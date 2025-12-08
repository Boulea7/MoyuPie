-- ============================================================
-- MoyuPie - Logger Module
-- Leveled logging with file output support
-- ============================================================

local platform = require("moyupie.lua.core.platform")

local M = {}

-- Log levels
M.LEVEL = {
    DEBUG = 1,
    INFO = 2,
    WARNING = 3,
    ERROR = 4,
    NONE = 5
}

-- Level names for output
local LEVEL_NAMES = {
    [1] = "DEBUG",
    [2] = "INFO",
    [3] = "WARN",
    [4] = "ERROR"
}

-- Default configuration
local config = {
    enabled = false,
    level = M.LEVEL.INFO,
    log_file = nil,
    max_size = 1024 * 1024,  -- 1MB max log file size
    console_output = false
}

--- Initialize logger with configuration
-- @param opts table Configuration options
--   - enabled: boolean Enable/disable logging
--   - level: number Minimum log level
--   - log_file: string|nil Log file path (nil for default)
--   - console_output: boolean Also print to console
function M.init(opts)
    opts = opts or {}

    config.enabled = opts.enabled or false
    config.level = opts.level or M.LEVEL.INFO
    config.console_output = opts.console_output or false

    if opts.log_file then
        config.log_file = opts.log_file
    else
        config.log_file = platform.get_config_path("moyupie.log")
    end

    -- Ensure config directory exists
    local dir = platform.get_moyupie_dir()
    if dir then
        platform.ensure_dir(dir)
    end
end

--- Check if logging should be performed
-- @param level number Log level to check
-- @return boolean True if should log
local function should_log(level)
    return config.enabled and level >= config.level
end

--- Format log message with timestamp and level
-- @param level number Log level
-- @param message string Log message
-- @return string Formatted log line
local function format_message(level, message)
    local timestamp = os.date("%Y-%m-%d %H:%M:%S")
    local level_name = LEVEL_NAMES[level] or "UNKNOWN"
    return string.format("[%s] [%s] %s", timestamp, level_name, message)
end

--- Get file size in bytes
-- @param path string File path
-- @return number File size or 0 if not exists
local function get_file_size(path)
    local f = io.open(path, "rb")
    if not f then return 0 end
    local size = f:seek("end")
    f:close()
    return size or 0
end

--- Rotate log file if too large
-- @param path string Log file path
local function rotate_if_needed(path)
    if not config.max_size or config.max_size <= 0 then
        return
    end

    local size = get_file_size(path)
    if size < config.max_size then
        return
    end

    -- Simple rotation: rename old file with .old suffix, then truncate
    local backup_path = path .. ".old"
    os.remove(backup_path)  -- Remove existing backup
    os.rename(path, backup_path)  -- Move current to backup
end

--- Write log message to file
-- @param formatted_message string Formatted log message
local function write_to_file(formatted_message)
    if not config.log_file then
        return
    end

    -- Check and rotate log file if exceeds max_size
    rotate_if_needed(config.log_file)

    local f = io.open(config.log_file, "a")
    if f then
        f:write(formatted_message .. "\n")
        f:close()
    end
end

--- Core logging function
-- @param level number Log level
-- @param message string Log message
-- @param ... any Additional arguments for string.format
local function log(level, message, ...)
    if not should_log(level) then
        return
    end

    -- Format message with additional arguments if provided
    if select("#", ...) > 0 then
        local ok, formatted = pcall(string.format, message, ...)
        if ok then
            message = formatted
        end
    end

    local formatted = format_message(level, message)

    -- Write to file
    write_to_file(formatted)

    -- Console output (for debugging)
    if config.console_output then
        print(formatted)
    end
end

--- Log debug message
-- @param message string Log message
-- @param ... any Additional arguments
function M.debug(message, ...)
    log(M.LEVEL.DEBUG, message, ...)
end

--- Log info message
-- @param message string Log message
-- @param ... any Additional arguments
function M.info(message, ...)
    log(M.LEVEL.INFO, message, ...)
end

--- Log warning message
-- @param message string Log message
-- @param ... any Additional arguments
function M.warning(message, ...)
    log(M.LEVEL.WARNING, message, ...)
end

--- Log error message
-- @param message string Log message
-- @param ... any Additional arguments
function M.error(message, ...)
    log(M.LEVEL.ERROR, message, ...)
end

--- Enable logging
function M.enable()
    config.enabled = true
end

--- Disable logging
function M.disable()
    config.enabled = false
end

--- Set log level
-- @param level number New log level
function M.set_level(level)
    config.level = level
end

--- Get current configuration
-- @return table Current configuration
function M.get_config()
    return {
        enabled = config.enabled,
        level = config.level,
        log_file = config.log_file
    }
end

--- Clear log file
function M.clear()
    if config.log_file then
        local f = io.open(config.log_file, "w")
        if f then
            f:close()
        end
    end
end

-- ============================================================
-- Reading Log (F202) - Separate from debug logging
-- Records committed text to a user-specified file
-- ============================================================

-- Reading log configuration (independent of debug logging)
local reading_log = {
    enabled = false,
    file_path = nil
}

--- Initialize reading log with file path
-- @param file_path string Path to reading log file
-- @param enabled boolean Enable/disable reading log
function M.init_reading_log(file_path, enabled)
    reading_log.enabled = enabled or false
    reading_log.file_path = file_path

    if reading_log.enabled and reading_log.file_path then
        -- Ensure parent directory exists
        local dir = reading_log.file_path:match("^(.+)[/\\][^/\\]+$")
        if dir then
            platform.ensure_dir(dir)
        end
        M.info("Reading log initialized: %s", reading_log.file_path)
    end
end

--- Check if reading log is active
-- @return boolean True if reading log is enabled and configured
function M.is_reading_log_active()
    return reading_log.enabled and reading_log.file_path ~= nil
        and reading_log.file_path ~= ""
end

--- Write reading content to log file
-- Format: [2025-12-07 10:30:00] 张三走进房间...
-- @param text string The reading text that was committed
-- @param timestamp string Optional timestamp (defaults to current time)
-- @return boolean Success status
function M.write_reading_log(text, timestamp)
    if not M.is_reading_log_active() then
        return false
    end

    if not text or text == "" then
        return false
    end

    -- Use provided timestamp or generate current
    timestamp = timestamp or os.date("%Y-%m-%d %H:%M:%S")

    -- Format: [timestamp] text
    local line = string.format("[%s] %s\n", timestamp, text)

    -- Append to reading log file
    local f, err = io.open(reading_log.file_path, "a")
    if not f then
        M.warning("Failed to open reading log: %s", err or "unknown error")
        return false
    end

    -- Protect both write and close operations
    local ok, write_err = pcall(function()
        f:write(line)
        f:flush()
        f:close()
    end)

    if not ok then
        -- Ensure file is closed even on error
        pcall(function() f:close() end)
        M.warning("Failed to write reading log: %s", write_err or "unknown error")
        return false
    end

    return true
end

--- Get reading log file path
-- @return string|nil Current reading log file path
function M.get_reading_log_path()
    return reading_log.file_path
end

--- Clear reading log file
function M.clear_reading_log()
    if reading_log.file_path then
        local f = io.open(reading_log.file_path, "w")
        if f then
            f:close()
            M.info("Reading log cleared: %s", reading_log.file_path)
        end
    end
end

return M
