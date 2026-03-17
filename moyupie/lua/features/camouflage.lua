-- ============================================================
-- MoyuPie - Camouflage Module (Dual Source Manager)
-- Manages reading source (display) and output source (commit)
-- v1.10.0: Added sliding window optimization for large files (F201)
-- ============================================================

local platform = require("moyupie.lua.core.platform")
local logger = require("moyupie.lua.utils.logger")

local M = {}

-- Maximum UTF-8 bytes per character
local MAX_UTF8_BACKTRACK = 6
local DEFAULT_CHUNK_SIZE = 3000  -- PERF-002: Increased from 1000 to reduce I/O operations

-- v1.10.0: Sliding window constants for large file optimization
local MAX_WINDOW_SIZE = 65536        -- 64KB max window in memory
local MAX_CHUNK_SIZE = 32768         -- 32KB max single read
local LARGE_FILE_THRESHOLD = 10485760 -- 10MB threshold for large file mode
local PRELOAD_TRIGGER = 0.75         -- Trigger window slide at 75% position

--- Check if byte is UTF-8 continuation byte (10xxxxxx)
local function is_utf8_continuation(byte)
    return byte and byte >= 128 and byte < 192
end

--- TextBuffer class for independent buffer instances
-- Unlike the singleton text_buffer module, this allows multiple instances
local TextBuffer = {}
TextBuffer.__index = TextBuffer

function TextBuffer.new()
    local self = setmetatable({}, TextBuffer)
    self.content = ""
    self.file_path = nil
    self.file_size = 0
    self.byte_offset = 0
    self.utf8_offset = 0
    self.utf8_offset_in_chunk = 0
    self.chunk_start_byte = 0
    self.chunk_size = DEFAULT_CHUNK_SIZE
    self.finished = false
    self.error_message = nil
    -- v1.10.0: Sliding window state
    self.is_large_file = false
    self.window_start_byte = 0
    self.backward_buffer = ""
    return self
end

function TextBuffer:init(file_path, byte_offset, utf8_offset)
    self.file_path = file_path
    self.byte_offset = byte_offset or 0
    self.utf8_offset = utf8_offset or 0
    self.utf8_offset_in_chunk = 0
    self.chunk_start_byte = self.byte_offset
    self.finished = false
    self.error_message = nil
    self.content = ""
    self.chunk_size = DEFAULT_CHUNK_SIZE
    -- v1.10.0: Reset sliding window state
    self.is_large_file = false
    self.window_start_byte = self.byte_offset
    self.backward_buffer = ""

    if not file_path or file_path == "" then
        self.error_message = "No content file specified"
        self.finished = true
        return false
    end

    local f = io.open(file_path, "rb")
    if not f then
        self.error_message = "Cannot open content file: " .. file_path
        self.finished = true
        return false
    end

    self.file_size = f:seek("end")
    f:close()

    -- v1.10.0: Detect large file and enable sliding window mode
    if self.file_size > LARGE_FILE_THRESHOLD then
        self.is_large_file = true
        self.chunk_size = MAX_CHUNK_SIZE
    end

    if self.byte_offset >= self.file_size then
        self.finished = true
        return true
    end

    return self:load_chunk()
end

function TextBuffer:load_chunk()
    if self.finished or not self.file_path then
        return false
    end

    local f = io.open(self.file_path, "rb")
    if not f then
        self.error_message = "Cannot open file for reading"
        self.finished = true
        return false
    end

    -- v1.10.0: Limit chunk size for large files
    local read_size = self.chunk_size
    if self.is_large_file and read_size > MAX_CHUNK_SIZE then
        read_size = MAX_CHUNK_SIZE
    end

    local backtrack_start = math.max(self.byte_offset - MAX_UTF8_BACKTRACK, 0)
    f:seek("set", backtrack_start)
    local raw = f:read(read_size + (self.byte_offset - backtrack_start))

    if not raw or raw == "" then
        self.finished = true
        f:close()
        return true
    end

    local rel_start = self.byte_offset - backtrack_start
    local backtrack_count = 0
    -- Use MAX_UTF8_BACKTRACK constant (6 bytes for safety margin)
    while rel_start > 0 and backtrack_count < MAX_UTF8_BACKTRACK and is_utf8_continuation(raw:byte(rel_start + 1)) do
        rel_start = rel_start - 1
        backtrack_count = backtrack_count + 1
    end

    -- Validate we found a valid UTF-8 start byte
    local start_byte = raw:byte(rel_start + 1)
    if start_byte and is_utf8_continuation(start_byte) then
        -- Still in continuation bytes - corrupted data
        self.error_message = "UTF-8 boundary correction failed"
        logger.error("UTF-8 boundary correction failed for file: %s at offset %d",
            self.file_path or "unknown", self.byte_offset)
        self.finished = true
        f:close()
        return false
    end

    self.byte_offset = backtrack_start + rel_start
    self.chunk_start_byte = self.byte_offset
    self.window_start_byte = self.byte_offset  -- v1.10.0

    local content = raw:sub(rel_start + 1)
    local ok = content ~= "" and pcall(utf8.codes, content)
    if not ok then
        self.error_message = "UTF-8 correction failed"
        logger.error("UTF-8 validation failed for file: %s at offset %d",
            self.file_path or "unknown", self.byte_offset)
        self.finished = true
        f:close()
        return false
    end

    f:close()

    -- v1.10.0: Save backward buffer for reread support in large file mode
    if self.is_large_file and self.content ~= "" then
        self.backward_buffer = self.content
    end

    self.content = content
    self.utf8_offset_in_chunk = 0

    if self.content == "" then
        self.finished = true
    end

    return true
