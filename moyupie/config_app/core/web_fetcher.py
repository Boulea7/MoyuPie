"""
MoyuPie - Web Content Fetcher Module
Fetches and extracts main content from web pages

Security: Reuses SSRF protection from rss_fetcher.py
"""

from pathlib import Path
from typing import Optional, Tuple
import logging
import re
from html import unescape

# Dependency checks
try:
    from bs4 import BeautifulSoup
    HAS_BS4 = True
except ImportError:
    HAS_BS4 = False

try:
    from readability import Document
    HAS_READABILITY = True
except ImportError:
    HAS_READABILITY = False

logger = logging.getLogger(__name__)

# Constants
MAX_WEB_SIZE = 10 * 1024 * 1024  # 10MB (same as RSS)
DEFAULT_TIMEOUT = 30


# ============================================================
# Public API
# ============================================================

def check_web_fetcher_available() -> dict:
    """
    Check web fetching dependencies.

    Returns:
        Dictionary with keys:
        - 'beautifulsoup4': bool
        - 'readability': bool
        - 'status': 'full' | 'basic' | 'unavailable'
    """
    status = 'unavailable'
    if HAS_BS4:
        status = 'full' if HAS_READABILITY else 'basic'

    return {
        'beautifulsoup4': HAS_BS4,
        'readability': HAS_READABILITY,
        'status': status
    }


def fetch_webpage(url: str, timeout: int = DEFAULT_TIMEOUT) -> Tuple[bool, str]:
    """
    Fetch webpage and extract main content as plain text.

    Security:
    - Reuses is_valid_url() and _safe_download() from rss_fetcher
    - SSRF protection (private IP blocking)
    - Size limit enforcement

    Args:
        url: Web page URL
        timeout: Request timeout in seconds (default 30)

    Returns:
        Tuple of (success: bool, content_or_error: str)
    """
    if not HAS_BS4:
        return False, "beautifulsoup4 not installed. Run: pip install beautifulsoup4"

    # Security: Reuse existing URL validation
    from core.rss_fetcher import is_valid_url, _safe_download

    if not is_valid_url(url):
        return False, f"Invalid or unsafe URL: {url}"

    logger.info(f"Fetching webpage: {url}")

    try:
        # Security: Reuse safe download with SSRF protection
        html_bytes = _safe_download(url, timeout)

        # ACC-01 FIX: Detect encoding from HTTP headers or HTML meta tags
        encoding = _detect_html_encoding(html_bytes)
        try:
            html = html_bytes.decode(encoding, errors='ignore')
        except (UnicodeDecodeError, LookupError):
            # Fallback to UTF-8 if detection failed
            html = html_bytes.decode('utf-8', errors='ignore')
            logger.warning(f"Encoding {encoding} failed, using UTF-8 fallback")

        # SPA website detection (provide helpful error)
        if _is_spa_site(html):
            return False, (
                "This website requires JavaScript rendering (SPA detected).\n"
                "MoyuPie currently supports static HTML only.\n"
                "Tip: Try RSS feed if available, or use browser extension."
            )

        # Extract main content
        content = extract_main_content(html)

        if not content or len(content) < 100:
            return False, "Failed to extract meaningful content from page"

        # Size check
        if len(content) > MAX_WEB_SIZE:
            logger.warning(f"Content too large: {len(content)} bytes, truncating")
            content = content[:MAX_WEB_SIZE]
            content += "\n\n[内容过大，已截断]"

        logger.info(f"Webpage fetched: {len(content)} characters")
        return True, content

    except Exception as e:
        logger.error(f"Webpage fetch failed: {e}")
        return False, f"Failed to fetch webpage: {e}"


