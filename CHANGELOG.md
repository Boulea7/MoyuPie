# Changelog

All notable changes to MoyuPie will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

---

## [1.9.0] - 2025-12-12

### Added
- **Rhythm Simulation Feature (F207)**:
  - New typing rhythm simulation to enhance disguise mode
  - Skip-count state machine: delays content updates by N input events
  - Configurable skip count (1-5 inputs) via GUI settings
  - Makes candidate updates feel more natural, less predictable
  - State reset on commit, mode switch, reread, source switch, and jump

- **GUI Rhythm Settings**:
  - Added "Rhythm" row in Active Source Settings group
  - Enable/disable checkbox with tooltip
  - Skip count spinbox (1-5 inputs suffix)
  - Settings load/save integration with config.txt

### Changed
- **Config Format Extended to 19 Lines (v1.9.0)**:
  - Line 18: `rhythm_enabled` (0 or 1)
  - Line 19: `rhythm_skip_count` (1-5)
  - Backward compatible: missing lines default to disabled

- **Lua Implementation**:
  - Added `ENV_KEYS` for rhythm state management
  - Modified `M.func()` with rhythm caching logic
  - Added `reset_rhythm_state()` helper function
  - Updated `M.init()` to load rhythm config

- **Python Implementation**:
  - Added `read_rhythm_config()` and `write_rhythm_config()` functions
  - Updated `CONFIG_LINE_COUNT` from 17 to 19
  - GUI version updated to v1.9.0

### Fixed
- **CONFIG_LINE_COUNT Mismatch**: Fixed critical bug where CONFIG_LINE_COUNT remained at 17 instead of 19, causing rhythm config read/write failures

### Technical Notes
- Rhythm simulation uses skip-count pattern (not timing delays) due to librime-lua sync constraints
- Cached content is stored in RIME environment for state persistence across filter calls
- All rhythm state resets are synchronized with query cache clearing

---

## [1.8.0] - 2025-12-12

### Added
- **Multi-Cloud Sync Provider Architecture**:
  - New `cloud_sync/base/` module with abstract `SyncProvider` class (~210 lines)
  - Defines: `SyncDirection`, `SyncStatus` enums
  - Provider interface: `connect()`, `disconnect()`, `start_watching()`, `sync_to_cloud()`, `sync_from_cloud()`

- **iCloud Provider** (refactored):
  - `providers/icloud_provider.py`: iCloud implementation as SyncProvider (~400 lines)
  - Wraps watchdog-based file monitoring
  - Directory: `~/Library/Mobile Documents/com~apple~CloudDocs/MoyuPie/`

- **OneDrive Provider**:
  - `providers/onedrive_provider.py`: OneDrive sync support (~400 lines)
  - Auto-detects OneDrive directory on Windows and macOS
  - Supports personal and business accounts
  - Directory: `OneDrive/MoyuPie/`

- **Google Drive Provider**:
  - `providers/googledrive_provider.py`: Google Drive sync support (~380 lines)
  - Auto-detects Google Drive client folder
  - Supports CloudStorage folder on macOS
  - Directory: `Google Drive/MoyuPie/`

- **S3/MinIO Provider**:
  - `providers/s3_provider.py`: S3-compatible object storage sync (~460 lines)
  - Supports AWS S3, MinIO, DigitalOcean Spaces, Backblaze B2
  - API-based polling (no real-time watching)
  - Configurable: endpoint, bucket, region, prefix, credentials
  - Version tracking with content hash
  - Dependency: `boto3>=1.28.0`

- **Cloud Sync GUI Settings**:
  - `dialogs/cloud_sync_dialog.py`: Cloud sync configuration dialog (~500 lines)
  - Provider selection: iCloud, OneDrive, Google Drive, S3/MinIO
  - S3 configuration form (endpoint, bucket, credentials)
  - Connection test with async threading
  - Settings persistence in `~/.moyupie/cloud_sync_settings.json`
  - Menu: Tools → Cloud Sync Settings...

- **F109: Source Switching Visual Feedback**:
  - `source_switcher.lua`: Added visual feedback for source switching
  - Shows "📚 Source Name (index/total)" after switch
  - Configurable feedback duration (default: 2 seconds)
  - New functions: `get_switch_feedback()`, `clear_feedback()`

### Changed
- **Cloud Sync Architecture**:
  - Modular provider pattern for extensibility
  - Each provider implements `SyncProvider` interface
  - Shared conflict resolution across all providers
  - Whitelist-based file filtering (sources.json, progress.dat, config.txt)

