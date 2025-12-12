-- ============================================================
-- MoyuPie - Configuration I/O Module
-- Atomic file operations with config/progress separation
-- ============================================================

local platform = require("moyupie.lua.core.platform")
local logger = require("moyupie.lua.utils.logger")

local M = {}

-- File names
local CONFIG_FILE = "config.txt"
local PROGRESS_FILE = "progress.dat"

-- ============================================================
-- Cache system for performance optimization (PERF-001)
-- Uses file size as mtime proxy due to librime-lua sandbox
-- ============================================================

-- Cache storage structure:
-- {
--   config = {data = {...}, size = 1234},
--   progress = {data = {...}, size = 567}
-- }
local file_cache = {
    config = nil,
    progress = nil
}

--- Get file size (proxy for mtime in librime-lua sandbox)
-- @param path string File path
-- @return number|nil File size in bytes, nil if error
local function get_file_size(path)
    if not path then
        return nil
    end

    local f = io.open(path, "r")
    if not f then
        return nil
    end

    local size = f:seek("end")
    f:close()

    return size
end

--- Check if cached data is valid
-- @param cache_entry table Cache entry with {data, size} fields
-- @param current_size number Current file size
-- @return boolean True if cache is valid
local function is_cache_valid(cache_entry, current_size)
    if not cache_entry then
        return false
    end

    if not cache_entry.data or not cache_entry.size then
        return false
    end

    -- Cache valid if file size unchanged
    return cache_entry.size == current_size
end

--- Invalidate all caches (called on write operations)
local function invalidate_caches()
    file_cache.config = nil
    file_cache.progress = nil
end

-- ============================================================
-- Atomic File Operations
-- ============================================================

--- Atomic file write using temp file + rename
-- Ensures crash safety: either complete write or no change
--
-- SECURITY NOTE: Lua standard library lacks fsync() system call.
-- f:flush() only flushes to OS buffer, not guaranteed to disk.
-- Risk: System crash before OS flush may cause data loss.
-- Mitigation: This is acceptable for progress tracking use case.
-- For critical data, use Python side with os.fsync().
--
-- @param path string Target file path
-- @param content string Content to write
-- @return boolean Success status
function M.atomic_write(path, content)
    if not path then
        return false
    end

    local tmp_path = path .. ".tmp"

    -- Write to temp file
    local f, err = io.open(tmp_path, "w")
    if not f then
        return false
    end

    local ok, write_err = pcall(function()
        f:write(content)
        f:flush()  -- Flushes to OS buffer (not fsync - see note above)
    end)
    f:close()

    if not ok then
        os.remove(tmp_path)
        return false
    end

    -- Platform-specific atomic rename
    if platform.IS_WINDOWS then
        -- Windows: use backup mechanism for safety
        local backup_path = path .. ".bak"
        os.remove(backup_path)  -- Remove old backup if exists

        -- Backup original file (if exists)
        local orig_exists = io.open(path, "r")
        if orig_exists then
            orig_exists:close()
            local backup_ok = os.rename(path, backup_path)
            if not backup_ok then
                os.remove(tmp_path)
                return false
            end
        end

        -- Rename temp to target
        local rename_ok = os.rename(tmp_path, path)
        if rename_ok then
            os.remove(backup_path)  -- Clean up backup on success
            return true
        else
            -- Restore backup on failure
            if orig_exists then
                os.rename(backup_path, path)
            end
            os.remove(tmp_path)
            return false
        end
    else
        -- Unix: atomic rename (overwrites target automatically)
        local rename_ok = os.rename(tmp_path, path)
        if not rename_ok then
            os.remove(tmp_path)
            return false
        end
        return true
    end
end

