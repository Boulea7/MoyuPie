-- ============================================================
-- MoyuPie - RIME Filter Entry Module
-- Integrates text buffer, config I/O, and RIME Filter API
-- ============================================================

local platform = require("moyupie.lua.core.platform")
local config_io = require("moyupie.lua.core.config_io")
local text_buffer = require("moyupie.lua.core.text_buffer")
local logger = require("moyupie.lua.utils.logger")

local M = {}

-- Query cache for performance optimization
local query_cache = {}

--- Resolve content file path (handle relative paths)
-- Security: rejects path traversal attempts and paths outside RIME directory
-- @param content_file string Path from config (may be relative)
-- @return string|nil Full path to content file, or nil if unsafe
local function resolve_content_path(content_file)
    if not content_file or content_file == "" then
        return nil
    end

    -- Security: reject path traversal attempts
    if content_file:find("%.%.") then
        logger.warning("Blocked unsafe path traversal: %s", content_file)
        return nil
    end

    local rime_dir = platform.get_rime_user_dir()
    if not rime_dir then
        return nil
    end

    local full_path
    -- Check if absolute path (Unix: starts with /, Windows: starts with drive letter)
    if content_file:match("^[/\\]") or content_file:match("^%a:") then
        full_path = content_file
        -- Security: verify absolute path is within RIME directory
        -- Normalize path separators for comparison
        local normalized_path = full_path:gsub("\\", "/")
        local normalized_rime = rime_dir:gsub("\\", "/")
        if not normalized_path:find(normalized_rime, 1, true) then
            logger.warning("Blocked path outside RIME directory: %s", content_file)
            return nil
        end
    else
        -- Relative path: prepend RIME user directory
        full_path = rime_dir .. platform.PATH_SEP .. content_file
    end

    return full_path
end

-- Environment state keys
local ENV_KEYS = {
    SPEED = "speed",
    COMMIT_NOTIFIER = "commit_notifier",
    INITIALIZED = "moyupie_initialized"
}

--- Initialize MoyuPie filter
-- Called by RIME when the filter is loaded
-- @param env table RIME environment object
function M.init(env)
    -- Initialize logger (disabled by default, enable for debugging)
    logger.init({
        enabled = false,
        level = logger.LEVEL.DEBUG
    })

    logger.info("MoyuPie initializing...")

    -- Read configuration
    local config = config_io.read_config()
    if not config then
        logger.warning("No configuration found, using defaults")
        config = { offset = 0, content_file = "", speed = 1 }
    end

    -- Get effective offset (progress takes precedence)
    local byte_offset, utf8_offset = config_io.get_effective_offset()

    -- Initialize text buffer
    local content_file = config.content_file
    if content_file and content_file ~= "" then
        local full_path = resolve_content_path(content_file)
        if not full_path then
            logger.error("Invalid content file path: %s", content_file)
        else
            logger.debug("Content file path: %s", full_path)

            local init_ok = text_buffer.init(full_path, byte_offset, utf8_offset)
            if not init_ok then
                logger.error("Failed to initialize text buffer: %s",
                    text_buffer.get_error() or "unknown error")
            else
                logger.info("Text buffer initialized at offset %d", byte_offset)
            end
        end
    else
        logger.warning("No content file configured")
    end

    -- Store speed in environment
    env[ENV_KEYS.SPEED] = config.speed or 1

    -- Register commit notifier to track text selection
    env[ENV_KEYS.COMMIT_NOTIFIER] = env.engine.context.commit_notifier:connect(
        function(ctx)
            M.on_commit(ctx, env)
        end
    )

    env[ENV_KEYS.INITIALIZED] = true
    logger.info("MoyuPie initialized successfully")
end

