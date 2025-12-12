-- ============================================================
-- MoyuPie - RIME Filter & Processor Entry Module (v1.9.0)
-- Integrates dual-source camouflage, backspace reread, mode switch
-- Adds customizable hotkeys (F108), reading log (F202)
-- Adds multi-source management (F105) and punctuation matching (F106)
-- Adds hotkey source switching (F109)
-- Adds jump navigation (v1.7.0)
-- Adds rhythm simulation (v1.9.0, F207)
-- ============================================================

local platform = require("moyupie.lua.core.platform")
local config_io = require("moyupie.lua.core.config_io")
local hotkey_config = require("moyupie.lua.core.hotkey_config")
local logger = require("moyupie.lua.utils.logger")
local camouflage = require("moyupie.lua.features.camouflage")
local backspace = require("moyupie.lua.features.backspace")
local mode_switcher = require("moyupie.lua.features.mode_switcher")
local source_switcher = require("moyupie.lua.features.source_switcher")
local jump = require("moyupie.lua.features.jump")  -- v1.7.0

local M = {}

-- Query cache for performance optimization (with size limit to prevent memory leak)
local query_cache = {}
local cache_keys_order = {}  -- Track insertion order for LRU eviction
local MAX_CACHE_SIZE = 50    -- Maximum cached entries

-- Global dual source manager instance
local dual_source_mgr = nil

-- RIME key event result constants
local kRejected = 0
local kAccepted = 1
local kNoop = 2

-- Environment state keys
local ENV_KEYS = {
    SPEED = "speed",
    COMMIT_NOTIFIER = "commit_notifier",
    INITIALIZED = "moyupie_initialized",
    -- v1.9.0: Rhythm simulation state
    RHYTHM_ENABLED = "rhythm_enabled",
    RHYTHM_SKIP_COUNT = "rhythm_skip_count",
    RHYTHM_LAST_UPDATE_LEN = "rhythm_last_update_len",
    RHYTHM_CACHED_DISPLAY = "rhythm_cached_display",
    RHYTHM_CACHED_OUTPUT = "rhythm_cached_output"
}

-- Punctuation boundaries for intelligent line breaking (F106)
-- Chinese and English punctuation marks that indicate sentence completion
local PUNCTUATION_BOUNDARIES = {
    ["."] = true, ["。"] = true,
    ["!"] = true, ["！"] = true,
    ["?"] = true, ["？"] = true,
    -- SEC-01 FIX: Use proper Lua string escaping for quotes
    ['"'] = true, ["\226\128\156"] = true, ["\226\128\157"] = true,  -- UTF-8 for Chinese quotes
    ["'"] = true, ["\226\128\152"] = true, ["\226\128\153"] = true,  -- UTF-8 for Chinese single quotes
    [";"] = true, ["；"] = true,
    [":"] = true, ["："] = true,
    [","] = true, ["，"] = true,  -- Include commas for better line breaking
}

-- ============================================================
-- Helper Functions
-- ============================================================

--- Extract UTF-8 character at specific position (1-indexed)
-- @param text string UTF-8 text
-- @param pos number Character position (1-indexed)
-- @return string|nil Single UTF-8 character or nil
local function utf8_char_at(text, pos)
    if not text or text == "" or pos < 1 then
        return nil
    end

    local byte_start = utf8.offset(text, pos)
    if not byte_start then
        return nil
    end

    local byte_end = utf8.offset(text, pos + 1)
    if not byte_end then
        byte_end = #text + 1
    end

    return string.sub(text, byte_start, byte_end - 1)
end

--- Adjust chunk boundary to end at punctuation marks (F106)
-- Searches within a window (target_length to target_length * 1.2) for
-- sentence-ending punctuation. Falls back to target_length if none found.
-- @param text string UTF-8 text to adjust
-- @param target_length number Target character length
-- @return string Adjusted text ending at punctuation or original length
local function adjust_chunk_boundary(text, target_length)
    if not text or text == "" or target_length < 1 then
        return text or ""
    end

    local text_len = utf8.len(text) or 0
    if text_len == 0 then
        return ""
    end

    -- If text is shorter than target, return as is
    if text_len <= target_length then
        return text
    end

    -- Search window: target_length to target_length * 1.2
    local max_search = math.min(text_len, math.floor(target_length * 1.2))
    local best_pos = target_length

    -- Search for punctuation from target_length to max_search
    for i = target_length, max_search do
        local char = utf8_char_at(text, i)
        if char and PUNCTUATION_BOUNDARIES[char] then
            best_pos = i
            break
        elseif not char then
            -- Invalid UTF-8 sequence detected, stop search
            logger.warning("Invalid UTF-8 at position %d, stopping boundary search", i)
            break
        end
    end

    -- Extract substring from start to best_pos (inclusive)
    local byte_start = 1
    local byte_end = utf8.offset(text, best_pos + 1)
    if not byte_end then
        byte_end = #text + 1
    end

    return string.sub(text, byte_start, byte_end - 1)