end

function TextBuffer:get_text(char_length)
    if self.finished or not self.content or self.content == "" then
        return ""
    end

    local start_byte = utf8.offset(self.content, self.utf8_offset_in_chunk + 1)
    if not start_byte then
        self:load_chunk()
        return ""
    end

    local end_byte = utf8.offset(self.content, self.utf8_offset_in_chunk + char_length + 1)
    if not end_byte then
        -- v1.10.0: Limit expansion for large files
        local max_expansion = self.is_large_file and MAX_WINDOW_SIZE or 100000
        if self.chunk_size < max_expansion then
            self.chunk_size = math.min(self.chunk_size * 2, max_expansion)
            self:load_chunk()
            start_byte = utf8.offset(self.content, self.utf8_offset_in_chunk + 1)
            end_byte = utf8.offset(self.content, self.utf8_offset_in_chunk + char_length + 1)
        end
        if not end_byte then
            end_byte = #self.content + 1
        end
        if not start_byte then
            return ""
        end
    end

    return string.sub(self.content, start_byte, end_byte - 1)
end

function TextBuffer:advance(byte_count, char_count)
    self.byte_offset = self.byte_offset + byte_count
    self.utf8_offset = self.utf8_offset + char_count
    self.utf8_offset_in_chunk = self.utf8_offset_in_chunk + char_count

    if self.byte_offset >= self.file_size then
        self.finished = true
        return
    end

    local next_byte = utf8.offset(self.content, self.utf8_offset_in_chunk + 1)
    if not next_byte then
        self.utf8_offset_in_chunk = 0
        self.chunk_start_byte = self.byte_offset
        self:load_chunk()
    end

    -- v1.10.0: Trigger preload at 75% window position for large files
    if self.is_large_file then
        local window_used = self.byte_offset - self.window_start_byte
        local window_total = #self.content
        if window_total > 0 and (window_used / window_total) > PRELOAD_TRIGGER then
            self.backward_buffer = self.content
            self.utf8_offset_in_chunk = 0
            self.chunk_start_byte = self.byte_offset
            self:load_chunk()
        end
    end
end

--- Get previous content from backward buffer (for reread feature)
-- v1.10.0: Enables re-reading previously consumed content
-- @param char_count number Maximum characters to retrieve
-- @return string Previous content (may be empty if unavailable)
function TextBuffer:reread_previous(char_count)
    if self.backward_buffer == "" then
        return ""
    end
    local len = utf8.len(self.backward_buffer) or 0
    if len == 0 then
        return ""
    end
    local start_pos = math.max(1, len - char_count + 1)
    local start_byte = utf8.offset(self.backward_buffer, start_pos)
    if not start_byte then
        return self.backward_buffer
    end
    return self.backward_buffer:sub(start_byte)
end

function TextBuffer:seek(byte_offset, utf8_offset)
    self.byte_offset = byte_offset or 0
    self.utf8_offset = utf8_offset or 0
    self.utf8_offset_in_chunk = 0
    self.chunk_start_byte = self.byte_offset
    self.finished = self.byte_offset >= self.file_size
    self.error_message = nil
    -- v1.10.0: Use appropriate chunk size for large files
    self.chunk_size = self.is_large_file and MAX_CHUNK_SIZE or DEFAULT_CHUNK_SIZE
    self.window_start_byte = self.byte_offset
    self.backward_buffer = ""  -- Clear backward buffer on seek

    if not self.finished then
        self:load_chunk()
    end
end

function TextBuffer:get_state()
    return {
        byte_offset = self.byte_offset,
        utf8_offset = self.utf8_offset,
        finished = self.finished,
        error_message = self.error_message,
        file_size = self.file_size,
        is_large_file = self.is_large_file  -- v1.10.0
    }
