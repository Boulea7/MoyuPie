-- ============================================================
-- MoyuPie - Source Switcher Module (F109)
-- Hotkey-based content source switching with ring navigation
-- v1.8.0: Added visual feedback for source switching
-- ============================================================

local config_io = require("moyupie.lua.core.config_io")
local hotkey_config = require("moyupie.lua.core.hotkey_config")
local logger = require("moyupie.lua.utils.logger")
local platform = require("moyupie.lua.core.platform")

local M = {}

-- Default hotkey for source switching
M.switch_source_key = "Control+n"

-- Source order list (populated from config)
M.source_order = {}

-- Current source index in the ring (1-based)
M.current_index = 1

-- Last known active source ID
M.active_source_id = nil

-- F109+ Visual feedback (v1.8.0)
M.last_switch_time = 0      -- os.time() when last switch occurred
M.last_switch_source = nil  -- Name of the switched source
M.feedback_duration = 2     -- Seconds to show feedback

-- ============================================================
-- Source Order Management
-- ============================================================

--- Parse source order string into a list of source IDs
-- @param order_str string Comma-separated source IDs
-- @return table List of source ID strings
local function parse_source_order(order_str)
    local sources = {}
    if not order_str or order_str == "" then
        return sources
    end

    for id in order_str:gmatch("[^,]+") do
        -- Trim whitespace
        local trimmed = id:match("^%s*(.-)%s*$")
        if trimmed and trimmed ~= "" then
            table.insert(sources, trimmed)
        end
    end

    return sources
end

--- Find index of a source ID in the order list
-- @param source_id string Source ID to find
-- @return number|nil Index (1-based), or nil if not found
local function find_source_index(source_id)
    if not source_id then
        return nil
    end

    for i, id in ipairs(M.source_order) do
        if id == source_id then
            return i
        end
    end

    return nil
end

--- Get the next source ID in the ring
-- @return string|nil Next source ID, or nil if no sources
local function get_next_source()
    if #M.source_order == 0 then
        return nil
    end

    -- Move to next index (wrap around)
    M.current_index = M.current_index % #M.source_order + 1

    return M.source_order[M.current_index]
end

--- Get the previous source ID in the ring
-- @return string|nil Previous source ID, or nil if no sources
local function get_previous_source()
    if #M.source_order == 0 then
        return nil
    end

    -- Move to previous index (wrap around)
    M.current_index = M.current_index - 1
    if M.current_index < 1 then
        M.current_index = #M.source_order
    end

    return M.source_order[M.current_index]
end

-- ============================================================
-- Source Switching Logic
-- ============================================================