--- Read configuration file
-- Config file format (line-based, v1.9.0: 19 lines):
--   Line 1: initial offset (number)
--   Line 2: content file path / reading_file (string)
--   Line 3: speed multiplier (number)
--   Line 4: mode - "normal" or "disguise" (optional, default: normal)
--   Line 5: output_file - path for disguise mode (optional)
--   Line 6: output_offset - offset for output file (optional)
--   Line 7: mode_switch_key - hotkey for mode switch (optional, default: Control+Shift+d)
--   Line 8: reread_key - hotkey for reread (optional, default: BackSpace)
--   Line 9: log_enabled - 0 or 1 for reading log (optional, default: 0)
--   Line 10: log_file - reading log file path (optional)
--   Line 11: content_source_type - "txt" or "rss" (optional, default: txt)
--   Line 12: rss_url - RSS source URL (optional)
--   Line 13: switch_source_key - hotkey for source switching (v1.5.0, default: Control+n)
--   Line 14: source_order - comma-separated source IDs (v1.5.0)
--   Line 15: jump_forward_key - hotkey for jumping forward (v1.7.0, default: Control+Shift+j)
--   Line 16: jump_backward_key - hotkey for jumping backward (v1.7.0, default: Control+Shift+k)
--   Line 17: jump_distance - distance in bytes to jump (v1.7.0, default: 1000)
--   Line 18: rhythm_enabled - 0 or 1 for rhythm simulation (v1.9.0, default: 0)
--   Line 19: rhythm_skip_count - inputs to skip before updating content (v1.9.0, default: 2)
-- @return table|nil Configuration table
function M.read_config()
    local path = platform.get_config_path(CONFIG_FILE)
    if not path then
        return nil
    end

    local f = io.open(path, "r")
    if not f then
        return nil
    end

    local config = {}

    -- Line 1: offset (reading source offset)
    local line = f:read("*l")
    config.offset = tonumber(line) or 0

    -- Line 2: content file path (reading source)
    line = f:read("*l")
    config.content_file = line or ""

    -- Line 3: speed
    line = f:read("*l")
    config.speed = tonumber(line) or 1

    -- Line 4: mode (optional, default: normal)
    line = f:read("*l")
    if line and line ~= "" then
        config.mode = line
    else
        config.mode = "normal"
    end

    -- Line 5: output file (for disguise mode)
    line = f:read("*l")
    config.output_file = line or ""

    -- Line 6: output offset
    line = f:read("*l")
    config.output_offset = tonumber(line) or 0

    -- Line 7: mode switch hotkey (optional, default: Control+Shift+d)
    line = f:read("*l")
    if line and line ~= "" then
        config.mode_switch_key = line
    else
        config.mode_switch_key = "Control+Shift+d"
    end

    -- Line 8: reread hotkey (optional, default: BackSpace)
    line = f:read("*l")
    if line and line ~= "" then
        config.reread_key = line
    else
        config.reread_key = "BackSpace"
    end

    -- Line 9: log enabled (optional, default: 0)
    line = f:read("*l")
    config.log_enabled = (tonumber(line) or 0) == 1

    -- Line 10: log file path (optional)
    line = f:read("*l")
    config.log_file = line or ""

    -- Line 11: content source type (optional, default: txt)
    line = f:read("*l")
    if line and line ~= "" then
        config.content_source_type = line
    else
        config.content_source_type = "txt"
    end

    -- Line 12: RSS URL (optional)
    line = f:read("*l")
    config.rss_url = line or ""

    -- Line 13: switch source hotkey (v1.5.0, optional, default: Control+n)
    line = f:read("*l")
    if line and line ~= "" then
        config.switch_source_key = line
    else
        config.switch_source_key = "Control+n"
    end

    -- Line 14: source order (v1.5.0, comma-separated source IDs)
    line = f:read("*l")
    config.source_order = line or ""

    -- Line 15: jump forward hotkey (v1.7.0, optional, default: Control+Shift+j)
    line = f:read("*l")
    if line and line ~= "" then
        config.jump_forward_key = line
    else
        config.jump_forward_key = "Control+Shift+j"
    end

    -- Line 16: jump backward hotkey (v1.7.0, optional, default: Control+Shift+k)
    line = f:read("*l")
    if line and line ~= "" then
        config.jump_backward_key = line
    else
        config.jump_backward_key = "Control+Shift+k"
    end

    -- Line 17: jump distance in bytes (v1.7.0, optional, default: 1000)
    line = f:read("*l")
    if line and line ~= "" then
        config.jump_distance = tonumber(line) or 1000
    else
        config.jump_distance = 1000
    end

    -- Line 18: rhythm enabled (v1.9.0, optional, default: 0)
    line = f:read("*l")
    config.rhythm_enabled = (tonumber(line) or 0) == 1

    -- Line 19: rhythm skip count (v1.9.0, optional, default: 2)
    line = f:read("*l")
    if line and line ~= "" then
        config.rhythm_skip_count = tonumber(line) or 2
    else
        config.rhythm_skip_count = 2
    end

    f:close()
    return config
