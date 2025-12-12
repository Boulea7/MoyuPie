-- ============================================================
-- MoyuPie - Jump Processor (v1.7.0)
-- Quick navigation: jump forward/backward by fixed distance
-- ============================================================

local logger = require("moyupie.lua.utils.logger")
local hotkey_config = require("moyupie.lua.core.hotkey_config")
local config_io = require("moyupie.lua.core.config_io")

local M = {}

-- RIME key event result constants
local kRejected = 0
local kAccepted = 1
local kNoop = 2

-- Default settings
M.jump_forward_key = "Control+Shift+j"
M.jump_backward_key = "Control+Shift+k"
M.jump_distance = 1000  -- Default jump distance in bytes

-- Reference to dual_source_mgr (set during init)
local dual_source_mgr = nil

--- Initialize jump processor
-- @param dsm DualSourceManager instance
-- @param config table Configuration from config_io.read_config()
function M.init(dsm, config)
    dual_source_mgr = dsm

    if not config then
        logger.warning("JumpProcessor: no config provided, using defaults")
        return
    end

    -- Read jump hotkeys from config (lines 15-16)
    if config.jump_forward_key and config.jump_forward_key ~= "" then
        local normalized = hotkey_config.normalize(config.jump_forward_key)
        -- JUMP-003 FIX: Validate hotkey
        if normalized and hotkey_config.is_valid(normalized) then
            M.jump_forward_key = normalized
        else
            logger.warning("JumpProcessor: invalid jump_forward_key '%s', using default", config.jump_forward_key)
        end
    end

    if config.jump_backward_key and config.jump_backward_key ~= "" then
        local normalized = hotkey_config.normalize(config.jump_backward_key)
        -- JUMP-003 FIX: Validate hotkey
        if normalized and hotkey_config.is_valid(normalized) then
            M.jump_backward_key = normalized
        else
            logger.warning("JumpProcessor: invalid jump_backward_key '%s', using default", config.jump_backward_key)
        end
    end

    -- Read jump distance from config (line 17, optional)
    if config.jump_distance then
        local distance = tonumber(config.jump_distance)
        if distance and distance > 0 and distance <= 10000 then
            M.jump_distance = distance
        else
            logger.warning("JumpProcessor: invalid jump_distance %s, using default %d",
                           config.jump_distance, M.jump_distance)
        end
    end

    logger.info("JumpProcessor initialized: forward=%s, backward=%s, distance=%d",
                M.jump_forward_key, M.jump_backward_key, M.jump_distance)
end

--- Jump forward by specified distance
-- @param distance number Bytes to jump forward (default: M.jump_distance)
-- @return boolean Success status
function M.jump_forward(distance)
    if not dual_source_mgr or not dual_source_mgr:is_initialized() then
        logger.warning("JumpProcessor: manager not initialized")
        return false
    end

    -- JUMP-002 FIX: Validate and clamp distance parameter
    distance = tonumber(distance) or M.jump_distance
    if distance < 0 or distance > 10000 then
        logger.warning("JumpProcessor: invalid distance %d, using default %d", distance, M.jump_distance)
        distance = M.jump_distance
    end

    -- Get current progress
    local progress = dual_source_mgr:get_progress()
    if not progress or not progress.offset then
        logger.error("JumpProcessor: cannot get current offset")
        return false
    end

    local current_offset = progress.offset
    local new_offset = current_offset + distance

    -- Boundary check: don't jump beyond file size
    local reading_buffer = dual_source_mgr.reading_buffer
    if reading_buffer and reading_buffer.file_size then
        if new_offset >= reading_buffer.file_size then
            new_offset = reading_buffer.file_size
            logger.info("JumpProcessor: reached end of file")
        end
    end

    -- Perform jump
    if reading_buffer then
        reading_buffer:seek(new_offset, 0)  -- Reset UTF-8 offset

        -- JUMP-004 FIX: Get aligned offset from buffer after seek
        -- load_chunk() aligns byte_offset to UTF-8 boundary
        local buffer_state = reading_buffer:get_state()
        local aligned_offset = buffer_state.byte_offset

        logger.info("JumpProcessor: jumped forward %d bytes (%d -> %d, aligned: %d)",
                    distance, current_offset, new_offset, aligned_offset)

        -- JUMP-001 FIX: Preserve all progress fields (output_offset, last_read_*, etc.)
        local full_progress = dual_source_mgr:get_progress()
        full_progress.offset = aligned_offset  -- Use aligned offset
        full_progress.utf8_offset = 0  -- Reset UTF-8 offset after jump

        -- Save updated progress (preserves output_offset and last_read_* fields)
        config_io.write_progress(full_progress)
        return true
    end

    return false
end

--- Jump backward by specified distance
-- @param distance number Bytes to jump backward (default: M.jump_distance)
-- @return boolean Success status
function M.jump_backward(distance)
    if not dual_source_mgr or not dual_source_mgr:is_initialized() then
        logger.warning("JumpProcessor: manager not initialized")
        return false
    end

    -- JUMP-002 FIX: Validate and clamp distance parameter
    distance = tonumber(distance) or M.jump_distance
    if distance < 0 or distance > 10000 then
        logger.warning("JumpProcessor: invalid distance %d, using default %d", distance, M.jump_distance)
        distance = M.jump_distance
    end

    -- Get current progress
    local progress = dual_source_mgr:get_progress()
    if not progress or not progress.offset then
        logger.error("JumpProcessor: cannot get current offset")
        return false
    end

    local current_offset = progress.offset
    -- Ensure non-negative offset
    local new_offset = math.max(0, current_offset - distance)

    -- Perform jump
    local reading_buffer = dual_source_mgr.reading_buffer
    if reading_buffer then
        reading_buffer:seek(new_offset, 0)  -- Reset UTF-8 offset

        -- JUMP-004 FIX: Get aligned offset from buffer after seek
        -- load_chunk() aligns byte_offset to UTF-8 boundary
        local buffer_state = reading_buffer:get_state()
        local aligned_offset = buffer_state.byte_offset

        logger.info("JumpProcessor: jumped backward %d bytes (%d -> %d, aligned: %d)",
                    distance, current_offset, new_offset, aligned_offset)

        -- JUMP-001 FIX: Preserve all progress fields
        local full_progress = dual_source_mgr:get_progress()
        full_progress.offset = aligned_offset  -- Use aligned offset
        full_progress.utf8_offset = 0

        -- Save updated progress
        config_io.write_progress(full_progress)
        return true
    end

    return false
end

--- RIME Processor function
-- Handles Ctrl+Shift+J (forward) and Ctrl+Shift+K (backward)
-- @param key_event KeyEvent object from RIME
-- @param env Environment object
-- @return number kRejected/kAccepted/kNoop
function M.processor(key_event, env)
    -- Only handle key press, not release
    if key_event:release() then
        return kNoop
    end

    local key_repr = key_event:repr()

    -- Check jump forward
    if hotkey_config.matches(key_repr, M.jump_forward_key) then
        local success = M.jump_forward()
        if success then
            logger.info("Jump forward triggered via hotkey")

            -- Clear candidate cache to show new content
            -- (This will be done in moyupie.lua's processor)

            return kAccepted
        end
        return kNoop
    end

    -- Check jump backward
    if hotkey_config.matches(key_repr, M.jump_backward_key) then
        local success = M.jump_backward()
        if success then
            logger.info("Jump backward triggered via hotkey")

            -- Clear candidate cache to show new content
            -- (This will be done in moyupie.lua's processor)

            return kAccepted
        end
        return kNoop
    end

    return kNoop
end

return M
