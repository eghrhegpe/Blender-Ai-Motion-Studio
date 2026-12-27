"""Pure Markdown rendering for Motion Studio pages; routing is injected by the caller."""
from html import escape
import re

# ---------------------------------------------------------------------------
# Markdown -> HTML (stdlib only; covers the constructs used in this repo)
# ---------------------------------------------------------------------------
FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})\s*([\w+-]*)\s*$")
HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)(?:\s+#+)?\s*$")
LIST_ITEM = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
HR = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$")
QUOTE = re.compile(r"^\s{0,3}>\s?(.*)$")
TABLE_DELIMITER = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)+\|?\s*$")
INLINE_CODE = re.compile(r"(`+)(.+?)\1", re.S)
AUTOLINK = re.compile(r"&lt;((?:https?|mailto):[^\s]+?)&gt;")
DESTINATION = r'(?:&lt;.*?&gt;|(?:[^\s()]|\([^\s()]*\))+)'
IMAGE = re.compile(r'!\[([^\]]*)\]\(\s*(' + DESTINATION + r')(?:\s+"([^"]*)")?\s*\)')
LINK = re.compile(r'\[([^\]]*)\]\(\s*(' + DESTINATION + r')(?:\s+"([^"]*)")?\s*\)')
STRONG = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", re.S)
STRIKE = re.compile(r"~~(?=\S)(.+?)(?<=\S)~~", re.S)
EMPHASIS = re.compile(r"(?<![\w*])\*(?=\S)([^*\n]+?)(?<=\S)\*(?![\w*])")
CJK = re.compile(r"[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef\u3000-\u303f]")


def slug(text):
    """GitHub-style heading anchor: lowercase, drop punctuation, spaces -> hyphens."""
    text = re.sub(r"[^\w\s-]", "", text.strip().lower())
    return re.sub(r"\s", "-", text)