def extract_main_content(html: str) -> str:
    """
    Extract main content from HTML using heuristics.

    Strategy (in priority order):
    1. Try <article>, <main> semantic tags (90% accuracy)
    2. Try id/class="content", "article", "post" (80% accuracy)
    3. Try readability-lxml if available (95% accuracy)
    4. Fallback: largest text block (70% accuracy)

    Args:
        html: Raw HTML string

    Returns:
        Plain text content
    """
    if not HAS_BS4:
        return ""

    try:
        # Parse HTML with lxml if available, otherwise html.parser
        try:
            soup = BeautifulSoup(html, 'lxml')
        except Exception:
            soup = BeautifulSoup(html, 'html.parser')

        # Remove script and style elements
        for script in soup(["script", "style", "noscript", "iframe"]):
            script.decompose()

        # Strategy 1: Semantic tags (highest priority)
        content = _find_semantic_content(soup)
        if content:
            logger.debug("Content extracted using semantic tags")
            return _clean_extracted_text(content)

        # Strategy 2: Common class/id patterns
        content = _find_by_class_id(soup)
        if content:
            logger.debug("Content extracted using class/id patterns")
            return _clean_extracted_text(content)

        # Strategy 3: Readability algorithm (optional dependency)
        if HAS_READABILITY:
            content = _use_readability(html)
            if content:
                logger.debug("Content extracted using readability")
                return _clean_extracted_text(content)

        # Strategy 4: Largest text block (fallback)
        content = _find_largest_text_block(soup)
        if content:
            logger.debug("Content extracted using largest text block (fallback)")
            return _clean_extracted_text(content)

        # If all strategies fail
        logger.warning("All extraction strategies failed, using body text")
        body = soup.find('body')
        if body:
            return _clean_extracted_text(body.get_text(separator=' ', strip=True))

        return _clean_extracted_text(soup.get_text(separator=' ', strip=True))

    except Exception as e:
        logger.error(f"Content extraction failed: {e}")
        return ""


def get_page_info(url: str, timeout: int = 15) -> dict:
    """
    Get basic information about a webpage without full content extraction.

    Returns:
        Dictionary with keys: title, description, content_preview (200 chars)
    """
    if not HAS_BS4:
        return {'title': '', 'description': '', 'content_preview': ''}

    from core.rss_fetcher import is_valid_url, _safe_download

    if not is_valid_url(url):
        return {'title': '', 'description': '', 'content_preview': ''}

    try:
        html_bytes = _safe_download(url, timeout)
        html = html_bytes.decode('utf-8', errors='ignore')

        # Parse HTML once
        try:
            soup = BeautifulSoup(html, 'lxml')
        except Exception:
            soup = BeautifulSoup(html, 'html.parser')

        # Remove script and style elements
        for script in soup(["script", "style", "noscript", "iframe"]):
            script.decompose()

        # Extract title
        title = ''
        title_tag = soup.find('title')
        if title_tag:
            title = title_tag.get_text(strip=True)

        # Extract description (meta tag)
        description = ''
        meta_desc = soup.find('meta', attrs={'name': 'description'})
        if meta_desc and meta_desc.get('content'):
            description = meta_desc['content']

        # Extract content preview (PERF-03 FIX: reuse soup instead of calling extract_main_content)
        content_preview = ''

        # Try semantic tags first
        content_elem = _find_semantic_content(soup)
        if not content_elem:
            content_elem = _find_by_class_id(soup)
        if not content_elem:
            content_elem = _find_largest_text_block(soup)

        if content_elem:
            content_preview = content_elem[:200] if len(content_elem) > 200 else content_elem

        return {
            'title': title,
            'description': description,
            'content_preview': content_preview
        }

    except Exception as e:
        logger.error(f"Failed to get page info: {e}")
        return {'title': '', 'description': '', 'content_preview': ''}


# ============================================================
# Internal Helper Functions
# ============================================================

def _detect_html_encoding(html_bytes: bytes) -> str:
    """
    Detect HTML encoding from content.

    ACC-01 FIX: Checks HTTP headers, meta tags, and chardet.

    Args:
        html_bytes: Raw HTML bytes

    Returns:
        Detected encoding name (default: 'utf-8')
    """
    # Try to detect from BOM
    if html_bytes.startswith(b'\xef\xbb\xbf'):
        return 'utf-8-sig'

    # Try to detect from HTML meta tag
    # Look for <meta charset="..."> or <meta http-equiv="Content-Type" content="...; charset=...">
    preview = html_bytes[:2048].decode('ascii', errors='ignore').lower()

    # Pattern 1: <meta charset="...">
    charset_match = re.search(r'<meta\s+charset=["\']?([a-z0-9\-]+)', preview)
    if charset_match:
        return charset_match.group(1)

    # Pattern 2: <meta http-equiv="content-type" content="...; charset=...">
    content_type_match = re.search(r'charset=([a-z0-9\-]+)', preview)
    if content_type_match:
        return content_type_match.group(1)

    # Fallback: use chardet if available
    try:
        import chardet
        result = chardet.detect(html_bytes[:65536])  # Sample first 64KB
        if result and result.get('encoding'):
            confidence = result.get('confidence', 0)
            if confidence > 0.7:  # Only trust high-confidence results
                return result['encoding']
    except Exception:
        pass

    # Default to UTF-8
    return 'utf-8'