- **GUI Updates**:
  - Added "Tools" menu to menu bar
  - Version display updated to v1.8.0

### Technical Notes
- All filesystem providers use watchdog for real-time monitoring
- S3 provider uses polling-based sync (no realtime)
- Atomic file writes with fsync for all providers
- Connection tests run in background threads to prevent UI blocking
- Provider settings stored separately from sync data

---

## [1.7.0] - 2025-12-12

### Added
- **Jump Navigation Feature**:
  - New `jump.lua` module for quick navigation (~220 lines)
  - `Ctrl+Shift+J`: Jump forward by configurable distance
  - `Ctrl+Shift+K`: Jump backward (rewind) by configurable distance
  - Default jump distance: 1000 bytes (configurable)
  - Integrated into main processor with hotkey support
  - Progress preservation during jumps (maintains all fields)

- **F107: iCloud Drive Synchronization** (MVP):
  - New `cloud_sync/` module with 3 files (~650 lines total)
  - `icloud_watcher.py`: File system monitoring with watchdog (~200 lines)
  - `sync_manager.py`: Bidirectional sync logic (~250 lines)
  - `conflict_resolver.py`: Conflict resolution strategies (~140 lines)
  - Features:
    - Automatic file monitoring (sources.json, progress.dat)
    - Last-Writer-Wins strategy for sources metadata
    - Max Progress strategy for reading progress
    - 1-second debounce for file events
    - Whitelist-based file filtering (security)
    - Atomic writes for all operations
  - iCloud directory: `~/Library/Mobile Documents/com~apple~CloudDocs/MoyuPie/`
  - Dependency: `watchdog>=3.0.0`

- **Test Infrastructure**:
  - New `tests/python/` directory with pytest framework
  - `test_sync_manager.py`: 13 tests for sync operations
  - `test_conflict_resolver.py`: 17 tests for conflict resolution
  - `test_config_manager.py`: 22 tests for config management
  - `conftest.py`: Shared fixtures for test isolation

- **Research Conclusions**:
  - R-006: lyaml not usable in librime-lua (C extension limitation)
  - R-007: Weasel/Squirrel comment styling fully supported

### Fixed
- **JUMP-001** (Critical): Jump operations now preserve all progress fields
  - Fixed: Progress save preserves `output_offset`, `output_utf8_offset`, `last_read_bytes`, `last_read_chars`
  - Impact: Prevents disguise mode desync and reread history loss after jumps

- **JUMP-002** (High): Jump distance parameter validation
  - Added: Range validation (0-10000 bytes) with fallback to default
  - Protection against negative or excessive jump values

- **JUMP-003** (Medium): Jump hotkey validation
  - Added: `hotkey_config.is_valid()` check after normalization
  - Invalid hotkeys now logged as warnings with fallback to defaults

- **JUMP-004** (High): UTF-8 boundary alignment in jumps
  - Fixed: Jump operations now use aligned offset from buffer after seek
  - Uses `text_buffer.get_state().byte_offset` for properly aligned position
  - Prevents landing in middle of multi-byte UTF-8 characters

- **SEC-01** (Critical): Lua syntax error in PUNCTUATION_BOUNDARIES
  - Fixed: Used UTF-8 byte sequences for Chinese quotes
  - Impact: Prevents module load failure

- **SEC-02** (High): DNS Rebinding protection gap
  - Added: Pre-resolve and validate IPs before download
  - Cached validated IPs to prevent time-of-check to time-of-use attacks

- **SEC-03** (High): Path traversal in sync_manager
  - Added: `ALLOWED_SYNC_FILES` whitelist validation
  - Both `sync_to_cloud()` and `sync_from_cloud()` validate filenames
  - Blocks arbitrary file access via sync operations

- **RES-01** (High): Large file memory exhaustion in dropbox import
  - Fixed: Use `convert_to_utf8_streaming()` instead of loading full file
  - Memory usage: O(file_size) → O(1MB chunk)

- **TECH-DEBT-001**: Directory fsync for durability
  - Added `_fsync_directory()` in `encoding_detector.py` and `config_manager.py`

- **TECH-DEBT-002**: Temporary file cleanup
  - Added `cleanup_temp_files()` in `config_manager.py`

### Changed
- Config file format: Extended from 14 lines to 17 lines
  - Line 15: `jump_forward_key` (default: "Control+Shift+j")
  - Line 16: `jump_backward_key` (default: "Control+Shift+k")
  - Line 17: `jump_distance` (default: 1000)
