"""Fast, deterministic page-text extraction and opportunity-aware truncation.

Discovery adapters often receive full HTML/JSON article bodies (WordPress REST,
Next.js payloads, RSS content). Cleaning them locally and keeping the
deadline/eligibility/fee paragraphs lets the LLM see the useful parts instead of
a naive ``text[:3000]`` slice that drops the fine print on longer pages.
"""

from __future__ import annotations

import re
from html import unescape
from urllib.parse import urljoin

try:  # selectolax is fast; lxml is the fallback
    from selectolax.parser import HTMLParser as _SelectolaxParser
except Exception:  # noqa: BLE001
    _SelectolaxParser = None

try:
    import lxml.html as _lxml_html
except Exception:  # noqa: BLE001
    _lxml_html = None

BOILERPLATE_RE = re.compile(
    r"(?i)^(menu|home|about|about us|contact|contact us|search|login|log in|"
    r"sign up|signup|register|subscribe|follow us|share|read more|"
    r"copyright.*|all rights reserved.*|privacy policy|privacy|"
    r"terms of use|terms of service|terms & conditions|terms|cookies?|sitemap|"
    r"back to top|skip to content|language|close|accept|accept all|"
    r"cookie settings|manage consent|advertisement)$"
)

_SIGNAL_WEIGHTS = (
    (re.compile(r"(?i)\bdeadline|closing date|closes?|due date|apply by|last date|application period\b"), 6),
    (re.compile(r"(?i)\bapply|application|how to apply|register|portal\b"), 4),
    (re.compile(r"(?i)\beligib|who can apply|requirements?|criteria|open to|nationalit|citizen|resident|age limit|gender\b"), 4),
    (re.compile(r"(?i)\bfee|tuition|funding|funded|scholarship|stipend|airfare|flight|travel|accommodation|housing|allowance|salary\b"), 4),
    (re.compile(r"(?i)\brolling|ongoing|currently open|now open|open until filled|not yet open|closed\b"), 5),
    (re.compile(r"(?i)\bdate|20(2[5-9])\b"), 1),
)


def _decode(text: str) -> str:
    text = unescape(text or "")
    return (
        text.replace("\u2018", "'").replace("\u2019", "'")
        .replace("\u201c", '"').replace("\u201d", '"')
        .replace("\u2013", "-").replace("\u2014", "-").replace("\u00a0", " ")
    )


def clean_page_text(text: str) -> str:
    """Strip boilerplate lines and normalise whitespace without paraphrasing."""
    if not text:
        return ""
    text = _decode(str(text))
    lines: list[str] = []
    for raw in text.splitlines():
        ln = re.sub(r"[ \t\r\f\v]+", " ", raw).strip()
        if len(ln) <= 2:
            continue
        if BOILERPLATE_RE.match(ln):
            continue
        lines.append(ln)
    out = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", out).strip()


def _block_score(block: str) -> int:
    score = 0
    for rx, weight in _SIGNAL_WEIGHTS:
        if rx.search(block):
            score += weight
    if len(block) > 80:
        score += 1
    return score


def smart_truncate(text: str, max_chars: int = 3500) -> str:
    """Keep the highest-signal paragraphs (deadline/eligibility/fees/apply)
    within ``max_chars`` while preserving the original verbatim wording/order.

    Whole lines/blocks are selected so quotes stay exact substrings of the page.
    """
    if not text:
        return ""
    if max_chars <= 0:
        return ""
    if len(text) <= max_chars:
        return text

    raw_lines = text.splitlines()
    # Group into blocks of up to 3 lines or ~600 chars; split very long lines
    # into sentence/whitespace chunks so one huge intro paragraph cannot crowd
    # out deadline/fee paragraphs.
    blocks: list[str] = []
    cur: list[str] = []
    cur_len = 0

    def _flush() -> None:
        nonlocal cur, cur_len
        if cur:
            blocks.append("\n".join(cur))
            cur, cur_len = [], 0

    def _split_long(s: str, size: int = 380) -> list[str]:
        parts: list[str] = []
        while len(s) > size:
            cut = s.rfind(" ", 0, size)
            if cut < size // 2:
                cut = size
            parts.append(s[:cut].strip())
            s = s[cut:].strip()
        if s:
            parts.append(s)
        return parts

    for ln in raw_lines:
        s = ln.strip()
        if not s:
            _flush()
            continue
        if len(s) > 650:
            _flush()
            for part in _split_long(s):
                blocks.append(part)
            continue
        if cur and (len(cur) >= 3 or cur_len + len(s) > 650):
            _flush()
        cur.append(s)
        cur_len += len(s) + 1
    _flush()
    if not blocks:
        return text[:max_chars]

    scored = [(i, b, _block_score(b)) for i, b in enumerate(blocks)]
    # First block (title/summary) is always kept. Then take the highest-signal
    # blocks (deadline/eligibility/fee/apply) first so they fit, and finally fill
    # leftover space with low-signal blocks in document order.
    selected: set[int] = {0}
    used = len(blocks[0]) + 1
    by_priority = sorted(scored[1:], key=lambda x: (-x[2], x[0]))
    for i, b, score in by_priority:
        if score <= 0:
            continue
        if used + len(b) + 1 > max_chars:
            continue
        selected.add(i)
        used += len(b) + 1
    for i, b, _ in scored[1:]:
        if i in selected:
            continue
        if used + len(b) + 1 > max_chars:
            break
        selected.add(i)
        used += len(b) + 1
    if len(selected) == 1 and len(blocks[0]) < max_chars:
        # Very long single blocks: keep the head and tail so deadlines in footers
        # are not lost.
        b = blocks[0]
        head = max_chars // 2
        tail = max_chars - head - 5
        return (b[:head] + "\n...\n" + b[-max(0, tail):])[:max_chars]
    chosen = [blocks[i] for i in sorted(selected)]
    out = "\n".join(chosen)
    return out[:max_chars]


