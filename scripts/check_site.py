#!/usr/bin/env python3
"""Offline validation for the 红宝书 / RedQuote static website.

Run from anywhere:
    python3 scripts/check_site.py

Uses only the Python 3 standard library (PyYAML is used for an extra workflow
syntax check when it happens to be installed). Exits 0 only if every check passes.
"""

from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

try:  # optional, never required
    import yaml  # type: ignore
except Exception:  # pragma: no cover - depends on the host Python
    yaml = None

ROOT = Path(__file__).resolve().parent.parent
ROOT_RESOLVED = ROOT.resolve()

SITE_ORIGIN = "https://redquote.github.io"

AASA = ".well-known/apple-app-site-association"

REQUIRED_FILES = [
    AASA,
    "index.html",
    "en/index.html",
    "privacy.html",
    "en/privacy.html",
    "support.html",
    "en/support.html",
    "styles.css",
    "404.html",
    "robots.txt",
    "sitemap.xml",
    ".nojekyll",
    ".github/workflows/pages.yml",
    "README.md",
    "scripts/check_site.py",
]

CANONICAL_URLS = {
    "index.html": f"{SITE_ORIGIN}/",
    "en/index.html": f"{SITE_ORIGIN}/en/",
    "privacy.html": f"{SITE_ORIGIN}/privacy.html",
    "en/privacy.html": f"{SITE_ORIGIN}/en/privacy.html",
    "support.html": f"{SITE_ORIGIN}/support.html",
    "en/support.html": f"{SITE_ORIGIN}/en/support.html",
}

ABSOLUTE_PATH_TO_REL = {
    "/": "index.html",
    "/index.html": "index.html",
    "/en/": "en/index.html",
    "/en/index.html": "en/index.html",
    "/privacy.html": "privacy.html",
    "/en/privacy.html": "en/privacy.html",
    "/support.html": "support.html",
    "/en/support.html": "en/support.html",
}

HARMONYOS_STORE_URL = "https://appgallery.huawei.com/app/detail?id=cn.rickytan.redquote"
GA4_MEASUREMENT_ID = "G-N8NSTY38PQ"
GA4_SCRIPT_URL = f"https://www.googletagmanager.com/gtag/js?id={GA4_MEASUREMENT_ID}"

ALLOWED_EXTERNAL = {
    "https://www.apple.com/legal/privacy",
    "https://appgallery.huawei.com/app/detail",
}

PAIR_PAGES = {
    "home": {"zh": "index.html", "en": "en/index.html"},
    "privacy": {"zh": "privacy.html", "en": "en/privacy.html"},
    "support": {"zh": "support.html", "en": "en/support.html"},
}

EXPECTED_LANG = {
    "index.html": "zh-Hans",
    "privacy.html": "zh-Hans",
    "support.html": "zh-Hans",
    "404.html": "zh-Hans",
    "en/index.html": "en",
    "en/privacy.html": "en",
    "en/support.html": "en",
}

PRIVACY_IDS = [
    "scope",
    "local-data",
    "icloud-sync",
    "purchases",
    "permissions",
    "network",
    "tracking",
    "retention",
    "children",
    "international",
    "changes",
    "contact",
]

SUPPORT_IDS = [
    "offline",
    "icloud",
    "purchases",
    "reminders",
    "widget",
    "saving",
    "links",
    "contact",
]

DISALLOWED_ASSET_SUFFIXES = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".icns",
    ".bmp",
    ".tif",
    ".tiff",
    ".svg",
    ".woff",
    ".woff2",
    ".ttf",
    ".otf",
    ".eot",
    ".pdf",
    ".zip",
    ".mp4",
    ".mov",
    ".mp3",
    ".wav",
    ".heic",
}

VOID_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}

BANNED_TAGS = {
    "script",
    "style",
    "img",
    "picture",
    "source",
    "iframe",
    "object",
    "embed",
    "video",
    "audio",
    "canvas",
    "form",
    "input",
    "textarea",
    "select",
    "button",
    "image",
    "foreignobject",
    "use",
    "base",
}

STAR_CHARS = "✦✧★☆"
CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")

def normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()

class SiteHTMLParser(HTMLParser):
    """HTMLParser that records elements, landmarks, IDs, and basic well-formedness."""

    def __init__(self, rel: str):
        super().__init__(convert_charrefs=True)
        self.rel = rel
        self.stack: list[dict] = []
        self.elements: list[dict] = []
        self.errors: list[str] = []
        self.ids: list[tuple[str, int]] = []
        self.star_count = 0
        self.body_parts: list[str] = []
        self.title_parts: list[str] = []
        self.headings: list[tuple[str, str]] = []
        self._heading_level: str | None = None
        self._heading_parts: list[str] = []
        self._heading_line = 0
        self.json_ld_blocks: list[tuple[int, str]] = []
        self._json_ld_line: int | None = None
        self._json_ld_parts: list[str] = []

    def _where(self) -> str:
        line, _col = self.getpos()
        return f"{self.rel}:{line}"

    @staticmethod
    def _attrs(attrs: list[tuple[str, str | None]], where: str, errors: list[str]) -> dict:
        result: dict = {}
        for key, value in attrs:
            key = key.lower()
            if key in result:
                errors.append(f"{where}: duplicate attribute '{key}'")
            result[key] = "" if value is None else value
        return result

    def _record(self, tag: str, attrs: dict, line: int, self_closing: bool = False) -> dict:
        element = {"tag": tag, "attrs": attrs, "line": line, "self_closing": self_closing}
        self.elements.append(element)
        if "id" in attrs:
            self.ids.append((attrs["id"], line))
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            if self._heading_level is not None:
                self.errors.append(f"{self.rel}:{line}: nested heading inside <{self._heading_level}>")
            else:
                self._heading_level = tag
                self._heading_parts = []
                self._heading_line = line
        return element

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        line, _col = self.getpos()
        clean = self._attrs(attrs, f"{self.rel}:{line}", self.errors)
        if tag in VOID_TAGS:
            self._record(tag, clean, line)
            return
        element = self._record(tag, clean, line)
        if tag == "script" and clean == {"type": "application/ld+json"}:
            self._json_ld_line = line
            self._json_ld_parts = []
        self.stack.append(element)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        line, _col = self.getpos()
        clean = self._attrs(attrs, f"{self.rel}:{line}", self.errors)
        self._record(tag, clean, line, self_closing=True)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        line, _col = self.getpos()
        if tag in VOID_TAGS:
            self.errors.append(f"{self.rel}:{line}: closing tag for void element </{tag}>")
            return
        if self._heading_level == tag:
            self.headings.append((tag, normalize_text(" ".join(self._heading_parts))))
            self._heading_level = None
            self._heading_parts = []
        if tag == "script" and self._json_ld_line is not None:
            self.json_ld_blocks.append((self._json_ld_line, "".join(self._json_ld_parts).strip()))
            self._json_ld_line = None
            self._json_ld_parts = []
        if not self.stack:
            self.errors.append(f"{self.rel}:{line}: unexpected closing tag </{tag}>")
            return
        if self.stack[-1]["tag"] == tag:
            self.stack.pop()
            return
        # Recovery: find nearest matching open element, report the mismatch.
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index]["tag"] == tag:
                expected = self.stack[-1]["tag"]
                self.errors.append(
                    f"{self.rel}:{line}: mismatched closing tag </{tag}>; open element is <{expected}>"
                )
                del self.stack[index:]
                return
        self.errors.append(f"{self.rel}:{line}: stray closing tag </{tag}>")

    def handle_data(self, data: str) -> None:
        if self._json_ld_line is not None:
            self._json_ld_parts.append(data)
            return
        if any(ch in data for ch in STAR_CHARS):
            self.star_count += sum(data.count(ch) for ch in STAR_CHARS)
            hidden = any(el["attrs"].get("aria-hidden") == "true" for el in self.stack)
            if not hidden:
                self.errors.append(
                    f"{self._where()}: decorative star character is outside an aria-hidden=\"true\" element"
                )
        if self._heading_level is not None:
            self._heading_parts.append(data)
        ancestors = [el["tag"] for el in self.stack]
        if "title" in ancestors:
            self.title_parts.append(data)
        if "body" in ancestors and not any(tag in ("script", "style", "svg") for tag in ancestors):
            self.body_parts.append(data)

    def close(self) -> None:
        super().close()
        if self.stack:
            left = ", ".join(f"<{el['tag']}> (line {el['line']})" for el in self.stack)
            self.errors.append(f"{self.rel}: unclosed element(s): {left}")

class Document:
    def __init__(self, path: Path, rel: str, text: str):
        self.path = path
        self.rel = rel
        self.raw = text
        self.parser = SiteHTMLParser(rel)
        try:
            self.parser.feed(text)
            self.parser.close()
        except Exception as exc:  # defensive: HTMLParser should not raise on ordinary HTML
            self.parser.errors.append(f"{rel}: parser exception: {exc}")
        self.text = normalize_text(" ".join(self.parser.body_parts))
        self.compact = re.sub(r"\s+", "", self.text)
        self.title = normalize_text(" ".join(self.parser.title_parts))
        self.ids = {identifier for identifier, _line in self.parser.ids}
        self.duplicate_ids = sorted(
            identifier
            for identifier in {i for i, _line in self.parser.ids}
            if sum(1 for i, _line in self.parser.ids if i == identifier) > 1
        )
        html_elements = [el for el in self.parser.elements if el["tag"] == "html"]
        self.html_lang = html_elements[0]["attrs"].get("lang", "") if html_elements else ""

    def count(self, tag: str) -> int:
        return sum(1 for el in self.parser.elements if el["tag"] == tag)

    def elements(self, tag: str) -> list[dict]:
        return [el for el in self.parser.elements if el["tag"] == tag]

def iter_site_files() -> list[tuple[Path, str]]:
    files: list[tuple[Path, str]] = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT)
        if any(part in (".git", "__pycache__") for part in rel.parts):
            continue
        if path.name == ".DS_Store":
            continue
        files.append((path, rel.as_posix()))
    return files

def allowed_external(url: str) -> bool:
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.netloc:
        return False
    if parsed.username or parsed.password or parsed.port:
        return False
    normalized = f"https://{parsed.netloc}{parsed.path.rstrip('/')}"
    if normalized == "https://appgallery.huawei.com/app/detail":
        return url == HARMONYOS_STORE_URL
    return normalized in ALLOWED_EXTERNAL