- Python config_manager: Updated `CONFIG_LINE_COUNT` from 14 to 17
- Lua module version: v1.5.0 → v1.7.0 (moyupie.lua)
- Backward compatibility: Old 14-line configs auto-extended with jump defaults

### Technical Notes
- Jump operations clear candidate cache to show new content immediately
- UI refresh triggered via `context:refresh_non_confirmed_composition()`
- File boundary checks prevent offset overflow
- Code review: Codex audit completed with all Critical/High issues fixed
- Test coverage: 30/52 tests passing (core sync modules 100%)

---

## [1.6.0] - 2025-12-10

### Added
- **F203**: Web page content extraction
  - New `web_fetcher.py` module for HTML content extraction (~420 lines)
  - Multi-strategy extraction: semantic tags → class/id patterns → readability → largest text block
  - Support for readability-lxml (optional) for 95% accuracy (Firefox Reader Mode algorithm)
  - SPA (Single Page Application) detection with helpful error messages
  - Async webpage fetching with `WebFetchThread` to prevent UI blocking
  - "+ Add Webpage" button in source list interface
  - Security: Reuses SSRF protection from `rss_fetcher.py`
  - Content size limit: 10MB (same as RSS)
  - Supports static HTML websites (JavaScript-rendered sites not supported in v1.6.0)

- **Dark Mode Support**:
  - New `theme_manager.py` module for theme management (~418 lines)
  - Three theme options: Light, Dark, Follow System
  - System theme detection:
    - macOS: `defaults read -g AppleInterfaceStyle`
    - Windows 10+: Registry `AppsUseLightTheme` key
  - Theme persistence to `~/.moyupie/ui_settings.json`
  - Menu bar theme switcher: View → Theme → [Light/Dark/Follow System]
  - QSS-based styling for all widgets (QMainWindow, QPushButton, QLineEdit, etc.)
  - First launch defaults to "Follow System"
  - Instant theme switching without restart

### Fixed
- **CFG-01** (High): `add_source()` now accepts "webpage" source type
  - Extended validation: `('txt', 'rss', 'webpage')`
  - Updated docstring with v1.6.0 annotation

- **UI-02** (Medium): Dark mode compatibility for source list
  - Removed hardcoded colors from `SourceItemWidget` (black/gray text)
  - Simplified `QListWidget` stylesheet for theme inheritance
  - Active source background uses theme-aware rgba color
  - Type badge colors maintained for brand consistency
  - Increased badge width to 55px for "WEBPAGE" text

- **PERF-03** (Medium): Eliminated double HTML parsing in `get_page_info()`
  - Now reuses single `soup` object for title/description/preview extraction
  - Performance improvement: ~50% faster on large pages

- **UX-04** (Medium): Improved cancel operation feedback
  - Increased wait time: 1s → 3s for graceful cancellation
  - Added "Cancelling... (waiting for network)" status message
  - Uses `QApplication.processEvents()` to update UI immediately
  - Docstring clarifies best-effort cancellation due to blocking I/O

### Changed
- Application version: v1.5.0 → v1.6.0
- Dependencies: Added `beautifulsoup4>=4.12.0`, `lxml>=4.9.0`, `readability-lxml>=0.8.1`
- GUI layout: Added menu bar with View menu
- Source type badge width: 40px → 55px (supports "WEBPAGE")

### Technical Notes
- **Webpage source storage**: Filenames use `web_{domain}_{sha256_hash}.txt` format
- **Theme storage**: `~/.moyupie/ui_settings.json` with atomic writes
- **Code review**: Passed Codex security audit with 4 issues fixed
- **Backward compatibility**: Existing sources.json and config.txt remain compatible

---

## [1.5.0] - 2025-12-10

### Added
- **F105-GUI**: Multi-source content management graphical interface
  - `SourceListWidget`: Unified list widget displaying all sources with progress indicators
  - `SourceItemWidget`: Individual source display with type icon, name, progress bar
  - `AddSourceDialog`: Dialog for adding TXT files or RSS feeds with encoding detection
  - `EditSourceDialog`: Dialog for editing source names
  - Visual progress bars with percentage display
  - Active source highlighting
  - Replaced separate file_group/rss_group with unified source management
- **F109**: Hotkey-based source switching
  - Default hotkey: `Ctrl+N` for switching to next source
  - Ring-based navigation (cycles through all sources)
  - Lua-side processor integration in `moyupie.lua`
  - New `source_switcher.lua` module under `features/`
- **Config format v1.5.0**: Extended to 14-line format
  - Line 13: `switch_source_key` (hotkey for F109, default: "Control+n")
  - Line 14: `source_order` (comma-separated source IDs for ring switching)

