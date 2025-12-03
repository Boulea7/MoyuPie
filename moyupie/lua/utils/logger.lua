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

--- Write log message to file
-- @param formatted_message string Formatted log message
local function write_to_file(formatted_message)
    if not config.log_file then
        return
    end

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

return M