def plain(text):
    """Strip inline Markdown syntax for labels and titles."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return re.sub(r"[`*_~]", "", text).strip()


def first_heading(text, level=1):
    """First ATX heading of the given level outside fenced code, as plain text."""
    fence = None
    for line in text.splitlines():
        m = FENCE.match(line)
        if m:
            char = m.group(1)[0]
            fence = None if fence == char else (fence or char)
            continue
        if fence:
            continue
        h = HEADING.match(line)
        if h and len(h.group(1)) == level:
            return plain(h.group(2))
    return None


def markdown_lead(text, limit=104):
    """First prose paragraph of a Markdown doc, stripped to a short card summary."""
    fence = None
    blocks, current = [], []
    def flush():
        if current:
            blocks.append(" ".join(current))
            current.clear()
    for line in text.splitlines():
        m = FENCE.match(line)
        if m:
            flush()
            char = m.group(1)[0]
            fence = None if fence == char else (fence or char)
            continue
        if fence:
            continue
        if not line.strip():
            flush()
            continue
        stripped = line.strip()
        if HEADING.match(stripped) or HR.match(stripped) or stripped.startswith("|"):
            flush()
            continue
        if stripped.startswith(">") or LIST_ITEM.match(stripped):
            flush()
            continue
        current.append(stripped)
    flush()
    for block in blocks:
        if re.fullmatch(r"(\s*\[[^\]]+\]\([^)]+\)\s*[·|/]?\s*)+", block):
            continue
        cleaned = re.sub(r"\s+", " ", plain(block)).strip()
        if len(cleaned) < 8:
            continue
        if len(cleaned) > limit:
            chunk = cleaned[:limit]
            cut = max(chunk.rfind(mark) for mark in "。；！？")
            if cut >= limit // 2:
                cleaned = chunk[:cut + 1]
            else:
                cleaned = cleaned[:limit - 1].rstrip() + "…"
        return cleaned
    return ""


def split_table_row(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    cells, cur, in_code, i = [], [], False, 0
    while i < len(s):
        ch = s[i]
        if ch == "`":
            in_code = not in_code
            cur.append(ch)
        elif ch == "|" and not in_code:
            cells.append("".join(cur).strip())
            cur = []
        elif ch == "\\" and i + 1 < len(s) and s[i + 1] == "|":
            cur.append("|")
            i += 1
        else:
            cur.append(ch)
        i += 1
    cells.append("".join(cur).strip())
    return cells


def join_lines(lines):
    out = ""
    for raw in lines:
        piece = raw.strip()
        if not piece:
            continue
        if out and not (CJK.match(out[-1]) or CJK.match(piece[0])):
            out += " "
        out += piece
    return out


class Markdown:
    """Render one Markdown document. `resolve(target, is_image)` returns a URL,
    None to drop the link (excluded), or the raw target to leave a broken link visible."""

    def __init__(self, resolve):
        self.resolve = resolve
        self.ids = {}

    # -- inline ------------------------------------------------------------
    def inline(self, text):
        store = []

        def stash(html):
            store.append(html)
            return f"\x00{len(store) - 1}\x00"

        text = INLINE_CODE.sub(lambda m: stash(f"<code>{escape(m.group(2))}</code>"), text)
        text = escape(text, quote=False)

        def restore(value, passes=6):
            for _ in range(passes):
                new = re.sub(r"\x00(\d+)\x00", lambda m: store[int(m.group(1))], value)
                if new == value:
                    break
                value = new
            return value

        def target_of(raw):
            if raw.startswith("&lt;") and raw.endswith("&gt;"):
                raw = raw[4:-4]
            return raw.replace("&amp;", "&")

        def autolink(m):
            url = m.group(1)
            return stash(f'<a href="{url}">{url}</a>')

        def image(m):
            alt, raw, title = m.group(1), target_of(m.group(2)), m.group(3)
            url = self.resolve(raw, True)
            if url is None:
                return stash(restore(alt))
            attrs = f'src="{escape(url, quote=True)}" alt="{restore(alt)}"'
            if title:
                attrs += f' title="{title}"'
            return stash(f"<img {attrs} loading=\"lazy\">")

        def link(m):
            label, raw, title = m.group(1), target_of(m.group(2)), m.group(3)
            url = self.resolve(raw, False)
            if url is None:
                return stash(restore(label))
            attrs = f'href="{escape(url, quote=True)}"'
            if title:
                attrs += f' title="{title}"'
            return stash(f"<a {attrs}>{label}</a>")

        text = IMAGE.sub(image, text)
        text = LINK.sub(link, text)
        text = AUTOLINK.sub(autolink, text)
        text = STRONG.sub(r"<strong>\1</strong>", text)
        text = STRIKE.sub(r"<del>\1</del>", text)
        text = EMPHASIS.sub(r"<em>\1</em>", text)
        return restore(text)

    # -- blocks ------------------------------------------------------------
    def render(self, text):
        lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        return self.blocks(lines)

    def heading_id(self, raw):
        base = slug(raw)
        key, n = base, 0
        while key in self.ids:
            n += 1
            key = f"{base}-{n}"
        self.ids[key] = True
        return key

    def blocks(self, lines):
        out, i, n = [], 0, len(lines)
        while i < n:
            line = lines[i]
            if not line.strip():
                i += 1
                continue
            fence = FENCE.match(line)
            if fence:
                mark, lang = fence.group(1), fence.group(2)
                closer = re.compile(r"^\s{0,3}" + re.escape(mark[0]) + "{" + str(len(mark)) + r",}\s*$")
                body, i = [], i + 1
                while i < n and not closer.match(lines[i]):
                    body.append(lines[i])
                    i += 1
                i += 1  # skip closing fence (or run past the end)
                content = escape("\n".join(body))
                cls = f' class="language-{escape(lang, quote=True)}"' if lang else ""
                out.append(f"<pre><code{cls}>{content}</code></pre>")
                continue
            heading = HEADING.match(line)
            if heading:
                level, raw = len(heading.group(1)), heading.group(2)
                key = self.heading_id(raw)
                out.append(f'<h{level} id="{escape(key, quote=True)}">{self.inline(raw)}</h{level}>')
                i += 1
                continue
            if HR.match(line) and not line.lstrip().startswith("|"):
                out.append("<hr>")
                i += 1
                continue
            if QUOTE.match(line):
                inner = []
                while i < n and QUOTE.match(lines[i]):
                    inner.append(QUOTE.match(lines[i]).group(1))
                    i += 1
                out.append(f"<blockquote>{self.blocks(inner)}</blockquote>")
                continue
            if "|" in line and i + 1 < n and TABLE_DELIMITER.match(lines[i + 1]):
                head = split_table_row(line)
                align = []
                for cell in split_table_row(lines[i + 1]):
                    cell = cell.strip()
                    if cell.startswith(":") and cell.endswith(":"):
                        align.append("center")
                    elif cell.endswith(":"):
                        align.append("right")
                    elif cell.startswith(":"):
                        align.append("left")
                    else:
                        align.append(None)
                i += 2
                body = []
                while i < n and lines[i].strip() and "|" in lines[i]:
                    body.append(split_table_row(lines[i]))
                    i += 1

                def cell_html(tag, text, col):
                    style = f' style="text-align:{align[col]}"' if col < len(align) and align[col] else ""
                    label = ""
                    if tag == "td":
                        raw_label = head[col] if col < len(head) else ""
                        label = f' data-label="{escape(plain(raw_label), quote=True)}"'
                    return f"<{tag}{style}{label}>{self.inline(text)}</{tag}>"

                thead = "".join(cell_html("th", c, k) for k, c in enumerate(head))
                rows = "".join("<tr>" + "".join(cell_html("td", c, k) for k, c in enumerate(row)) + "</tr>"
                               for row in body)
                has_img = "<img" in thead or "<img" in rows
                wide = (f' data-wide="1" style="--cols:{len(head)}"'
                        if len(head) >= 3 and not has_img else "")
                out.append(f'<div class="table-scroll" role="region" aria-label="表格" tabindex="0"{wide}>'
                           f'<table><thead><tr>{thead}</tr></thead><tbody>{rows}</tbody></table></div>')
                continue
            if LIST_ITEM.match(line):
                html, i = self.list_block(lines, i)
                out.append(html)
                continue
            para = [line]
            i += 1
            while i < n:
                nxt = lines[i]
                if not nxt.strip() or FENCE.match(nxt) or HEADING.match(nxt) or HR.match(nxt) \
                        or QUOTE.match(nxt) or LIST_ITEM.match(nxt):
                    break
                if "|" in nxt and i + 1 < n and TABLE_DELIMITER.match(lines[i + 1]):
                    break
                para.append(nxt)
                i += 1
            out.append(f"<p>{self.inline(join_lines(para))}</p>")
        return "".join(out)

    def list_block(self, lines, start):
        first = LIST_ITEM.match(lines[start])
        base = len(first.group(1))
        ordered = first.group(2)[0].isdigit()
        items, i, n = [], start, len(lines)
        while i < n:
            m = LIST_ITEM.match(lines[i])
            if not m or len(m.group(1)) != base or m.group(2)[0].isdigit() != ordered:
                break
            content = [m.group(3)]
            i += 1
            while i < n:
                line = lines[i]
                if not line.strip():
                    j = i
                    while j < n and not lines[j].strip():
                        j += 1
                    if j < n:
                        nxt = lines[j]
                        nm = LIST_ITEM.match(nxt)
                        if len(nxt) - len(nxt.lstrip(" ")) > base:
                            content.append("")
                            i = j
                            continue
                        if nm and len(nm.group(1)) == base:
                            i = j
                    break
                indent = len(line) - len(line.lstrip(" "))
                if indent > base:
                    content.append(line[min(indent, base + 2):])
                    i += 1
                    continue
                break
            items.append(content)
        rendered = []
        for content in items:
            inner = self.blocks(content).strip()
            match = re.match(r"^<p>(.*?)</p>(.*)$", inner, re.S)
            if match and "<p>" not in match.group(2):
                inner = match.group(1) + match.group(2)
            rendered.append(f"<li>{inner}</li>")
        tag = "ol" if ordered else "ul"
        return f"<{tag}>{''.join(rendered)}</{tag}>", i
