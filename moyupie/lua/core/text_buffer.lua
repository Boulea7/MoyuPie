-- ============================================================
-- MoyuPie - Text Buffer Module
-- UTF-8 text handling with safe boundary detection
-- ============================================================

local M = {}

-- Default chunk size for reading
M.DEFAULT_CHUNK_SIZE = 1000

-- Maximum UTF-8 bytes per character (4 in spec, 6 for safety)
M.MAX_UTF8_BACKTRACK = 6

-- Buffer state
local buffer = {
    content = "",               -- Current content chunk
    file_path = nil,            -- Content file path
    file_size = 0,              -- Total file size
    byte_offset = 0,            -- Current byte position in file
    utf8_offset = 0,            -- Global UTF-8 character position
    utf8_offset_in_chunk = 0,   -- UTF-8 offset inside current chunk
    chunk_start_byte = 0,       -- File byte position where current chunk starts
    chunk_size = M.DEFAULT_CHUNK_SIZE,
    finished = false,           -- End of file reached
    error_message = nil         -- Last error message
}

--- Check if byte is UTF-8 continuation byte (10xxxxxx)
-- @param byte number Byte value
-- @return boolean True if continuation byte
local function is_utf8_continuation(byte)
    return byte and byte >= 128 and byte < 192
end

--- Initialize buffer with content file
-- @param file_path string Path to content file
-- @param byte_offset number Starting byte offset (default 0)
-- @param utf8_offset number Starting UTF-8 offset (default 0)
-- @return boolean Success status
function M.init(file_path, byte_offset, utf8_offset)
    buffer.file_path = file_path
    buffer.byte_offset = byte_offset or 0
    buffer.utf8_offset = utf8_offset or 0
    buffer.utf8_offset_in_chunk = 0
    buffer.chunk_start_byte = buffer.byte_offset
    buffer.finished = false
    buffer.error_message = nil
    buffer.content = ""
    buffer.chunk_size = M.DEFAULT_CHUNK_SIZE

    if not file_path or file_path == "" then
        buffer.error_message = "No content file specified"
        buffer.finished = true
        return false
    end

    -- Get file size
    local f = io.open(file_path, "rb")
    if not f then
        buffer.error_message = "Cannot open content file: " .. file_path
        buffer.finished = true
        return false
    end

    buffer.file_size = f:seek("end")
    f:close()

    -- Check if already at end
    if buffer.byte_offset >= buffer.file_size then
        buffer.finished = true
        return true
    end

    -- Load initial chunk
    return M.load_chunk()
end

--- Load content chunk from current offset with UTF-8 boundary handling
-- Uses backward backtrack to find valid UTF-8 boundary (prevents character loss)
-- @return boolean Success status
function M.load_chunk()
    if buffer.finished or not buffer.file_path then
        return false
    end

    local f = io.open(buffer.file_path, "rb")
    if not f then
        buffer.error_message = "Cannot open file for reading"
        buffer.finished = true
        return false
    end

    -- Read with extra bytes before target position for backtrack
    local backtrack_start = math.max(buffer.byte_offset - M.MAX_UTF8_BACKTRACK, 0)
    f:seek("set", backtrack_start)
    local raw = f:read(buffer.chunk_size + (buffer.byte_offset - backtrack_start))

    if not raw or raw == "" then
        buffer.finished = true
        f:close()
        return true
    end

    -- Calculate relative start position within raw buffer
    local rel_start = buffer.byte_offset - backtrack_start

    -- Backtrack: move backward until not on a continuation byte
    -- This ensures we start at a valid UTF-8 character boundary
    while rel_start > 0 and is_utf8_continuation(raw:byte(rel_start + 1)) do
        rel_start = rel_start - 1
    end

    -- Update byte offset to aligned position
    buffer.byte_offset = backtrack_start + rel_start
    buffer.chunk_start_byte = buffer.byte_offset

    -- Extract content from aligned position
    local content = raw:sub(rel_start + 1)

    -- Validate UTF-8 integrity
    local ok = content ~= "" and pcall(utf8.codes, content)
    if not ok then
        buffer.error_message = "UTF-8 correction failed - file may be non-UTF-8 encoded"
        buffer.finished = true
        f:close()
        return false
    end

    f:close()

    buffer.content = content
    buffer.utf8_offset_in_chunk = 0

    if buffer.content == "" then
        buffer.finished = true
    end

    return true