end

-- ============================================================
-- Filter Functions
-- ============================================================

--- Initialize MoyuPie filter
-- Called by RIME when the filter is loaded
-- @param env table RIME environment object
function M.init(env)
    -- Initialize logger (disabled by default, enable for debugging)
    logger.init({
        enabled = false,
        level = logger.LEVEL.DEBUG
    })

    logger.info("MoyuPie v1.9.0 initializing...")

    -- Read configuration
    local config = config_io.read_config()
    if not config then
        logger.warning("No configuration found, using defaults")
        config = {
            offset = 0,
            content_file = "",
            speed = 1,
            mode = "normal",
            output_file = "",
            output_offset = 0,
            mode_switch_key = "Control+Shift+d",
            reread_key = "BackSpace",
            log_enabled = false,
            log_file = "",
            jump_forward_key = "Control+Shift+j",  -- v1.7.0
            jump_backward_key = "Control+Shift+k", -- v1.7.0
            jump_distance = 1000,                   -- v1.7.0
            rhythm_enabled = false,                 -- v1.9.0
            rhythm_skip_count = 2                   -- v1.9.0
        }
    end

    -- Read progress
    local progress = config_io.read_progress()

    -- Initialize dual source manager
    dual_source_mgr = camouflage.new()
    local init_ok = dual_source_mgr:init(config, progress)

    if not init_ok then
        -- CRITICAL: Do not mark as initialized if init failed
        env[ENV_KEYS.INITIALIZED] = false
        logger.error("Failed to initialize DualSourceManager; aborting init")
        return
    end

    logger.info("DualSourceManager initialized, mode: %s", dual_source_mgr:get_mode())

    -- Store speed in environment
    env[ENV_KEYS.SPEED] = config.speed or 1

    -- v1.9.0: Store rhythm configuration in environment
    env[ENV_KEYS.RHYTHM_ENABLED] = config.rhythm_enabled or false
    env[ENV_KEYS.RHYTHM_SKIP_COUNT] = config.rhythm_skip_count or 2
    env[ENV_KEYS.RHYTHM_LAST_UPDATE_LEN] = 0
    env[ENV_KEYS.RHYTHM_CACHED_DISPLAY] = nil
    env[ENV_KEYS.RHYTHM_CACHED_OUTPUT] = nil

    if env[ENV_KEYS.RHYTHM_ENABLED] then
        logger.info("Rhythm simulation enabled: skip_count=%d", env[ENV_KEYS.RHYTHM_SKIP_COUNT])
    end

    -- F108: Configure customizable hotkeys
    mode_switcher.set_hotkey(config.mode_switch_key)
    backspace.set_hotkey(config.reread_key)
    logger.info("Hotkeys configured: mode_switch=%s, reread=%s",
        mode_switcher.get_hotkey(), backspace.get_hotkey())

    -- v1.7.0: Initialize jump processor
    jump.init(dual_source_mgr, config)
    -- JUMP-004 FIX: Use jump module's keys for logging
    logger.info("Jump processor initialized: forward=%s, backward=%s, distance=%d",
        jump.jump_forward_key,
        jump.jump_backward_key,
        jump.jump_distance)

    -- F202: Initialize reading log
    if config.log_enabled and config.log_file and config.log_file ~= "" then
        logger.init_reading_log(config.log_file, true)
        logger.info("Reading log enabled: %s", config.log_file)
    end

    -- Register commit notifier to track text selection
    env[ENV_KEYS.COMMIT_NOTIFIER] = env.engine.context.commit_notifier:connect(
        function(ctx)
            M.on_commit(ctx, env)
        end
    )

    -- Set up processor references for standalone mode
    backspace.dual_source_mgr = dual_source_mgr
    mode_switcher.dual_source_mgr = dual_source_mgr
    mode_switcher.on_mode_change = function(new_mode)
        -- Clear cache on mode change (both data and order list)
        query_cache = {}
        cache_keys_order = {}
    end

    env[ENV_KEYS.INITIALIZED] = true
    logger.info("MoyuPie initialized successfully")