--- Handle commit event when user selects a candidate
-- @param ctx table RIME context object
-- @param env table RIME environment object
local function on_commit(ctx, env)
    local cand = ctx:get_selected_candidate()

    -- Process all candidate types (not just "custom")
    -- This fixes the issue where only custom type was tracked
    if not cand then
        return
    end

    local text = ctx:get_commit_text()
    if not text or text == "" then
        return
    end

    local byte_count = #text
    local char_count = utf8.len(text) or 0

    logger.debug("Committed: %d bytes, %d chars", byte_count, char_count)

    -- Advance text buffer position
    text_buffer.advance(byte_count, char_count)

    -- Clear query cache
    query_cache = {}

    -- Save progress atomically
    local state = text_buffer.get_state()
    local save_ok = config_io.write_progress(state.byte_offset, state.utf8_offset)

    if save_ok then
        logger.debug("Progress saved: byte=%d, utf8=%d",
            state.byte_offset, state.utf8_offset)
    else
        logger.error("Failed to save progress")
    end
end

-- Expose on_commit for module reference
M.on_commit = on_commit

--- Query text from buffer with caching
-- @param char_length number Number of UTF-8 characters to retrieve
-- @return string Text content
local function query_text(char_length)
    -- Check cache first
    if query_cache[char_length] then
        logger.debug("Cache hit for length %d", char_length)
        return query_cache[char_length]
    end

    -- Check if buffer is finished
    if text_buffer.is_finished() then
        -- Try to reinitialize from config
        local config = config_io.read_config()
        if config and config.content_file ~= "" then
            local full_path = resolve_content_path(config.content_file)
            if full_path then
                local byte_offset, utf8_offset = config_io.get_effective_offset()
                text_buffer.init(full_path, byte_offset, utf8_offset)
            end
        end
        return ""
    end

    -- Get text from buffer
    local text = text_buffer.get_text(char_length)

    -- Cache result
    if text and text ~= "" then
        query_cache[char_length] = text
    end

    return text or ""
end

--- Main filter function
-- Called by RIME for each input to generate candidates
-- @param input iterator RIME candidate iterator
-- @param env table RIME environment object
function M.func(input, env)
    -- Collect all existing candidates
    local candidates = {}
    for cand in input:iter() do
        table.insert(candidates, cand)
    end

    -- Need at least one candidate to determine position
    if #candidates == 0 then
        return
    end

    -- Get first candidate as reference
    local first = candidates[1]
    local input_text = first.text
    local input_len = utf8.len(input_text) or 0

    -- Calculate requested text length based on speed
    local speed = env[ENV_KEYS.SPEED] or 1
    local request_len = math.floor(input_len * speed)

    if request_len < 1 then
        request_len = 1
    end

    logger.debug("Input: %s (len=%d), requesting %d chars",
        input_text, input_len, request_len)

    -- Query text from buffer
    local novel_text = query_text(request_len)

    -- Create custom candidate with novel text
    if novel_text and novel_text ~= "" then
        local custom_cand = Candidate(
            "moyupie",           -- type
            first.start,        -- start position
            first._end,         -- end position
            novel_text,         -- text content
            ""                  -- comment (empty for cleaner UI)
        )

        -- Insert custom candidate at the beginning
        table.insert(candidates, 1, custom_cand)
    end

    -- Yield all candidates
    for _, c in ipairs(candidates) do
        yield(c)
    end
end

--- Cleanup function
-- Called by RIME when the filter is unloaded
-- @param env table RIME environment object
function M.fini(env)
    logger.info("MoyuPie shutting down...")

    -- Disconnect commit notifier
    if env[ENV_KEYS.COMMIT_NOTIFIER] then
        env[ENV_KEYS.COMMIT_NOTIFIER]:disconnect()
        env[ENV_KEYS.COMMIT_NOTIFIER] = nil
    end

    -- Save final progress
    local state = text_buffer.get_state()
    if state and state.byte_offset > 0 then
        config_io.write_progress(state.byte_offset, state.utf8_offset)
        logger.info("Final progress saved")
    end

    env[ENV_KEYS.INITIALIZED] = false
    logger.info("MoyuPie shutdown complete")
end

return M