def resolve_site_url(url: str) -> str | None:
    """Map an absolute https://redquote.github.io/... URL to a site-relative page."""
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc != "redquote.github.io":
        return None
    if parsed.query or parsed.fragment:
        return None
    return ABSOLUTE_PATH_TO_REL.get(parsed.path)

def resolve_local_target(doc: Document, ref: str) -> tuple[str | None, str, str | None]:
    """Resolve a local href/src against the site root.

    Returns (target_rel, fragment, error). Root-relative paths are resolved from
    the site root (needed for 404.html); relative paths from the document.
    """
    parsed = urlsplit(ref)
    path_part = unquote(parsed.path)
    fragment = unquote(parsed.fragment)
    if path_part == "":
        return doc.rel, fragment, None
    if path_part.startswith("/"):
        raw_target = ROOT / path_part.lstrip("/")
    else:
        raw_target = doc.path.parent / path_part
    target = raw_target.resolve()
    try:
        target.relative_to(ROOT_RESOLVED)
    except ValueError:
        return None, fragment, f"local target escapes the site root: {ref}"
    if path_part.endswith("/") or target.is_dir():
        target = target / "index.html"
    try:
        rel = target.relative_to(ROOT_RESOLVED).as_posix()
    except ValueError:
        return None, fragment, f"local target escapes the site root: {ref}"
    if not target.is_file():
        return None, fragment, f"local target does not exist: {ref}"
    return rel, fragment, None

# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

def check_required_files() -> list[str]:
    errors: list[str] = []
    for rel in REQUIRED_FILES:
        path = ROOT / rel
        if not path.is_file():
            errors.append(f"missing required file: {rel}")
        elif rel != ".nojekyll" and path.stat().st_size == 0:
            errors.append(f"required file is empty: {rel}")
    if (ROOT / AASA).is_file():
        expected = {"appIDs": ["G2DGKXFDHZ.cn.rickytan.redquote"], "components": [{"/": "/"}]}
        try:
            if json.loads((ROOT / AASA).read_text(encoding="utf-8")) != {"applinks": {"details": [expected]}}:
                errors.append("Universal Links must only match the main RedQuote app and the root path")
        except ValueError as exc:
            errors.append(f"Invalid association JSON: {exc}")
    nojekyll = ROOT / ".nojekyll"
    if nojekyll.is_file() and nojekyll.read_text(encoding="utf-8", errors="replace").strip():
        errors.append(".nojekyll must be an empty marker file")
    for _path, rel in iter_site_files():
        suffix = Path(rel).suffix.lower()
        if suffix in DISALLOWED_ASSET_SUFFIXES:
            errors.append(f"disallowed binary/image/font asset present: {rel}")
    extra = sorted(set(rel for _path, rel in iter_site_files()) - set(REQUIRED_FILES))
    for rel in extra:
        errors.append(f"unexpected file present in site root: {rel}")
    return errors

def check_html_structure(docs: dict[str, Document]) -> list[str]:
    errors: list[str] = []
    for rel, doc in docs.items():
        errors.extend(doc.parser.errors)
        errors.extend(f"{rel}: duplicate id '{identifier}'" for identifier in doc.duplicate_ids)
        if not doc.title:
            errors.append(f"{rel}: missing non-empty <title>")
        if not doc.html_lang:
            errors.append(f"{rel}: missing lang attribute on <html>")
        expected_lang = EXPECTED_LANG.get(rel)
        if expected_lang and doc.html_lang != expected_lang:
            errors.append(f"{rel}: <html lang> is '{doc.html_lang}', expected '{expected_lang}'")
        h1s = [el for el in doc.parser.elements if el["tag"] == "h1"]
        if len(h1s) != 1:
            errors.append(f"{rel}: expected exactly one <h1>, found {len(h1s)}")
        if any(not text for level, text in doc.parser.headings if level == "h1"):
            errors.append(f"{rel}: <h1> is empty")
        for tag in ("header", "main", "footer"):
            if doc.count(tag) != 1:
                errors.append(f"{rel}: expected exactly one <{tag}>, found {doc.count(tag)}")
        if doc.count("nav") < 1:
            errors.append(f"{rel}: missing <nav> landmark")
        main_elements = doc.elements("main")
        if main_elements:
            main = main_elements[0]
            if main["attrs"].get("id") != "main-content":
                errors.append(f"{rel}: <main> must have id=\"main-content\"")
            if main["attrs"].get("tabindex") != "-1":
                errors.append(f"{rel}: <main> should have tabindex=\"-1\" for the skip link")
        if "main-content" not in doc.ids:
            errors.append(f"{rel}: missing #main-content target")
        anchors = doc.elements("a")
        if not anchors:
            errors.append(f"{rel}: no anchors found")
        else:
            first = anchors[0]
            if "skip-link" not in first["attrs"].get("class", "").split():
                errors.append(f"{rel}: first link must be the skip link")
            if first["attrs"].get("href") != "#main-content":
                errors.append(f"{rel}: skip link must target #main-content")
        # Meta basics
        metas = doc.elements("meta")
        if not any("charset" in el["attrs"] and el["attrs"]["charset"].lower() == "utf-8" for el in metas):
            errors.append(f"{rel}: missing <meta charset=\"utf-8\">")
        viewport = [el for el in metas if el["attrs"].get("name") == "viewport"]
        if not viewport or "width=device-width" not in viewport[0]["attrs"].get("content", ""):
            errors.append(f"{rel}: missing responsive viewport meta")
        if not any(el["attrs"].get("name") == "color-scheme" for el in metas):
            errors.append(f"{rel}: missing color-scheme meta")
        for el in metas:
            if "http-equiv" in el["attrs"]:
                errors.append(f"{rel}:{el['line']}: unexpected meta http-equiv")
        # Accessible names for nav landmarks and aria-labelledby references
        for el in doc.parser.elements:
            attrs = el["attrs"]
            if "aria-labelledby" in attrs:
                for ref_id in attrs["aria-labelledby"].split():
                    if ref_id not in doc.ids:
                        errors.append(
                            f"{rel}:{el['line']}: aria-labelledby references missing id '{ref_id}'"
                        )
        for nav in doc.elements("nav"):
            attrs = nav["attrs"]
            labelledby = attrs.get("aria-labelledby", "")
            name = attrs.get("aria-label", "").strip()
            names_from_ids = all(ref in doc.ids for ref in labelledby.split()) and bool(labelledby)
            if not name and not names_from_ids:
                errors.append(f"{rel}:{nav['line']}: <nav> lacks an accessible name")
        # Stylesheet and link relations
        stylesheets = []
        for link in doc.elements("link"):
            attrs = link["attrs"]
            rel_tokens = set(attrs.get("rel", "").split())
            if rel_tokens == {"stylesheet"}:
                stylesheets.append(attrs.get("href", ""))
            elif rel_tokens == {"canonical"}:
                expected_canonical = CANONICAL_URLS.get(rel)
                if expected_canonical is None:
                    errors.append(f"{rel}:{link['line']}: canonical link is not allowed on this page")
                elif attrs.get("href", "") != expected_canonical:
                    errors.append(
                        f"{rel}:{link['line']}: canonical href must be {expected_canonical!r}"
                    )
            elif "alternate" in rel_tokens:
                if "hreflang" not in attrs:
                    errors.append(f"{rel}:{link['line']}: alternate link missing hreflang")
            else:
                errors.append(f"{rel}:{link['line']}: unexpected <link rel=\"{attrs.get('rel', '')}\">")
        if len(stylesheets) != 1:
            errors.append(f"{rel}: expected exactly one stylesheet link, found {len(stylesheets)}")
        # Forbidden tags/assets (allow declarative JSON-LD, GA4 gtag.js, and inline HarmonyOS redirect on home pages)
        for el in doc.parser.elements:
            if el["tag"] == "script":
                attrs = el["attrs"]
                if attrs == {"type": "application/ld+json"}:
                    continue
                if attrs == {"data-role": "ga4"}:
                    continue
                if "async" in attrs and attrs.get("src") == GA4_SCRIPT_URL and set(attrs.keys()) == {"async", "src"}:
                    continue
                if rel in ("index.html", "en/index.html") and attrs == {"data-role": "harmonyos-redirect"}:
                    continue
                errors.append(
                    f"{rel}:{el['line']}: forbidden <script> tag (only JSON-LD, GA4 gtag, and home-page HarmonyOS redirect are allowed)"
                )
                continue
            if el["tag"] in BANNED_TAGS:
                errors.append(f"{rel}:{el['line']}: forbidden tag <{el['tag']}> (site must stay script-free and asset-free)")
            if el["tag"] == "link":
                continue
        if doc.parser.star_count == 0:
            errors.append(f"{rel}: expected decorative star ornaments (marked aria-hidden)")
        if rel in ("index.html", "en/index.html"):
            icons = doc.elements("svg")
            if len(icons) != 4 or any(icon["attrs"].get("aria-hidden") != "true" for icon in icons):
                errors.append(f"{rel}: expected four decorative illustrations")
        else:
            # Inline emblem: exactly two SVGs, both in header/footer
            svg_elements = doc.elements("svg")
            if len(svg_elements) != 2:
                errors.append(f"{rel}: expected 2 inline emblem SVGs (header + footer), found {len(svg_elements)}")
            if doc.raw.count('stroke="#E3BC6A"') != 4:
                errors.append(f"{rel}: expected double gold border strokes in the header and footer emblems")
            if doc.raw.count("<polygon") != 2:
                errors.append(f"{rel}: expected a star polygon in each emblem")
        # Page-specific checks
        if rel in ("privacy.html", "en/privacy.html", "support.html", "en/support.html"):
            current = "privacy.html" if "privacy" in rel else "support.html"
            current_links = [
                el for el in anchors if el["attrs"].get("aria-current") == "page"
            ]
            if not any(el["attrs"].get("href") == current for el in current_links):
                errors.append(f"{rel}: header nav missing aria-current=\"page\" for {current}")
            if len(current_links) != 1:
                errors.append(f"{rel}: expected exactly one aria-current=\"page\" link")
        if rel in ("404.html",):
            if "这一页不在书里" not in doc.compact:
                errors.append("404.html: missing Chinese 404 message")
            if "This page is not in the book." not in doc.text:
                errors.append("404.html: missing English 404 message")
            if not any(el["attrs"].get("lang") == "en" for el in doc.parser.elements):
                errors.append("404.html: missing lang=\"en\" markup for the English text")
            if not any(
                el["attrs"].get("name") == "robots" and "noindex" in el["attrs"].get("content", "")
                for el in metas
            ):
                errors.append("404.html: missing noindex robots meta")
        else:
            expected_canonical = CANONICAL_URLS.get(rel)
            canonical_links = [
                link
                for link in doc.elements("link")
                if set(link["attrs"].get("rel", "").split()) == {"canonical"}
            ]
            if len(canonical_links) != 1:
                errors.append(f"{rel}: expected exactly one canonical link, found {len(canonical_links)}")
            metas_by_key: dict[tuple[str, str], str] = {}
            for meta in metas:
                attrs = meta["attrs"]
                if "property" in attrs:
                    metas_by_key[("property", attrs["property"])] = attrs.get("content", "")
                if "name" in attrs:
                    metas_by_key[("name", attrs["name"])] = attrs.get("content", "")
            for prop in ("og:type", "og:site_name", "og:title", "og:description", "og:url", "og:locale"):
                if not metas_by_key.get(("property", prop), "").strip():
                    errors.append(f"{rel}: missing Open Graph meta property {prop}")
            if metas_by_key.get(("property", "og:url"), "") != expected_canonical:
                errors.append(f"{rel}: og:url must match canonical {expected_canonical!r}")
            expected_locale = "zh_CN" if rel.startswith("index.html") or not rel.startswith("en/") else "en_US"
            expected_alt = "en_US" if expected_locale == "zh_CN" else "zh_CN"
            if metas_by_key.get(("property", "og:locale"), "") != expected_locale:
                errors.append(f"{rel}: og:locale must be {expected_locale}")
            if metas_by_key.get(("property", "og:locale:alternate"), "") != expected_alt:
                errors.append(f"{rel}: og:locale:alternate must be {expected_alt}")
            if metas_by_key.get(("name", "twitter:card"), "") != "summary":
                errors.append(f"{rel}: twitter:card must be 'summary'")
            for name in ("twitter:title", "twitter:description"):
                if not metas_by_key.get(("name", name), "").strip():
                    errors.append(f"{rel}: missing {name} meta")
    # Confirm every SVG was recorded inside a header or footer ancestor.
    for rel, doc in docs.items():
        # Ancestor relations are validated during parsing via the opening stack;
        # re-walk raw markup cheaply to make sure no SVG sits outside header/footer.
        body = doc.raw
        for match in re.finditer(r"<svg\b", body):
            before = body[: match.start()]
            header_open = before.rfind("<header")
            header_close = before.rfind("</header>")
            footer_open = before.rfind("<footer")
            footer_close = before.rfind("</footer>")
            in_header = header_open > header_close
            in_footer = footer_open > footer_close
            if not (in_header or in_footer or rel in ("index.html", "en/index.html")):
                errors.append(f"{rel}: inline <svg> found outside header/footer")
    return errors