end

function TextBuffer:is_finished()
    return self.finished
end

-- ============================================================
-- DualSourceManager - Main public interface
-- ============================================================

local DualSourceManager = {}
DualSourceManager.__index = DualSourceManager

--- Create new dual source manager instance
-- @return DualSourceManager
function M.new()
    local self = setmetatable({}, DualSourceManager)
    self.reading_buffer = nil  -- For display (novel)
    self.output_buffer = nil   -- For output (work document)
    self.mode = "normal"       -- "normal" or "disguise"
    self.last_read_bytes = 0   -- For reread feature
    self.last_read_chars = 0
    self.initialized = false
    return self
end

--- Initialize dual source manager
-- @param config table Configuration from config_io.read_config()
-- @param progress table Progress from config_io.read_progress() (optional)
-- @return boolean Success status
function DualSourceManager:init(config, progress)
    if not config then
        logger.error("DualSourceManager: no config provided")
        return false
    end

    self.mode = config.mode or "normal"
    progress = progress or {}

    -- Initialize reading source (always required)
    local reading_path = config.content_file
    if reading_path and reading_path ~= "" then
        -- Resolve relative path
        reading_path = self:resolve_path(reading_path)
        if reading_path then
            self.reading_buffer = TextBuffer.new()
            local byte_off = progress.offset or config.offset or 0
            local utf8_off = progress.utf8_offset or 0
            if not self.reading_buffer:init(reading_path, byte_off, utf8_off) then
                logger.error("Failed to init reading buffer: %s",
                    self.reading_buffer.error_message or "unknown")
                return false
            end
            logger.info("Reading source initialized: %s at offset %d", reading_path, byte_off)
        end
    end

    -- Initialize output source (only for disguise mode)
    if self.mode == "disguise" and config.output_file and config.output_file ~= "" then
        local output_path = self:resolve_path(config.output_file)
        if output_path then
            self.output_buffer = TextBuffer.new()
            local byte_off = progress.output_offset or config.output_offset or 0
            local utf8_off = progress.output_utf8_offset or 0
            if not self.output_buffer:init(output_path, byte_off, utf8_off) then
                logger.warning("Failed to init output buffer: %s",
                    self.output_buffer.error_message or "unknown")
                -- Continue without output buffer in normal mode
                self.output_buffer = nil
                self.mode = "normal"
            else
                logger.info("Output source initialized: %s at offset %d", output_path, byte_off)
            end
        end
    end

    -- Load last read info for reread
    self.last_read_bytes = progress.last_read_bytes or 0
    self.last_read_chars = progress.last_read_chars or 0

    self.initialized = self.reading_buffer ~= nil
    return self.initialized
end

--- Normalize path for comparison (lowercase on Windows, forward slashes)
-- @param path string Path to normalize
-- @return string Normalized path without trailing slash
local function normalize_path(path)
    if not path then return "" end
    local norm = path:gsub("\\", "/"):gsub("/+$", "")
    -- Lowercase on Windows for case-insensitive comparison
    if platform.IS_WINDOWS then
        norm = norm:lower()
    end
    return norm
end

