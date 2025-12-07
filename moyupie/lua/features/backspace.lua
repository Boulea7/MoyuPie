-- ============================================================
-- MoyuPie - Backspace Reread Processor (F102)
-- Customizable hotkey to rewind reading progress
-- ============================================================

local logger = require("moyupie.lua.utils.logger")
local hotkey_config = require("moyupie.lua.core.hotkey_config")

local M = {}

-- RIME key event result constants
local kRejected = 0  -- Pass to next processor
local kAccepted = 1  -- Consume key, stop processing
local kNoop = 2      -- Do nothing, pass to next

-- Dynamic hotkey (set from config)
M.reread_key = "BackSpace"

--- Set reread hotkey
-- @param hotkey string Hotkey string (e.g., "BackSpace" or "Control+b")
function M.set_hotkey(hotkey)
    if hotkey and hotkey ~= "" then
        local normalized = hotkey_config.normalize(hotkey)
        if normalized and hotkey_config.is_valid(normalized) then
            M.reread_key = normalized
            logger.info("BackspaceProcessor: hotkey set to %s", M.reread_key)
        else
            logger.warning("BackspaceProcessor: invalid hotkey %s, using default", hotkey)
        end
    end
end

--- Check if key matches reread hotkey
-- @param key_repr string Key representation from RIME
-- @return boolean True if matches
local function is_reread_key(key_repr)
    return hotkey_config.matches(key_repr, M.reread_key)
end

--- Create backspace processor
-- @param dual_source_mgr DualSourceManager instance from camouflage module
-- @return function RIME processor function
function M.create_processor(dual_source_mgr)
    if not dual_source_mgr then
        logger.error("BackspaceProcessor: no dual_source_mgr provided")
        return nil
    end

    --- RIME Processor function
    -- @param key_event KeyEvent object
    -- @param env Environment object with engine, etc.
    -- @return number kRejected/kAccepted/kNoop
    local function processor(key_event, env)
        -- Only handle key press, not release
        if key_event:release() then
            return kNoop
        end

        -- Check if reread key
        local key_repr = key_event:repr()
        if not is_reread_key(key_repr) then
            return kNoop
        end

        -- Get input context
        local context = env.engine.context
        if not context then
            return kNoop
        end

        -- Only reread when input is empty (no pending input)
        -- This prevents interference with normal editing
        local input = context.input
        if input and input ~= "" then
            return kNoop  -- Let normal key handle it
        end

        -- Check if manager is initialized and has content to reread
        if not dual_source_mgr:is_initialized() then
            return kNoop
        end

        -- Attempt reread
        local success = dual_source_mgr:reread()
        if success then
            logger.info("BackspaceProcessor: reread triggered")
            -- Notify RIME to refresh candidates
            -- This triggers filter to re-run with new offset
            context:refresh_non_confirmed_composition()
            return kAccepted  -- Consume the key
        end

        -- No content to reread (at beginning or no last_read)
        return kNoop
    end

    return processor
end

--- Alternative: Standalone processor for RIME registration
-- This version uses a global reference set externally
-- Usage: Set M.dual_source_mgr before registration
M.dual_source_mgr = nil

function M.processor(key_event, env)
    if not M.dual_source_mgr then
        return kNoop
    end

    -- Delegate to internal logic
    if key_event:release() then
        return kNoop
    end

    if not is_reread_key(key_event:repr()) then
        return kNoop
    end

    local context = env.engine.context
    if not context then
        return kNoop
    end

    if context.input and context.input ~= "" then
        return kNoop
    end

    if not M.dual_source_mgr:is_initialized() then
        return kNoop
    end

    local success = M.dual_source_mgr:reread()
    if success then
        logger.info("BackspaceProcessor: reread triggered")
        context:refresh_non_confirmed_composition()
        return kAccepted
    end

    return kNoop
end

--- Get current hotkey
-- @return string Current reread hotkey
function M.get_hotkey()
    return M.reread_key
end

return M