end

--- Handle commit event when user selects a candidate
-- @param ctx table RIME context object
-- @param env table RIME environment object
local function on_commit(ctx, env)
    local cand = ctx:get_selected_candidate()

    if not cand then
        return
    end

    -- Check if this is our candidate
    if cand.type ~= "moyupie" then
        return
    end

    local text = ctx:get_commit_text()
    if not text or text == "" then
        return
    end

    logger.debug("Committed: %s", text)

    -- Get display and output text for dual source tracking
    local display_text = text
    local output_text = nil

    -- In disguise mode, the committed text is from output source
    -- We need to advance both sources appropriately
    if dual_source_mgr then
        local mode = dual_source_mgr:get_mode()
        if mode == "disguise" then
            -- In disguise mode, text is from output source
            -- Display text is in the comment, get it from cache
            output_text = text
            -- Get actual reading content for logging
            display_text = cand.comment or text
        end
        dual_source_mgr:commit(display_text, output_text)
    end

    -- F202: Write to reading log if enabled
    if logger.is_reading_log_active() then
        local log_text = display_text or text
        local ok = logger.write_reading_log(log_text)
        if ok then
            logger.debug("Reading log written: %s", log_text:sub(1, 20))
        end
    end

    -- Clear query cache
    query_cache = {}
    cache_keys_order = {}

    -- v1.9.0: Reset rhythm state on commit
    env[ENV_KEYS.RHYTHM_LAST_UPDATE_LEN] = 0
    env[ENV_KEYS.RHYTHM_CACHED_DISPLAY] = nil
    env[ENV_KEYS.RHYTHM_CACHED_OUTPUT] = nil

    -- Save progress atomically
    if dual_source_mgr then
        local progress = dual_source_mgr:get_progress()
        local save_ok = config_io.write_progress(progress)

        if save_ok then
            logger.debug("Progress saved: offset=%d", progress.offset or 0)
        else
            logger.error("Failed to save progress")
        end
    end
end

-- Expose on_commit for module reference
M.on_commit = on_commit

