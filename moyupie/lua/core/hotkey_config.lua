-- ============================================================
-- MoyuPie - Hotkey Configuration Module
-- Parse and validate RIME hotkey strings
-- ============================================================

local M = {}

-- Valid modifier keys in RIME format
local VALID_MODIFIERS = {
    ["Control"] = true,
    ["Shift"] = true,
    ["Alt"] = true,
    ["Meta"] = true,
    ["Super"] = true
}

-- Common key names in RIME format
local VALID_KEYS = {
    -- Letters
    ["a"] = true, ["b"] = true, ["c"] = true, ["d"] = true, ["e"] = true,
    ["f"] = true, ["g"] = true, ["h"] = true, ["i"] = true, ["j"] = true,
    ["k"] = true, ["l"] = true, ["m"] = true, ["n"] = true, ["o"] = true,
    ["p"] = true, ["q"] = true, ["r"] = true, ["s"] = true, ["t"] = true,
    ["u"] = true, ["v"] = true, ["w"] = true, ["x"] = true, ["y"] = true,
    ["z"] = true,
    -- Function keys
    ["F1"] = true, ["F2"] = true, ["F3"] = true, ["F4"] = true,
    ["F5"] = true, ["F6"] = true, ["F7"] = true, ["F8"] = true,
    ["F9"] = true, ["F10"] = true, ["F11"] = true, ["F12"] = true,
    -- Special keys
    ["BackSpace"] = true, ["Delete"] = true, ["Tab"] = true,
    ["Return"] = true, ["Escape"] = true, ["space"] = true,
    ["Home"] = true, ["End"] = true, ["Insert"] = true,
    ["Page_Up"] = true, ["Page_Down"] = true,
    ["Left"] = true, ["Right"] = true, ["Up"] = true, ["Down"] = true,
    -- Numbers
    ["0"] = true, ["1"] = true, ["2"] = true, ["3"] = true, ["4"] = true,
    ["5"] = true, ["6"] = true, ["7"] = true, ["8"] = true, ["9"] = true
}

--- Normalize hotkey string to standard format
-- Example: "ctrl+shift+D" -> "Control+Shift+d"
-- @param hotkey_str string Raw hotkey string
-- @return string Normalized hotkey string
function M.normalize(hotkey_str)
    if not hotkey_str or hotkey_str == "" then
        return nil
    end

    local parts = {}
    for part in hotkey_str:gmatch("[^+]+") do
        -- Trim whitespace
        part = part:match("^%s*(.-)%s*$")

        -- Normalize modifiers
        local lower = part:lower()
        if lower == "ctrl" or lower == "control" then
            table.insert(parts, "Control")
        elseif lower == "shift" then
            table.insert(parts, "Shift")
        elseif lower == "alt" then
            table.insert(parts, "Alt")
        elseif lower == "meta" or lower == "cmd" or lower == "command" then
            table.insert(parts, "Meta")
        elseif lower == "super" or lower == "win" or lower == "windows" then
            table.insert(parts, "Super")
        else
            -- Keep key as-is (case sensitive for special keys)
            if VALID_KEYS[part] then
                table.insert(parts, part)
            elseif VALID_KEYS[lower] then
                table.insert(parts, lower)
            else
                -- Single letter - use lowercase
                if #part == 1 and part:match("%a") then
                    table.insert(parts, lower)
                else
                    table.insert(parts, part)
                end
            end
        end
    end

    return table.concat(parts, "+")
end

--- Validate hotkey string format
-- @param hotkey_str string Hotkey string to validate
-- @return boolean True if valid RIME format
function M.is_valid(hotkey_str)
    if not hotkey_str or hotkey_str == "" then
        return false
    end

    local parts = {}
    for part in hotkey_str:gmatch("[^+]+") do
        table.insert(parts, part:match("^%s*(.-)%s*$"))
    end

    if #parts == 0 then
        return false
    end

    -- Last part must be a key (not modifier)
    local key = parts[#parts]
    local key_lower = key:lower()

    -- Check if it's a valid key
    local key_valid = VALID_KEYS[key] or VALID_KEYS[key_lower] or
                      (#key == 1 and key:match("%a"))

    if not key_valid then
        return false
    end

    -- All other parts must be modifiers
    for i = 1, #parts - 1 do
        if not VALID_MODIFIERS[parts[i]] then
            return false
        end
    end

    return true
end

--- Check if key event matches hotkey configuration
-- Handles case-insensitive comparison for letters
-- @param key_repr string RIME key event representation
-- @param hotkey_config string Configured hotkey string
-- @return boolean True if matches
function M.matches(key_repr, hotkey_config)
    if not key_repr or not hotkey_config then
        return false
    end

    -- Normalize both for comparison
    local norm_repr = M.normalize(key_repr)
    local norm_config = M.normalize(hotkey_config)

    if not norm_repr or not norm_config then
        return false
    end

    -- Case-insensitive comparison for the whole string
    return norm_repr:lower() == norm_config:lower()
end

--- Generate all case variants of a hotkey for matching
-- Example: "Control+Shift+d" -> {"Control+Shift+d", "Control+Shift+D"}
-- @param hotkey_str string Base hotkey string
-- @return table Array of variant strings
function M.get_variants(hotkey_str)
    if not hotkey_str or hotkey_str == "" then
        return {}
    end

    local normalized = M.normalize(hotkey_str)
    if not normalized then
        return {}
    end

    local variants = { normalized }

    -- For single letter keys, add uppercase variant
    local last_part = normalized:match("[^+]+$")
    if last_part and #last_part == 1 and last_part:match("%a") then
        local upper_variant = normalized:gsub(last_part .. "$", last_part:upper())
        table.insert(variants, upper_variant)
    end

    -- Also add modifier order variants (Shift+Control vs Control+Shift)
    local parts = {}
    for part in normalized:gmatch("[^+]+") do
        table.insert(parts, part)
    end

    if #parts >= 3 then
        -- Swap first two modifiers
        local swapped = { parts[2], parts[1] }
        for i = 3, #parts do
            table.insert(swapped, parts[i])
        end
        table.insert(variants, table.concat(swapped, "+"))
    end

    return variants
end

--- Get default hotkeys
-- @return table Default hotkey configuration
function M.get_defaults()
    return {
        mode_switch_key = "Control+Shift+d",
        reread_key = "BackSpace"
    }
end

return M
