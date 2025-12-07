-- ============================================================
-- MoyuPie - Backspace Reread Processor (F102)
-- Intercepts BackSpace to rewind reading progress
-- ============================================================

local logger = require("moyupie.lua.utils.logger")

local M = {}

-- RIME key event result constants
local kRejected = 0  -- Pass to next processor
local kAccepted = 1  -- Consume key, stop processing
local kNoop = 2      -- Do nothing, pass to next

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

        -- Check if BackSpace
        local key_repr = key_event:repr()
        if key_repr ~= "BackSpace" then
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
            return kNoop  -- Let normal backspace handle it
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

    if key_event:repr() ~= "BackSpace" then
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

return M