### Fixed
- **SECURITY-004**: Path traversal vulnerability in `source_switcher.lua`
  - Added `platform.normalize_path()` validation
  - Verify paths stay within moyupie directory
  - UUID format validation (`^[a-f0-9%-]+$`)
- **SECURITY-005**: Weak RSS filename uniqueness in `add_source_dialog.py`
  - SHA256 hash (was MD5) with 16-char truncation
  - Domain sanitization removing port and unsafe characters
  - Filename validation to prevent path injection
- **PLATFORM-001**: Windows atomic write race condition
  - New `_atomic_replace()` function with backup mechanism
  - Backup + rename + cleanup pattern for Windows
  - Proper fallback restoration on failure

### Changed
- GUI architecture: Single `SourceListWidget` replaces separate file/RSS groups
- Configuration line count: 12 → 14 lines
- Lua module version: v1.4.0 → v1.5.0
- Python config_manager: Added `IS_WINDOWS` detection and `_atomic_replace()`

### Technical Notes
- Backward compatible: Old 12-line config.txt is auto-migrated
- Source order is synced between GUI and Lua on each switch
- Ring switching index maintained independently in Lua runtime

---

## [1.4.0] - 2025-12-09

### Added
- **F105**: Multi-source content management (Python backend)
  - ContentSource dataclass with UUID, progress tracking, timestamps
  - CRUD API: `add_source()`, `remove_source()`, `update_source()`, `switch_source()`, `list_sources()`
  - sources.json storage with atomic writes
  - Automatic migration from v1.3.0 config.txt (preserves progress)
  - CLI interface for source management (GUI deferred to v1.5.0)
- **F106**: Intelligent punctuation-based line breaking
  - Searches 1.2x window for sentence-ending punctuation
  - Supports Chinese/English punctuation marks (。！？，；：""'')
  - Minimal performance overhead (<5ms)
  - Graceful fallback to original length when no punctuation found

### Fixed
- **PERF-003**: Streaming encoding conversion (prevents OOM on large files)
  - Memory usage: O(file_size) → O(1MB chunk)
  - 150MB GBK file: 30MB peak (was 250-300MB)
  - Incremental decoder handles multi-byte character boundaries
  - BOM handling with proper temp file cleanup
- **SECURITY-002**: Path validation bypass via similar directory names (v1.2.0)
  - Strict prefix matching: `/rime/` vs `/rime_evil/`
  - Python-side symlink defense
- **SECURITY-003**: RSS SSRF incomplete mitigation (v1.2.0)
  - IPv4/IPv6 private address validation
  - HTTP redirect re-validation
- **CODE-REVIEW-001**: F105/F106 critical issues (v1.4.0)
  - Race condition in `switch_source()` (atomic writes with temp file + replace)
  - UUID collision risk (uniqueness validation + 10-retry mechanism)
  - UTF-8 boundary nil checks in `adjust_chunk_boundary()`
  - Migration progress preservation (reads from config.txt + progress.dat)
  - Search loop protection in punctuation matching

### Changed
- Configuration architecture: Added sources.json, config.txt remains for Lua compatibility
- Lua module version: v1.2.0 → v1.4.0
- Documentation updates: PRD.md, DESIGN.md, USER_GUIDE.md with F105/F106 details

### Technical Debt
- Low priority: Directory fsync missing (power loss edge case)
- Low priority: Temp file cleanup on process kill
- GUI for F105 deferred to v1.5.0 (backend API complete)

---

## [1.3.0] - 2025-12-09

### Added
- **PERF-001**: Configuration file caching (file size as mtime proxy)
  - I/O reduction: 97%, cache hit: 0.1-0.5ms (was 2-3ms)
  - Automatic invalidation on write
  - Memory-efficient (stores size+path only)
- **PERF-002**: Chunk size optimization (1000 → 3000 bytes)
  - I/O reduction: 67%, coverage: 20→60 inputs per chunk
  - Single-line change with significant impact

### Fixed
- Logger import missing in config_io.lua (Codex review)
- Cache invalidation on config write operations

---

## [1.2.0] - 2025-12-07

### Added
- **F101**: Dual-source camouflage (DualSourceManager)
  - Display source (reading content) + Output source (work document)
  - Independent progress tracking for both sources
  - Mode switching: normal vs disguise
- **F102**: Backspace reread processor
  - Intercepts BackSpace key to trigger reread
  - Works without deleting committed text
  - Customizable hotkey support
