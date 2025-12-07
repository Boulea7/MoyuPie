"""
MoyuPie - RSS Feed Fetcher Module
Fetches and parses RSS 2.0 and Atom feeds
"""

from pathlib import Path
from typing import Optional
import logging
import re
import socket
import ipaddress
from html import unescape
from urllib.parse import urlparse

try:
    import feedparser
    HAS_FEEDPARSER = True
except ImportError:
    HAS_FEEDPARSER = False

logger = logging.getLogger(__name__)


# Supported feed formats
SUPPORTED_FORMATS = ['rss', 'atom', 'rss20', 'atom10']

# Maximum RSS content size (10MB)
MAX_RSS_SIZE = 10 * 1024 * 1024


def is_valid_url(url: str) -> bool:
    """
    Validate URL and block SSRF attempts.
    Blocks localhost and private IP addresses.

    Args:
        url: URL string to validate

    Returns:
        True if valid and safe URL
    """
    if not url or not isinstance(url, str):
        return False

    try:
        result = urlparse(url)

        # Basic validation
        if result.scheme not in ('http', 'https'):
            return False
        if not result.netloc:
            return False
        if len(url) > 2048:
            return False

        # SECURITY: Block private IP addresses to prevent SSRF
        hostname = result.hostname
        if not hostname:
            return False

        # Block localhost variants
        if hostname.lower() in ('localhost', '127.0.0.1', '::1', '0.0.0.0'):
            logger.warning(f"Blocked localhost URL: {url}")
            return False

        # Try to resolve hostname and check if private
        try:
            ip = socket.gethostbyname(hostname)
            ip_obj = ipaddress.ip_address(ip)

            # Block private/reserved IP ranges
            if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local:
                logger.warning(f"Blocked private IP URL: {url} -> {ip}")
                return False
        except (socket.gaierror, ValueError):
            # Cannot resolve - allow but log warning
            logger.warning(f"Cannot resolve hostname: {hostname}")
            pass

        return True

    except Exception as e:
        logger.error(f"URL validation error: {e}")
        return False


def _clean_html(html_content: str) -> str:
    """
    Remove HTML tags and clean up text content.

    Args:
        html_content: HTML string to clean

    Returns:
        Plain text without HTML tags
    """
    if not html_content:
        return ""

    # Unescape HTML entities
    text = unescape(html_content)

    # Remove HTML tags
    text = re.sub(r'<[^>]+>', '', text)

    # Normalize whitespace
    text = re.sub(r'\s+', ' ', text)

    # Trim
    return text.strip()


def _get_entry_content(entry) -> str:
    """
    Extract content from a feed entry.

    Args:
        entry: feedparser entry object

    Returns:
        Plain text content
    """
    # Try content first (usually in Atom feeds)
    if hasattr(entry, 'content') and entry.content:
        for content in entry.content:
            if content.get('type', '').startswith('text/'):
                return _clean_html(content.get('value', ''))
        # Fallback to first content
        return _clean_html(entry.content[0].get('value', ''))

    # Try summary (common in RSS)
    if hasattr(entry, 'summary') and entry.summary:
        return _clean_html(entry.summary)

    # Try description
    if hasattr(entry, 'description') and entry.description:
        return _clean_html(entry.description)

    return ""