def check_links_and_assets(docs: dict[str, Document]) -> tuple[list[str], int, int]:
    errors: list[str] = []
    local_count = 0
    external_count = 0
    url_attrs = ("href", "src", "srcset", "poster", "data", "action", "formaction")
    for rel, doc in docs.items():
        for el in doc.parser.elements:
            tag = el["tag"]
            attrs = el["attrs"]
            for attr in url_attrs:
                if attr not in attrs:
                    continue
                value = attrs[attr].strip()
                where = f"{rel}:{el['line']}"
                if not value:
                    errors.append(f"{where}: empty {attr} attribute on <{tag}>")
                    continue
                if tag == "a" and attr == "href" and value == "mailto:vibesoft.dev@gmail.com":
                    continue
                if value == "#":
                    errors.append(f"{where}: href=\"#\" is a placeholder, not a real target")
                    continue
                if tag == "link":
                    rel_tokens = set(attrs.get("rel", "").split())
                    if rel_tokens == {"stylesheet"}:
                        local_count += 1
                        target_rel, fragment, error = resolve_local_target(doc, value)
                        if error:
                            errors.append(f"{where}: {error}")
                        elif fragment:
                            errors.append(f"{where}: stylesheet link must not contain a fragment")
                        continue
                    if rel_tokens == {"canonical"} or ("alternate" in rel_tokens and "hreflang" in attrs):
                        if resolve_site_url(value) is None:
                            errors.append(f"{where}: site link must be an absolute https://redquote.github.io/ URL: {value}")
                        local_count += 1
                        continue
                parsed = urlsplit(value)
                external = parsed.scheme.lower() in ("http", "https") or value.startswith("//")
                if external:
                    if tag == "script" and attr == "src" and value == GA4_SCRIPT_URL:
                        external_count += 1
                        continue
                    if not (tag == "a" and attr == "href"):
                        errors.append(f"{where}: external resource in <{tag} {attr}=\"{value}\"> is not allowed")
                        continue
                    if not allowed_external(value):
                        errors.append(f"{where}: external link is not on the allowlist: {value}")
                        continue
                    external_count += 1
                    if attrs.get("target") == "_blank":
                        rel_tokens = set(attrs.get("rel", "").split())
                        if "noopener" not in rel_tokens:
                            errors.append(f"{where}: target=\"_blank\" link lacks rel=\"noopener\"")
                    continue
                if parsed.scheme or value.startswith("//"):
                    errors.append(f"{where}: disallowed URL scheme in {attr}=\"{value}\"")
                    continue
                local_count += 1
                target_rel, fragment, error = resolve_local_target(doc, value)
                if error:
                    errors.append(f"{where}: {error}")
                    continue
                if fragment:
                    target_doc = docs.get(target_rel) if target_rel else None
                    if target_doc is None:
                        errors.append(f"{where}: fragment #{fragment} points to a non-HTML or unknown target: {value}")
                    elif fragment not in target_doc.ids:
                        errors.append(f"{where}: missing fragment target #{fragment} in {target_rel}")
    # CSS reference checks
    css_path = ROOT / "styles.css"
    if css_path.is_file():
        css = css_path.read_text(encoding="utf-8")
        css_clean = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
        if re.search(r"@import\b", css_clean, re.I):
            errors.append("styles.css: @import is not allowed")
        if re.search(r"@font-face\b", css_clean, re.I):
            errors.append("styles.css: @font-face is not allowed (system fonts only)")
        if re.search(r"url\s*\(", css_clean, re.I):
            errors.append("styles.css: url(...) references are not allowed")
        if re.search(r"https?://", css_clean, re.I):
            errors.append("styles.css: external URLs are not allowed")
        if re.search(r"sans-serif", css_clean, re.I):
            errors.append("styles.css: sans-serif stack found; use the system serif stacks only")
        if re.search(r"<script|javascript:", css_clean, re.I):
            errors.append("styles.css: script content is not allowed")
        depth = 0
        quote: str | None = None
        escaped = False
        for char in css_clean:
            if quote:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == quote:
                    quote = None
                continue
            if char in ("'", '"'):
                quote = char
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth < 0:
                    errors.append("styles.css: unbalanced closing brace")
                    break
        if depth != 0:
            errors.append(f"styles.css: unbalanced braces (final depth {depth})")
        for required in (
            "@media (prefers-color-scheme: dark)",
            "@media (prefers-reduced-motion: reduce)",
            ":focus-visible",
            "skip-link",
        ):
            if required not in css_clean:
                errors.append(f"styles.css: missing required accessibility/theme rule: {required}")
    return errors, local_count, external_count

def check_bilingual(docs: dict[str, Document]) -> list[str]:
    errors: list[str] = []
    for family, pair in PAIR_PAGES.items():
        zh_rel, en_rel = pair["zh"], pair["en"]
        if zh_rel not in docs or en_rel not in docs:
            errors.append(f"{family}: missing language pair files")
            continue
        zh, en = docs[zh_rel], docs[en_rel]
        if zh.html_lang != "zh-Hans":
            errors.append(f"{zh_rel}: expected lang=\"zh-Hans\"")
        if en.html_lang != "en":
            errors.append(f"{en_rel}: expected lang=\"en\"")
        if len(CJK_RE.findall(zh.text)) < (20 if family == "home" else 150):
            errors.append(f"{zh_rel}: Chinese body text looks incomplete")
        if len(re.findall(r"[A-Za-z]{3,}", en.text)) < (20 if family == "home" else 150):
            errors.append(f"{en_rel}: English body text looks incomplete")
        for doc, kind in ((zh, "zh"), (en, "en")):
            expected_switch = en_rel if kind == "zh" else zh_rel
            expected_switch_hreflang = "en" if kind == "zh" else "zh-Hans"
            expected_switch_lang = "en" if kind == "zh" else "zh-Hans"
            # hreflang alternates
            alternates: dict[str, tuple[str, str]] = {}
            for link in doc.elements("link"):
                rel_tokens = set(link["attrs"].get("rel", "").split())
                if "alternate" in rel_tokens and "hreflang" in link["attrs"]:
                    hreflang = link["attrs"]["hreflang"]
                    href = link["attrs"].get("href", "")
                    target_rel = resolve_site_url(href)
                    if target_rel is None:
                        errors.append(
                            f"{doc.rel}: hreflang={hreflang} link must be an absolute {SITE_ORIGIN}/ page URL: {href}"
                        )
                        continue
                    if hreflang in alternates:
                        errors.append(f"{doc.rel}: duplicate hreflang=\"{hreflang}\" link")
                    alternates[hreflang] = (href, target_rel)
            expected_alternates = {"zh-Hans": zh_rel, "en": en_rel, "x-default": zh_rel}
            for hreflang, expected_target in expected_alternates.items():
                if hreflang not in alternates:
                    errors.append(f"{doc.rel}: missing hreflang=\"{hreflang}\" alternate")
                elif alternates[hreflang][1] != expected_target:
                    errors.append(
                        f"{doc.rel}: hreflang=\"{hreflang}\" resolves to {alternates[hreflang][1]}, expected {expected_target}"
                    )
            # Language switch link
            switches = [
                el
                for el in doc.elements("a")
                if "lang-switch" in el["attrs"].get("class", "").split()
            ]
            if len(switches) != 1:
                errors.append(f"{doc.rel}: expected exactly one .lang-switch link, found {len(switches)}")
            else:
                switch = switches[0]["attrs"]
                target_rel, _fragment, error = resolve_local_target(doc, switch.get("href", ""))
                if error or target_rel != expected_switch:
                    errors.append(
                        f"{doc.rel}: language switch points to {target_rel or switch.get('href')!r}, expected {expected_switch}"
                    )
                if switch.get("hreflang") != expected_switch_hreflang:
                    errors.append(f"{doc.rel}: language switch hreflang must be {expected_switch_hreflang}")
                if switch.get("lang") != expected_switch_lang:
                    errors.append(f"{doc.rel}: language switch lang must be {expected_switch_lang}")
    return errors

