-- ============================================================
-- MoyuPie - Mode Switcher Processor (F103)
-- Customizable hotkey to toggle normal/disguise mode
-- ============================================================

local logger = require("moyupie.lua.utils.logger")
local config_io = require("moyupie.lua.core.config_io")
local hotkey_config = require("moyupie.lua.core.hotkey_config")

local M = {}

-- RIME key event result constants
local kRejected = 0  -- Pass to next processor
local kAccepted = 1  -- Consume key, stop processing
local kNoop = 2      -- Do nothing, pass to next

-- Dynamic hotkey (set from config)
M.mode_switch_key = "Control+Shift+d"

--- Set mode switch hotkey
-- @param hotkey string Hotkey string (e.g., "Control+Shift+d")
function M.set_hotkey(hotkey)
    if hotkey and hotkey ~= "" then
        local normalized = hotkey_config.normalize(hotkey)
        if normalized and hotkey_config.is_valid(normalized) then
            M.mode_switch_key = normalized
            logger.info("ModeSwitcher: hotkey set to %s", M.mode_switch_key)
        else
            logger.warning("ModeSwitcher: invalid hotkey %s, using default", hotkey)
        end
    end
end

--- Check if key matches mode switch hotkey
-- @param key_repr string Key representation from RIME
-- @return boolean True if matches
local function is_mode_switch_key(key_repr)
    return hotkey_config.matches(key_repr, M.mode_switch_key)
end

--- Create mode switcher processor
-- @param dual_source_mgr DualSourceManager instance
-- @param on_mode_change function Optional callback(new_mode)
-- @return function RIME processor function
function M.create_processor(dual_source_mgr, on_mode_change)
    if not dual_source_mgr then
        logger.error("ModeSwitcher: no dual_source_mgr provided")
        return nil
    end

    --- RIME Processor function
    -- @param key_event KeyEvent object
    -- @param env Environment object
    -- @return number kRejected/kAccepted/kNoop
    local function processor(key_event, env)
        -- Only handle key press
        if key_event:release() then
            return kNoop
        end

        local key_repr = key_event:repr()
        if not is_mode_switch_key(key_repr) then
            return kNoop
        end

        -- Toggle mode
        local new_mode = dual_source_mgr:toggle_mode()
        logger.info("ModeSwitcher: mode changed to %s", new_mode)

        -- Update config file for persistence
        local config = config_io.read_config()
        if config then
            config.mode = new_mode
            config_io.write_config(config)
            logger.info("ModeSwitcher: config updated")
        end

        -- Call optional callback
        if on_mode_change then
            on_mode_change(new_mode)
        end

        -- Refresh UI to show mode change effect
        local context = env.engine.context
        if context then
            context:refresh_non_confirmed_composition()
        end

        return kAccepted
    end

    return processor
end

--- Alternative: Standalone processor for RIME registration
-- Set M.dual_source_mgr and M.on_mode_change before registration
M.dual_source_mgr = nil
M.on_mode_change = nil

function M.processor(key_event, env)
    if not M.dual_source_mgr then
        return kNoop
    end

    if key_event:release() then
        return kNoop
    end

    if not is_mode_switch_key(key_event:repr()) then
        return kNoop
    end

    local new_mode = M.dual_source_mgr:toggle_mode()
    logger.info("ModeSwitcher: mode changed to %s", new_mode)

    local config = config_io.read_config()
    if config then
        config.mode = new_mode
        config_io.write_config(config)
    end

    if M.on_mode_change then
        M.on_mode_change(new_mode)
    end

    local context = env.engine.context
    if context then
        context:refresh_non_confirmed_composition()
    end

    return kAccepted
end

--- Get current mode display text for UI feedback
-- @param mode string "normal" or "disguise"
-- @return string Display text
function M.get_mode_display(mode)
    if mode == "disguise" then
        return "[伪装模式]"
    else
        return "[普通模式]"
    end
end

--- Get current hotkey
-- @return string Current mode switch hotkey
function M.get_hotkey()
    return M.mode_switch_key
end

return M