end

--- Write configuration file
-- @param config table Configuration with all fields (19 lines, v1.9.0)
-- @return boolean Success status
function M.write_config(config)
    local path = platform.get_config_path(CONFIG_FILE)
    if not path then
        return false
    end

    -- Ensure directory exists
    platform.ensure_dir(platform.get_moyupie_dir())

    local content = string.format("%d\n%s\n%s\n%s\n%s\n%d\n%s\n%s\n%d\n%s\n%s\n%s\n%s\n%s\n%s\n%s\n%s\n%d\n%d\n",
        config.offset or 0,
        config.content_file or "",
        config.speed or 1,
        config.mode or "normal",
        config.output_file or "",
        config.output_offset or 0,
        config.mode_switch_key or "Control+Shift+d",
        config.reread_key or "BackSpace",
        config.log_enabled and 1 or 0,
        config.log_file or "",
        config.content_source_type or "txt",
        config.rss_url or "",
        config.switch_source_key or "Control+n",    -- v1.5.0: Line 13
        config.source_order or "",                   -- v1.5.0: Line 14
        config.jump_forward_key or "Control+Shift+j",  -- v1.7.0: Line 15
        config.jump_backward_key or "Control+Shift+k", -- v1.7.0: Line 16
        tostring(config.jump_distance or 1000),        -- v1.7.0: Line 17
        config.rhythm_enabled and 1 or 0,              -- v1.9.0: Line 18
        config.rhythm_skip_count or 2                  -- v1.9.0: Line 19
    )

    local write_ok = M.atomic_write(path, content)

    -- PERF-001: Invalidate cache on successful write
    if write_ok then
        invalidate_caches()
    end

    return write_ok
end

--- Read progress file
-- Progress file format (key=value):
--   offset=12345              (reading source byte offset)
--   utf8_offset=6789          (reading source UTF-8 offset)
--   output_offset=1234        (output source byte offset, for disguise mode)
--   output_utf8_offset=567    (output source UTF-8 offset)
--   last_read_bytes=20        (last committed text byte count, for reread)
--   last_read_chars=10        (last committed text char count, for reread)
--   last_update=2025-12-03T10:30:00
-- @return table|nil Progress table
function M.read_progress()
    local path = platform.get_config_path(PROGRESS_FILE)
    if not path then
        return nil
    end

    local f = io.open(path, "r")
    if not f then
        return nil
    end

    local progress = {}
    for line in f:lines() do
        -- Skip empty lines
        if not line:match("^%s*$") then
            local key, value = line:match("^([%w_]+)=(.+)$")
            if key and value then
                -- Numeric fields
                if key == "offset" or key == "utf8_offset" or
                   key == "output_offset" or key == "output_utf8_offset" or
                   key == "last_read_bytes" or key == "last_read_chars" then
                    progress[key] = tonumber(value) or 0
                else
                    progress[key] = value
                end
            end
        end
    end
    f:close()

    return progress
end