def text_patterns(
    doc: Document, lang: str, checks: list[tuple[str, list[str]]], prefix: str
) -> list[str]:
    errors: list[str] = []
    haystack = doc.compact if lang == "zh" else doc.text
    flags = 0 if lang == "zh" else re.IGNORECASE
    for label, patterns in checks:
        for pattern in patterns:
            if not re.search(pattern, haystack, flags):
                errors.append(f"{prefix}: missing {label} disclosure (pattern: {pattern})")
    return errors

def check_home_facts(docs: dict[str, Document]) -> list[str]:
    errors = []
    for rel, doc in docs.items():
        if not any(a["attrs"].get("href") == "mailto:vibesoft.dev@gmail.com" for a in doc.elements("a")):
            errors.append(f"{rel}: missing contact email")
    for rel in ("index.html", "en/index.html"):
        if rel not in docs:
            continue
        doc = docs[rel]
        status = "Coming soon" if rel.startswith("en/") else "敬请期待"
        if doc.text.count(status) != 1:
            errors.append(f"{rel}: expected one pending download (App Store)")
        harmony_links = [
            a for a in doc.elements("a") if a["attrs"].get("href") == HARMONYOS_STORE_URL
        ]
        if len(harmony_links) != 1:
            errors.append(f"{rel}: expected one HarmonyOS AppGallery download link ({HARMONYOS_STORE_URL})")
        redirect_scripts = [
            el for el in doc.elements("script") if el["attrs"] == {"data-role": "harmonyos-redirect"}
        ]
        if len(redirect_scripts) != 1:
            errors.append(f"{rel}: expected one inline HarmonyOS redirect script")
        elif HARMONYOS_STORE_URL not in doc.raw or "OpenHarmony" not in doc.raw:
            errors.append(f"{rel}: HarmonyOS redirect script must detect OpenHarmony/HarmonyOS and redirect to {HARMONYOS_STORE_URL}")
        for term in ("App Store", "HarmonyOS", "iPhone", "iPad"):
            if term not in doc.text:
                errors.append(f"{rel}: missing {term}")
        if not 0 < doc.raw.find('id="downloads"') < doc.raw.find('id="features"'):
            errors.append(f"{rel}: downloads must precede features")
    return errors

PRIVACY_CHECKS: list[tuple[str, list[str], list[str]]] = [
    (
        "version and effective date",
        [r"本隐私政策（版本2\.1，生效日期2026-12-19）", r"当前版本为2\.1，生效日期为2026-12-19"],
        [r"Privacy Policy \(Version 2\.1, effective 2026-12-19\)", r"The current version is 2\.1, effective 2026-12-19"],
    ),
    (
        "scope, no developer servers, no account, contact channel",
        [r"开发者不运营服务器", r"没有RedQuote账号", r"vibesoft[.]dev@gmail[.]com", r"这是开发者唯一的公开联系渠道"],
        [r"does not operate servers", r"no RedQuote account system", r"vibesoft[.]dev@gmail[.]com", r"only public contact channel"],
    ),
    (
        "data stored locally",
        [
            r"本机存储的数据",
            r"保存在您的设备本地",

            r"上次抽到的语录标识",
            r"同步时钟与设备快照标识符",
            r"本地提醒队列",
            r"本地数据格式升级",
            r"已购抽取次数余额",
            r"交易标识符与交易账本",
            r"通知权限、提醒开关",
            r"本地提醒队列与小组件状态",
        ],
        [
            r"Data stored locally",
            r"stored locally on your device",

            r"last drawn quote identifier",
            r"sync clocks",
            r"device snapshot identifier",
            r"Local data format upgrades",
            r"purchased draw balance",
            r"transaction identifiers, and the transaction ledger",
            r"notification permission, the reminder switch",
            r"local reminder queue, and widget state",
        ],
    ),
    (
        "local data and optional features",
        [r"应用启动时加载本地数据", r"在您查看语录时记录阅读活动", r"小组件可展示语录正文", r"主动开启并允许通知"],
        [r"loads local data at startup", r"records reading activity when you view a quote", r"widget, it can display quote text", r"require notification permission"],

    ),
    (
        "optional iCloud sync processed by Apple",
        [
            r"iCloud同步是可选的",
            r"已登录iCloud",
            r"iCloud键值存储",
            r"由Apple提供并处理",
            r"不运营同步服务器",
            r"无法访问这些数据",
        ],
        [
            r"iCloud sync is optional",
            r"signed in to iCloud",
            r"iCloud key-value storage",
            r"provided and processed by Apple",
            r"does not operate sync servers",
            r"cannot access this data",
        ],
    ),
    (
        "iCloud synced items",
        [
            r"会同步的数据",
            r"收藏，包括删除墓碑",
            r"抽到的卡片次数与重复记录",
            r"里程碑",
            r"阅读与日历历史",
            r"首次启动与全套收集标记",
            r"当日免费抽取使用情况",
            r"文字大小、卡面字体、外观、提醒时间",
        ],
        [
            r"Data that is synced",
            r"Favorites, including deletion tombstones",
            r"Drawn card counts and duplicates",
            r"Milestones",
            r"Reading and calendar history",
            r"First-launch and full-set flags",
            r"Same-day free draw usage",
            r"Preferences: text size, card font, appearance, and reminder time",
        ],
    ),
    (
        "iCloud not-synced items",
        [
            r"不会同步的数据",
            r"已购抽取次数余额与交易账本",
            r"通知权限与提醒开关（提醒时间属于偏好设置，会同步）",
            r"运动与健身（Motion&Fitness）与照片权限状态",
            r"小组件状态",
        ],
        [
            r"Data that is not synced",
            r"Purchased draw balance and the transaction ledger",
            r"Notification permission and the reminder on/off switch \(reminder time is a preference and is synced\)",
            r"Motion & Fitness and Photos permission status",
            r"Widget state",
        ],
    ),
    (
        "purchase ledger stays local; sync cannot duplicate or roll back",
        [
            r"已购抽取次数余额与交易账本只保存在本机",
            r"iCloud同步不会重复增加或回滚",
            r"iCloud同步绝不会重复或回滚",
        ],
        [
            r"Purchased draw balance and the transaction ledger stay on this device only",
            r"iCloud sync can never duplicate or roll back purchased draws",
        ],
    ),
    (
        "device snapshot identifier",
        [r"设备快照标识符", r"每次全新安装", r"不是广告标识符（IDFA）", r"不用于跨应用跟踪"],
        [r"device snapshot identifier", r"per-install random", r"randomly generated for each installation", r"not used for cross-app tracking"],
    ),
    (
        "stopping sync and offline local data",
        [
            r"系统设置的iCloud中关闭本应用的iCloud开关",
            r"退出iCloud登录",
            r"本应用不提供单独删除iCloud同步数据的按钮",
            r"Apple的iCloud存储管理功能是否包含键值存储数据取决于Apple的系统实现",
            r"本机数据仍可离线使用",
        ],
        [
            r"turn off the App's iCloud switch in system iCloud settings",
            r"sign out of iCloud",
            r"does not provide a separate button to delete iCloud sync data",
            r"iCloud storage management tools include key-value storage data depends on Apple's system implementation",
            r"local data remains available offline",
        ],
    ),
    (
        "uninstall, backups, and persistent cloud snapshots",
        [
            r"卸载本应用会移除本机数据（受系统备份影响）",
            r"iCloud中的同步快照可能继续保留",
            r"重新安装且满足同步条件",
        ],
        [
            r"Uninstalling the App removes local app data \(subject to system backups\)",
            r"cloud snapshots may persist in iCloud",
            r"reinstall the App and meet the sync conditions",
        ],
    ),
    (
        "StoreKit payments, prices, consumables, no subscription",
        [
            r"消耗型项目",
            r"通过AppleStoreKit购买",
            r"不提供订阅",
            r"所有付款均由Apple处理",
            r"AppStore本地店面显示为准",
            r"不接收或保存您的支付卡信息或Apple账户凭据",
        ],
        [
            r"consumable items purchased through Apple StoreKit",
            r"does not offer a subscription",
            r"All payments are processed by Apple",
            r"local App Store storefront",
            r"does not receive or store your payment card details or Apple account credentials",
        ],
    ),
    (
        "verified matching transactions, credited once, local ledger",
        [
            r"核验与购买匹配的交易",
            r"同一笔经核验且匹配的交易只入账一次",
            r"为防重复入账",
            r"交易标识符与购买余额保存在本机",
        ],
        [
            r"verifies transactions that match a purchase",
            r"Each verified matching transaction is credited once",
            r"To prevent duplicate crediting",
            r"stores transaction identifiers and your purchase balance locally on this device",
        ],
    ),
    (
        "consumables non-transferable, unsynced, loss risk",
        [
            r"已购抽取次数不可转让",
            r"不参与iCloud同步",
            r"不能通过RedQuote账号在其他设备上恢复",
            r"卸载本应用或更换设备可能导致未使用的已购次数丢失",
        ],
        [
            r"Purchased draws are non-transferable",
            r"are not synced through iCloud",
            r"cannot be restored on another device through a RedQuote account",
            r"Uninstalling the App or changing devices may cause unused purchased draws to be lost",
        ],
    ),
    (
        "draw probabilities",
        [
            r"473个候选条目中等概率选取",
            r"每张1/473",
            r"排除上一张抽到的卡片",
            r"每张1/472",
            r"抽取结果可能重复",
            r"抽取概率说明会在购买前展示",
        ],
        [
            r"473 candidate entries",
            r"1/473 each",
            r"excludes the previously drawn card",
            r"1/472 each",
            r"results may repeat",
            r"Draw probabilities are disclosed before purchase",
        ],
    ),
    (
        "notification permission and local reminder",
        [
            r"通知（可选）",
            r"仅用于本地每日提醒",
            r"提醒默认关闭",
            r"默认时间为08:30",
            r"仅使用本地通知",
            r"不使用远程推送",
            r"30天滚动队列",
        ],
        [
            r"Notifications \(optional\)",
            r"Used only for the local daily reminder",
            r"off by default",
            r"(?:defaults to|default time is) 08:30",
            r"uses local notifications only",
            r"with no remote push",
            r"rolling 30-day queue",
        ],
    ),
    (
        "Motion & Fitness permission",
        [
            r"运动与健身（Motion&Fitness）",
            r"仅在每日抽取（Draw）页面处于活动状态时",
            r"摇一摇",
            r"实时处理",
            r"不会存储",
            r"应用不会在抽卡页之外读取传感器数据",
            r"是否显示系统权限提示或设置入口取决于",
            r"仍可点击按钮抽取",
        ],
        [
            r"Motion & Fitness",
            r"only while the Draw screen is active",
            r"shake-to-draw",
            r"processed live and never stored",
            r"does not read sensor data outside the Draw screen",
            r"whether iOS shows a system Motion & Fitness prompt",
            r"still draw by tapping the button",
        ],
    ),
    (
        "Photos Add-Only permission and wallpapers",
        [
            r"照片（仅添加/Add-Only）",
            r"3:4分享海报",
            r"4款锁屏壁纸",
            r"仅能添加照片，从不读取您的相册内容",
            r"4款锁屏壁纸不含二维码",
            r"应用不会自动更改您的壁纸",
        ],
        [
            r"Photos \(Add-Only\)",
            r"3:4 share poster",
            r"four lock-screen wallpapers",
            r"can add photos only and never reads your photo library",
            r"contain no QR codes",
            r"does not change your wallpaper automatically",
        ],
    ),
    (
        "no camera/location/contacts/health/tracking permissions",
        [r"不请求相机、定位、通讯录、健康数据或跟踪（IDFA/ATT）权限", r"不使用广告标识符"],
        [r"does not request Camera, Location, Contacts, Health, or tracking \(IDFA/ATT\) permissions", r"does not use an advertising identifier"],
    ),
    (
        "offline-first network and browser behavior",
        [
            r"核心阅读、搜索、背诵、日历、收藏、抽取与卡册功能不依赖开发者服务器",
            r"不加载远程文章、网页或第三方内容",
            r"不内置浏览器，不上传日志",
            r"出处链接只有在您点按时才会在系统浏览器中打开",
        ],
        [
            r"core reading, search, recitation, calendar, favorites, draws, and card album features do not rely on developer servers",
            r"does not load remote articles, web pages, or third-party content",
            r"does not include an embedded browser and does not upload logs",
            r"Source links open in the system browser only when you tap them",
        ],
    ),
    (
        "no tracking, ads, third-party SDKs, or account",
        [
            r"无跟踪、无广告、无第三方SDK",
            r"不展示广告",
            r"不集成广告网络、分析工具或第三方SDK",
            r"不使用广告标识符（IDFA）",
            r"不进行跨应用或跨网站跟踪",
            r"不请求跟踪许可",
            r"没有RedQuote账号，无需注册或登录",
        ],
        [
            r"No tracking, ads, or third-party SDKs",
            r"shows no ads",
            r"integrates no ad networks, analytics tools, or third-party SDKs",
            r"uses no advertising identifier \(IDFA\)",
            r"does not track you across apps or websites",
            r"does not request tracking permission",
            r"no registration or login is required",
        ],
    ),
    (
        "retention, deletion, and user choices",
        [
            r"保留、删除与您的选择",
            r"卸载会移除本机数据",
            r"系统备份可能保留副本",
            r"已保存的海报与壁纸",
            r"留在系统相册中",
            r"在系统设置中开启或关闭通知、运动与健身及照片权限",
            r"提醒开关、权限与小组件状态不参与同步",
            r"您的权利",
            r"数据可携带",
            r"向当地监管机构投诉",
            r"不“出售”个人信息",
        ],
        [
            r"Retention, deletion, and your choices",
            r"Uninstalling removes local app data",
            r"system backups may retain copies",
            r"Saved posters and wallpapers",
            r"remain in your photo library",
            r"enable or disable Notifications, Motion & Fitness, and Photos permissions",
            r"reminder switch, permissions, and widget state are not synced",
            r"Your rights",
            r"data portability",
            r"local regulator",
            r'does not "sell" personal information',
        ],
    ),
    (
        "children's privacy",
        [r"不面向13岁以下儿童", r"不会明知地收集儿童的个人数据", r"没有RedQuote账号", r"不运营收集个人数据的服务器"],
        [r"not directed to children under 13", r"does not knowingly collect personal data from children", r"has no RedQuote account", r"does not operate servers that collect personal data"],
    ),
    (
        "international processing through Apple",
        [
            r"通过Apple进行的国际处理",
            r"不自行进行个人数据的国际传输",
            r"国家或地区以外",
            r"开发者无法控制或访问",
            r"Apple隐私政策",
        ],
        [
            r"International processing through Apple",
            r"does not operate servers or itself transfer personal data internationally",
            r"outside your country or region",
            r"developer cannot control or access it",
            r"Apple's Privacy Policy",
        ],
    ),
    (
        "policy changes and version",
        [r"政策变更与版本", r"发布在本页面", r"同步更新版本号与生效日期", r"重大变更"],
        [r"Policy changes and version", r"posted on this page with a new version number and effective date", r"material changes"],
    ),
    (
        "contact by email and sensitive-information warning",
        [
            r"请来信至",
            r"这是开发者唯一的公开联系渠道",
            r"请勿在邮件中包含敏感个人信息",
            r"AppleID",
            r"邮箱地址",
            r"电话号码",
            r"订单号",
            r"付款信息",
            r"vibesoft[.]dev@gmail[.]com",
            r"请直接联系Apple",
        ],
        [
            r"contact the developer by email",
            r"only public contact channel",
            r"do not include sensitive personal information in an email",
            r"Apple ID",
            r"email address",
            r"phone number",
            r"order number",
            r"payment information",
            r"vibesoft[.]dev@gmail[.]com",
            r"contact Apple directly",
        ],
    ),
]