def prepare_page_text(text: str, max_chars: int = 3500) -> str:
    """Clean + opportunity-aware truncation used before every LLM call."""
    return smart_truncate(clean_page_text(text), max_chars)


def _html_root(body: bytes | str):
    if isinstance(body, str):
        raw_str = body
    else:
        raw_str = (body or b"").decode("utf-8", errors="ignore")
    # Preserve block boundaries so paragraphs don't run together into one line.
    raw_str = re.sub(r"(?i)<br\s*/?>", "\n", raw_str)
    raw_str = re.sub(
        r"(?i)</(p|div|li|h[1-6]|tr|section|article|blockquote|ul|ol|pre)>",
        lambda m: f"</{m.group(1)}>\n",
        raw_str,
    )
    raw = raw_str.encode("utf-8", errors="ignore")
    if _SelectolaxParser is not None:
        try:
            tree = _SelectolaxParser(raw)
            for node in tree.css("script, style, noscript, svg, iframe, form, nav, footer, header, aside, button, input, select"):
                node.decompose()
            return tree
        except Exception:  # noqa: BLE001
            pass
    if _lxml_html is not None:
        try:
            return _lxml_html.fromstring(raw)
        except Exception:  # noqa: BLE001
            return None
    return None


def html_to_text(body: bytes | str) -> str:
    """Extract readable text from an HTML fragment/full document."""
    tree = _html_root(body)
    if tree is None:
        # Last-resort regex strip.
        raw = body.decode("utf-8", "ignore") if isinstance(body, (bytes, bytearray)) else str(body or "")
        raw = re.sub(r"(?is)<(script|style|noscript|nav|footer|header)[^>]*>.*?</\1>", " ", raw)
        text = re.sub(r"(?s)<[^>]+>", "\n", raw)
        return clean_page_text(text)
    if hasattr(tree, "css"):
        for sel in ("main", "article", ".entry-content", ".post-content", "#content", "body"):
            node = tree.css_first(sel)
            if node is not None:
                tree = node
                break
        text = tree.text(separator="\n")
    else:
        for bad in tree.xpath("//script | //style | //noscript | //svg | //iframe | //form | //nav | //footer | //header | //aside | //button | //input | //select"):
            try:
                bad.drop_tree()
            except Exception:  # noqa: BLE001
                pass
        nodes = (
            tree.xpath("//main") or tree.xpath("//article")
            or tree.xpath("//*[@class='entry-content']") or tree.xpath("//body")
            or [tree]
        )
        text = "\n".join(n.text_content() for n in nodes)
    return clean_page_text(text)


def extract_links_with_text(body: bytes | str, base_url: str) -> list[tuple[str, str]]:
    """Return de-duplicated ``(absolute_url, anchor_text)`` pairs."""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    if isinstance(body, str):
        raw = body.encode("utf-8", errors="ignore")
    else:
        raw = body or b""
    if _SelectolaxParser is not None:
        try:
            tree = _SelectolaxParser(raw)
            for a in tree.css("a[href]"):
                href = (a.attributes.get("href") or "").strip()
                if not href or href.lower().startswith(("#", "mailto:", "javascript:", "tel:")):
                    continue
                url = urljoin(base_url, href)
                if url in seen:
                    continue
                seen.add(url)
                out.append((url, (a.text(strip=True) or "")[:200]))
            return out
        except Exception:  # noqa: BLE001
            pass
    if _lxml_html is not None:
        try:
            tree = _lxml_html.fromstring(raw)
            for el in tree.xpath("//a[@href]"):
                href = (el.get("href") or "").strip()
                if not href or href.lower().startswith(("#", "mailto:", "javascript:", "tel:")):
                    continue
                url = urljoin(base_url, href)
                if url in seen:
                    continue
                seen.add(url)
                out.append((url, re.sub(r"\s+", " ", el.text_content() or "").strip()[:200]))
        except Exception:  # noqa: BLE001
            pass
    return out