--- Extract a JSON string value safely, handling escaped quotes
-- @param json string JSON fragment
-- @param key string Key to extract
-- @return string|nil Value or nil if not found
local function extract_json_string(json, key)
    -- Pattern: "key": "value" or "key" : "value"
    -- Handles escaped quotes within value
    local pattern = '"' .. key .. '"%s*:%s*"'
    local start_pos = json:find(pattern)
    if not start_pos then
        return nil
    end

    -- Find the opening quote of the value
    local value_start = json:find('"', start_pos + #key + 2)
    if not value_start then
        return nil
    end

    -- Find the closing quote, handling escaped quotes
    local i = value_start + 1
    local result = {}
    while i <= #json do
        local c = json:sub(i, i)
        if c == '\\' and i + 1 <= #json then
            -- Escaped character
            local next_c = json:sub(i + 1, i + 1)
            if next_c == '"' then
                table.insert(result, '"')
            elseif next_c == '\\' then
                table.insert(result, '\\')
            elseif next_c == 'n' then
                table.insert(result, '\n')
            elseif next_c == 't' then
                table.insert(result, '\t')
            else
                table.insert(result, next_c)
            end
            i = i + 2
        elseif c == '"' then
            -- End of string
            break
        else
            table.insert(result, c)
            i = i + 1
        end
    end

    return table.concat(result)
end

--- Extract a JSON number value
-- @param json string JSON fragment
-- @param key string Key to extract
-- @return number|nil Value or nil if not found
local function extract_json_number(json, key)
    -- Pattern: "key": 123 or "key" : 123.456
    local pattern = '"' .. key .. '"%s*:%s*([%-]?%d+%.?%d*)'
    local value = json:match(pattern)
    return value and tonumber(value)
end

--- Load source metadata from sources.json
-- Note: Due to librime-lua sandbox, we can only read the file directly
-- H4 FIX: Improved JSON parsing with better object boundary detection
-- @return table|nil Source metadata map {id -> {name, path, type, progress}}
local function load_sources_metadata()
    local moyupie_dir = platform.get_moyupie_dir()
    if not moyupie_dir then
        return nil
    end

    -- Security: Use normalized path to prevent path traversal
    local sources_path = platform.normalize_path(
        moyupie_dir .. platform.PATH_SEP .. "sources.json"
    )

    -- Security: Verify path is within moyupie directory
    if not sources_path then
        logger.warning("Failed to normalize sources.json path")
        return nil
    end

    -- Additional check: ensure path starts with moyupie_dir
    local moyupie_dir_normalized = platform.normalize_path(moyupie_dir)
    if not moyupie_dir_normalized or
       not sources_path:find("^" .. moyupie_dir_normalized:gsub("([%.%+%-%*%?%[%]%^%$%(%)%%])", "%%%1"), 1) then
        logger.error("SECURITY: Blocked path outside moyupie directory: %s", sources_path or "nil")
        return nil
    end

    -- Try to read sources.json
    local f = io.open(sources_path, "r")
    if not f then
        logger.debug("sources.json not found at %s", sources_path)
        return nil
    end

    local content = f:read("*a")
    f:close()

    if not content or content == "" then
        return nil
    end

    -- H4 FIX: Improved JSON parsing
    -- Parse by finding balanced braces for each object in the "sources" array
    local metadata = {}

    -- Find the "sources" array start
    local sources_start = content:find('"sources"%s*:%s*%[')
    if not sources_start then
        logger.warning("sources array not found in sources.json")
        return metadata
    end

    -- Extract each object by matching balanced braces
    -- Start after the opening bracket of sources array
    local array_start = content:find('%[', sources_start)
    if not array_start then
        return metadata
    end

    local pos = array_start + 1
    while pos <= #content do
        -- Find the next object start
        local obj_start = content:find('{', pos)
        if not obj_start then
            break
        end

        -- Find matching closing brace using depth counting
        local depth = 1
        local obj_end = obj_start + 1
        local in_string = false
        local escape = false

        while obj_end <= #content and depth > 0 do
            local c = content:sub(obj_end, obj_end)

            if escape then
                escape = false
            elseif c == '\\' then
                escape = true
            elseif c == '"' then
                in_string = not in_string
            elseif not in_string then
                if c == '{' then
                    depth = depth + 1
                elseif c == '}' then
                    depth = depth - 1
                elseif c == ']' and depth == 0 then
                    -- End of sources array
                    break
                end
            end
            obj_end = obj_end + 1
        end

        if depth == 0 then
            -- Found a complete object
            local obj_json = content:sub(obj_start, obj_end)

            -- Extract fields using safe extraction functions
            local id = extract_json_string(obj_json, "id")
            local name = extract_json_string(obj_json, "name")
            local source_type = extract_json_string(obj_json, "type")
            local path = extract_json_string(obj_json, "path")
            local progress = extract_json_number(obj_json, "progress") or 0

            -- Security: Validate UUID format (only allow hex chars and hyphens)
            if id and not id:match('^[a-f0-9%-]+$') then
                logger.warning("SECURITY: Invalid source ID format, skipping: %s", id)
            elseif id then
                metadata[id] = {
                    name = name or "Unknown",
                    type = source_type or "txt",
                    path = path or "",
                    progress = progress
                }
            end
        end

        pos = obj_end + 1
    end

    return metadata
end

--- Switch to the next source in the ring
-- Updates config.txt with new source information
-- @param env table RIME environment (for notification)
-- @return boolean Success status
function M.switch_to_next(env)
    local next_id = get_next_source()
    if not next_id then
        logger.warning("No sources available for switching")
        return false
    end

    return M.switch_to_source(next_id, env)
end

--- Switch to a specific source by ID
-- @param source_id string Target source ID
-- @param env table RIME environment (for notification)
-- @return boolean Success status
function M.switch_to_source(source_id, env)
    if not source_id then
        return false
    end

    -- Load source metadata
    local metadata = load_sources_metadata()
    if not metadata then
        logger.warning("Failed to load sources metadata")
        return false
    end

    local source = metadata[source_id]
    if not source then
        logger.warning("Source not found: %s", source_id)
        return false
    end

    -- Read current config
    local config = config_io.read_config()
    if not config then
        logger.error("Failed to read config for source switching")
        return false
    end

    -- Update config with new source info
    config.offset = source.progress
    config.content_file = source.path
    config.content_source_type = source.type

    -- For RSS sources, set rss_url
    if source.type == "rss" then
        config.rss_url = source.path
    else
        config.rss_url = ""
    end

    -- Write updated config
    local success = config_io.write_config(config)

    if success then
        -- H3 FIX: Also sync progress.dat to ensure Lua-side offset is correct
        -- This prevents the old progress from overriding the new source's offset
        local progress_success = config_io.write_progress({
            offset = source.progress,
            utf8_offset = 0
        })
        if not progress_success then
            logger.warning("Failed to sync progress.dat during source switch")
        end

        M.active_source_id = source_id
        -- Update current_index to match the new active source
        local idx = find_source_index(source_id)
        if idx then
            M.current_index = idx
        end

        -- F109+ Visual feedback (v1.8.0)
        M.last_switch_time = os.time()
        M.last_switch_source = source.name

        logger.info("Switched to source: %s (%s)", source.name, source_id)

        -- Note: Notification to user would require env access
        -- In practice, the candidate display will change on next filter call
    else
        logger.error("Failed to write config for source switching")
    end

    return success
end

-- ============================================================
-- Initialization and Configuration
-- ============================================================

--- Initialize source switcher from config
-- Called at module load and after config changes
function M.init()
    local config = config_io.read_config_cached()
    if not config then
        logger.debug("No config available for source switcher init")
        return
    end

    -- Set hotkey
    if config.switch_source_key and config.switch_source_key ~= "" then
        local normalized = hotkey_config.normalize(config.switch_source_key)
        if normalized and hotkey_config.is_valid(normalized) then
            M.switch_source_key = normalized
            logger.debug("Source switch hotkey set to: %s", M.switch_source_key)
        end
    end

    -- Parse source order
    if config.source_order and config.source_order ~= "" then
        M.source_order = parse_source_order(config.source_order)
        logger.debug("Loaded %d sources in order", #M.source_order)
    end

    -- Determine current index based on active source
    -- The active source is identified by matching config.content_file
    if #M.source_order > 0 then
        local metadata = load_sources_metadata()
        if metadata then
            for id, source in pairs(metadata) do
                if source.path == config.content_file then
                    M.active_source_id = id
                    local idx = find_source_index(id)
                    if idx then
                        M.current_index = idx
                        logger.debug("Current source index: %d (%s)", M.current_index, source.name)
                    end
                    break
                end
            end
        end
    end
end

--- Reload configuration (call after config changes)
function M.reload()
    M.init()
end

-- ============================================================
-- Processor for Hotkey Handling
-- ============================================================

--- Process key event for source switching (F109)
-- @param key_event userdata RIME key event
-- @param env table RIME environment
-- @return number 0=kRejected, 1=kAccepted, 2=kNoop
function M.processor(key_event, env)
    local kNoop = 2
    local kAccepted = 1
    local kRejected = 0

    -- Ignore key release events
    if key_event:release() then
        return kNoop
    end

    -- Check if this is the switch source hotkey
    local key_repr = key_event:repr()
    if not hotkey_config.matches(key_repr, M.switch_source_key) then
        return kNoop
    end

    -- Check if we have sources to switch between
    if #M.source_order < 2 then
        logger.debug("Not enough sources for switching (count=%d)", #M.source_order)
        return kNoop
    end

    -- Perform the switch
    local success = M.switch_to_next(env)

    if success then
        logger.info("Source switched via hotkey")
        return kAccepted
    else
        logger.warning("Source switch failed")
        return kNoop
    end
end

--- Get current source name for display
-- @return string Current source name, or "Unknown" if not available
function M.get_current_source_name()
    if not M.active_source_id then
        return "Unknown"
    end

    local metadata = load_sources_metadata()
    if metadata and metadata[M.active_source_id] then
        return metadata[M.active_source_id].name
    end

    return "Unknown"
end

--- Get source count
-- @return number Number of available sources
function M.get_source_count()
    return #M.source_order
end

--- Get visual feedback message for source switch (F109+ v1.8.0)
-- Returns a message if a recent switch occurred, nil otherwise
-- @return string|nil Feedback message like "📚 Novel A (2/5)"
function M.get_switch_feedback()
    if not M.last_switch_source then
        return nil
    end

    local elapsed = os.time() - M.last_switch_time
    if elapsed > M.feedback_duration then
        -- Feedback expired, clear the state
        M.last_switch_source = nil
        return nil
    end

    -- Format: "📚 Source Name (index/total)"
    local total = #M.source_order
    local index = M.current_index
    return string.format("📚 %s (%d/%d)", M.last_switch_source, index, total)
end

--- Clear visual feedback manually
-- Call this after displaying the feedback
function M.clear_feedback()
    M.last_switch_source = nil
    M.last_switch_time = 0
end

-- Initialize on module load
M.init()

return M