SUPPORT_CHECKS: dict[str, tuple[list[str], list[str]]] = {
    "offline": (
        [
            r"没有网络时可以使用哪些功能",
            r"离线优先",
            r"收录473则条目",
            r"37组",

            r"437则篇章条目由本项目自行编排",
            r"并非声称复刻某一原始版本",
            r"内容与出处校订仍在持续进行中",
            r"遮词背诵",
            r"语录日历",
            r"全库或收藏中搜索",
            r"界面提供简体中文与English",
            r"语录正文保持中文",
        ],
        [
            r"work without a network connection",
            r"offline-first",
            r"473 entries across 37 groups",

            r"437 chapter entries are organized by this project",
            r"not a claim of reproducing an original edition",
            r"Content and source review is ongoing",
            r"masked-word recitation",
            r"quote calendar",
            r"full library or your favorites",
            r"Simplified Chinese and English",
            r"quote text remains in Chinese",
        ],
    ),
    "icloud": (
        [
            r"iCloud同步是必需的吗",
            r"iCloud同步完全可选",
            r"当您已登录iCloud",
            r"已登录iCloud",
            r"iCloud键值存储",
            r"删除墓碑",
            r"已购抽取次数余额与交易账本",
            r"通知权限与提醒开关",
            r"运动与健身及照片权限状态",
            r"小组件状态",
            r"设备快照标识符",
            r"不会重复增加或回滚",
            r"关闭本应用的iCloud开关",
            r"退出iCloud登录",
            r"卸载应用会移除本机数据",
            r"系统备份可能保留副本",
            r"iCloud中的同步快照可能继续保留",
            r"本应用不提供单独删除iCloud同步数据的按钮",
            r"重新安装且满足同步条件后恢复",
        ],
        [
            r"iCloud sync is entirely optional",
            r"when you are signed in to iCloud",
            r"signed in to iCloud",
            r"iCloud key-value storage",
            r"deletion tombstones",
            r"Purchased draw balance and the transaction ledger",
            r"Notification permission and the reminder on/off switch",
            r"Motion & Fitness and Photos permission status",
            r"Widget state",
            r"device snapshot identifier",
            r"can never duplicate or roll back purchased draws",
            r"turn off the app's iCloud switch",
            r"sign out of iCloud",
            r"Uninstalling the app removes local app data",
            r"system backups",
            r"Cloud snapshots may persist in iCloud",
            r"does not provide a separate button to delete iCloud sync data",
            r"reinstall the app and meet the sync conditions",
        ],
    ),
    "purchases": (
        [
            r"每个本地日有3次免费抽取机会",
            r"消耗型补充包",
            r"通过AppleStoreKit购买",
            r"无订阅",
            r"同一抽取规则",
            r"结果可能重复",
            r"473个候选条目中等概率选取",
            r"每张1/473",
            r"排除上一张抽到的卡片",
            r"每张1/472",
            r"概率说明会在购买前展示",
            r"恢复购买",
            r"交易标识符与购买余额保存在本机",
            r"不可转让",
            r"不参与iCloud同步",
            r"本应用没有RedQuote账号",
            r"不能在其他设备上恢复",
            r"卸载应用或更换设备可能导致未使用的已购次数丢失",
            r"重复的卡片",
        ],
        [
            r"each local day includes 3 free draws",
            r"\+5 and \+20",
            r"consumable draw packs",
            r"Apple StoreKit",
            r"there is no subscription",
            r"same draw rules",
            r"results may repeat",
            r"equal probability from 473 candidate entries",
            r"1/473 each",
            r"excludes the previously drawn card",
            r"1/472 each",
            r"disclosed before purchase",
            r"restore a purchase",
            r"transaction identifiers and your purchase balance locally on this device",
            r"non-transferable",
            r"not synced through iCloud",
            r"there is no RedQuote account",
            r"cannot be restored on another device",
            r"Uninstalling the app or changing devices may cause unused purchased draws to be lost",
            r"duplicate card",
        ],
    ),
    "reminders": (
        [
            r"本地每日提醒默认关闭",
            r"默认时间为08:30",
            r"通知权限",
            r"仅使用本地通知",
            r"不使用远程推送",
            r"30天滚动队列",
            r"运动与健身",
            r"摇一摇",
            r"实时处理、不会存储",
            r"是否显示系统权限提示或设置入口取决于",
            r"或直接点击按钮抽取",
            r"仅添加",
            r"从不读取您的相册",
            r"不请求相机、定位、通讯录、健康数据或跟踪（IDFA/ATT）权限",
        ],
        [
            r"off by default",
            r"(?:defaults to|default time is) 08:30",
            r"notification permission",
            r"local notifications only",
            r"no remote push",
            r"rolling 30-day queue",
            r"Motion & Fitness",
            r"shake-to-draw",
            r"processed live and never stored",
            r"whether iOS shows a system Motion & Fitness prompt",
            r"or tap the draw button instead",
            r"Photos Add-Only",
            r"never reads your photo library",
            r"does not request Camera, Location, Contacts, Health, or tracking",
        ],
    ),
    "widget": (
        [r"中等尺寸的WidgetKit小组件", r"如何添加红宝书小组件", r"不参与iCloud同步"],
        [r"medium WidgetKit widget", r"How do I add the RedQuote widget", r"not synced through iCloud"],
    ),
    "saving": (
        [
            r"3:4分享海报",
            r"4款锁屏壁纸",
            r"均不含二维码",
            r"仅添加",
            r"不会读取您的相册内容",
            r"应用不会自动更改您的壁纸",
            r"系统壁纸设置中手动",
        ],
        [
            r"3:4 share poster",
            r"four lock-screen wallpapers",
            r"contain no QR codes",
            r"Photos Add-Only",
            r"does not read your photo library",
            r"does not change your wallpaper automatically",
            r"set the image as your wallpaper manually",
        ],
    ),
    "links": (
        [
            r"出处链接只有在您点按时才会在系统浏览器中打开",
            r"不内置浏览器，不上传日志",
            r"不加载远程文章、网页或第三方内容",
            r"开发者不运营服务器",
            r"不会。开发者不运营服务器",
        ],
        [
            r"Source links open in the system browser only when you tap them",
            r"no embedded browser, does not upload logs",
            r"does not load remote articles, web pages, or third-party content",
            r"does not operate servers",
        ],
    ),
    "contact": (
        [
            r"vibesoft[.]dev@gmail[.]com",
            r"请勿在邮件中提供敏感个人信息",
            r"AppleID",
            r"订单号",
            r"付款信息",
            r"vibesoft[.]dev@gmail[.]com",
            r"无法查询您的Apple账户、购买记录或iCloud数据",
            r"联系Apple",
        ],
        [
            r"vibesoft[.]dev@gmail[.]com",
            r"do not send sensitive personal information by email",
            r"Apple ID",
            r"order number",
            r"payment information",
            r"vibesoft[.]dev@gmail[.]com",
            r"cannot look up your Apple account, purchase records, or iCloud data",
            r"contact Apple directly",
        ],
    ),
}