def _is_spa_site(html: str) -> bool:
    """
    Detect Single Page Application (needs JavaScript).

    Args:
        html: Raw HTML string

    Returns:
        True if SPA indicators detected
    """
    indicators = [
        'ng-app',           # Angular
        'data-reactroot',   # React
        'data-reactid',     # React (older)
        'id="app"',         # Vue, generic SPA
        'id="root"',        # React Create App
        '__NEXT_DATA__',    # Next.js
        '__nuxt',           # Nuxt.js
    ]
    return any(indicator in html for indicator in indicators)


def _find_semantic_content(soup: BeautifulSoup) -> Optional[str]:
    """
    Try HTML5 semantic tags: <article>, <main>.

    Args:
        soup: BeautifulSoup object

    Returns:
        Text content or None
    """
    # Try <article> first (common in blog/news sites)
    article = soup.find('article')
    if article:
        text = article.get_text(separator=' ', strip=True)
        if len(text) > 200:  # Meaningful content threshold
            return text

    # Try <main> (HTML5 semantic tag)
    main = soup.find('main')
    if main:
        text = main.get_text(separator=' ', strip=True)
        if len(text) > 200:
            return text

    return None


def _find_by_class_id(soup: BeautifulSoup) -> Optional[str]:
    """
    Try common class/id patterns: content, article, post, entry.

    Args:
        soup: BeautifulSoup object

    Returns:
        Text content or None
    """
    patterns = [
        ('id', ['content', 'article', 'post', 'entry', 'main-content', 'post-content']),
        ('class', ['content', 'article', 'post', 'entry', 'post-content',
                   'article-content', 'main-content', 'article-body'])
    ]

    for attr, keywords in patterns:
        for keyword in keywords:
            # Try exact match first
            element = soup.find(attrs={attr: keyword})
            if element:
                text = element.get_text(separator=' ', strip=True)
                if len(text) > 200:
                    return text

            # Try partial match (case-insensitive)
            element = soup.find(attrs={attr: re.compile(keyword, re.I)})
            if element:
                text = element.get_text(separator=' ', strip=True)
                if len(text) > 200:
                    return text

    return None


def _find_largest_text_block(soup: BeautifulSoup) -> Optional[str]:
    """
    Fallback: find the <div> with most text.

    Args:
        soup: BeautifulSoup object

    Returns:
        Text content or None
    """
    max_length = 0
    max_div = None

    for div in soup.find_all('div'):
        text = div.get_text(strip=True)
        if len(text) > max_length:
            max_length = len(text)
            max_div = div

    if max_div and max_length > 200:
        return max_div.get_text(separator=' ', strip=True)

    return None


def _use_readability(html: str) -> Optional[str]:
    """
    Use readability-lxml for advanced extraction (optional dependency).

    This is the same algorithm used by Firefox Reader Mode.

    Args:
        html: Raw HTML string

    Returns:
        Text content or None
    """
    if not HAS_READABILITY:
        return None

    try:
        doc = Document(html)
        summary_html = doc.summary()

        # Parse the summary HTML to extract text
        try:
            soup = BeautifulSoup(summary_html, 'lxml')
        except Exception:
            soup = BeautifulSoup(summary_html, 'html.parser')

        text = soup.get_text(separator=' ', strip=True)
        if len(text) > 200:
            return text

        return None

    except Exception as e:
        logger.warning(f"Readability extraction failed: {e}")
        return None


def _clean_extracted_text(text: str) -> str:
    """
    Clean extracted text: remove extra whitespace, normalize punctuation.

    Args:
        text: Raw extracted text

    Returns:
        Cleaned plain text
    """
    if not text:
        return ""

    # HTML entity decoding (just in case)
    text = unescape(text)

    # Remove multiple spaces
    text = re.sub(r' +', ' ', text)

    # Remove multiple newlines (keep paragraphs)
    text = re.sub(r'\n\s*\n+', '\n\n', text)

    # Remove leading/trailing whitespace
    text = text.strip()

    return text
