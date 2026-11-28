"""Whitelist HTML cleaner for migrated WordPress content (Stage 18).

Removes Gutenberg comments, scripts, inline styles, classes and event attributes; unwraps layout
<div>/<span>; replaces every <iframe> by a neutral marker (historical Power BI embeds are never
loaded automatically); rewrites links and image sources through callbacks. Text is not changed.
"""
from __future__ import annotations

import html
import re
from collections import Counter
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Callable

BLOCK_ID = re.compile(r"^block-[0-9a-f-]{36}$")
KEEP = {
    "p", "br", "h1", "h2", "h3", "h4", "h5", "h6", "a", "strong", "b", "em", "i", "u", "s", "del", "ins", "mark",
    "small", "sub", "sup", "kbd", "abbr", "cite", "q", "blockquote", "ul", "ol", "li", "dl", "dt", "dd", "pre",
    "code", "figure", "figcaption", "img", "table", "caption", "thead", "tbody", "tfoot", "tr", "th", "td", "hr",
}
VOID = {"br", "img", "hr"}
DROP_WITH_CONTENT = {"script", "style", "noscript", "form", "input", "button", "select", "textarea", "object", "embed"}
UNWRAP = {"div", "span", "font", "section", "article", "header", "footer", "center"}
ATTRS = {
    "a": {"href", "title"},
    "img": {"src", "alt", "width", "height"},
    "td": {"colspan", "rowspan"},
    "th": {"colspan", "rowspan", "scope"},
    "ol": {"start", "reversed"},
}
CLASS_MAP = {"wp-block-table": "qs-table", "wp-block-image": "qs-figure", "wp-block-code": "qs-code",
             "wp-block-preformatted": "qs-pre"}

# href callback returns (new_href, None) to keep a link, or (None, label) to withhold it
HrefFn = Callable[[str], tuple]
SrcFn = Callable[[str], str]


@dataclass
class Cleaned:
    html: str
    embeds: list = field(default_factory=list)       # original iframe src (never written to Git)
    images: list = field(default_factory=list)       # rewritten image paths
    links: list = field(default_factory=list)        # rewritten hrefs
    withheld: list = field(default_factory=list)     # labels of withheld links
    unknown_tags: Counter = field(default_factory=Counter)


class _Cleaner(HTMLParser):
    def __init__(self, href_fn: HrefFn, src_fn: SrcFn):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.href_fn, self.src_fn = href_fn, src_fn
        self.res = Cleaned("")
        self.drop_depth = 0
        self.stack: list[str] = []   # emitted closing tags ('' for unwrapped)
        self.in_pre = 0

    # -- helpers
    def _attrs(self, tag: str, attrs: list) -> str:
        allowed = ATTRS.get(tag, set())
        out = []
        cls = [CLASS_MAP[c] for c in (dict(attrs).get("class") or "").split() if c in CLASS_MAP]
        for k, v in attrs:
            if v is None:
                v = ""
            if k == "id" and v and not BLOCK_ID.match(v) and tag != "a":
                out.append(("id", v))
            elif k in allowed:
                out.append((k, v))
        if cls:
            out.append(("class", " ".join(sorted(set(cls)))))
        return "".join(f' {k}="{html.escape(v, quote=True)}"' for k, v in out)

    # -- parser events
    def handle_starttag(self, tag, attrs):
        if self.drop_depth:
            if tag in DROP_WITH_CONTENT:
                self.drop_depth += 1
            return
        if tag in DROP_WITH_CONTENT:
            self.drop_depth = 1
            return
        if tag == "iframe":
            src = dict(attrs).get("src") or ""
            self.res.embeds.append(src)
            self.out.append(f'<div class="qs-legacy-embed" data-embed="{len(self.res.embeds)}"></div>')
            self.stack.append("#iframe")
            return
        if tag in UNWRAP or tag not in KEEP:
            if tag not in UNWRAP:
                self.res.unknown_tags[tag] += 1
            if tag not in VOID:
                self.stack.append("")
            return
        if tag == "a":
            href = dict(attrs).get("href") or ""
            new, label = self.href_fn(href)
            if label:
                self.res.withheld.append(label)
                self.out.append(f'<span class="qs-withheld" data-withheld="{html.escape(label)}">')
                self.stack.append("span")
                return
            attrs = [(k, v) for k, v in attrs if k != "href"] + [("href", new)]
            self.res.links.append(new)
            extra = ' rel="noopener noreferrer"' if new.startswith(("http://", "https://")) else ""
            self.out.append(f"<a{self._attrs('a', attrs)}{extra}>")
            self.stack.append("a")
            return
        if tag == "img":
            a = dict(attrs)
            src = self.src_fn(a.get("src") or "")
            self.res.images.append(src)
            attrs = [(k, v) for k, v in attrs if k != "src"] + [("src", src)]
            self.out.append(f'<img{self._attrs("img", attrs)} loading="lazy" decoding="async">')
            return
        if tag == "pre":
            self.in_pre += 1
        self.out.append(f"<{tag}{self._attrs(tag, attrs)}>")
        if tag not in VOID:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID and tag != "iframe" and not self.drop_depth:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if self.drop_depth:
            if tag in DROP_WITH_CONTENT:
                self.drop_depth -= 1
            return
        if tag in VOID or not self.stack:
            return
        top = self.stack.pop()
        if top == "#iframe":
            if tag != "iframe":  # tolerate a missing </iframe>
                self.handle_endtag(tag)
            return
        if top:
            if top == "pre":
                self.in_pre -= 1
            self.out.append(f"</{top}>")

    def handle_data(self, data):
        if self.drop_depth or (self.stack and self.stack[-1] == "#iframe"):
            return
        self.out.append(html.escape(data.replace("﻿", ""), quote=False))

    def close_all(self):
        while self.stack:
            top = self.stack.pop()
            if top and top != "#iframe":
                self.out.append(f"</{top}>")


def _tidy(s: str) -> str:
    s = re.sub(r"[ \t]+\n", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    s = re.sub(r"<p>\s*</p>", "", s)
    s = re.sub(r"<figure>\s*(<div class=\"qs-legacy-embed\" data-embed=\"\d+\"></div>)\s*</figure>", r"\1", s)
    return s.strip() + "\n"


def clean(raw: str, href_fn: HrefFn, src_fn: SrcFn) -> Cleaned:
    raw = re.sub(r"<!--.*?-->", "", raw, flags=re.S)
    p = _Cleaner(href_fn, src_fn)
    p.feed(raw)
    p.close()
    p.close_all()
    res = p.res
    res.html = _tidy("".join(p.out))
    # a withheld link whose text was the URL itself: show a neutral label instead of the address
    res.html = re.sub(
        r'(<span class="qs-withheld" data-withheld="([^"]+)">)\s*(?:https?://|www\.)[^<]*(</span>)',
        lambda m: f"{m.group(1)}[{m.group(2)}]{m.group(3)}", res.html)
    return res


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "iframe"):
            self.skip += 1
        self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "iframe") and self.skip:
            self.skip -= 1
        self.parts.append(" ")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


ZERO_WIDTH = dict.fromkeys(map(ord, "﻿​‌‍"), None)


def plain_text(fragment: str) -> str:
    """Visible text of an HTML fragment, whitespace-normalised (used by search, tests and comparison)."""
    p = _Text()
    p.feed(re.sub(r"<!--.*?-->", " ", fragment, flags=re.S))
    p.close()
    t = "".join(p.parts).replace("\xa0", " ").translate(ZERO_WIDTH)
    return re.sub(r"\s+", " ", t).strip()