def check_doc_indexes(
    doc: Document, required_ids: list[str], expected_kind: str
) -> list[str]:
    errors: list[str] = []
    for identifier in required_ids:
        if identifier not in doc.ids:
            errors.append(f"{doc.rel}: missing section id #{identifier}")
    toc_links = set()
    for anchor in doc.elements("a"):
        href = anchor["attrs"].get("href", "")
        if href.startswith("#"):
            toc_links.add(href[1:])
    for identifier in required_ids:
        if identifier not in toc_links:
            errors.append(f"{doc.rel}: table of contents is missing a link to #{identifier}")
    if expected_kind == "privacy":
        sections = [
            el
            for el in doc.parser.elements
            if el["tag"] == "section" and "policy-section" in el["attrs"].get("class", "").split()
        ]
        if len(sections) != 12:
            errors.append(f"{doc.rel}: expected 12 privacy sections, found {len(sections)}")
        summary = [el for el in doc.parser.elements if "summary-card" in el["attrs"].get("class", "").split()]
        if len(summary) != 1:
            errors.append(f"{doc.rel}: expected one summary card")
    if expected_kind == "support":
        sections = [
            el
            for el in doc.parser.elements
            if el["tag"] == "section" and "faq-section" in el["attrs"].get("class", "").split()
        ]
        if len(sections) != len(SUPPORT_IDS):
            errors.append(f"{doc.rel}: expected {len(SUPPORT_IDS)} FAQ sections, found {len(sections)}")
    return errors

def check_privacy(docs: dict[str, Document]) -> list[str]:
    errors: list[str] = []
    for rel, lang in (("privacy.html", "zh"), ("en/privacy.html", "en")):
        if rel not in docs:
            errors.append(f"missing privacy page: {rel}")
            continue
        doc = docs[rel]
        errors.extend(check_doc_indexes(doc, PRIVACY_IDS, "privacy"))
        for label, zh_patterns, en_patterns in PRIVACY_CHECKS:
            patterns = zh_patterns if lang == "zh" else en_patterns
            haystack = doc.compact if lang == "zh" else doc.text
            flags = 0 if lang == "zh" else re.IGNORECASE
            for pattern in patterns:
                if not re.search(pattern, haystack, flags):
                    errors.append(f"{rel}: missing {label} disclosure (pattern: {pattern})")
        if not (ROOT / rel).read_text(encoding="utf-8").count("2026-12-19"):
            errors.append(f"{rel}: effective date 2026-12-19 not present")
        if not any(el["attrs"].get("datetime") == "2026-12-19" for el in doc.elements("time")):
            errors.append(f"{rel}: missing <time datetime=\"2026-12-19\">")
        if "support.html" not in doc.raw and "../support.html" not in doc.raw:
            errors.append(f"{rel}: missing link to support page")
    return errors

def check_support(docs: dict[str, Document]) -> list[str]:
    errors: list[str] = []
    for rel, lang in (("support.html", "zh"), ("en/support.html", "en")):
        if rel not in docs:
            errors.append(f"missing support page: {rel}")
            continue
        doc = docs[rel]
        errors.extend(check_doc_indexes(doc, SUPPORT_IDS, "support"))
        for section_id in SUPPORT_IDS:
            zh_patterns, en_patterns = SUPPORT_CHECKS[section_id]
            patterns = zh_patterns if lang == "zh" else en_patterns
            haystack = doc.compact if lang == "zh" else doc.text
            flags = 0 if lang == "zh" else re.IGNORECASE
            for pattern in patterns:
                if not re.search(pattern, haystack, flags):
                    errors.append(
                        f"{rel}: FAQ section #{section_id} missing required content (pattern: {pattern})"
                    )
        pending = "发布准备中" if lang == "zh" else "in preparation"
        if pending not in (doc.compact if lang == "zh" else doc.text):
            errors.append(f"{rel}: missing pending-release note")
    return errors

def top_level_block(text: str, key: str) -> str | None:
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        if re.match(rf"^{re.escape(key)}:\s*(?:#.*)?$", line):
            start = index + 1
            break
    if start is None:
        return None
    block: list[str] = []
    for line in lines[start:]:
        if re.match(r"^[A-Za-z0-9_.-]+:", line):
            break
        block.append(line)
    return "\n".join(block)

def check_workflow() -> list[str]:
    errors: list[str] = []
    wf_path = ROOT / ".github/workflows/pages.yml"
    if not wf_path.is_file():
        return ["missing .github/workflows/pages.yml"]
    text = wf_path.read_text(encoding="utf-8")
    if "\t" in text:
        errors.append("workflow: tab characters found; use spaces for YAML indentation")
    if not re.search(r"^name:\s+\S", text, re.M):
        errors.append("workflow: missing top-level name")
    on_block = top_level_block(text, "on")
    if on_block is None:
        errors.append("workflow: missing 'on:' trigger block")
        on_block = ""
    for pattern, label in (
        (r"^\s+push:\s*$", "push trigger"),
        (r"^\s+branches:\s*$", "push branches filter"),
        (r"^\s+-\s+main\s*$", "main branch in push filter"),
        (r"^  workflow_dispatch:\s*$", "workflow_dispatch trigger"),
    ):
        if not re.search(pattern, on_block, re.M):
            errors.append(f"workflow: missing {label}")
    # Only 'main' should be listed as a push branch.
    branch_block = re.search(r"^\s+branches:\s*\n((?:\s+-\s+\S+\s*\n)+)", on_block, re.M)
    if branch_block:
        branches = re.findall(r"-\s+(\S+)", branch_block.group(1))
        if branches != ["main"]:
            errors.append(f"workflow: push branches should be ['main'], found {branches}")
    permissions_block = top_level_block(text, "permissions")
    if permissions_block is None:
        errors.append("workflow: missing top-level permissions block")
        permissions_block = ""
    for pattern, label in (
        (r"^\s+contents:\s*read\s*$", "permissions.contents: read"),
        (r"^\s+pages:\s*write\s*$", "permissions.pages: write"),
        (r"^\s+id-token:\s*write\s*$", "permissions.id-token: write"),
    ):
        if not re.search(pattern, permissions_block, re.M):
            errors.append(f"workflow: missing {label}")
    concurrency_block = top_level_block(text, "concurrency")
    if concurrency_block is None:
        errors.append("workflow: missing top-level concurrency block")
        concurrency_block = ""
    if not re.search(r"^\s+group:\s*['\"]?pages['\"]?\s*$", concurrency_block, re.M):
        errors.append("workflow: concurrency.group must be 'pages'")
    if not re.search(r"^\s+cancel-in-progress:\s*false\s*$", concurrency_block, re.M):
        errors.append("workflow: concurrency.cancel-in-progress must be false")
    jobs_block = top_level_block(text, "jobs")
    if jobs_block is None:
        errors.append("workflow: missing jobs block")
        jobs_block = ""
    if not re.search(r"^  deploy:\s*$", jobs_block, re.M):
        errors.append("workflow: missing deploy job")
    if not re.search(r"^\s+runs-on:\s*ubuntu-latest\s*$", jobs_block, re.M):
        errors.append("workflow: deploy job should run on ubuntu-latest")
    if not re.search(r"^\s+environment:\s*\n\s+name:\s*github-pages\s*$", jobs_block, re.M):
        errors.append("workflow: missing environment: name: github-pages")
    required_uses = [
        "actions/checkout@v4",
        "actions/configure-pages@v5",
        "actions/upload-pages-artifact@v3",
        "actions/deploy-pages@v4",
    ]
    used_actions = re.findall(r"^\s*(?:-\s*)?uses:\s*(\S+)\s*$", jobs_block, re.M)
    if used_actions != required_uses:
        errors.append(
            f"workflow: expected actions {required_uses} in order, found {used_actions}"
        )
    upload_match = re.search(
        r"uses:\s*actions/upload-pages-artifact@v3\s*\n((?:[ \t]+.*\n?)*)", jobs_block
    )
    upload_window = upload_match.group(1) if upload_match else ""
    # Stop the window at the next step.
    upload_window = upload_window.split("- name:")[0]
    if not re.search(r"^\s+with:\s*$", upload_window, re.M) or not re.search(
        r"^\s+path:\s*['\"]?\./?['\"]?\s*$", upload_window, re.M
    ):
        errors.append("workflow: upload-pages-artifact step must set with.path: '.'")
    if not re.search(
        r"id:\s*deployment\s*\n\s+uses:\s*actions/deploy-pages@v4", jobs_block
    ):
        errors.append("workflow: deploy-pages step should have id: deployment")
    if "scripts/check_site.py" not in jobs_block:
        errors.append("workflow: validation step (scripts/check_site.py) is missing")
    if re.search(r"\$\{\{\s*secrets\.", text):
        errors.append("workflow: should not reference repository secrets")
    # Optional full YAML syntax validation.
    if yaml is not None:
        try:
            data = yaml.safe_load(text)
            if not isinstance(data, dict):
                errors.append("workflow: YAML root must be a mapping")
            else:
                triggers = data.get("on", data.get(True))
                if not isinstance(triggers, dict):
                    errors.append("workflow: YAML triggers must be a mapping")
                else:
                    push = triggers.get("push")
                    if not isinstance(push, dict) or push.get("branches") != ["main"]:
                        errors.append("workflow: YAML push.branches must be ['main']")
                    if "workflow_dispatch" not in triggers:
                        errors.append("workflow: YAML missing workflow_dispatch")
                perms = data.get("permissions")
                expected_perms = {"contents": "read", "pages": "write", "id-token": "write"}
                if perms != expected_perms:
                    errors.append(f"workflow: YAML permissions mismatch: {perms!r}")
                conc = data.get("concurrency")
                if conc != {"group": "pages", "cancel-in-progress": False}:
                    errors.append(f"workflow: YAML concurrency mismatch: {conc!r}")
                jobs = data.get("jobs")
                if not isinstance(jobs, dict) or "deploy" not in jobs:
                    errors.append("workflow: YAML missing jobs.deploy")
                else:
                    deploy = jobs["deploy"]
                    env = deploy.get("environment")
                    if not isinstance(env, dict) or env.get("name") != "github-pages":
                        errors.append("workflow: YAML jobs.deploy.environment.name must be github-pages")
                    if deploy.get("runs-on") != "ubuntu-latest":
                        errors.append("workflow: YAML jobs.deploy.runs-on must be ubuntu-latest")
                    steps = deploy.get("steps", [])
                    uses = [step.get("uses") for step in steps if isinstance(step, dict) and step.get("uses")]
                    if uses != required_uses:
                        errors.append(f"workflow: YAML uses mismatch: {uses!r}")
                    for step in steps:
                        if isinstance(step, dict) and str(step.get("uses", "")).endswith("upload-pages-artifact@v3"):
                            if step.get("with", {}).get("path") != ".":
                                errors.append("workflow: YAML upload step with.path must be '.'")
                        if isinstance(step, dict) and str(step.get("uses", "")).endswith("deploy-pages@v4"):
                            if step.get("id") != "deployment":
                                errors.append("workflow: YAML deploy step id must be deployment")
        except Exception as exc:
            errors.append(f"workflow: YAML syntax error: {exc}")
    return errors