def fetch_rss(url: str, max_items: int = 50, timeout: int = 30) -> tuple[bool, str]:
    """
    Fetch RSS feed and convert to plain text.

    Args:
        url: RSS feed URL
        max_items: Maximum number of items to fetch (default 50)
        timeout: Request timeout in seconds (default 30)

    Returns:
        Tuple of (success: bool, content_or_error: str)
        On success, returns (True, plain_text_content)
        On failure, returns (False, error_message)
    """
    if not HAS_FEEDPARSER:
        return False, "feedparser library not installed. Run: pip install feedparser"

    if not is_valid_url(url):
        return False, f"Invalid URL: {url}"

    logger.info(f"Fetching RSS from: {url}")

    # SECURITY: Set socket timeout to prevent hanging
    old_timeout = socket.getdefaulttimeout()
    socket.setdefaulttimeout(timeout)

    try:
        # Fetch and parse feed with timeout protection
        feed = feedparser.parse(url)

        # Check for errors
        if feed.bozo and feed.bozo_exception:
            # feedparser sets bozo=1 for ill-formed feeds
            # Some feeds are still usable despite being bozo
            if not feed.entries:
                error_msg = str(feed.bozo_exception)
                logger.error(f"Feed parsing failed: {error_msg}")
                return False, f"Failed to parse feed: {error_msg}"
            else:
                logger.warning(f"Feed has issues but still parseable: {feed.bozo_exception}")

        if not feed.entries:
            return False, "No entries found in feed"

        # Check feed format
        feed_type = feed.version if hasattr(feed, 'version') else 'unknown'
        logger.info(f"Feed type: {feed_type}, entries: {len(feed.entries)}")

        # Build content
        content_parts = []
        feed_title = feed.feed.get('title', 'RSS Feed') if hasattr(feed, 'feed') else 'RSS Feed'
        content_parts.append(f"# {_clean_html(feed_title)}\n")

        for i, entry in enumerate(feed.entries[:max_items]):
            # Entry title
            title = entry.get('title', f'Item {i + 1}')
            title = _clean_html(title)

            # Entry content
            content = _get_entry_content(entry)

            # Build entry text
            if content:
                content_parts.append(f"【{title}】\n{content}\n")
            else:
                content_parts.append(f"【{title}】\n")

        result = "\n".join(content_parts)

        # SECURITY: Limit content size to prevent memory exhaustion
        if len(result) > MAX_RSS_SIZE:
            logger.warning(f"RSS content too large: {len(result)} bytes, truncating")
            result = result[:MAX_RSS_SIZE]
            result += "\n\n[内容过大，已截断]"

        logger.info(f"RSS fetched successfully: {len(result)} characters, {min(len(feed.entries), max_items)} items")

        return True, result

    except socket.timeout:
        error_msg = f"RSS fetch timeout after {timeout}s"
        logger.error(error_msg)
        return False, error_msg
    except Exception as e:
        error_msg = f"RSS fetch failed: {e}"
        logger.error(error_msg)
        return False, error_msg
    finally:
        # IMPORTANT: Restore original timeout
        socket.setdefaulttimeout(old_timeout)


def fetch_and_save(url: str, output_path: str,
                   max_items: int = 50) -> tuple[bool, str]:
    """
    Fetch RSS feed and save to file.

    Args:
        url: RSS feed URL
        output_path: Path to save the content
        max_items: Maximum number of items to fetch

    Returns:
        Tuple of (success: bool, message: str)
    """
    success, content = fetch_rss(url, max_items)

    if not success:
        return False, content  # content contains error message

    try:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        with open(path, 'w', encoding='utf-8') as f:
            f.write(content)

        logger.info(f"RSS content saved to: {output_path}")
        return True, f"Saved {len(content)} characters to {output_path}"

    except Exception as e:
        error_msg = f"Failed to save: {e}"
        logger.error(error_msg)
        return False, error_msg


def get_feed_info(url: str) -> dict:
    """
    Get information about an RSS feed without fetching all content.

    Args:
        url: RSS feed URL

    Returns:
        Dictionary with feed information
    """
    if not HAS_FEEDPARSER:
        return {'error': 'feedparser not installed'}

    if not is_valid_url(url):
        return {'error': 'Invalid URL'}

    try:
        feed = feedparser.parse(url)

        info = {
            'url': url,
            'title': _clean_html(feed.feed.get('title', '')) if hasattr(feed, 'feed') else '',
            'description': _clean_html(feed.feed.get('description', '')) if hasattr(feed, 'feed') else '',
            'entry_count': len(feed.entries),
            'format': feed.version if hasattr(feed, 'version') else 'unknown',
        }

        if feed.entries:
            info['latest_entry'] = {
                'title': _clean_html(feed.entries[0].get('title', '')),
                'published': feed.entries[0].get('published', ''),
            }

        return info

    except Exception as e:
        return {'error': str(e)}


def check_feedparser_available() -> bool:
    """
    Check if feedparser library is available.

    Returns:
        True if feedparser is installed
    """
    return HAS_FEEDPARSER
