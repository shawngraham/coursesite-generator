#!/usr/bin/env python3
"""
Static site generator for course websites.
Reads course metadata from config.json (or --config <file>):
- Transforms content/**/*.md into docs/**/*.html
- Transforms slides/**/*.md into reveal.js decks in docs/slides/**/*.html
- Parses a .bib file, generates docs/bibliography.html, and links Markdown citations
- Auto-generates docs/slides/index.html and docs/search-index.json
- Copies static/ into docs/static/
Uses only Python's standard library.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent

DEFAULT_CONFIG: dict[str, Any] = {
    "lang": "en",
    "course_code": "COURSE 101",
    "site_title": "Course Website",
    "site_tagline": "Course Syllabus, Schedule & Resources",
    "term": "Current Term",
    "department": "",
    "instructor": {
        "name": "Instructor Name",
        "email": "instructor@example.edu",
        "office_hours": "value",
        "office_location": "value",
    },
    "quick_info_title": "Course Quick Info",
    "quick_info": [
        {"label": "Source", "value": "Markdown + Python + GitHub Pages"},
    ],
    "eras": {
        "enabled": True,
        "default": "modern",
        "storage_key": "course-site-era",
        "widget_title": "Time-Travel Mode",
        "widget_description": "Use the Eras button in the header to experience this course site through five historical interfaces.",
    },
    "slides": {
        "enabled": True,
        "nav_title": "Slides",
        "nav_order": 5,
        "index_title": "Lecture Slides",
        "index_section": "Presentations",
        "index_subtitle": "Interactive reveal.js decks compiled from slides/*.md.",
        "default_theme": "night",
    },
    "bibliography": {
        "enabled": True,
        "bib_file": "references.bib",
        "page_title": "Bibliography",
        "nav_title": "Bibliography",
        "nav_order": 6,
        "section": "References",
        "subtitle": "Course readings and primary sources cited across pages.",
    },
    "search": {
        "enabled": True,
        "placeholder": "Search course... (/)",
    },
    "toc": {
        "enabled": True,
        "title": "On This Page",
        "min_headings": 2,
        "min_level": 2,
        "max_level": 3,
    },
    "footer_text": "Built with `build.py` &bull; Served on GitHub Pages",
    "paths": {
        "content": "content",
        "slides": "slides",
        "templates": "templates",
        "static": "static",
        "output": "docs",
    },
}

ADMONITION_ALIASES = {
    "caution": "warning",
    "important": "warning",
    "attention": "warning",
    "error": "danger",
    "bug": "danger",
    "hint": "tip",
    "check": "success",
    "done": "success",
    "abstract": "info",
    "summary": "info",
}

LIST_ITEM_RE = re.compile(r"^([ \t]*)([-*]|\d+\.)[ \t]+(.*)$")

LATEX_REPLACEMENTS = (
    (r'\{\\"a\}|\\\"a', "ä"), (r'\{\\"o\}|\\\"o', "ö"), (r'\{\\"u\}|\\\"u', "ü"),
    (r'\{\\"A\}|\\\"A', "Ä"), (r'\{\\"O\}|\\\"O', "Ö"), (r'\{\\"U\}|\\\"U', "Ü"),
    (r"\{\\'a\}|\\'a", "á"), (r"\{\\'e\}|\\'e", "é"), (r"\{\\'i\}|\\'i", "í"),
    (r"\{\\'o\}|\\'o", "ó"), (r"\{\\'u\}|\\'u", "ú"), (r"\{\\'E\}|\\'E", "É"),
    (r"\{\\`a\}|\\`a", "à"), (r"\{\\`e\}|\\`e", "è"),
    (r"\{\\\^o\}|\\\^o", "ô"), (r"\{\\~n\}|\\~n", "ñ"),
    (r"\{\\c\{c\}\}|\\c\{c\}", "ç"), (r"\{\\ss\}|\\ss\b", "ß"),
    (r"\\&", "&"), (r"\\%", "%"), (r"\\\$", "$"),
    (r"---", "—"), (r"--", "–"), (r"~", " "),
)


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(merged.get(k), dict):
            merged[k] = deep_merge(merged[k], v)
        else:
            merged[k] = v
    return merged


def resolve_config_path(arg: str) -> Path:
    candidate = Path(arg)
    if candidate.is_absolute():
        if candidate.exists():
            return candidate
        raise FileNotFoundError(f"Config file not found: {candidate}")
    cwd_candidate = Path.cwd() / candidate
    if cwd_candidate.exists():
        return cwd_candidate.resolve()
    root_candidate = ROOT_DIR / candidate
    if root_candidate.exists():
        return root_candidate.resolve()
    raise FileNotFoundError(
        f"Config file '{arg}' not found in {Path.cwd()} or {ROOT_DIR}."
    )


def load_config(config_path: Path) -> dict[str, Any]:
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    user_cfg = json.loads(config_path.read_text(encoding="utf-8-sig"))
    return deep_merge(DEFAULT_CONFIG, user_cfg)


def lookup_config(config: dict[str, Any], dotted_key: str) -> str | None:
    cur: Any = config
    for part in dotted_key.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    if isinstance(cur, (str, int, float, bool)):
        return str(cur)
    return None


def expand_config_tokens(text: str, config: dict[str, Any]) -> str:
    def _repl(m: re.Match[str]) -> str:
        val = lookup_config(config, m.group(1))
        return val if val is not None else m.group(0)

    return re.sub(r"\{\{config\.([A-Za-z0-9_.-]+)\}\}", _repl, text)


# ---------------------------------------------------------------------------
# BibTeX / Better BibTeX Parser & Citation Linker
# ---------------------------------------------------------------------------

def clean_bibtex_text(val: str) -> str:
    txt = val.strip()
    for pat, repl in LATEX_REPLACEMENTS:
        txt = re.sub(pat, repl, txt)
    txt = re.sub(r"\\(?:emph|textit|textbf|textsc|url)\{([^{}]*)\}", r"\1", txt)
    txt = re.sub(r"[{}]", "", txt)
    return re.sub(r"\s+", " ", txt).strip()


def split_top_level_and(raw_authors: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    buf: list[str] = []
    i = 0
    low = raw_authors.lower()
    while i < len(raw_authors):
        ch = raw_authors[i]
        if ch == "{":
            depth += 1
            buf.append(ch)
            i += 1
        elif ch == "}":
            depth = max(0, depth - 1)
            buf.append(ch)
            i += 1
        elif depth == 0 and re.match(r"\s+and\s+", low[i:]):
            m = re.match(r"\s+and\s+", low[i:])
            assert m is not None
            parts.append("".join(buf).strip())
            buf = []
            i += len(m.group(0))
        else:
            buf.append(ch)
            i += 1
    if buf:
        parts.append("".join(buf).strip())
    return [p for p in parts if p]


def parse_authors(raw_authors: str) -> list[dict[str, str]]:
    parsed: list[dict[str, str]] = []
    for raw in split_top_level_and(raw_authors):
        stripped = raw.strip()
        if stripped.startswith("{") and stripped.endswith("}"):
            corp = clean_bibtex_text(stripped)
            parsed.append({"last": corp, "display": corp})
        elif "," in stripped:
            last_raw, first_raw = stripped.split(",", 1)
            last = clean_bibtex_text(last_raw)
            first = clean_bibtex_text(first_raw)
            parsed.append({
                "last": last,
                "display": f"{last}, {first}" if first else last,
            })
        else:
            clean = clean_bibtex_text(stripped)
            words = clean.split()
            last = words[-1] if words else clean
            parsed.append({"last": last, "display": clean})
    return parsed


def bib_anchor(key: str) -> str:
    return "bib-" + re.sub(r"[^A-Za-z0-9_.-]", "-", key)


def format_cite_short(entry: dict[str, Any]) -> str:
    authors = entry["authors"]
    if not authors:
        label = entry["key"]
    elif len(authors) == 1:
        label = authors[0]["last"]
    elif len(authors) == 2:
        label = f"{authors[0]['last']} & {authors[1]['last']}"
    else:
        label = f"{authors[0]['last']} et al."
    return f"{label}, {entry['year']}" if entry["year"] else label


def format_cite_narrative(entry: dict[str, Any]) -> str:
    authors = entry["authors"]
    if not authors:
        label = entry["key"]
    elif len(authors) == 1:
        label = authors[0]["last"]
    elif len(authors) == 2:
        label = f"{authors[0]['last']} and {authors[1]['last']}"
    else:
        label = f"{authors[0]['last']} et al."
    return f"{label} ({entry['year']})" if entry["year"] else label


def _read_braced(text: str, pos: int) -> tuple[str, int]:
    depth = 0
    start = pos + 1
    i = pos
    while i < len(text):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start:i], i + 1
        i += 1
    return text[start:], len(text)


def _read_quoted(text: str, pos: int) -> tuple[str, int]:
    depth = 0
    i = pos + 1
    start = i
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
        elif ch == '"' and depth == 0:
            return text[start:i], i + 1
        i += 1
    return text[start:], len(text)


def _parse_bib_fields(body: str, strings: dict[str, str]) -> dict[str, str]:
    fields: dict[str, str] = {}
    i = 0
    n = len(body)
    while i < n:
        while i < n and body[i] in " \t\r\n,":
            i += 1
        if i >= n:
            break
        m = re.match(r"([A-Za-z0-9_:-]+)\s*=\s*", body[i:])
        if not m:
            break
        field_name = m.group(1).lower()
        i += m.end()

        val_parts: list[str] = []
        while i < n:
            while i < n and body[i] in " \t\r\n":
                i += 1
            if i >= n:
                break
            if body[i] == "{":
                part, i = _read_braced(body, i)
                val_parts.append(part)
            elif body[i] == '"':
                part, i = _read_quoted(body, i)
                val_parts.append(part)
            else:
                tm = re.match(r"([A-Za-z0-9_.:-]+)", body[i:])
                if tm:
                    tok = tm.group(1)
                    val_parts.append(strings.get(tok.lower(), tok))
                    i += tm.end()
                else:
                    break
            while i < n and body[i] in " \t\r\n":
                i += 1
            if i < n and body[i] == "#":
                i += 1
                continue
            break
        fields[field_name] = "".join(val_parts)
    return fields


def load_bibliography(bib_path: Path | None) -> dict[str, dict[str, Any]]:
    if not bib_path or not bib_path.exists():
        return {}

    text = bib_path.read_text(encoding="utf-8-sig")
    strings: dict[str, str] = {}
    entries: dict[str, dict[str, Any]] = {}

    i = 0
    n = len(text)
    while i < n:
        if text[i] == "%":
            nl = text.find("\n", i)
            i = n if nl == -1 else nl + 1
            continue
        if text[i] != "@":
            i += 1
            continue

        tm = re.match(r"@([A-Za-z]+)\s*([{(])", text[i:])
        if not tm:
            i += 1
            continue

        entry_type = tm.group(1).lower()
        open_ch = tm.group(2)
        close_ch = "}" if open_ch == "{" else ")"
        start_pos = i + tm.end()

        depth = 1
        j = start_pos
        in_quotes = False
        while j < n and depth > 0:
            ch = text[j]
            if ch == "\\" and j + 1 < n:
                j += 2
                continue
            if ch == '"' and open_ch == "{":
                in_quotes = not in_quotes
            elif not in_quotes:
                if ch == open_ch:
                    depth += 1
                elif ch == close_ch:
                    depth -= 1
            j += 1

        inner = text[start_pos : j - 1]
        i = j

        if entry_type in ("comment", "preamble"):
            continue
        if entry_type == "string":
            for k, v in _parse_bib_fields(inner, strings).items():
                strings[k] = v
            continue
        if "," not in inner:
            continue

        citekey, rest = inner.split(",", 1)
        citekey = citekey.strip()
        if not citekey:
            continue

        fields = _parse_bib_fields(rest, strings)
        raw_authors = fields.get("author") or fields.get("editor") or ""
        authors = parse_authors(raw_authors) if raw_authors else []

        raw_year = fields.get("year") or fields.get("date") or ""
        ym = re.search(r"\b(\d{4})\b", raw_year)
        year = ym.group(1) if ym else clean_bibtex_text(raw_year)

        title = clean_bibtex_text(fields.get("title") or citekey)
        container = clean_bibtex_text(fields.get("journaltitle") or fields.get("journal") or fields.get("booktitle") or "")
        publisher = clean_bibtex_text(fields.get("publisher") or fields.get("institution") or fields.get("school") or "")

        entries[citekey] = {
            "key": citekey,
            "anchor": bib_anchor(citekey),
            "type": entry_type,
            "authors": authors,
            "is_editor": not fields.get("author") and bool(fields.get("editor")),
            "year": year,
            "title": title,
            "container": container,
            "publisher": publisher,
            "volume": clean_bibtex_text(fields.get("volume", "")),
            "number": clean_bibtex_text(fields.get("number", "")),
            "pages": clean_bibtex_text(fields.get("pages", "")),
            "doi": fields.get("doi", "").strip(),
            "url": fields.get("url", "").strip(),
            "sort_key": (
                authors[0]["last"].lower() if authors else citekey.lower(),
                year or "9999",
                title.lower(),
            ),
        }

    return entries


def render_bibliography_html(
    bib_entries: dict[str, dict[str, Any]],
    cited_by: dict[str, list[dict[str, str]]],
) -> str:
    if not bib_entries:
        return "<p>No bibliography entries found.</p>"

    sorted_entries = sorted(bib_entries.values(), key=lambda e: e["sort_key"])
    items_html: list[str] = []

    for entry in sorted_entries:
        key = entry["key"]
        anchor = entry["anchor"]

        author_names = [a["display"] for a in entry["authors"]]
        if not author_names:
            author_str = ""
        elif len(author_names) == 1:
            author_str = author_names[0]
        elif len(author_names) == 2:
            author_str = f"{author_names[0]} and {author_names[1]}"
        else:
            author_str = f"{', '.join(author_names[:-1])}, and {author_names[-1]}"
        if author_str and entry["is_editor"]:
            ed_label = "Eds." if len(author_names) > 1 else "Ed."
            author_str = f"{author_str} ({ed_label})"

        parts: list[str] = []
        if author_str:
            parts.append(f"{html.escape(author_str)}.")
        if entry["year"]:
            parts.append(f"({html.escape(entry['year'])}).")

        if entry["type"] in ("article", "incollection", "inproceedings") and entry["container"]:
            parts.append(f"&ldquo;{html.escape(entry['title'])}.&rdquo;")
            cont = f"<em>{html.escape(entry['container'])}</em>"
            vol_parts: list[str] = []
            if entry["volume"]:
                v = html.escape(entry["volume"])
                if entry["number"]:
                    v += f"({html.escape(entry['number'])})"
                vol_parts.append(v)
            if entry["pages"]:
                vol_parts.append(f"pp. {html.escape(entry['pages'])}")
            if vol_parts:
                cont += f", {', '.join(vol_parts)}"
            parts.append(f"{cont}.")
        else:
            parts.append(f"<em>{html.escape(entry['title'])}.</em>")

        if entry["publisher"]:
            parts.append(f"{html.escape(entry['publisher'])}.")

        links: list[str] = []
        if entry["doi"]:
            doi_url = entry["doi"] if entry["doi"].startswith("http") else f"https://doi.org/{entry['doi']}"
            links.append(f'<a href="{html.escape(doi_url)}" target="_blank" rel="noopener">DOI</a>')
        elif entry["url"]:
            links.append(f'<a href="{html.escape(entry["url"])}" target="_blank" rel="noopener">Link</a>')

        cites = cited_by.get(key, [])
        cited_html = ""
        if cites:
            cite_links = ", ".join(
                f'<a href="{html.escape(c["url"])}">{html.escape(c["title"])}</a>'
                for c in cites
            )
            cited_html = f'<span class="bib-cited-on">Cited on: {cite_links}</span>'

        meta_bits = [f'<a class="bib-key-anchor" href="#{html.escape(anchor)}"><code>@{html.escape(key)}</code></a>']
        meta_bits.extend(links)
        if cited_html:
            meta_bits.append(cited_html)

        items_html.append(
            f'<li class="bib-entry" id="{html.escape(anchor)}">'
            f'<div class="bib-citation">{" ".join(parts)}</div>'
            f'<div class="bib-meta">{" &bull; ".join(meta_bits)}</div>'
            f"</li>"
        )

    return f'<ol class="bib-list">{"".join(items_html)}</ol>'


def apply_citations(
    text: str,
    root_prefix: str,
    bib_ctx: dict[str, Any] | None,
    protect_fn: Any = None,
) -> str:
    if not bib_ctx or not bib_ctx.get("entries"):
        return text

    entries = bib_ctx["entries"]
    bib_url = bib_ctx["bib_url"]
    cited_by = bib_ctx["cited_by"]
    source_page = bib_ctx.get("source_page")

    def _wrap(raw_html: str) -> str:
        return protect_fn(raw_html) if protect_fn else raw_html

    def _record_cite(key: str) -> None:
        if not source_page:
            return
        bucket = cited_by.setdefault(key, [])
        if not any(p["url"] == source_page["url"] for p in bucket):
            bucket.append(source_page)

    def _bracket_cite_repl(m: re.Match[str]) -> str:
        raw_inner = m.group(1)
        segments = raw_inner.split(";")
        matched_any = False
        rendered_segs: list[str] = []

        for seg in segments:
            sm = re.match(r"^(.*?)@([A-Za-z0-9_][A-Za-z0-9_.:+-]*)(.*)$", seg)
            if not sm:
                rendered_segs.append(seg.strip())
                continue
            prefix, raw_key, suffix = sm.group(1), sm.group(2), sm.group(3)
            key = raw_key
            while key and key not in entries and key[-1] in ".,:;":
                suffix = key[-1] + suffix
                key = key[:-1]
            if key not in entries:
                rendered_segs.append(seg.strip())
                continue
            matched_any = True
            _record_cite(key)
            entry = entries[key]
            href = f"{root_prefix}{bib_url}#{entry['anchor']}"
            open_a = _wrap(f'<a class="cite-link" href="{html.escape(href)}">')
            close_a = _wrap("</a>")
            label = html.escape(format_cite_short(entry))
            rendered_segs.append(f"{prefix.lstrip()}{open_a}{label}{close_a}{suffix.rstrip()}")

        if not matched_any:
            return m.group(0)
        open_span = _wrap('<span class="citation">(')
        close_span = _wrap(")</span>")
        return f"{open_span}{'; '.join(rendered_segs)}{close_span}"

    text = re.sub(r"\[([^\[\]]*@[A-Za-z0-9_][A-Za-z0-9_.:+-]*[^\[\]]*)\]", _bracket_cite_repl, text)

    def _narrative_cite_repl(m: re.Match[str]) -> str:
        raw_key = m.group(1)
        trailing = ""
        key = raw_key
        while key and key not in entries and key[-1] in ".,:;":
            trailing = key[-1] + trailing
            key = key[:-1]
        if key not in entries:
            return m.group(0)
        _record_cite(key)
        entry = entries[key]
        href = f"{root_prefix}{bib_url}#{entry['anchor']}"
        open_a = _wrap(f'<a class="cite-link cite-narrative" href="{html.escape(href)}">')
        close_a = _wrap("</a>")
        label = html.escape(format_cite_narrative(entry))
        return f"{open_a}{label}{close_a}{trailing}"

    return re.sub(r"(?<![A-Za-z0-9_@])@([A-Za-z0-9_][A-Za-z0-9_.:+-]*)", _narrative_cite_repl, text)


# ---------------------------------------------------------------------------
# Frontmatter, Shortcodes, and Markdown Parser
# ---------------------------------------------------------------------------

def parse_yaml_scalar(raw_val: str) -> Any:
    val = raw_val.strip()
    if (val.startswith("'") and val.endswith("'")) or (val.startswith('"') and val.endswith('"')):
        return val[1:-1]
    low = val.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low in ("null", "none", "~"):
        return None
    if re.fullmatch(r"-?\d+", val):
        return int(val)
    if re.fullmatch(r"-?\d+\.\d+", val):
        return float(val)
    return val


def parse_frontmatter(raw: str, typed: bool = False) -> tuple[dict[str, Any], str]:
    match = re.match(r"^---\s*\r?\n(.*?)\r?\n---\s*\r?\n(.*)$", raw, re.DOTALL)
    if not match:
        return {}, raw
    meta: dict[str, Any] = {}
    for line in match.group(1).splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, val = line.split(":", 1)
        k = key.strip()
        meta[k] = parse_yaml_scalar(val) if typed else val.strip().strip('"').strip("'")
    return meta, match.group(2)


def resolve_url(url: str, root_prefix: str) -> str:
    if not url:
        return ""
    if re.match(r"^(https?://|//|/|data:|mailto:|#)", url):
        return url
    return f"{root_prefix}{url.lstrip('./')}"


def parse_attrs(attr_str: str) -> dict[str, str]:
    attrs: dict[str, str] = {}
    pattern = r'(\w+)\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s"\']+))'
    for m in re.finditer(pattern, attr_str):
        val = (
            m.group(2)
            if m.group(2) is not None
            else (m.group(3) if m.group(3) is not None else m.group(4))
        )
        attrs[m.group(1).lower()] = val
    return attrs


def render_shortcode(tag: str, attr_str: str, root_prefix: str, flags: dict[str, bool]) -> str:
    attrs = parse_attrs(attr_str)
    tag = tag.lower()
    caption = attrs.get("caption", "")
    cap_html = f"<figcaption>{html.escape(caption)}</figcaption>" if caption else ""

    if tag == "image":
        src = html.escape(resolve_url(attrs.get("src", ""), root_prefix))
        alt = html.escape(attrs.get("alt", caption or "Course image"))
        width_attr = f' style="max-width:{html.escape(attrs["width"])}"' if attrs.get("width") else ""
        return (
            f'<figure class="media-figure media-image"{width_attr}>'
            f'<img src="{src}" alt="{alt}" loading="lazy">'
            f"{cap_html}</figure>"
        )

    if tag == "video":
        if attrs.get("youtube"):
            yt = attrs["youtube"].strip()
            yt_match = re.search(r"(?:v=|youtu\.be/|embed/)([A-Za-z0-9_-]{6,})", yt)
            yt_id = yt_match.group(1) if yt_match else yt
            title = html.escape(attrs.get("title", caption or "Embedded YouTube video"))
            return (
                f'<figure class="media-figure media-video">'
                f'<div class="embed-16x9"><iframe src="https://www.youtube-nocookie.com/embed/{html.escape(yt_id)}" '
                f'title="{title}" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" '
                f'allowfullscreen loading="lazy"></iframe></div>'
                f"{cap_html}</figure>"
            )
        if attrs.get("vimeo"):
            vm = attrs["vimeo"].strip()
            vm_match = re.search(r"vimeo\.com/(?:video/)?(\d+)", vm)
            vm_id = vm_match.group(1) if vm_match else vm
            title = html.escape(attrs.get("title", caption or "Embedded Vimeo video"))
            return (
                f'<figure class="media-figure media-video">'
                f'<div class="embed-16x9"><iframe src="https://player.vimeo.com/video/{html.escape(vm_id)}" '
                f'title="{title}" allowfullscreen loading="lazy"></iframe></div>'
                f"{cap_html}</figure>"
            )
        src = html.escape(resolve_url(attrs.get("src", ""), root_prefix))
        poster = f' poster="{html.escape(resolve_url(attrs["poster"], root_prefix))}"' if attrs.get("poster") else ""
        return (
            f'<figure class="media-figure media-video">'
            f'<video controls preload="metadata"{poster}><source src="{src}">'
            f'Your browser does not support HTML5 video. <a href="{src}">Download video</a>.</video>'
            f"{cap_html}</figure>"
        )

    if tag == "audio":
        src = html.escape(resolve_url(attrs.get("src", ""), root_prefix))
        title = attrs.get("title", "")
        title_html = f'<div class="audio-title">{html.escape(title)}</div>' if title else ""
        return (
            f'<figure class="media-figure media-audio">{title_html}'
            f'<audio controls preload="metadata" src="{src}">'
            f'Your browser does not support HTML5 audio. <a href="{src}">Download audio</a>.</audio>'
            f"{cap_html}</figure>"
        )

    if tag == "map":
        flags["has_map"] = True
        lat = html.escape(attrs.get("lat", "34.0689"))
        lon = html.escape(attrs.get("lon", "-118.4452"))
        zoom = html.escape(attrs.get("zoom", "12"))
        label = html.escape(attrs.get("label", "Location"))
        markers = html.escape(attrs.get("markers", ""))
        height = html.escape(attrs.get("height", "360"))
        osm_link = f"https://www.openstreetmap.org/?mlat={lat}&amp;mlon={lon}#map={zoom}/{lat}/{lon}"
        return (
            f'<figure class="media-figure media-map">'
            f'<div class="hist-map" data-lat="{lat}" data-lon="{lon}" data-zoom="{zoom}" '
            f'data-label="{label}" data-markers="{markers}" style="height:{height}px;">'
            f'<p class="map-fallback">Loading interactive map... '
            f'<a href="{osm_link}" target="_blank" rel="noopener">Open in OpenStreetMap</a></p>'
            f"</div>{cap_html}</figure>"
        )

    if tag == "model":
        flags["has_model"] = True
        src = html.escape(resolve_url(attrs.get("src", ""), root_prefix))
        alt = html.escape(attrs.get("alt", caption or "Interactive 3D object"))
        poster = f' poster="{html.escape(resolve_url(attrs["poster"], root_prefix))}"' if attrs.get("poster") else ""
        auto_rotate = " auto-rotate" if attrs.get("auto_rotate", "true").lower() != "false" else ""
        return (
            f'<figure class="media-figure media-3d">'
            f'<model-viewer src="{src}" alt="{alt}"{poster}{auto_rotate} '
            f'camera-controls touch-action="pan-y" shadow-intensity="1"></model-viewer>'
            f"{cap_html}</figure>"
        )

    if tag == "iframe":
        src = html.escape(resolve_url(attrs.get("src", ""), root_prefix))
        title = html.escape(attrs.get("title", caption or "Embedded interactive frame"))
        height = html.escape(attrs.get("height", "380"))
        return (
            f'<figure class="media-figure media-iframe">'
            f'<iframe src="{src}" title="{title}" style="height:{height}px;" loading="lazy"></iframe>'
            f'<div class="iframe-bar"><a href="{src}" target="_blank" rel="noopener">Open embedded view in new tab &nearr;</a></div>'
            f"{cap_html}</figure>"
        )

    return html.escape(f"{{{{{tag} {attr_str}}}}}")


def render_admonition(attr_str: str, inner_html: str) -> str:
    attrs = parse_attrs(attr_str)
    raw_type = attrs.get("type", "note").strip().lower()
    adm_type = ADMONITION_ALIASES.get(raw_type, raw_type)
    if adm_type not in {"note", "info", "tip", "success", "warning", "danger"}:
        adm_type = "note"

    if "title" in attrs:
        title = attrs["title"]
    else:
        title = raw_type.capitalize() if raw_type else "Note"

    collapsible = attrs.get("collapsible", "").lower() == "true" or "open" in attrs
    if collapsible:
        is_open = attrs.get("open", "true").lower() != "false"
        open_attr = " open" if is_open else ""
        summary_text = html.escape(title or adm_type.capitalize())
        return (
            f'<details class="admonition admonition--{adm_type}"{open_attr}>'
            f'<summary class="admonition-title">{summary_text}</summary>'
            f'<div class="admonition-body">{inner_html}</div>'
            f"</details>"
        )

    title_html = f'<div class="admonition-title">{html.escape(title)}</div>' if title else ""
    return (
        f'<aside class="admonition admonition--{adm_type}" role="note">'
        f"{title_html}"
        f'<div class="admonition-body">{inner_html}</div>'
        f"</aside>"
    )


def slugify(text: str) -> str:
    clean = re.sub(r"<[^>]+>", "", text).lower()
    clean = re.sub(r"[^a-z0-9\s-]", "", clean).strip()
    return re.sub(r"[\s-]+", "-", clean) or "section"


def finalize_headings(
    html_text: str,
    *,
    min_level: int = 2,
    max_level: int = 3,
) -> tuple[str, list[dict[str, Any]]]:
    used_ids: dict[str, int] = {}
    toc_items: list[dict[str, Any]] = []

    def _repl(m: re.Match[str]) -> str:
        lvl = int(m.group(1))
        inner_html = m.group(2)
        plain = html.unescape(re.sub(r"<[^>]+>", "", inner_html)).strip()
        base_id = slugify(plain)
        count = used_ids.get(base_id, 0) + 1
        used_ids[base_id] = count
        hid = base_id if count == 1 else f"{base_id}-{count}"

        if min_level <= lvl <= max_level and plain:
            toc_items.append({"level": lvl, "id": hid, "text": plain})

        return f'<h{lvl} id="{hid}">{inner_html}</h{lvl}>'

    updated = re.sub(
        r'<h([1-6])(?:\s+id="[^"]*")?>(.*?)</h\1>',
        _repl,
        html_text,
        flags=re.DOTALL,
    )
    return updated, toc_items


def render_toc_html(
    toc_items: list[dict[str, Any]],
    config: dict[str, Any],
    *,
    enabled_on_page: bool = True,
) -> str:
    toc_cfg = config.get("toc", {})
    if not enabled_on_page or not toc_cfg.get("enabled", True):
        return ""
    min_headings = int(toc_cfg.get("min_headings", 2))
    if len(toc_items) < min_headings:
        return ""

    title = html.escape(str(toc_cfg.get("title", "On This Page")))
    links = "".join(
        f'<li class="toc-item toc-level-{item["level"]}">'
        f'<a class="toc-link" href="#{html.escape(item["id"])}">{html.escape(item["text"])}</a>'
        f"</li>"
        for item in toc_items
    )
    return (
        f'<section class="side-card side-card--toc">'
        f"<h2>{title}</h2>"
        f'<nav class="toc-nav" aria-label="Table of contents">'
        f'<ul class="toc-list">{links}</ul>'
        f"</nav>"
        f"</section>"
    )


def html_to_search_text(raw_html: str) -> str:
    cleaned = re.sub(r"<!--.*?-->", " ", raw_html, flags=re.DOTALL)
    cleaned = re.sub(r"<(script|style|svg)\b[^>]*>.*?</\1>", " ", cleaned, flags=re.DOTALL | re.IGNORECASE)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = html.unescape(cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def format_inline(
    text: str,
    root_prefix: str,
    placeholders: dict[str, str],
    bib_ctx: dict[str, Any] | None = None,
) -> str:
    def _code_repl(m: re.Match[str]) -> str:
        key = f"@@CODE:{len(placeholders)}@@"
        placeholders[key] = f"<code>{html.escape(m.group(1))}</code>"
        return key

    text = re.sub(r"`([^`]+)`", _code_repl, text)

    def _tag_protect(tag_html: str) -> str:
        key = f"@@TAG:{len(placeholders)}@@"
        placeholders[key] = tag_html
        return key

    def _img_repl(m: re.Match[str]) -> str:
        alt = html.escape(m.group(1))
        src = html.escape(resolve_url(m.group(2).strip(), root_prefix))
        return _tag_protect(f'<img src="{src}" alt="{alt}" loading="lazy">')

    text = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", _img_repl, text)

    def _link_repl(m: re.Match[str]) -> str:
        label = m.group(1)
        url = resolve_url(m.group(2).strip(), root_prefix)
        ext = ' target="_blank" rel="noopener"' if url.startswith(("http://", "https://")) else ""
        open_tag = _tag_protect(f'<a href="{html.escape(url)}"{ext}>')
        close_tag = _tag_protect("</a>")
        return f"{open_tag}{label}{close_tag}"

    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", _link_repl, text)
    text = apply_citations(text, root_prefix, bib_ctx, protect_fn=_tag_protect)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"__([^_]+)__", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", text)
    text = re.sub(r"(?<!\w)_([^_\n]+?)_(?!\w)", r"<em>\1</em>", text)
    return text


def render_inline_markdown(
    text: str,
    root_prefix: str,
    config: dict[str, Any],
    bib_ctx: dict[str, Any] | None = None,
) -> str:
    placeholders: dict[str, str] = {}
    expanded = expand_config_tokens(text, config)
    rendered = format_inline(expanded, root_prefix, placeholders, bib_ctx=bib_ctx)
    for key, val in reversed(list(placeholders.items())):
        rendered = rendered.replace(key, val)
    return rendered


def _line_indent(line: str) -> int:
    expanded = line.replace("\t", "    ")
    return len(expanded) - len(expanded.lstrip(" "))


def _parse_list(
    lines: list[str],
    start_idx: int,
    root_prefix: str,
    placeholders: dict[str, str],
    is_block_start: Any,
    bib_ctx: dict[str, Any] | None = None,
) -> tuple[str, int]:
    first_m = LIST_ITEM_RE.match(lines[start_idx])
    assert first_m is not None
    base_indent = len(first_m.group(1).replace("\t", "    "))
    first_marker = first_m.group(2)
    base_type = "ol" if first_marker.endswith(".") else "ul"
    start_attr = ""
    if base_type == "ol":
        start_num = int(first_marker[:-1])
        if start_num != 1:
            start_attr = f' start="{start_num}"'

    items_html: list[str] = []
    i = start_idx

    while i < len(lines):
        j = i
        while j < len(lines) and not lines[j].strip():
            j += 1
        if j >= len(lines):
            break

        m = LIST_ITEM_RE.match(lines[j])
        if not m:
            break
        cur_indent = len(m.group(1).replace("\t", "    "))
        cur_type = "ol" if m.group(2).endswith(".") else "ul"
        if cur_indent != base_indent or cur_type != base_type:
            break

        i = j + 1
        text_buf = [m.group(3).strip()]
        li_parts: list[str] = []

        while i < len(lines):
            if not lines[i].strip():
                k = i
                while k < len(lines) and not lines[k].strip():
                    k += 1
                if k >= len(lines):
                    break
                km = LIST_ITEM_RE.match(lines[k])
                if km:
                    k_indent = len(km.group(1).replace("\t", "    "))
                    if k_indent > base_indent:
                        i = k
                        continue
                    break
                if _line_indent(lines[k]) >= base_indent + 2 and not is_block_start(lines[k]):
                    if text_buf:
                        li_parts.append(f"<p>{format_inline(' '.join(text_buf), root_prefix, placeholders, bib_ctx=bib_ctx)}</p>")
                        text_buf = []
                    i = k
                    continue
                break

            nm = LIST_ITEM_RE.match(lines[i])
            if nm:
                n_indent = len(nm.group(1).replace("\t", "    "))
                if n_indent > base_indent:
                    if text_buf:
                        inline_txt = format_inline(" ".join(text_buf), root_prefix, placeholders, bib_ctx=bib_ctx)
                        li_parts.append(f"<p>{inline_txt}</p>" if li_parts else inline_txt)
                        text_buf = []
                    sub_html, i = _parse_list(lines, i, root_prefix, placeholders, is_block_start, bib_ctx=bib_ctx)
                    li_parts.append(sub_html)
                    continue
                break

            if is_block_start(lines[i]):
                break

            text_buf.append(lines[i].strip())
            i += 1

        if text_buf:
            inline_txt = format_inline(" ".join(text_buf), root_prefix, placeholders, bib_ctx=bib_ctx)
            li_parts.append(f"<p>{inline_txt}</p>" if li_parts else inline_txt)

        items_html.append(f"<li>{''.join(li_parts)}</li>")

    return f"<{base_type}{start_attr}>{''.join(items_html)}</{base_type}>", i


def _parse_blocks(
    text: str,
    root_prefix: str,
    placeholders: dict[str, str],
    block_placeholders: dict[str, str],
    bib_ctx: dict[str, Any] | None = None,
) -> str:
    lines = text.splitlines()
    out: list[str] = []
    i = 0

    def is_block_start(ln: str) -> bool:
        s = ln.strip()
        return (
            not s
            or s.startswith(("#", ">", "- ", "* ", "---", "***", "@@FENCE:", "@@BLOCK:"))
            or bool(re.match(r"^\d+\.\s+", s))
            or (s.startswith("|") and "|" in s[1:])
        )

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        if stripped in placeholders and stripped.startswith("@@FENCE:"):
            out.append(placeholders[stripped])
            i += 1
            continue

        if stripped in block_placeholders:
            out.append(block_placeholders[stripped])
            i += 1
            continue

        if stripped.startswith("<") and re.match(r"^<(div|section|figure|iframe|video|audio|details|table|aside)\b", stripped, re.I):
            html_lines = [line]
            i += 1
            while i < len(lines) and lines[i].strip():
                html_lines.append(lines[i])
                i += 1
            out.append("\n".join(html_lines))
            continue

        h_match = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if h_match:
            lvl = len(h_match.group(1))
            inner = format_inline(h_match.group(2).strip(), root_prefix, placeholders, bib_ctx=bib_ctx)
            hid = slugify(inner)
            out.append(f'<h{lvl} id="{hid}">{inner}</h{lvl}>')
            i += 1
            continue

        if re.match(r"^(-{3,}|\*{3,})$", stripped):
            out.append("<hr>")
            i += 1
            continue

        if stripped.startswith(">"):
            bq_lines = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                bq_lines.append(re.sub(r"^>\s?", "", lines[i].strip()))
                i += 1
            inner = format_inline(" ".join(bq_lines), root_prefix, placeholders, bib_ctx=bib_ctx)
            out.append(f"<blockquote><p>{inner}</p></blockquote>")
            continue

        if (
            stripped.startswith("|")
            and i + 1 < len(lines)
            and re.match(r"^\|?[\s:\-|]+\|[\s:\-|]*$", lines[i + 1].strip())
        ):
            headers = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            th_html = "".join(
                f"<th>{format_inline(h, root_prefix, placeholders, bib_ctx=bib_ctx)}</th>"
                for h in headers
            )
            body_html = ""
            for row in rows:
                tds = "".join(
                    f"<td>{format_inline(c, root_prefix, placeholders, bib_ctx=bib_ctx)}</td>"
                    for c in row
                )
                body_html += f"<tr>{tds}</tr>"
            out.append(f'<div class="table-wrap"><table><thead><tr>{th_html}</tr></thead><tbody>{body_html}</tbody></table></div>')
            continue

        if LIST_ITEM_RE.match(line):
            list_html, i = _parse_list(lines, i, root_prefix, placeholders, is_block_start, bib_ctx=bib_ctx)
            out.append(list_html)
            continue

        p_lines = [stripped]
        i += 1
        while i < len(lines) and not is_block_start(lines[i]):
            p_lines.append(lines[i].strip())
            i += 1
        p_html = format_inline(" ".join(p_lines), root_prefix, placeholders, bib_ctx=bib_ctx)
        out.append(f"<p>{p_html}</p>")

    return "\n".join(out)


def render_markdown(
    md_text: str,
    root_prefix: str,
    config: dict[str, Any],
    bib_ctx: dict[str, Any] | None = None,
) -> tuple[str, dict[str, bool]]:
    placeholders: dict[str, str] = {}
    block_placeholders: dict[str, str] = {}
    flags = {"has_map": False, "has_model": False}

    def _fence_repl(m: re.Match[str]) -> str:
        lang = m.group(1).strip()
        code = html.escape(m.group(2).rstrip("\n"))
        cls = f' class="language-{html.escape(lang)}"' if lang else ""
        key = f"@@FENCE:{len(placeholders)}@@"
        placeholders[key] = f"<pre><code{cls}>{code}</code></pre>"
        return f"\n{key}\n"

    text = re.sub(r"```([A-Za-z0-9_-]*)\r?\n(.*?)\r?\n```", _fence_repl, md_text, flags=re.DOTALL)

    def _inline_protect(m: re.Match[str]) -> str:
        key = f"@@CODE:{len(placeholders)}@@"
        placeholders[key] = f"<code>{html.escape(m.group(1))}</code>"
        return key

    text = re.sub(r"`([^`\n]+)`", _inline_protect, text)
    text = expand_config_tokens(text, config)

    def _sc_repl(m: re.Match[str]) -> str:
        key = f"@@BLOCK:{len(block_placeholders)}@@"
        block_placeholders[key] = render_shortcode(m.group(1), m.group(2), root_prefix, flags)
        return f"\n{key}\n"

    text = re.sub(
        r"\{\{(image|video|audio|map|model|iframe)\b([^}]*)\}\}",
        _sc_repl,
        text,
        flags=re.IGNORECASE,
    )

    def _adm_repl(m: re.Match[str]) -> str:
        inner_html = _parse_blocks(m.group(3), root_prefix, placeholders, block_placeholders, bib_ctx=bib_ctx)
        key = f"@@BLOCK:{len(block_placeholders)}@@"
        block_placeholders[key] = render_admonition(m.group(2), inner_html)
        return f"\n{key}\n"

    text = re.sub(
        r"\{\{%\s*(admonition|callout)\b(.*?)%\}\}(.*?)\{\{%\s*/\1\s*%\}\}",
        _adm_repl,
        text,
        flags=re.DOTALL | re.IGNORECASE,
    )

    result = _parse_blocks(text, root_prefix, placeholders, block_placeholders, bib_ctx=bib_ctx)
    for key, val in reversed(list(block_placeholders.items())):
        result = result.replace(f"<p>{key}</p>", val).replace(key, val)
    for key, val in reversed(list(placeholders.items())):
        result = result.replace(key, val)

    return result, flags


# ---------------------------------------------------------------------------
# Template Helpers (Reusable Config-Driven Blocks)
# ---------------------------------------------------------------------------

def render_base_page(
    template: str,
    config: dict[str, Any],
    nav_pages: list[dict[str, Any]],
    *,
    current_url: str,
    root_prefix: str,
    page_title: str,
    page_description: str,
    page_section: str,
    subtitle_html: str,
    content_html: str,
    extra_head: str = "",
    toc_html: str = "",
    bib_ctx: dict[str, Any] | None = None,
) -> str:
    eras_cfg = config["eras"]
    eras_enabled = bool(eras_cfg.get("enabled", True))
    course_code = str(config.get("course_code", "COURSE"))

    nav_items = []
    for idx, npage in enumerate(nav_pages, start=1):
        href = f"{root_prefix}{npage['url']}"
        is_active = npage["url"] == current_url
        cls = ' class="nav-link is-active"' if is_active else ' class="nav-link"'
        aria = ' aria-current="page"' if is_active else ""
        nav_items.append(
            f'<li><a href="{href}"{cls}{aria} data-num="{idx}">'
            f"{html.escape(str(npage['nav_title']))}</a></li>"
        )

    quick_items = config.get("quick_info") or []
    quick_rows = "".join(
        f"<dt>{html.escape(str(item.get('label', '')))}</dt>"
        f"<dd>{html.escape(str(item.get('value', '')))}</dd>"
        for item in quick_items
    )
    quick_info_html = (
        f'<section class="side-card">'
        f'<h2>{html.escape(str(config.get("quick_info_title", "Course Quick Info")))}</h2>'
        f'<dl class="meta-list">{quick_rows}</dl>'
        f"</section>"
        if quick_items
        else ""
    )

    if eras_enabled:
        era_strip_html = (
            '<div class="era-status-strip" aria-live="polite">'
            f'<span id="era-status-text">{html.escape(course_code)} // Modern Web Interface</span>'
            '<span class="era-shortcut-hint">Tip: Press <kbd>E</kbd> to switch eras</span>'
            "</div>"
        )
        era_picker_html = """<div class="era-picker" id="era-picker">
        <button
          type="button"
          class="era-toggle-btn"
          id="era-toggle-btn"
          aria-haspopup="true"
          aria-expanded="false"
          aria-controls="era-menu"
        >
          <span class="era-btn-label">Eras:</span>
          <span id="era-current-name">Modern</span>
          <span aria-hidden="true">&#9662;</span>
        </button>

        <div class="era-menu" id="era-menu" role="menu" hidden>
          <button type="button" role="menuitemradio" data-era-choice="plato">
            <strong>PLATO IV (1972)</strong>
            <span>Orange-on-black plasma terminal</span>
          </button>
          <button type="button" role="menuitemradio" data-era-choice="bbs">
            <strong>Dial-Up BBS (1988)</strong>
            <span>ANSI color &amp; double-line ASCII</span>
          </button>
          <button type="button" role="menuitemradio" data-era-choice="web1995">
            <strong>Early Web (ca. 1995)</strong>
            <span>Netscape gray, Times &amp; 3D bevels</span>
          </button>
          <button type="button" role="menuitemradio" data-era-choice="web20">
            <strong>Web 2.0 (2007)</strong>
            <span>Glossy gradients, tabs &amp; BETA badge</span>
          </button>
          <button type="button" role="menuitemradio" data-era-choice="modern">
            <strong>Modern Web (2026)</strong>
            <span>Clean academic editorial layout</span>
          </button>
        </div>
      </div>"""
        era_sidebar_html = (
            '<section class="side-card">'
            f'<h2>{html.escape(str(eras_cfg.get("widget_title", "Time-Travel Mode")))}</h2>'
            f'<p>{html.escape(str(eras_cfg.get("widget_description", "")))}</p>'
            '<div class="quick-era-pills">'
            '<button type="button" data-era-choice="plato">PLATO</button>'
            '<button type="button" data-era-choice="bbs">BBS</button>'
            '<button type="button" data-era-choice="web1995">1995</button>'
            '<button type="button" data-era-choice="web20">Web 2.0</button>'
            '<button type="button" data-era-choice="modern">Modern</button>'
            "</div></section>"
        )
    else:
        era_strip_html = ""
        era_picker_html = ""
        era_sidebar_html = ""

    search_cfg = config.get("search", {})
    if search_cfg.get("enabled", True):
        placeholder = html.escape(str(search_cfg.get("placeholder", "Search course... (/)")))
        search_html = (
            '<div class="site-search" id="site-search" role="search">'
            '<label class="skip-link" for="site-search-input">Search course site</label>'
            f'<input id="site-search-input" class="search-input" type="search" '
            f'placeholder="{placeholder}" autocomplete="off" aria-label="Search course site">'
            '<div id="search-results" class="search-results" role="region" aria-live="polite" hidden></div>'
            "</div>"
        )
    else:
        search_html = ""

    footer_html = render_inline_markdown(str(config.get("footer_text", "")), root_prefix, config, bib_ctx=bib_ctx)

    return (
        template.replace("{{root}}", root_prefix)
        .replace("{{lang}}", html.escape(str(config.get("lang", "en"))))
        .replace("{{default_era}}", html.escape(str(eras_cfg.get("default", "modern"))))
        .replace("{{era_storage_key}}", html.escape(str(eras_cfg.get("storage_key", "course-site-era"))))
        .replace("{{eras_enabled}}", "true" if eras_enabled else "false")
        .replace("{{course_code}}", html.escape(course_code))
        .replace("{{site_title}}", html.escape(str(config["site_title"])))
        .replace("{{site_tagline}}", html.escape(str(config["site_tagline"])))
        .replace("{{page_title}}", html.escape(page_title))
        .replace("{{page_description}}", html.escape(page_description))
        .replace("{{page_section}}", html.escape(page_section))
        .replace("{{subtitle_html}}", subtitle_html)
        .replace("{{nav_html}}", "\n          ".join(nav_items))
        .replace("{{extra_head}}", extra_head)
        .replace("{{era_strip_html}}", era_strip_html)
        .replace("{{search_html}}", search_html)
        .replace("{{era_picker_html}}", era_picker_html)
        .replace("{{quick_info_html}}", quick_info_html)
        .replace("{{era_sidebar_html}}", era_sidebar_html)
        .replace("{{toc_html}}", toc_html)
        .replace("{{footer_text}}", footer_html)
        .replace("{{content}}", content_html)
    )


# ---------------------------------------------------------------------------
# Reveal.js Slides Builder
# ---------------------------------------------------------------------------

def infer_slide_title(body: str, fallback: str) -> str:
    m = re.search(r"^\s*#{1,3}\s+(.+)$", body, re.MULTILINE)
    if m:
        return re.sub(r"[*_`]", "", m.group(1)).strip()
    return fallback


def strip_slide_notes_for_search(
    slide_md: str,
    separator: str,
    vertical_sep: str | None,
    notes_separator: str,
) -> str:
    fences: dict[str, str] = {}

    def _mask_fence(m: re.Match[str]) -> str:
        key = f"@@SLIDEFENCE:{len(fences)}@@"
        fences[key] = m.group(2)
        return key

    masked = re.sub(r"```([A-Za-z0-9_-]*)\r?\n(.*?)\r?\n```", _mask_fence, slide_md, flags=re.DOTALL)

    sep_pattern = separator if separator != r"^\r?\n---\r?\n$" else r"^[ \t]*---[ \t]*$"
    try:
        chunks = re.split(sep_pattern, masked, flags=re.MULTILINE)
    except re.error:
        chunks = re.split(r"^[ \t]*---[ \t]*$", masked, flags=re.MULTILINE)

    if vertical_sep:
        subchunks: list[str] = []
        for ch in chunks:
            try:
                subchunks.extend(re.split(str(vertical_sep), ch, flags=re.MULTILINE))
            except re.error:
                subchunks.append(ch)
        chunks = subchunks

    cleaned_chunks: list[str] = []
    for ch in chunks:
        try:
            m = re.search(notes_separator, ch, flags=re.MULTILINE)
        except re.error:
            m = re.search(r"^[Nn]otes?:", ch, flags=re.MULTILINE)
        if m:
            ch = ch[:m.start()]
        for key, code in fences.items():
            ch = ch.replace(key, code)
        if ch.strip():
            cleaned_chunks.append(ch)

    return " ".join(cleaned_chunks)


def prepare_slide_markdown(
    body: str,
    root_prefix: str,
    config: dict[str, Any],
    bib_ctx: dict[str, Any] | None = None,
) -> str:
    code_stash: dict[str, str] = {}

    def _stash_fence(m: re.Match[str]) -> str:
        key = f"@@SLIDECODE:{len(code_stash)}@@"
        code_stash[key] = m.group(0)
        return key

    cleaned = re.sub(r"```([A-Za-z0-9_-]*)\r?\n(.*?)\r?\n```", _stash_fence, body, flags=re.DOTALL)
    cleaned = re.sub(r"`([^`\n]+)`", _stash_fence, cleaned)

    cleaned = expand_config_tokens(cleaned, config)
    cleaned = apply_citations(cleaned, root_prefix, bib_ctx)

    cleaned = re.sub(r"\((?:\./)?static/", f"({root_prefix}static/", cleaned)
    cleaned = re.sub(
        r'([a-zA-Z0-9_-]+\s*=\s*["\'])(?:\./)?static/',
        rf"\1{root_prefix}static/",
        cleaned,
    )
    cleaned = re.sub(
        r'url\(\s*(["\']?)(?:\./)?static/',
        rf"url(\1{root_prefix}static/",
        cleaned,
    )

    for key, orig in code_stash.items():
        cleaned = cleaned.replace(key, orig)

    cleaned = re.sub(r"\r?\n---\s*$", "", cleaned.rstrip())
    cleaned = cleaned.replace("</textarea>", "&lt;/textarea&gt;")
    return cleaned.strip()


def build_slides(
    base_template: str,
    nav_pages: list[dict[str, Any]],
    config: dict[str, Any],
    slides_dir: Path,
    templates_dir: Path,
    output_dir: Path,
    bib_entries: dict[str, dict[str, Any]],
    cited_by: dict[str, list[dict[str, str]]],
) -> list[dict[str, str]]:
    slides_cfg = config["slides"]
    if not slides_cfg.get("enabled", True) or not slides_dir.exists():
        return []

    slide_template = (templates_dir / "slide.html").read_text(encoding="utf-8")
    decks: list[dict[str, str]] = []
    meta_only_keys = {"title", "subtitle", "date", "theme", "separator", "verticalSeparator", "notesSeparator"}

    for md_path in sorted(slides_dir.rglob("*.md")):
        rel_md = md_path.relative_to(slides_dir)
        rel_html = Path("slides") / rel_md.with_suffix(".html")
        depth = len(rel_html.parent.parts)
        root_prefix = "../" * depth

        raw = md_path.read_text(encoding="utf-8")
        meta, body = parse_frontmatter(raw, typed=True)

        fallback_title = rel_md.stem.replace("-", " ").replace("_", " ").title()
        slide_title = str(meta.get("title") or infer_slide_title(body, fallback_title))
        theme = str(meta.get("theme") or slides_cfg.get("default_theme", "night"))
        separator = str(meta.get("separator") or r"^\r?\n---\r?\n$")
        notes_separator = str(meta.get("notesSeparator") or r"^[Nn]otes?:")
        vertical_sep = meta.get("verticalSeparator")
        vertical_attr = (
            f'data-separator-vertical="{html.escape(str(vertical_sep))}"'
            if vertical_sep
            else ""
        )

        reveal_config = {k: v for k, v in meta.items() if k not in meta_only_keys}
        deck_url = f"slides/{rel_md.with_suffix('.html').as_posix()}"
        slide_bib_ctx = {
            "entries": bib_entries,
            "bib_url": "bibliography.html",
            "cited_by": cited_by,
            "source_page": {"title": slide_title, "url": deck_url},
        }
        slide_md = prepare_slide_markdown(body, root_prefix, config, bib_ctx=slide_bib_ctx)

        rendered = (
            slide_template.replace("{{root}}", root_prefix)
            .replace("{{site_title}}", html.escape(str(config["site_title"])))
            .replace("{{slide_title}}", html.escape(slide_title))
            .replace("{{theme}}", html.escape(theme))
            .replace("{{separator}}", html.escape(separator))
            .replace("{{vertical_separator_attr}}", vertical_attr)
            .replace("{{notes_separator}}", html.escape(notes_separator))
            .replace("{{reveal_config_json}}", json.dumps(reveal_config))
            .replace("{{slide_markdown}}", slide_md)
        )

        out_path = output_dir / rel_html
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")

        visible_slide_md = strip_slide_notes_for_search(
            slide_md,
            separator,
            str(vertical_sep) if vertical_sep else None,
            notes_separator,
        )
        slide_text = re.sub(r"!\[[^\]]*\]\([^)]+\)|[#*_`>|]", " ", visible_slide_md)
        slide_text = html_to_search_text(slide_text)

        decks.append({
            "title": slide_title,
            "date": str(meta.get("date") or "—"),
            "url": rel_md.with_suffix(".html").as_posix(),
            "search_url": deck_url,
            "text": slide_text,
        })

    if decks:
        rows = "".join(
            f'<tr><td><a href="{html.escape(d["url"])}"><strong>{html.escape(d["title"])}</strong></a></td>'
            f'<td>{html.escape(d["date"])}</td></tr>'
            for d in decks
        )
        index_content = (
            "<p>Select any lecture deck below to launch the interactive <strong>reveal.js</strong> presentation. "
            "Inside any deck press <code>O</code> for Slide Overview, or <code>F</code> for Fullscreen.</p>"
            '<div class="table-wrap"><table><thead><tr>'
            "<th>Presentation</th><th>Date</th>"
            f"</tr></thead><tbody>{rows}</tbody></table></div>"
        )
    else:
        index_content = "<p>No slide decks found in <code>slides/</code> yet.</p>"

    subtitle = str(slides_cfg.get("index_subtitle", ""))
    subtitle_html = f'<p class="page-subtitle">{html.escape(subtitle)}</p>' if subtitle else ""

    slides_index_html = render_base_page(
        base_template,
        config,
        nav_pages,
        current_url="slides/index.html",
        root_prefix="../",
        page_title=str(slides_cfg.get("index_title", "Lecture Slides")),
        page_description=f"Lecture slide decks for {config['site_title']}.",
        page_section=str(slides_cfg.get("index_section", "Presentations")),
        subtitle_html=subtitle_html,
        content_html=index_content,
    )
    slides_index_out = output_dir / "slides" / "index.html"
    slides_index_out.parent.mkdir(parents=True, exist_ok=True)
    slides_index_out.write_text(slides_index_html, encoding="utf-8")

    return decks


# ---------------------------------------------------------------------------
# Site Builder
# ---------------------------------------------------------------------------

def build(config_path: Path) -> None:
    config = load_config(config_path)
    base_dir = config_path.parent
    paths = config["paths"]

    def resolve_project_path(rel_or_abs: str) -> Path:
        p = Path(rel_or_abs)
        if p.is_absolute():
            return p
        return (base_dir / p) if (base_dir / p).exists() else (ROOT_DIR / p)

    content_dir = resolve_project_path(paths["content"])
    slides_dir = resolve_project_path(paths["slides"])
    templates_dir = resolve_project_path(paths["templates"])
    static_dir = resolve_project_path(paths["static"])
    out_p = Path(paths["output"])
    output_dir = out_p if out_p.is_absolute() else (base_dir / out_p)

    bib_cfg = config.get("bibliography", {})
    bib_enabled = bool(bib_cfg.get("enabled", True))
    bib_path = resolve_project_path(str(bib_cfg.get("bib_file", "references.bib"))) if bib_enabled else None
    bib_entries = load_bibliography(bib_path) if bib_enabled else {}
    has_bibliography = bib_enabled and bool(bib_entries)
    cited_by: dict[str, list[dict[str, str]]] = {}

    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / ".nojekyll").write_text("", encoding="utf-8")

    if static_dir.exists():
        shutil.copytree(static_dir, output_dir / "static")

    base_template = (templates_dir / "base.html").read_text(encoding="utf-8")

    for required_token in ("{{quick_info_html}}", "{{era_picker_html}}", "{{search_html}}", "{{toc_html}}", "{{footer_text}}"):
        if required_token not in base_template:
            print(
                f"WARNING: {templates_dir / 'base.html'} is missing {required_token}; "
                "update templates/base.html to match this build.py."
            )

    pages = []
    for md_path in sorted(content_dir.rglob("*.md")):
        rel_md = md_path.relative_to(content_dir)
        rel_html = rel_md.with_suffix(".html")
        raw = md_path.read_text(encoding="utf-8")
        meta, body = parse_frontmatter(raw)
        pages.append({
            "rel_html": rel_html,
            "url": rel_html.as_posix(),
            "meta": meta,
            "body": body,
            "title": expand_config_tokens(str(meta.get("title", rel_md.stem.replace("-", " ").title())), config),
            "nav_title": expand_config_tokens(str(meta.get("nav_title", meta.get("title", rel_md.stem.title()))), config),
            "nav_order": int(meta.get("nav_order", "99")),
            "show_in_nav": str(meta.get("show_in_nav", "true")).lower() == "true",
            "section": expand_config_tokens(str(meta.get("section", "Course")), config),
            "subtitle": expand_config_tokens(str(meta.get("subtitle", "")), config),
            "description": expand_config_tokens(str(meta.get("description", config["site_tagline"])), config),
        })

    nav_pages = [p for p in pages if p["show_in_nav"]]
    slides_cfg = config["slides"]
    if slides_cfg.get("enabled", True) and slides_dir.exists():
        nav_pages.append({
            "url": "slides/index.html",
            "nav_title": slides_cfg.get("nav_title", "Slides"),
            "nav_order": int(slides_cfg.get("nav_order", 5)),
        })
    if has_bibliography:
        nav_pages.append({
            "url": "bibliography.html",
            "nav_title": bib_cfg.get("nav_title", "Bibliography"),
            "nav_order": int(bib_cfg.get("nav_order", 6)),
        })
    nav_pages.sort(key=lambda p: (p["nav_order"], str(p["nav_title"])))

    search_records: list[dict[str, str]] = []
    toc_cfg = config.get("toc", {})

    for page in pages:
        depth = len(page["rel_html"].parent.parts)
        root_prefix = "../" * depth if depth else "./"

        bib_ctx = {
            "entries": bib_entries,
            "bib_url": "bibliography.html",
            "cited_by": cited_by,
            "source_page": {"title": page["title"], "url": page["url"]},
        }
        content_html, flags = render_markdown(page["body"], root_prefix, config, bib_ctx=bib_ctx)
        content_html, toc_items = finalize_headings(
            content_html,
            min_level=int(toc_cfg.get("min_level", 2)),
            max_level=int(toc_cfg.get("max_level", 3)),
        )
        page_toc_enabled = str(page["meta"].get("toc", "true")).lower() == "true"
        toc_html = render_toc_html(toc_items, config, enabled_on_page=page_toc_enabled)

        extra_head = ""
        if flags["has_map"]:
            extra_head += (
                '\n  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" '
                'integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=" crossorigin="">'
                '\n  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js" '
                'integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo=" crossorigin="" defer></script>'
            )
        if flags["has_model"]:
            extra_head += (
                '\n  <script type="module" '
                'src="https://ajax.googleapis.com/ajax/libs/model-viewer/4.4.0/model-viewer.min.js"></script>'
            )

        subtitle_html = (
            f'<p class="page-subtitle">{html.escape(page["subtitle"])}</p>'
            if page["subtitle"]
            else ""
        )

        rendered = render_base_page(
            base_template,
            config,
            nav_pages,
            current_url=page["url"],
            root_prefix=root_prefix,
            page_title=page["title"],
            page_description=page["description"],
            page_section=page["section"],
            subtitle_html=subtitle_html,
            content_html=content_html,
            extra_head=extra_head,
            toc_html=toc_html,
            bib_ctx=bib_ctx,
        )

        out_path = output_dir / page["rel_html"]
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")

        search_records.append({
            "title": page["title"],
            "section": page["section"],
            "url": page["url"],
            "kind": "Page",
            "text": html_to_search_text(content_html),
        })

    decks = build_slides(
        base_template,
        nav_pages,
        config,
        slides_dir,
        templates_dir,
        output_dir,
        bib_entries,
        cited_by,
    )

    for d in decks:
        search_records.append({
            "title": d["title"],
            "section": f"Slides ({d['date']})" if d["date"] != "—" else "Slides",
            "url": d["search_url"],
            "kind": "Slides",
            "text": d["text"],
        })

    if has_bibliography:
        bib_html = render_bibliography_html(bib_entries, cited_by)
        bib_title = str(bib_cfg.get("page_title", "Bibliography"))
        bib_sub = str(bib_cfg.get("subtitle", ""))
        bib_sub_html = f'<p class="page-subtitle">{html.escape(bib_sub)}</p>' if bib_sub else ""

        rendered_bib = render_base_page(
            base_template,
            config,
            nav_pages,
            current_url="bibliography.html",
            root_prefix="./",
            page_title=bib_title,
            page_description=bib_sub or f"Bibliography for {config['site_title']}.",
            page_section=str(bib_cfg.get("section", "References")),
            subtitle_html=bib_sub_html,
            content_html=bib_html,
        )
        (output_dir / "bibliography.html").write_text(rendered_bib, encoding="utf-8")

        search_records.append({
            "title": bib_title,
            "section": str(bib_cfg.get("section", "References")),
            "url": "bibliography.html",
            "kind": "Page",
            "text": html_to_search_text(bib_html),
        })

    if config.get("search", {}).get("enabled", True):
        (output_dir / "search-index.json").write_text(
            json.dumps(search_records, ensure_ascii=False),
            encoding="utf-8",
        )

    print(
        f"Built {len(pages)} pages, {len(decks)} slide decks, and {len(bib_entries)} bibliography entries into {output_dir}\n"
        f"Config: {config_path} | course_code={config['course_code']!r} | site_title={config['site_title']!r}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build static course website.")
    parser.add_argument("--config", default="config.json", help="Path to course config JSON file.")
    args = parser.parse_args()
    build(resolve_config_path(args.config))