def check_seo(docs: dict[str, Document]) -> list[str]:
    errors: list[str] = []
    # robots.txt
    robots_path = ROOT / "robots.txt"
    if not robots_path.is_file():
        errors.append("missing robots.txt")
    else:
        robots = robots_path.read_text(encoding="utf-8")
        if "User-agent: *" not in robots or "Allow: /" not in robots:
            errors.append("robots.txt: must include 'User-agent: *' and 'Allow: /'")
        if f"Sitemap: {SITE_ORIGIN}/sitemap.xml" not in robots:
            errors.append(f"robots.txt: must declare Sitemap: {SITE_ORIGIN}/sitemap.xml")

    # sitemap.xml
    sitemap_path = ROOT / "sitemap.xml"
    if not sitemap_path.is_file():
        errors.append("missing sitemap.xml")
    else:
        try:
            root_el = ET.fromstring(sitemap_path.read_text(encoding="utf-8"))
        except ET.ParseError as exc:
            errors.append(f"sitemap.xml: invalid XML: {exc}")
        else:
            ns_sm = "http://www.sitemaps.org/schemas/sitemap/0.9"
            ns_xhtml = "http://www.w3.org/1999/xhtml"
            seen_locs: list[str] = []
            for url_el in root_el.findall(f"{{{ns_sm}}}url"):
                loc_el = url_el.find(f"{{{ns_sm}}}loc")
                lastmod_el = url_el.find(f"{{{ns_sm}}}lastmod")
                loc = (loc_el.text or "").strip() if loc_el is not None else ""
                seen_locs.append(loc)
                if lastmod_el is None or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", (lastmod_el.text or "").strip()):
                    errors.append(f"sitemap.xml: invalid or missing <lastmod> for {loc or '(empty loc)'}")
                rel = resolve_site_url(loc)
                if rel is None:
                    errors.append(f"sitemap.xml: loc must be a canonical {SITE_ORIGIN} URL: {loc}")
                    continue
                pair = next((p for p in PAIR_PAGES.values() if rel in p.values()), None)
                if pair is not None:
                    links = {
                        link.attrib.get("hreflang", ""): link.attrib.get("href", "")
                        for link in url_el.findall(f"{{{ns_xhtml}}}link")
                        if link.attrib.get("rel") == "alternate"
                    }
                    expected_links = {
                        "zh-Hans": CANONICAL_URLS[pair["zh"]],
                        "en": CANONICAL_URLS[pair["en"]],
                        "x-default": CANONICAL_URLS[pair["zh"]],
                    }
                    if links != expected_links:
                        errors.append(f"sitemap.xml: hreflang alternates mismatch for {loc}")
            expected_locs = set(CANONICAL_URLS.values())
            if set(seen_locs) != expected_locs or len(seen_locs) != len(expected_locs):
                errors.append(
                    f"sitemap.xml: expected exact canonical URLs {sorted(expected_locs)}, found {sorted(seen_locs)}"
                )

    # Indexable page meta + JSON-LD checks
    for rel, canonical in CANONICAL_URLS.items():
        doc = docs.get(rel)
        if doc is None:
            continue
        metas = {
            el["attrs"].get("name", ""): el["attrs"].get("content", "")
            for el in doc.elements("meta")
            if "name" in el["attrs"]
        }
        robots_meta = metas.get("robots", "")
        if "index" not in robots_meta or "follow" not in robots_meta or "noindex" in robots_meta:
            errors.append(f"{rel}: missing index, follow robots meta")
        if not metas.get("keywords", "").strip():
            errors.append(f"{rel}: missing non-empty keywords meta")
        if not metas.get("author", "").strip():
            errors.append(f"{rel}: missing non-empty author meta")
        if not doc.parser.json_ld_blocks:
            errors.append(f"{rel}: missing declarative JSON-LD structured data")
            continue
        graph_types: set[str] = set()
        faq_questions: list[str] = []
        for line, raw_json in doc.parser.json_ld_blocks:
            try:
                payload = json.loads(raw_json)
            except ValueError as exc:
                errors.append(f"{rel}:{line}: invalid JSON-LD: {exc}")
                continue
            if not isinstance(payload, dict) or payload.get("@context") != "https://schema.org":
                errors.append(f"{rel}:{line}: JSON-LD must declare @context https://schema.org")
                continue
            items = payload.get("@graph") if isinstance(payload.get("@graph"), list) else [payload]
            for item in items:
                if not isinstance(item, dict):
                    continue
                item_type = item.get("@type")
                if isinstance(item_type, str):
                    graph_types.add(item_type)
                if item_type == "FAQPage":
                    for qa in item.get("mainEntity", []):
                        if isinstance(qa, dict) and qa.get("@type") == "Question":
                            name = str(qa.get("name", "")).strip()
                            ans = qa.get("acceptedAnswer", {})
                            ans_text = str(ans.get("text", "")).strip() if isinstance(ans, dict) else ""
                            if not name or not ans_text:
                                errors.append(f"{rel}:{line}: FAQPage Question missing name or answer text")
                            else:
                                faq_questions.append(name)
        if rel in ("index.html", "en/index.html"):
            for req_type in ("Organization", "WebSite", "SoftwareApplication"):
                if req_type not in graph_types:
                    errors.append(f"{rel}: JSON-LD missing {req_type}")
        elif rel in ("support.html", "en/support.html"):
            for req_type in ("BreadcrumbList", "FAQPage"):
                if req_type not in graph_types:
                    errors.append(f"{rel}: JSON-LD missing {req_type}")
            visible_h3s = {text for level, text in doc.parser.headings if level == "h3"}
            if not faq_questions:
                errors.append(f"{rel}: FAQPage JSON-LD has no questions")
            for question in faq_questions:
                if question not in visible_h3s:
                    errors.append(f"{rel}: FAQPage question not found in visible <h3> headings: {question}")
        elif rel in ("privacy.html", "en/privacy.html"):
            for req_type in ("BreadcrumbList", "WebPage"):
                if req_type not in graph_types:
                    errors.append(f"{rel}: JSON-LD missing {req_type}")
    for rel, doc in docs.items():
        has_loader = any(
            el["tag"] == "script" and el["attrs"].get("src") == GA4_SCRIPT_URL
            for el in doc.elements("script")
        )
        has_init = any(
            el["tag"] == "script" and el["attrs"] == {"data-role": "ga4"}
            for el in doc.elements("script")
        )
        if not has_loader or not has_init or GA4_MEASUREMENT_ID not in doc.raw:
            errors.append(f"{rel}: missing Google Analytics ({GA4_MEASUREMENT_ID}) snippet")
    return errors