- **F103**: Mode switch hotkey (Ctrl+Shift+D)
  - Quick toggle between normal/disguise modes
  - Persistent mode setting in config.txt
  - UI refresh on mode change
- **F108**: Customizable hotkeys
  - RIME-compatible hotkey parsing
  - Supports Control+Shift+key format
  - Configuration via config.txt lines 7-8
- **F202**: Reading log output
  - Bypass output to user-specified log file
  - Configurable via log_enabled + log_file settings
  - Atomic file operations with proper close protection
- **F104**: RSS source support
  - RSS 2.0 / Atom feed parsing
  - SSRF protection (blocks localhost + private IPs)
  - Timeout control (socket timeout + feedparser)
  - Content size limit (10MB maximum)

### Fixed
- **BUG-001**: Cross-platform path hardcoding (platform.lua)
  - `package.config` detection + HOME/USERPROFILE fallback chain
  - Safe path construction for Windows/macOS
- **BUG-002**: Config file race condition (atomic writes)
  - Temp file + rename pattern
  - Windows-specific backup mechanism
- **BUG-003**: UTF-8 boundary infinite loop risk (MAX_UTF8_BACKTRACK)
  - 6-byte backtrack limit
  - Chunk-level offset tracking
- **BUG-004**: commit_notifier type check
  - Handles all candidate types (not just "moyupie")
  - Graceful degradation on unexpected types
- **SECURITY-001**: Path injection (is_safe_filename)
  - Path traversal character validation
  - Rejects `..`, `/`, `\`, NULL bytes, control chars
- **BUG-006**: Windows atomic write race (backup mechanism)
  - path.bak → rename → cleanup sequence
  - Avoids "file in use" errors

### Changed
- Modular architecture: Split monolithic Lua file into core/features/utils
- LRU cache with size limits to prevent memory leaks
- Configuration file upgraded to 12-line format

---

## [1.1.0] - 2025-12-04

### Added
- Modular rewrite: moyupie/ directory structure
- Core modules:
  - `core/platform.lua`: OS detection, path handling
  - `core/config_io.lua`: Configuration I/O with atomic writes
  - `core/text_buffer.lua`: UTF-8 safe text chunking
- Feature modules:
  - `features/camouflage.lua`: Dual-source management
  - `features/backspace.lua`: Reread processor
  - `features/mode_switcher.lua`: Mode toggle logic
- Python config tool with dropbox mode (macOS sandbox adaptation)

### Fixed
- Path handling issues on Windows/macOS
- UTF-8 boundary detection edge cases
- Race conditions in config file writes

---

## [1.0.0] - 2025-12-03

### Added
- Initial release
- Basic reading functionality with RIME filter
- Progress tracking (byte offset)
- Speed multiplier (0.5x - 10x)
- Simple 3-line configuration format:
  - Line 1: offset
  - Line 2: file_path
  - Line 3: speed
- Candidate insertion at position 1
- Commit notifier for progress update

### Known Limitations
- Single content source only
- No encoding auto-detection (UTF-8 only)
- No error handling for invalid files
- Platform-specific path hardcoding
- Potential UTF-8 boundary issues

---

## Version Comparison

| Version | Key Features | Lines of Lua | Configuration Format |
|---------|-------------|--------------|---------------------|
| v1.0.0 | Basic reading | ~300 | 3-line txt |
| v1.1.0 | Modular architecture | ~800 | 3-line txt |
| v1.2.0 | Dual-source + RSS | ~1200 | 12-line txt |
| v1.3.0 | Performance optimizations | ~1200 | 12-line txt |
| v1.4.0 | Multi-source management | ~1300 | 12-line txt + sources.json |
| v1.5.0 | GUI + Hotkey switching | ~1500 | 14-line txt + sources.json |
| v1.6.0 | Web pages + Dark mode | ~1500 | 14-line txt + sources.json |
| v1.7.0 | iCloud sync + Jump navigation | ~1700 | 17-line txt + sources.json |

---

## Roadmap

### v1.8.0 (In Progress)
- F107+: OneDrive / Google Drive / S3 sync providers
- F109+: Source switching with visual feedback
- Cloud sync settings GUI panel
- SyncProvider abstraction for multi-cloud support

### v2.0.0 (Future)
- F111: AI-powered content recommendation
- F112: Multi-device sync with conflict resolution
- Performance: Lua content caching (LRU)
- Testing: 80%+ coverage with property-based tests

---

## Contributing

We welcome contributions! Please see [CONTRIBUTING.md](./CONTRIBUTING.md) for details.

## License

This project is licensed under the MIT License - see the [LICENSE](./LICENSE) file for details.
