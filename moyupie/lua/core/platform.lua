-- ============================================================
-- MoyuPie - Platform Detection Module
-- Cross-platform path and environment utilities
-- ============================================================

local M = {}

-- Operating system path separator: "/" for Unix, "\\" for Windows
M.PATH_SEP = package.config:sub(1, 1)

-- Detect if running on Windows
M.IS_WINDOWS = M.PATH_SEP == "\\"

--- Get user home directory with fallback chain
-- Priority: HOME (Unix/macOS) > USERPROFILE (Windows) > HOMEDRIVE+HOMEPATH
-- @return string|nil Home directory path
function M.get_home_directory()
    local home = os.getenv("HOME")
    if home and home ~= "" then
        return home
    end

    home = os.getenv("USERPROFILE")
    if home and home ~= "" then
        return home
    end

    local drive = os.getenv("HOMEDRIVE") or ""
    local path = os.getenv("HOMEPATH") or ""
    if drive ~= "" and path ~= "" then
        return drive .. path
    end

    return nil
end

--- Get MoyuPie configuration directory path
-- @return string|nil Configuration directory path (~/.moyupie)
function M.get_moyupie_dir()
    local home = M.get_home_directory()
    if not home then
        return nil
    end
    return home .. M.PATH_SEP .. ".moyupie"
end

--- Validate filename to prevent path traversal attacks
-- @param filename string File name to validate
-- @return boolean True if filename is safe
function M.is_safe_filename(filename)
    if not filename or filename == "" then
        return false
    end
    -- Reject path traversal attempts
    if filename:match("%.%.") or filename:match("[/\\]") then
        return false
    end
    return true
end

--- Build full file path within MoyuPie config directory
-- @param filename string File name (must not contain path separators)
-- @return string|nil Full path, nil if validation fails
function M.get_config_path(filename)
    if not M.is_safe_filename(filename) then
        return nil
    end

    local dir = M.get_moyupie_dir()
    if not dir then
        return nil
    end

    return dir .. M.PATH_SEP .. filename
end

--- Get RIME user data directory (platform-specific)
-- @return string|nil RIME user data directory path
function M.get_rime_user_dir()
    -- Check environment variable first
    local rime_dir = os.getenv("RIME_USER_DATA_DIR")
    if rime_dir and rime_dir ~= "" then
        return rime_dir
    end

    local home = M.get_home_directory()
    if not home then
        return nil
    end

    if M.IS_WINDOWS then
        -- Windows: %AppData%\Rime
        local appdata = os.getenv("APPDATA")
        if appdata then
            return appdata .. M.PATH_SEP .. "Rime"
        end
    else
        -- macOS: ~/Library/Rime
        -- Linux: ~/.local/share/fcitx5/rime or ~/.config/ibus/rime
        local macos_path = home .. "/Library/Rime"
        local f = io.open(macos_path .. "/default.yaml", "r")
        if f then
            f:close()
            return macos_path
        end

        -- Try Linux fcitx5 path
        local linux_path = home .. "/.local/share/fcitx5/rime"
        f = io.open(linux_path .. "/default.yaml", "r")
        if f then
            f:close()
            return linux_path
        end
    end

    return nil
end

--- Check if a file exists
-- @param path string File path to check
-- @return boolean True if file exists
function M.file_exists(path)
    if not path then
        return false
    end
    local f = io.open(path, "r")
    if f then
        f:close()
        return true
    end
    return false
end

--- Ensure directory exists (create if not)
-- Note: This is a best-effort function, may fail silently
-- Security: validates path to prevent command injection
-- @param dir_path string Directory path
-- @return boolean True if directory exists or was created
function M.ensure_dir(dir_path)
    if not dir_path or dir_path == "" then
        return false
    end

    -- Security: reject shell metacharacters to prevent command injection
    -- Only allow: alphanumeric, path separators, underscore, dash, dot, space
    if dir_path:match('[;&|`$\n<>(){}\'"]') then
        return false
    end

    -- Security: verify path starts with home directory prefix
    local home = M.get_home_directory()
    if home then
        -- Escape magic characters in home path for pattern matching
        local home_pattern = home:gsub("([%(%)%.%%%+%-%*%?%[%]%^%$])", "%%%1")
        if not dir_path:match("^" .. home_pattern) then
            return false  -- Reject paths outside home directory
        end
    end

    -- Escape any remaining quotes for safety
    local safe_path = dir_path:gsub('"', '\\"')

    -- Try to create directory using os-specific command
    -- This is a workaround since Lua doesn't have native mkdir
    if M.IS_WINDOWS then
        os.execute('mkdir "' .. safe_path .. '" 2>nul')
    else
        os.execute('mkdir -p "' .. safe_path .. '" 2>/dev/null')
    end
    return true
end

return M