def check_placeholders_and_policy_claims() -> list[str]:
    errors: list[str] = []
    scanned_suffixes = {".html", ".css", ".md", ".yml", ".yaml", ".js", ".mjs", ".json", ".xml", ".txt"}
    scans: list[tuple[str, str]] = []
    for path, rel in iter_site_files():
        if rel == "scripts/check_site.py":
            continue
        if path.suffix.lower() in scanned_suffixes:
            scans.append((rel, path.read_text(encoding="utf-8")))
    patterns = [
        (r"example\.invalid", "example.invalid placeholder URL"),
        (r"example\.(?:com|org|net)\b", "example domain"),
        (r"id0000000000", "placeholder App Store ID"),
        (r"your[-_]domain", "domain placeholder"),
        (r"\bTODO\b", "TODO marker"),
        (r"\bTBD\b", "TBD marker"),
        (r"\bFIXME\b", "FIXME marker"),
        (r"lorem\s+ipsum", "lorem ipsum filler"),
        (r"\bplaceholder\b", "placeholder wording"),
        (r"github\.com/.+?/issues|GitHub Issues", "obsolete contact channel"),
        (r"\btel:", "tel link (no phone contact is allowed)"),
        (r"apps\.apple\.com|itunes\.apple\.com", "App Store URL"),
        (r"RedQuote-iOS", "private repository reference"),
        (r"/Users/", "local absolute path"),
        (r"(?<!cn\.)rickytan(?!\.redquote)", "local username"),
        (r"\.env\b", "environment file reference"),
        (r"\bdebug\b", "debug-build reference"),
        (r"\bTestFlight\b", "TestFlight reference"),
        (r"\.\./RedQuote", "reference to a private repository"),
    ]
    for rel, content in scans:
        for pattern, label in patterns:
            match = re.search(pattern, content, re.IGNORECASE)
            if match:
                line = content.count("\n", 0, match.start()) + 1
                errors.append(f"{rel}:{line}: {label}: '{match.group(0)}'")
        for match in re.finditer(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", content):
            if match.group(0) == "vibesoft.dev@gmail.com":
                continue
            errors.append(f"{rel}: possible email address found: '{match.group(0)}'")
    availability_patterns = [
        r"apps\.apple\.com",
        r"itunes\.apple\.com",
        r"Download on the App Store",
        r"立即下载",
        r"立即上架",
        r"即将上架",
        r"现已上架",
        r"已经上架",
        r"available now on the app store",
        r"out now on the app store",
        r"coming soon to the app store",
    ]
    for rel, content in scans:
        if not rel.endswith(".html"):
            continue
        for pattern in availability_patterns:
            if re.search(pattern, content, re.IGNORECASE):
                errors.append(f"{rel}: forbidden App Store availability/download claim: {pattern}")
    # Both home pages must state the pending status.
    for rel, token, lang in (
        ("index.html", "敬请期待", "zh"),
        ("en/index.html", "Coming soon", "en"),
    ):
        path = ROOT / rel
        if not path.is_file():
            continue
        content = path.read_text(encoding="utf-8")
        needle = token if lang == "zh" else token.lower()
        haystack = content if lang == "zh" else content.lower()
        if needle not in haystack:
            errors.append(f"{rel}: missing pending-release statement")
    return errors

def check_contrast() -> tuple[list[str], int, int, str]:
    errors: list[str] = []
    css_path = ROOT / "styles.css"
    if not css_path.is_file():
        return ["missing styles.css"], 0, 0, ""
    css = css_path.read_text(encoding="utf-8")

    def hex_vars(block: str) -> dict[str, str]:
        return {
            name: value.upper()
            for name, value in re.findall(r"--([a-z0-9-]+)\s*:\s*(#[0-9a-fA-F]{6})\s*;", block)
        }

    light_match = re.search(r":root\s*\{(.*?)\}", css, re.S)
    dark_match = re.search(
        r"@media\s*\(prefers-color-scheme:\s*dark\)\s*\{\s*:root\s*\{(.*?)\}", css, re.S
    )
    if not light_match:
        return ["styles.css: missing light :root token block"], 0, 0, ""
    if not dark_match:
        return ["styles.css: missing dark prefers-color-scheme :root block"], 0, 0, ""
    light_vars = hex_vars(light_match.group(1))
    dark_vars = dict(light_vars)
    dark_vars.update(hex_vars(dark_match.group(1)))

    def luminance(color: str) -> float:
        color = color.lstrip("#")
        red, green, blue = (int(color[i : i + 2], 16) / 255.0 for i in (0, 2, 4))

        def linear(channel: float) -> float:
            return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4

        return 0.2126 * linear(red) + 0.7152 * linear(green) + 0.0722 * linear(blue)

    def ratio(fg: str, bg: str) -> float:
        high, low = sorted((luminance(fg), luminance(bg)), reverse=True)
        return (high + 0.05) / (low + 0.05)

    aa_pairs = [
        ("ink", "bg"),
        ("ink", "bg-alt"),
        ("ink", "surface"),
        ("muted", "bg"),
        ("muted", "bg-alt"),
        ("muted", "surface"),
        ("link", "bg"),
        ("link", "bg-alt"),
        ("link", "surface"),
        ("gold-text", "bg"),
        ("gold-text", "bg-alt"),
        ("gold-text", "surface"),
        ("button-ink", "red"),
        ("button-ink", "red-strong"),
        ("band-ink", "band-start"),
        ("band-ink", "band-end"),
        ("band-muted", "band-start"),
        ("band-muted", "band-end"),
        ("band-gold", "band-start"),
        ("band-gold", "band-end"),
        ("band-button-ink", "band-button-bg"),
        ("band-button-hover-ink", "band-button-hover-bg"),
        ("footer-ink", "footer-bg"),
        ("footer-muted", "footer-bg"),
        ("footer-gold", "footer-bg"),
    ]
    non_text_pairs = [
        ("focus", "bg"),
        ("focus", "surface"),
        ("focus-footer", "footer-bg"),
        ("focus-on-red", "band-start"),
        ("focus-on-red", "band-end"),
    ]
    minimum = 99.0
    checked = 0
    for theme, variables in (("light", light_vars), ("dark", dark_vars)):
        for fg_name, bg_name in aa_pairs:
            checked += 1
            if fg_name not in variables or bg_name not in variables:
                errors.append(f"contrast ({theme}): missing token for {fg_name}/{bg_name}")
                continue
            value = ratio(variables[fg_name], variables[bg_name])
            minimum = min(minimum, value)
            if value < 4.5:
                errors.append(
                    f"contrast ({theme}): --{fg_name} {variables[fg_name]} on --{bg_name} {variables[bg_name]} is {value:.2f}:1 (< 4.5:1)"
                )
        for fg_name, bg_name in non_text_pairs:
            checked += 1
            if fg_name not in variables or bg_name not in variables:
                errors.append(f"contrast ({theme}): missing token for {fg_name}/{bg_name}")
                continue
            value = ratio(variables[fg_name], variables[bg_name])
            if value < 3.0:
                errors.append(
                    f"contrast ({theme}): focus token --{fg_name} on --{bg_name} is {value:.2f}:1 (< 3:1)"
                )
    return errors, len(aa_pairs) * 2, len(non_text_pairs) * 2, f"min text contrast {minimum:.2f}:1"

def main() -> int:
    print("红宝书 / RedQuote — offline website checks")
    print(f"Site root: {ROOT}")
    failures = 0

    def report(name: str, errors: list[str], detail: str = "") -> None:
        nonlocal failures
        if errors:
            failures += len(errors)
            print(f"[FAIL] {name} ({len(errors)} issue(s))")
            for error in errors[:30]:
                print(f"       - {error}")
            if len(errors) > 30:
                print(f"       ... and {len(errors) - 30} more")
        else:
            suffix = f" — {detail}" if detail else ""
            print(f"[PASS] {name}{suffix}")

    required_errors = check_required_files()
    report("Required files and asset policy", required_errors, f"{len(REQUIRED_FILES)} required files present")
    if any(error.startswith("missing required file") for error in required_errors):
        print(f"\nFAILED: {failures} issue(s); fix missing files and re-run.")
        return 1

    docs: dict[str, Document] = {}
    for path, rel in iter_site_files():
        if path.suffix.lower() == ".html":
            docs[rel] = Document(path, rel, path.read_text(encoding="utf-8"))

    structure_errors = check_html_structure(docs)
    report(
        "HTML structure, landmarks, accessibility hooks, and inline emblems",
        structure_errors,
        f"{len(docs)} HTML documents; one h1, skip link, landmarks, no scripts, decorative SVGs",
    )

    link_errors, local_count, external_count = check_links_and_assets(docs)
    report(
        "Local links, fragments, and external resource policy",
        link_errors,
        f"{local_count} local references and {external_count} allowlisted external links checked",
    )

    bilingual_errors = check_bilingual(docs)
    report(
        "Bilingual pairs, lang attributes, hreflang alternates, and language switches",
        bilingual_errors,
        "3 pairs + bilingual 404 checked",
    )

    seo_errors = check_seo(docs)
    report(
        "SEO metadata, robots.txt, sitemap.xml, and declarative JSON-LD",
        seo_errors,
        f"{len(CANONICAL_URLS)} canonical pages + robots.txt + bilingual sitemap.xml verified",
    )

    home_errors = check_home_facts(docs)
    report(
        "Home product facts and pending-release status (zh + en)",
        home_errors,
        "both platforms and contact links verified",
    )

    privacy_errors = check_privacy(docs)
    report(
        "Privacy policy version 2.1 / 2026-12-19 and required disclosures (zh + en)",
        privacy_errors,
        f"{len(PRIVACY_CHECKS)} disclosure groups + 12 sections in each language",
    )

    support_errors = check_support(docs)
    report(
        "Support FAQ coverage (zh + en)",
        support_errors,
        f"{len(SUPPORT_IDS)} topics in each language",
    )

    workflow_errors = check_workflow()
    yaml_note = "textual + YAML parse" if yaml is not None else "textual checks (PyYAML not installed)"
    report(
        "GitHub Pages workflow",
        workflow_errors,
        f"triggers, permissions, concurrency, environment, actions, artifact path ({yaml_note})",
    )

    placeholder_errors = check_placeholders_and_policy_claims()
    report(
        "Placeholder, contact, private-reference, and availability-claim scan",
        placeholder_errors,
        "no fabricated contacts, placeholder tokens, App Store URLs, or private references",
    )

    contrast_errors, text_pairs, focus_pairs, contrast_detail = check_contrast()
    report(
        "WCAG AA color contrast (light + dark)",
        contrast_errors,
        f"{text_pairs} text pairs at ≥ 4.5:1, {focus_pairs} focus pairs at ≥ 3:1; {contrast_detail}",
    )

    if failures:
        print(f"\nFAILED: {failures} issue(s) found.")
        return 1
    print("\nAll checks passed.")
    print("Files verified:")
    for path, rel in iter_site_files():
        print(f"  - {rel} ({path.stat().st_size} bytes)")
    return 0

if __name__ == "__main__":
    sys.exit(main())
