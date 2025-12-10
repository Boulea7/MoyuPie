"""
MoyuPie - Conflict Resolver Module
Resolves conflicts when syncing sources.json between devices

v1.7.0: F107 - iCloud Drive conflict resolution
"""

import logging
from typing import Dict, Tuple
from datetime import datetime

logger = logging.getLogger(__name__)


def resolve_sources_conflict(local_data: Dict, icloud_data: Dict) -> Tuple[Dict, int]:
    """
    Resolve conflicts in sources.json between local and iCloud versions.

    Strategy:
    1. Merge all sources from both files (by ID)
    2. For each source ID present in both:
       - Keep version with later last_read_at timestamp
       - For progress: use max(local.progress, icloud.progress)
    3. Active source: prefer local

    Args:
        local_data: Local sources.json data
        icloud_data: iCloud sources.json data

    Returns:
        Tuple of (merged_data, conflict_count)
    """
    local_sources = local_data.get('sources', [])
    icloud_sources = icloud_data.get('sources', [])
    local_active = local_data.get('active_source_id')
    icloud_active = icloud_data.get('active_source_id')

    # Build source dictionaries by ID
    local_by_id = {s['id']: s for s in local_sources}
    icloud_by_id = {s['id']: s for s in icloud_sources}

    merged_sources = []
    conflict_count = 0

    # Get all unique source IDs
    all_ids = set(local_by_id.keys()) | set(icloud_by_id.keys())

    for source_id in all_ids:
        local_source = local_by_id.get(source_id)
        icloud_source = icloud_by_id.get(source_id)

        if local_source and not icloud_source:
            # Only in local
            merged_sources.append(local_source)
        elif icloud_source and not local_source:
            # Only in iCloud
            merged_sources.append(icloud_source)
        else:
            # In both - resolve conflict
            conflict_count += 1
            merged_source = _merge_single_source(local_source, icloud_source)
            merged_sources.append(merged_source)

    # Active source: prefer local, fallback to iCloud
    merged_active = local_active if local_active else icloud_active

    # Validate active source exists
    if merged_active and merged_active not in {s['id'] for s in merged_sources}:
        logger.warning(f"Active source {merged_active} not found in merged sources, resetting")
        merged_active = merged_sources[0]['id'] if merged_sources else None

    merged_data = {
        'version': local_data.get('version', '1.4.0'),
        'sources': merged_sources,
        'active_source_id': merged_active
    }

    logger.info(f"Merged sources: {len(merged_sources)} total, {conflict_count} conflicts resolved")
    return merged_data, conflict_count


def _merge_single_source(local: Dict, icloud: Dict) -> Dict:
    """
    Merge a single source that exists in both local and iCloud.

    Strategy:
    - Use version with later last_read_at
    - For progress: use max(local.progress, icloud.progress)

    Args:
        local: Local source dict
        icloud: iCloud source dict

    Returns:
        Merged source dict
    """
    # Parse timestamps
    local_time = _parse_timestamp(local.get('last_read_at', ''))
    icloud_time = _parse_timestamp(icloud.get('last_read_at', ''))

    # Choose newer version
    if local_time >= icloud_time:
        base_source = local.copy()
        logger.debug(f"Using local version for source {local['id']} (newer)")
    else:
        base_source = icloud.copy()
        logger.debug(f"Using iCloud version for source {icloud['id']} (newer)")

    # Always use max progress (prevent progress loss)
    local_progress = local.get('progress', 0)
    icloud_progress = icloud.get('progress', 0)
    base_source['progress'] = max(local_progress, icloud_progress)

    # Same for UTF-8 offset
    local_utf8 = local.get('utf8_offset', 0)
    icloud_utf8 = icloud.get('utf8_offset', 0)
    base_source['utf8_offset'] = max(local_utf8, icloud_utf8)

    return base_source


def _parse_timestamp(timestamp_str: str) -> datetime:
    """
    Parse ISO timestamp string.

    Args:
        timestamp_str: ISO 8601 timestamp

    Returns:
        datetime object, or epoch (1970-01-01) if parsing fails
    """
    if not timestamp_str:
        return datetime(1970, 1, 1)

    try:
        return datetime.fromisoformat(timestamp_str)
    except (ValueError, TypeError):
        logger.warning(f"Invalid timestamp: {timestamp_str}")
        return datetime(1970, 1, 1)