--- Write progress file using atomic write
-- @param progress table Progress data with optional fields:
--   offset, utf8_offset - reading source offsets
--   output_offset, output_utf8_offset - output source offsets (disguise mode)
--   last_read_bytes, last_read_chars - for reread feature
-- @return boolean Success status
function M.write_progress(progress)
    local path = platform.get_config_path(PROGRESS_FILE)
    if not path then
        return false
    end

    -- Ensure directory exists
    platform.ensure_dir(platform.get_moyupie_dir())

    -- Handle legacy call signature: write_progress(offset_number)
    -- Note: Legacy two-argument call is no longer supported; use table instead
    if type(progress) == "number" then
        local offset = progress
        progress = { offset = offset, utf8_offset = 0 }
        logger.warning("Legacy write_progress(number) call detected, use table format instead")
    end

    local lines = {}
    table.insert(lines, string.format("offset=%d", progress.offset or 0))
    table.insert(lines, string.format("utf8_offset=%d", progress.utf8_offset or 0))

    -- Output source progress (for disguise mode)
    if progress.output_offset then
        table.insert(lines, string.format("output_offset=%d", progress.output_offset))
    end
    if progress.output_utf8_offset then
        table.insert(lines, string.format("output_utf8_offset=%d", progress.output_utf8_offset))
    end

    -- Last read info (for reread feature)
    if progress.last_read_bytes then
        table.insert(lines, string.format("last_read_bytes=%d", progress.last_read_bytes))
    end
    if progress.last_read_chars then
        table.insert(lines, string.format("last_read_chars=%d", progress.last_read_chars))
    end

    table.insert(lines, string.format("last_update=%s", os.date("%Y-%m-%dT%H:%M:%S")))

    local content = table.concat(lines, "\n") .. "\n"
    local write_ok = M.atomic_write(path, content)

    -- PERF-001: Invalidate cache on successful write
    if write_ok then
        invalidate_caches()
    end

    return write_ok
end

--- Get effective offset (progress takes precedence over config)
-- @return number, number byte_offset, utf8_offset
function M.get_effective_offset()
    local progress = M.read_progress()
    if progress and progress.offset then
        return progress.offset, progress.utf8_offset or 0
    end

    local config = M.read_config()
    if config and config.offset then
        return config.offset, 0
    end

    return 0, 0
end

--- Get configuration path for external use
-- @return string|nil Config file path
function M.get_config_file_path()
    return platform.get_config_path(CONFIG_FILE)
end

--- Get progress path for external use
-- @return string|nil Progress file path
function M.get_progress_file_path()
    return platform.get_config_path(PROGRESS_FILE)
end

-- ============================================================
-- Cached Read Operations (PERF-001 Optimization)
-- ============================================================

--- Read configuration file with caching (PERF-001 optimization)
-- M4 FIX: Disabled caching for config.txt because file-size-only validation
-- cannot detect same-size content changes (e.g., speed 1.0 -> 2.0).
-- Config changes are frequent in multi-source scenarios.
-- @return table|nil Configuration table
function M.read_config_cached()
    -- M4 FIX: Directly read without caching to ensure consistency
    -- when Python modifies config.txt (e.g., speed changes, source switches)
    return M.read_config()
end

--- Read progress file with caching (PERF-001 optimization)
-- Uses file size as mtime proxy for cache invalidation
-- @return table|nil Progress table
function M.read_progress_cached()
    local path = platform.get_config_path(PROGRESS_FILE)
    if not path then
        return nil
    end

    -- Get current file size
    local current_size = get_file_size(path)
    if not current_size then
        -- File doesn't exist - return empty progress
        return nil
    end

    -- Check cache validity
    if is_cache_valid(file_cache.progress, current_size) then
        logger.debug("Progress cache hit (size=%d)", current_size)
        return file_cache.progress.data
    end

    -- Cache miss or invalid - read from file
    logger.debug("Progress cache miss, reloading (size=%d)", current_size)
    local progress = M.read_progress()

    if progress then
        -- Update cache
        file_cache.progress = {
            data = progress,
            size = current_size
        }
    end

    return progress
end

return M
