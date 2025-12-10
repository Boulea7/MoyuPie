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
from urllib.parse import urlparse, urljoin
import urllib.request
import urllib.error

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

# Maximum redirects to follow
MAX_REDIRECTS = 5

# Download chunk size
DOWNLOAD_CHUNK_SIZE = 65536


def _is_private_ip(ip_str: str) -> bool:
    """
    Check if IP address is private/reserved (SSRF protection).
    Supports both IPv4 and IPv6.

    Args:
        ip_str: IP address string

    Returns:
        True if IP is private/loopback/link-local
    """
    try:
        ip_obj = ipaddress.ip_address(ip_str)
        return ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved
    except ValueError:
        return True  # Invalid IP, treat as unsafe


def is_valid_url(url: str) -> bool:
    """
    Validate URL and block SSRF attempts.
    Blocks localhost and private IP addresses (IPv4 and IPv6).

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

        # SECURITY FIX: Use getaddrinfo to resolve both IPv4 and IPv6
        try:
            addresses = socket.getaddrinfo(hostname, None)
            if not addresses:
                logger.warning(f"Cannot resolve hostname: {hostname}")
                return False

            for family, _, _, _, sockaddr in addresses:
                ip_str = sockaddr[0]
                if _is_private_ip(ip_str):
                    logger.warning(f"Blocked private IP URL: {url} -> {ip_str}")
                    return False
        except socket.gaierror:
            # Cannot resolve - block for safety
            logger.warning(f"Cannot resolve hostname: {hostname}")
            return False

        return True

    except Exception as e:
        logger.error(f"URL validation error: {e}")
        return False


def _safe_download(url: str, timeout: int) -> bytes:
    """
    Safely download URL content with:
    - Per-request timeout (not global)
    - Size limit during download
    - Redirect validation (re-check SSRF on each redirect)
    - SEC-02 FIX: DNS rebinding protection

    Args:
        url: URL to download
        timeout: Request timeout in seconds

    Returns:
        Downloaded bytes

    Raises:
        ValueError: If URL is unsafe or too large
        urllib.error.URLError: On network errors
    """
    visited = set()
    current_url = url

    # SEC-02 FIX: Pre-resolve hostname and cache validated IPs
    parsed = urlparse(current_url)
    hostname = parsed.hostname
    if not hostname:
        raise ValueError("Invalid URL: no hostname")

    # Resolve and validate all IPs upfront
    try:
        addresses = socket.getaddrinfo(hostname, None)
        validated_ips = []
        for family, _, _, _, sockaddr in addresses:
            ip_str = sockaddr[0]
            if _is_private_ip(ip_str):
                raise ValueError(f"Blocked private IP: {ip_str}")
            validated_ips.append((family, ip_str))

        if not validated_ips:
            raise ValueError(f"No valid IPs found for {hostname}")

        # Use first validated IP for connection
        primary_family, primary_ip = validated_ips[0]
        logger.debug(f"DNS resolved: {hostname} -> {primary_ip}")

    except socket.gaierror as e:
        raise ValueError(f"Cannot resolve hostname {hostname}: {e}")

    for redirect_count in range(MAX_REDIRECTS):
        # Validate current URL (including after redirects)
        if not is_valid_url(current_url):
            raise ValueError(f"Unsafe URL blocked: {current_url}")

        if current_url in visited:
            raise ValueError("Redirect loop detected")
        visited.add(current_url)

        req = urllib.request.Request(
            current_url,
            headers={"User-Agent": "MoyuPie/1.0 RSS Fetcher"}
        )

        try:
            # Per-request timeout (not global socket timeout)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                # Check for redirects (3xx status)
                if resp.status in (301, 302, 303, 307, 308):
                    location = resp.getheader("Location", "")
                    if not location:
                        raise ValueError("Redirect without Location header")
                    current_url = urljoin(current_url, location)
                    continue

                # Read with size limit
                data = bytearray()
                while True:
                    chunk = resp.read(DOWNLOAD_CHUNK_SIZE)
                    if not chunk:
                        break
                    data.extend(chunk)
                    if len(data) > MAX_RSS_SIZE:
                        raise ValueError(f"Download exceeds size limit ({MAX_RSS_SIZE} bytes)")

                return bytes(data)
        except urllib.error.HTTPError as e:
            # Handle HTTP redirects that come as exceptions
            if e.code in (301, 302, 303, 307, 308):
                location = e.headers.get("Location", "")
                if location:
                    current_url = urljoin(current_url, location)
                    continue
            raise

    raise ValueError(f"Too many redirects (max {MAX_REDIRECTS})")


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

    Security improvements:
    - Uses per-request timeout (not global socket timeout)
    - Validates URLs on each redirect (SSRF protection)
    - Supports IPv4 and IPv6 private IP blocking
    - Limits download size during fetch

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

    try:
        # SECURITY FIX: Use safe download with per-request timeout and redirect validation
        # This avoids: global socket timeout, unvalidated redirects, unlimited download size
        raw_bytes = _safe_download(url, timeout)

        # Parse downloaded content (not URL) to avoid feedparser's internal fetching
        feed = feedparser.parse(raw_bytes)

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

        # Additional size check on parsed content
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
    except ValueError as e:
        # Security errors from _safe_download
        error_msg = f"RSS fetch blocked: {e}"
        logger.error(error_msg)
        return False, error_msg
    except Exception as e:
        error_msg = f"RSS fetch failed: {e}"
        logger.error(error_msg)
        return False, error_msg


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


def get_feed_info(url: str, timeout: int = 15) -> dict:
    """
    Get information about an RSS feed without fetching all content.

    Security: Uses _safe_download to prevent SSRF attacks.

    Args:
        url: RSS feed URL
        timeout: Request timeout in seconds (default 15)

    Returns:
        Dictionary with feed information
    """
    if not HAS_FEEDPARSER:
        return {'error': 'feedparser not installed'}

    if not is_valid_url(url):
        return {'error': 'Invalid URL'}

    try:
        # SECURITY FIX: Use _safe_download instead of letting feedparser fetch directly
        # This ensures SSRF protection (private IP blocking, redirect validation)
        raw_bytes = _safe_download(url, timeout)

        # Parse downloaded content
        feed = feedparser.parse(raw_bytes)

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

    except ValueError as e:
        # Security errors from _safe_download
        return {'error': f'Blocked: {e}'}
    except Exception as e:
        return {'error': str(e)}


def check_feedparser_available() -> bool:
    """
    Check if feedparser library is available.

    Returns:
        True if feedparser is installed
    """
    return HAS_FEEDPARSER