end

--- Get text of specified UTF-8 character length from current position
-- @param char_length number Number of UTF-8 characters to get
-- @return string Text content (may be shorter if near end)
function M.get_text(char_length)
    if buffer.finished or not buffer.content or buffer.content == "" then
        return ""
    end

    -- Calculate start position within current chunk using chunk-local offset
    local start_byte = utf8.offset(buffer.content, buffer.utf8_offset_in_chunk + 1)
    if not start_byte then
        -- Offset beyond current chunk, try to reload
        M.load_chunk()
        return ""
    end

    -- Calculate end position
    local end_byte = utf8.offset(buffer.content, buffer.utf8_offset_in_chunk + char_length + 1)
    if not end_byte then
        -- Requested length exceeds chunk, reload larger chunk
        if buffer.chunk_size < 100000 then
            buffer.chunk_size = buffer.chunk_size * 10
            M.load_chunk()
            -- Retry with larger chunk
            start_byte = utf8.offset(buffer.content, buffer.utf8_offset_in_chunk + 1)
            end_byte = utf8.offset(buffer.content, buffer.utf8_offset_in_chunk + char_length + 1)
        end
        -- If still not enough, return whatever we have
        if not end_byte then
            end_byte = #buffer.content + 1
        end
        if not start_byte then
            return ""
        end
    end

    return string.sub(buffer.content, start_byte, end_byte - 1)
end

--- Advance buffer position after text is consumed
-- Automatically loads next chunk when current is exhausted
-- @param byte_count number Bytes consumed
-- @param char_count number UTF-8 characters consumed
function M.advance(byte_count, char_count)
    buffer.byte_offset = buffer.byte_offset + byte_count
    buffer.utf8_offset = buffer.utf8_offset + char_count
    buffer.utf8_offset_in_chunk = buffer.utf8_offset_in_chunk + char_count

    -- Check if reached end of file
    if buffer.byte_offset >= buffer.file_size then
        buffer.finished = true
        return
    end

    -- Check if current chunk is exhausted, load next if needed
    local next_byte = utf8.offset(buffer.content, buffer.utf8_offset_in_chunk + 1)
    if not next_byte then
        -- Reset chunk-local offset and load next chunk
        buffer.utf8_offset_in_chunk = 0
        buffer.chunk_start_byte = buffer.byte_offset
        M.load_chunk()
    end
end

--- Get current buffer state
-- @return table Buffer state {byte_offset, utf8_offset, finished, error_message}
function M.get_state()
    return {
        byte_offset = buffer.byte_offset,
        utf8_offset = buffer.utf8_offset,
        finished = buffer.finished,
        error_message = buffer.error_message,
        file_size = buffer.file_size
    }
end

--- Check if buffer has reached end of file
-- @return boolean True if finished
function M.is_finished()
    return buffer.finished
end

--- Get last error message
-- @return string|nil Error message
function M.get_error()
    return buffer.error_message
end

--- Reset buffer to specified position
-- @param byte_offset number New byte offset
-- @param utf8_offset number New UTF-8 offset
function M.seek(byte_offset, utf8_offset)
    buffer.byte_offset = byte_offset or 0
    buffer.utf8_offset = utf8_offset or 0
    buffer.utf8_offset_in_chunk = 0
    buffer.chunk_start_byte = buffer.byte_offset
    buffer.finished = buffer.byte_offset >= buffer.file_size
    buffer.error_message = nil
    buffer.chunk_size = M.DEFAULT_CHUNK_SIZE

    if not buffer.finished then
        M.load_chunk()
    end
end

--- Get progress percentage
-- @return number Progress percentage (0-100)
function M.get_progress()
    if buffer.file_size == 0 then
        return 100
    end
    return math.floor(buffer.byte_offset * 100 / buffer.file_size)
end

return M