--- Check if path is strictly within base directory (prefix match)
-- Prevents bypass via similar directory names like /rime_evil/
-- @param path string Path to check
-- @param base string Base directory
-- @return boolean True if path is within base
local function is_path_within(path, base)
    local norm_path = normalize_path(path)
    local norm_base = normalize_path(base)

    -- Exact match is allowed
    if norm_path == norm_base then
        return true
    end

    -- Strict prefix match: must be base + "/"
    local prefix = norm_base .. "/"
    return norm_path:sub(1, #prefix) == prefix
end

--- Resolve content path (relative to RIME directory)
-- Security: comprehensive path traversal protection
-- @param file_path string Path from config
-- @return string|nil Full path or nil if invalid
function DualSourceManager:resolve_path(file_path)
    if not file_path or file_path == "" then
        return nil
    end

    -- Security: comprehensive path traversal checks
    -- Block: .., URL-encoded dots (%2e, %2E), NULL bytes, control characters
    if file_path:match("%.%.") or
       file_path:match("%%2[eE]") or
       file_path:match("%z") or
       file_path:match("[\1-\31]") then
        logger.warning("Blocked unsafe path: %s", file_path)
        return nil
    end

    -- Normalize path separators for validation
    local normalized = file_path:gsub("\\", "/")

    -- Block multiple slashes and leading dots
    if normalized:match("//") or normalized:match("^%.") then
        logger.warning("Blocked malformed path: %s", file_path)
        return nil
    end

    local rime_dir = platform.get_rime_user_dir()
    if not rime_dir then
        return nil
    end

    local resolved_path

    -- Handle absolute vs relative paths
    if file_path:match("^[/\\]") or file_path:match("^%a:") then
        -- Absolute path
        resolved_path = file_path
    else
        -- Relative path: prepend RIME directory
        resolved_path = rime_dir .. platform.PATH_SEP .. file_path
    end

    -- SECURITY FIX: Use strict prefix matching instead of string.find
    -- This prevents bypass via directory names like /rime_evil/
    if not is_path_within(resolved_path, rime_dir) then
        logger.warning("Path escapes RIME directory: %s -> %s", file_path, resolved_path)
        return nil
    end

    -- Note: librime-lua sandbox doesn't have lfs for symlink detection
    -- Symlink attacks should be mitigated by Python config tool validation
    -- (dropbox_handler.py checks for symlinks before copying)

    return resolved_path
end

--- Get display text (from reading source)
-- Used to show in candidate box
-- @param char_length number Number of UTF-8 characters
-- @return string Text content
function DualSourceManager:get_display_text(char_length)
    if not self.reading_buffer then
        return ""
    end
    return self.reading_buffer:get_text(char_length)
end

--- Get output text (from output source in disguise mode, or reading source)
-- Used for actual commit
-- @param char_length number Number of UTF-8 characters
-- @return string Text content
function DualSourceManager:get_output_text(char_length)
    if self.mode == "disguise" and self.output_buffer then
        return self.output_buffer:get_text(char_length)
    end
    -- Normal mode: output = display
    return self:get_display_text(char_length)
end

--- Commit text and advance both sources
-- Call this when user selects a candidate
-- @param display_text string The displayed text (for byte/char count)
-- @param output_text string The output text (may differ in disguise mode)
function DualSourceManager:commit(display_text, output_text)
    if not display_text then
        return
    end

    local display_bytes = #display_text
    local display_chars = utf8.len(display_text) or 0

    -- Save for reread feature
    self.last_read_bytes = display_bytes
    self.last_read_chars = display_chars

    -- Advance reading source
    if self.reading_buffer then
        self.reading_buffer:advance(display_bytes, display_chars)
    end

    -- Advance output source (in disguise mode)
    if self.mode == "disguise" and self.output_buffer and output_text then
        local output_bytes = #output_text
        local output_chars = utf8.len(output_text) or 0
        self.output_buffer:advance(output_bytes, output_chars)
    end
end

--- Reread: go back to previous position
-- For re-reading content that was just committed
-- @return boolean Success status
function DualSourceManager:reread()
    if not self.reading_buffer or self.last_read_bytes == 0 then
        return false
    end

    local state = self.reading_buffer:get_state()
    local new_byte = math.max(0, state.byte_offset - self.last_read_bytes)
    local new_utf8 = math.max(0, state.utf8_offset - self.last_read_chars)

    self.reading_buffer:seek(new_byte, new_utf8)
    logger.info("Reread: moved back %d bytes to offset %d", self.last_read_bytes, new_byte)

    -- Note: output source is NOT rewound (user still needs work output)
    return true
end

--- Toggle mode between normal and disguise
-- @return string New mode
function DualSourceManager:toggle_mode()
    if self.mode == "normal" then
        if self.output_buffer then
            self.mode = "disguise"
        else
            logger.warning("Cannot switch to disguise mode: no output source configured")
        end
    else
        self.mode = "normal"
    end
    logger.info("Mode switched to: %s", self.mode)
    return self.mode
end

--- Get current mode
-- @return string "normal" or "disguise"
function DualSourceManager:get_mode()
    return self.mode
end

--- Set mode directly
-- @param mode string "normal" or "disguise"
function DualSourceManager:set_mode(mode)
    if mode == "disguise" and not self.output_buffer then
        logger.warning("Cannot set disguise mode: no output source")
        return
    end
    self.mode = mode
end

--- Get progress data for saving
-- @return table Progress data for config_io.write_progress()
function DualSourceManager:get_progress()
    local progress = {
        last_read_bytes = self.last_read_bytes,
        last_read_chars = self.last_read_chars
    }

    if self.reading_buffer then
        local state = self.reading_buffer:get_state()
        progress.offset = state.byte_offset
        progress.utf8_offset = state.utf8_offset
    end

    if self.output_buffer then
        local state = self.output_buffer:get_state()
        progress.output_offset = state.byte_offset
        progress.output_utf8_offset = state.utf8_offset
    end

    return progress
end

--- Check if reading source is finished
-- @return boolean True if finished
function DualSourceManager:is_finished()
    return not self.reading_buffer or self.reading_buffer:is_finished()
end

--- Check if initialized
-- @return boolean True if initialized successfully
function DualSourceManager:is_initialized()
    return self.initialized
end

return M