--- Query text from dual source manager with caching
-- @param char_length number Number of UTF-8 characters to retrieve
-- @return string, string display_text, output_text
local function query_text(char_length)
    -- Check cache first
    local cache_key = char_length
    if query_cache[cache_key] then
        logger.debug("Cache hit for length %d", char_length)
        return query_cache[cache_key].display, query_cache[cache_key].output
    end

    if not dual_source_mgr or not dual_source_mgr:is_initialized() then
        return "", ""
    end

    -- Check if finished
    if dual_source_mgr:is_finished() then
        -- Try to reinitialize from config (use cached version for performance)
        local config = config_io.read_config_cached()
        local progress = config_io.read_progress_cached()
        if config then
            dual_source_mgr:init(config, progress)
        end
        return "", ""
    end

    -- Get text from dual source manager
    local display_text = dual_source_mgr:get_display_text(char_length)
    local output_text = dual_source_mgr:get_output_text(char_length)

    -- Cache result with LRU eviction
    if display_text and display_text ~= "" then
        -- Remove old entry if exists (prevent duplicates in order list)
        if query_cache[cache_key] then
            for i, k in ipairs(cache_keys_order) do
                if k == cache_key then
                    table.remove(cache_keys_order, i)
                    break
                end
            end
        end

        query_cache[cache_key] = {
            display = display_text,
            output = output_text
        }
        table.insert(cache_keys_order, cache_key)

        -- Evict oldest entry if cache is full
        while #cache_keys_order > MAX_CACHE_SIZE do
            local oldest = table.remove(cache_keys_order, 1)
            query_cache[oldest] = nil
        end
    end

    return display_text or "", output_text or ""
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

    -- v1.9.0: Rhythm simulation (F207)
    -- Skip content update if within rhythm skip count
    local rhythm_enabled = env[ENV_KEYS.RHYTHM_ENABLED]
    local rhythm_skip_count = env[ENV_KEYS.RHYTHM_SKIP_COUNT] or 2
    local last_update_len = env[ENV_KEYS.RHYTHM_LAST_UPDATE_LEN] or 0

    local display_text, output_text

    if rhythm_enabled and input_len > 0 then
        local delta = input_len - last_update_len

        -- Use cached content if within skip count
        if delta > 0 and delta < rhythm_skip_count then
            display_text = env[ENV_KEYS.RHYTHM_CACHED_DISPLAY]
            output_text = env[ENV_KEYS.RHYTHM_CACHED_OUTPUT]

            if display_text then
                logger.debug("Rhythm: using cached content (delta=%d, skip=%d)",
                    delta, rhythm_skip_count)
            end
        end

        -- Update content if no cache or exceeded skip count
        if not display_text or display_text == "" then
            -- F106: Query extra text for punctuation boundary adjustment
            -- Request 1.2x text to search for sentence-ending punctuation
            local fetch_len = math.floor(request_len * 1.2)
            local raw_display_text, raw_output_text = query_text(fetch_len)

            -- Adjust boundaries to end at punctuation marks
            display_text = adjust_chunk_boundary(raw_display_text, request_len)
            output_text = adjust_chunk_boundary(raw_output_text, request_len)

            -- Cache content for rhythm simulation
            env[ENV_KEYS.RHYTHM_LAST_UPDATE_LEN] = input_len
            env[ENV_KEYS.RHYTHM_CACHED_DISPLAY] = display_text
            env[ENV_KEYS.RHYTHM_CACHED_OUTPUT] = output_text

            logger.debug("Rhythm: updated content (new_len=%d)", input_len)
        end
    else
        -- Non-rhythm mode: always fetch fresh content
        -- F106: Query extra text for punctuation boundary adjustment
        local fetch_len = math.floor(request_len * 1.2)
        local raw_display_text, raw_output_text = query_text(fetch_len)

        -- Adjust boundaries to end at punctuation marks
        display_text = adjust_chunk_boundary(raw_display_text, request_len)
        output_text = adjust_chunk_boundary(raw_output_text, request_len)
    end

    -- Create custom candidate
    if display_text and display_text ~= "" then
        local mode = dual_source_mgr and dual_source_mgr:get_mode() or "normal"
        local cand_text, cand_comment

        if mode == "disguise" and output_text and output_text ~= "" then
            -- Disguise mode: output text as candidate, display in comment
            cand_text = output_text
            cand_comment = display_text  -- Show reading content in comment
        else
            -- Normal mode: display text as candidate
            cand_text = display_text
            cand_comment = ""
        end

        local custom_cand = Candidate(
            "moyupie",           -- type
            first.start,        -- start position
            first._end,         -- end position
            cand_text,          -- text content (what gets committed)
            cand_comment        -- comment (displayed after text)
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
    if dual_source_mgr and dual_source_mgr:is_initialized() then
        local progress = dual_source_mgr:get_progress()
        config_io.write_progress(progress)
        logger.info("Final progress saved")
    end

    -- Clear global references
    dual_source_mgr = nil
    backspace.dual_source_mgr = nil
    mode_switcher.dual_source_mgr = nil

    env[ENV_KEYS.INITIALIZED] = false
    logger.info("MoyuPie shutdown complete")
end

-- ============================================================
-- Processor Functions (for RIME lua_processor registration)
-- ============================================================

--- Helper function to reset rhythm simulation state (v1.9.0)
-- Called when content changes (mode switch, reread, source switch, jump)
-- @param env table RIME environment object
local function reset_rhythm_state(env)
    env[ENV_KEYS.RHYTHM_LAST_UPDATE_LEN] = 0
    env[ENV_KEYS.RHYTHM_CACHED_DISPLAY] = nil
    env[ENV_KEYS.RHYTHM_CACHED_OUTPUT] = nil
end

--- Combined processor handling both backspace and mode switch
-- Register as: lua_processor@*moyupie_processor
-- Uses dynamic hotkeys from F108 configuration
-- @param key_event KeyEvent object
-- @param env table RIME environment object
-- @return number kRejected/kAccepted/kNoop
function M.processor(key_event, env)
    -- Only handle key press, not release
    if key_event:release() then
        return kNoop
    end

    local key_repr = key_event:repr()

    -- F108: Check mode switch using configured hotkey
    local mode_key = mode_switcher.get_hotkey()
    if hotkey_config.matches(key_repr, mode_key) then
        if dual_source_mgr then
            local new_mode = dual_source_mgr:toggle_mode()
            logger.info("Mode switched to: %s", new_mode)

            -- Update config for persistence (use cached version)
            local config = config_io.read_config_cached()
            if config then
                config.mode = new_mode
                config_io.write_config(config)  -- write_config will auto-invalidate cache
            end

            -- Clear cache (both data and order list)
            query_cache = {}
            cache_keys_order = {}

            -- v1.9.0: Reset rhythm state on mode switch
            reset_rhythm_state(env)

            -- Refresh UI
            local context = env.engine.context
            if context then
                context:refresh_non_confirmed_composition()
            end

            return kAccepted
        end
    end

    -- F108: Check reread using configured hotkey
    local reread_key = backspace.get_hotkey()
    if hotkey_config.matches(key_repr, reread_key) then
        local context = env.engine.context
        if context then
            local input = context.input
            -- Only reread when input is empty
            if (not input or input == "") and dual_source_mgr then
                if dual_source_mgr:is_initialized() then
                    local success = dual_source_mgr:reread()
                    if success then
                        logger.info("Reread triggered")
                        query_cache = {}
                        cache_keys_order = {}
                        -- v1.9.0: Reset rhythm state on reread
                        reset_rhythm_state(env)
                        context:refresh_non_confirmed_composition()
                        return kAccepted
                    end
                end
            end
        end
    end

    -- F109: Check source switch using configured hotkey
    local switch_key = source_switcher.switch_source_key
    if hotkey_config.matches(key_repr, switch_key) then
        -- Only allow switching when there are multiple sources
        if source_switcher.get_source_count() >= 2 then
            local success = source_switcher.switch_to_next(env)
            if success then
                logger.info("Source switched via hotkey to: %s", source_switcher.get_current_source_name())

                -- Reinitialize dual source manager with new config
                local new_config = config_io.read_config()
                local new_progress = config_io.read_progress()
                if new_config and dual_source_mgr then
                    dual_source_mgr:init(new_config, new_progress)
                end

                -- Clear cache
                query_cache = {}
                cache_keys_order = {}

                -- v1.9.0: Reset rhythm state on source switch
                reset_rhythm_state(env)

                -- Refresh UI
                local context = env.engine.context
                if context then
                    context:refresh_non_confirmed_composition()
                end

                return kAccepted
            end
        else
            logger.debug("Not enough sources for switching (count=%d)", source_switcher.get_source_count())
        end
    end

    -- v1.7.0: Check jump forward/backward hotkeys
    if hotkey_config.matches(key_repr, jump.jump_forward_key) then
        local success = jump.jump_forward()
        if success then
            logger.info("Jump forward triggered (distance: %d bytes)", jump.jump_distance)

            -- Clear cache to show new content
            query_cache = {}
            cache_keys_order = {}

            -- v1.9.0: Reset rhythm state on jump
            reset_rhythm_state(env)

            -- Refresh UI
            local context = env.engine.context
            if context then
                context:refresh_non_confirmed_composition()
            end

            return kAccepted
        end
    end

    if hotkey_config.matches(key_repr, jump.jump_backward_key) then
        local success = jump.jump_backward()
        if success then
            logger.info("Jump backward triggered (distance: %d bytes)", jump.jump_distance)

            -- Clear cache to show new content
            query_cache = {}
            cache_keys_order = {}

            -- v1.9.0: Reset rhythm state on jump
            reset_rhythm_state(env)

            -- Refresh UI
            local context = env.engine.context
            if context then
                context:refresh_non_confirmed_composition()
            end

            return kAccepted
        end
    end

    return kNoop
end

-- ============================================================
-- Processor initialization (for standalone processor mode)
-- ============================================================

--- Initialize processor (if registered separately)
-- @param env table RIME environment object
function M.processor_init(env)
    -- Processor uses global dual_source_mgr set by filter init
    logger.info("MoyuPie processor initialized")
end

--- Cleanup processor
-- @param env table RIME environment object
function M.processor_fini(env)
    logger.info("MoyuPie processor shutdown")
end

-- ============================================================
-- Utility exports for external use
-- ============================================================

--- Get current mode
-- @return string "normal" or "disguise"
function M.get_mode()
    if dual_source_mgr then
        return dual_source_mgr:get_mode()
    end
    return "normal"
end

--- Get dual source manager (for advanced usage)
-- @return DualSourceManager|nil
function M.get_dual_source_mgr()
    return dual_source_mgr
end

return M
