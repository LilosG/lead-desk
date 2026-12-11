"""Pulls a prospect's logo, brand colour, dark-theme signal, real photos, heritage year and headings."""
from __future__ import annotations

import hashlib
import re
import xml.etree.ElementTree as ET
from io import BytesIO
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from PIL import Image, UnidentifiedImageError

from app.services.demo_design import hls, is_brand_usable, normalize_hex

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
PAGE_LIMIT = 2_000_000
LOGO_LIMIT = 1_500_000
PHOTO_LIMIT = 3_500_000
SVG_LIMIT = 350_000
TIMEOUT = 8
LOGO_MAX_HEIGHT = 160
LOGO_MIN_WIDTH = 60

Fetcher = Callable[[str, int], bytes | None]


def _fetch(url: str, limit: int) -> bytes | None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    try:
        with requests.get(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
            timeout=TIMEOUT,
            stream=True,
            allow_redirects=True,
        ) as response:
            if not response.ok:
                return None
            body = bytearray()
            for chunk in response.iter_content(65536):
                body.extend(chunk)
                if len(body) > limit:
                    return None
            return bytes(body)
    except requests.RequestException:
        return None


_BADGE_WORDS = (
    "bbb", "angi", "homeadvisor", "yelp", "google", "facebook", "instagram", "tiktok",
    "youtube", "linkedin", "twitter", "houzz", "thumbtack", "nextdoor", "porch",
    "badge", "award", "partner", "certified", "visa", "mastercard", "amex", "discover",
    "opentable", "resy", "doordash", "ubereats", "grubhub", "toast", "godaddy", "wix",
    "squarespace", "wordpress", "avatar", "icon", "spinner", "pixel", "map",
)
_BRAND_HINTS = ("logo", "brand", "navbar-brand", "site-title", "custom-logo", "header-logo")
_CSS_BRAND_VAR = re.compile(
    r"--(?:[a-z0-9-]+-)?(?:primary|brand|accent|main|theme)(?:-(?:color|500|600))?\s*:\s*(#[0-9a-fA-F]{3,6})\b",
    re.I,
)
_INLINE_BG_COLOR = re.compile(r"background(?:-color)?\s*:\s*(#[0-9a-fA-F]{3,6}|rgb\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*\))", re.I)
_HEX_ANY = re.compile(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
_RGB_ANY = re.compile(r"rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)", re.I)
_SINCE_RE = re.compile(r"\b(?:since|est\.?|established(?:\s+in)?|serving[^.]{0,35}since)\s+(19[2-9]\d|20[0-1]\d)\b", re.I)
_GENERIC_HEADINGS = {
    "about", "about us", "contact", "contact us", "photo gallery", "gallery", "our work",
    "services", "our services", "testimonials", "reviews", "welcome", "home", "hours",
    "get in touch", "faq", "faqs", "locations", "areas served", "menu", "subscribe",
}


def _rgb_str_to_hex(text: str) -> str | None:
    m = _RGB_ANY.search(text)
    if not m:
        return normalize_hex(text)
    r, g, b = (max(0, min(255, int(v))) for v in m.groups())
    return f"#{r:02x}{g:02x}{b:02x}"


def _name_tokens(name: str | None) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", (name or "").lower()) if len(t) >= 4]


def _is_home_link(tag: Any, base_url: str) -> bool:
    anchor = tag.find_parent("a")
    if not anchor:
        return False
    href = (anchor.get("href") or "").strip()
    if href in {"/", "#", "./", "index.html", "index.php"}:
        return True
    if base_url and href.rstrip("/") == base_url.rstrip("/"):
        return True
    return False


def _logo_candidates(soup: BeautifulSoup, base_url: str, business_name: str | None = None) -> list[str]:
    tokens = _name_tokens(business_name)
    scored: list[tuple[int, str]] = []
    for img in soup.find_all("img"):
        src = img.get("src") or img.get("data-src") or img.get("data-lazy-src") or ""
        srcset = img.get("srcset") or ""
        if not src and srcset:
            src = srcset.split(",")[0].strip().split(" ")[0]
        if not src or src.startswith("data:"):
            continue
        parent = img.parent
        grand = parent.parent if parent else None
        attrs = " ".join(
            str(v) for v in (
                src, img.get("alt"), img.get("id"), " ".join(img.get("class") or []),
                parent.get("id") if parent else "",
                " ".join(parent.get("class") or []) if parent else "",
                grand.get("id") if grand else "",
                " ".join(grand.get("class") or []) if grand else "",
            ) if v
        ).lower()
        if any(word in attrs for word in _BADGE_WORDS):
            continue
        in_header = img.find_parent(["header", "nav"]) is not None
        in_footer = img.find_parent("footer") is not None
        if in_footer and not in_header:
            continue
        has_hint = any(hint in attrs for hint in _BRAND_HINTS)
        has_name = any(token in attrs for token in tokens)
        home_linked = in_header and _is_home_link(img, base_url)
        if not (has_hint or (in_header and (has_name or home_linked))):
            continue
        if not in_header and not (has_hint and has_name):
            continue
        rank = (
            (0 if in_header else 4)
            + (0 if "logo" in attrs else 1)
            + (0 if "logo" in src.lower() else 1)
        )
        scored.append((rank, urljoin(base_url, src)))
    seen: list[str] = []
    for _, url in sorted(scored, key=lambda item: item[0]):
        if url not in seen:
            seen.append(url)
    return seen[:4]


def _inline_svg_candidates(soup: BeautifulSoup, base_url: str, business_name: str | None = None) -> list[bytes]:
    tokens = _name_tokens(business_name)
    found: list[bytes] = []
    for container in soup.find_all(["header", "nav"]):
        for svg in container.find_all("svg"):
            parent = svg.parent
            attrs = " ".join(
                str(v) for v in (
                    svg.get("id"), " ".join(svg.get("class") or []),
                    svg.get("aria-label"),
                    parent.get("id") if parent else "",
                    " ".join(parent.get("class") or []) if parent else "",
                    parent.get("aria-label") if parent else "",
                ) if v
            ).lower()
            if any(word in attrs for word in _BADGE_WORDS):
                continue
            has_hint = any(hint in attrs for hint in _BRAND_HINTS)
            has_name = any(token in attrs for token in tokens)
            if has_hint or has_name or _is_home_link(svg, base_url):
                raw = str(svg).encode("utf-8")
                if 80 <= len(raw) <= SVG_LIMIT:
                    found.append(raw)
    return found[:2]


_FORBIDDEN_SVG_TAGS = {"script", "foreignobject", "iframe", "object", "embed", "image", "use"}


def _sanitize_svg(data: bytes) -> tuple[bytes, str | None, bool] | None:
    if len(data) > SVG_LIMIT:
        return None
    try:
        text = data.decode("utf-8", errors="ignore").strip()
    except Exception:
        return None
    start = text.find("<svg")
    if start == -1:
        return None
    text = text[start:]
    try:
        ET.register_namespace("", "http://www.w3.org/2000/svg")
        root = ET.fromstring(text)
    except ET.ParseError:
        return None
    if root.tag.split("}")[-1].lower() != "svg":
        return None

    vb = (root.attrib.get("viewBox") or "").replace(",", " ").split()
    if len(vb) == 4:
        try:
            vw, vh = float(vb[2]), float(vb[3])
            if (vw <= 32 and vh <= 32) or vh <= 0 or vw / vh > 14:
                return None
        except ValueError:
            pass

    def clean_node(node: ET.Element) -> None:
        for child in list(node):
            tag_name = child.tag.split("}")[-1].lower()
            if tag_name in _FORBIDDEN_SVG_TAGS:
                node.remove(child)
                continue
            clean_node(child)
        for attr in list(node.attrib):
            attr_low = attr.split("}")[-1].lower()
            val = str(node.attrib[attr]).strip().lower()
            if attr_low.startswith("on") or "javascript:" in val or "data:text/html" in val:
                del node.attrib[attr]
            elif attr_low in {"href", "xlink:href"} and (val.startswith("http") or val.startswith("//")):
                del node.attrib[attr]

    clean_node(root)
    if len(list(root.iter())) <= 1:
        return None

    serialized = ET.tostring(root, encoding="utf-8", xml_declaration=False)
    hex_matches = [normalize_hex(m) for m in _HEX_ANY.findall(serialized.decode("utf-8", errors="ignore"))]
    colors = [c for c in hex_matches if c]
    brand_color = next((c for c in colors if is_brand_usable(c)), None)
    light_votes = [hls(c)[1] > 0.80 for c in colors]
    mostly_light = bool(light_votes) and (sum(light_votes) / len(light_votes) >= 0.65)
    return serialized, brand_color, mostly_light


def _theme_color(soup: BeautifulSoup) -> str | None:
    for meta_name in ("theme-color", "msapplication-TileColor"):
        tag = soup.find("meta", attrs={"name": re.compile(f"^{meta_name}$", re.I)})
        color = normalize_hex((tag.get("content") if tag else "") or "")
        if is_brand_usable(color):
            return color
    for style_tag in soup.find_all("style")[:8]:
        css_text = style_tag.string or style_tag.get_text() or ""
        for match in _CSS_BRAND_VAR.finditer(css_text[:60_000]):
            color = normalize_hex(match.group(1))
            if is_brand_usable(color):
                return color
    # Inspect inline button/CTA backgrounds (GoDaddy / Wix / Squarespace builders)
    for btn in soup.find_all(["button", "a"], limit=40):
        style_attr = btn.get("style") or ""
        m = _INLINE_BG_COLOR.search(style_attr)
        if m:
            color = _rgb_str_to_hex(m.group(1))
            if is_brand_usable(color):
                return color
    # Fallback: most frequent saturated accent hex in inline <style> blocks
    counts: dict[str, int] = {}
    for style_tag in soup.find_all("style")[:6]:
        css_text = (style_tag.string or style_tag.get_text() or "")[:50_000]
        for raw in _HEX_ANY.findall(css_text):
            c = normalize_hex(raw)
            if c and is_brand_usable(c):
                counts[c] = counts.get(c, 0) + 1
    if counts:
        return max(counts, key=counts.get)
    return None


def _detect_dark_theme(soup: BeautifulSoup, raw_html: str) -> bool:
    for tag_name in ("body", "main"):
        el = soup.find(tag_name)
        if not el:
            continue
        cls = " ".join(el.get("class") or []).lower()
        if any(k in cls for k in ("theme-dark", "dark-mode", "bg-black", "bg-dark", "dark-theme")):
            return True
        m = _INLINE_BG_COLOR.search(el.get("style") or "")
        if m:
            c = _rgb_str_to_hex(m.group(1))
            if c and hls(c)[1] < 0.16:
                return True
    low = raw_html[:60_000].lower()
    if re.search(r"body\s*\{[^}]{0,140}background(?:-color)?\s*:\s*(?:#000|#0[0-9a-f]{5}|#1[0-6][0-9a-f]{4}|black|rgb\(\s*0\s*,\s*0\s*,\s*0\s*\))", low):
        return True
    return '"background-color":"#000000"' in low or "background-color: rgb(0, 0, 0)" in low


def _extract_site_facts(soup: BeautifulSoup, business_name: str | None) -> dict[str, Any]:
    text = " ".join(soup.get_text(" ", strip=True).split())
    m = _SINCE_RE.search(text[:12_000])
    established_year = int(m.group(1)) if m else None

    name_low = (business_name or "").strip().lower()
    services: list[str] = []
    blurbs: dict[str, str] = {}
    for heading in soup.find_all(["h2", "h3", "h4"], limit=40):
        title = " ".join(heading.get_text(" ", strip=True).split())
        t_low = title.lower().strip(" .:!|-")
        if not (4 <= len(title) <= 44) or t_low in _GENERIC_HEADINGS:
            continue
        if name_low and (t_low == name_low or name_low in t_low):
            continue
        if any(ch.isdigit() for ch in title) or "?" in title or "@" in title:
            continue
        sib = heading.find_next_sibling(["p", "div"])
        desc = " ".join((sib.get_text(" ", strip=True) if sib else "").split())
        if title not in services:
            services.append(title)
            if 28 <= len(desc) <= 220:
                blurbs[title] = desc
        if len(services) >= 6:
            break

    low_head = text[:8000].lower()
    is_commercial = "commercial" in low_head or any("commercial" in s.lower() for s in services)
    return {
        "established_year": established_year,
        "scraped_services": services,
        "scraped_blurbs": blurbs,
        "is_commercial": is_commercial,
    }


def _photo_candidates(soup: BeautifulSoup, base_url: str, logo_urls: set[str]) -> list[str]:
    urls: list[str] = []
    # Check og:image first if present
    og = soup.find("meta", attrs={"property": "og:image"})
    if og and og.get("content"):
        u = urljoin(base_url, og["content"].strip())
        if u not in logo_urls and not any(w in u.lower() for w in _BADGE_WORDS):
            urls.append(u)

    for img in soup.find_all("img", limit=60):
        src = img.get("src") or img.get("data-src") or img.get("data-lazy-src") or ""
        srcset = img.get("srcset") or ""
        if srcset:
            best = srcset.split(",")[-1].strip().split(" ")[0]
            if best:
                src = best
        if not src or src.startswith("data:"):
            continue
        full = urljoin(base_url, src)
        low = full.lower()
        if full in logo_urls or full in urls or low.split("?")[0].endswith(".svg"):
            continue
        if any(w in low for w in (*_BADGE_WORDS, "logo")):
            continue
        if img.find_parent(["nav", "footer"]) is not None:
            continue
        urls.append(full)
        if len(urls) >= 8:
            break
    return urls


def _logo_colors(image: Image.Image) -> tuple[str | None, bool]:
    rgba = image.convert("RGBA")
    rgba.thumbnail((200, 200))
    raw = rgba.tobytes()
    pixels = [tuple(raw[i:i + 4]) for i in range(0, len(raw), 4) if raw[i + 3] > 200]
    if not pixels:
        return None, False
    mean_light = sum((0.2126 * r + 0.7152 * g + 0.0722 * b) / 255 for r, g, b, _ in pixels) / len(pixels)
    buckets: dict[tuple[int, int, int], int] = {}
    for r, g, b, _ in pixels:
        color = f"#{r:02x}{g:02x}{b:02x}"
        if not is_brand_usable(color):
            continue
        key = (r // 24, g // 24, b // 24)
        buckets[key] = buckets.get(key, 0) + 1
    if not buckets or max(buckets.values()) < len(pixels) * 0.04:
        return None, mean_light > 0.78
    r, g, b = max(buckets, key=buckets.get)
    return f"#{r * 24 + 12:02x}{g * 24 + 12:02x}{b * 24 + 12:02x}", mean_light > 0.78


def _has_transparency(image: Image.Image) -> bool:
    if image.mode in {"RGBA", "LA"} or "transparency" in image.info:
        alpha = image.convert("RGBA").getchannel("A")
        return alpha.getextrema()[0] < 250
    return False


def _save_brand_asset(root: Path, base_url: str, place_id: str, raw_bytes: bytes, ext: str, prefix: str = "logo") -> str:
    key = hashlib.sha256(place_id.encode("utf-8")).hexdigest()[:16]
    media_dir = root / "_media" / key
    media_dir.mkdir(parents=True, exist_ok=True)
    name = f"{prefix}-{hashlib.sha256(raw_bytes).hexdigest()[:12]}.{ext}"
    (media_dir / name).write_bytes(raw_bytes)
    return f"{base_url.rstrip('/')}/_media/{key}/{name}"


def _extract_real_photos(
    candidates: list[str],
    *,
    root: Path,
    base_url: str,
    place_id: str,
    fetch: Fetcher,
) -> list[str]:
    saved: list[str] = []
    for url in candidates:
        data = fetch(url, PHOTO_LIMIT)
        if not data:
            continue
        try:
            with Image.open(BytesIO(data)) as img:
                img.load()
                if img.width < 520 or img.height < 300:
                    continue
                ratio = img.width / max(1, img.height)
                if ratio > 3.6 or ratio < 0.55:
                    continue
                if _has_transparency(img):
                    continue
                rgb = img.convert("RGB")
        except (UnidentifiedImageError, OSError, ValueError):
            continue
        if rgb.width > 1440:
            rgb = rgb.resize((1440, round(rgb.height * 1440 / rgb.width)), Image.LANCZOS)
        out = BytesIO()
        rgb.save(out, "JPEG", quality=84, optimize=True)
        saved.append(_save_brand_asset(root, base_url, place_id, out.getvalue(), "jpg", prefix="site"))
        if len(saved) >= 3:
            break
    return saved


def ingest_external_photos(
    photo_urls: list[str],
    *,
    place_id: str,
    root: Path,
    base_url: str,
    fetch: Fetcher = _fetch,
) -> list[str]:
    """Download, validate, resize, and self-host external (e.g. GBP) photos."""
    cleaned = [u.strip() for u in (photo_urls or []) if isinstance(u, str) and u.strip().startswith("https://")]
    if not cleaned:
        return []
    return _extract_real_photos(
        cleaned[:6],
        root=root,
        base_url=base_url,
        place_id=place_id,
        fetch=fetch,
    )


def extract_brand(
    website_url: str | None,
    *,
    place_id: str,
    business_name: str | None = None,
    root: Path,
    base_url: str,
    fetch: Fetcher = _fetch,
    prefetched_html: str | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "color": None,
        "logo_url": None,
        "logo_on_dark": False,
        "dark_theme": False,
        "established_year": None,
        "scraped_services": [],
        "scraped_blurbs": {},
        "is_commercial": False,
        "site_photos": [],
        "source": website_url,
    }
    if not website_url and not prefetched_html:
        return result
    try:
        if prefetched_html and len(prefetched_html.strip()) >= 120:
            raw_text = prefetched_html[:PAGE_LIMIT]
        else:
            if not website_url:
                return result
            html = fetch(website_url, PAGE_LIMIT)
            if not html:
                return result
            raw_text = html.decode("utf-8", errors="ignore")
        effective_url = website_url or "https://example.invalid/"
        soup = BeautifulSoup(raw_text, "html.parser")
        result["color"] = _theme_color(soup)
        result["dark_theme"] = _detect_dark_theme(soup, raw_text)
        result.update(_extract_site_facts(soup, business_name))

        logo_cands = _logo_candidates(soup, effective_url, business_name)
        for logo_url in logo_cands:
            is_svg_url = logo_url.lower().split("?")[0].endswith(".svg")
            data = fetch(logo_url, SVG_LIMIT if is_svg_url else LOGO_LIMIT)
            if not data:
                continue
            if is_svg_url or data.lstrip()[:64].lower().startswith((b"<svg", b"<?xml")):
                cleaned = _sanitize_svg(data)
                if cleaned is not None:
                    svg_bytes, color, light = cleaned
                    result["logo_url"] = _save_brand_asset(root, base_url, place_id, svg_bytes, "svg")
                    result["logo_on_dark"] = light
                    result["color"] = result["color"] or color
                    break
                continue
            try:
                with Image.open(BytesIO(data)) as image:
                    image.load()
                    if image.width < LOGO_MIN_WIDTH or image.width / max(1, image.height) > 12:
                        continue
                    color, light = _logo_colors(image)
                    transparent = _has_transparency(image)
                    logo = image.convert("RGBA")
            except (UnidentifiedImageError, OSError, ValueError):
                continue
            if logo.height > LOGO_MAX_HEIGHT:
                logo = logo.resize(
                    (round(logo.width * LOGO_MAX_HEIGHT / logo.height), LOGO_MAX_HEIGHT), Image.LANCZOS,
                )
            out = BytesIO()
            logo.save(out, "PNG", optimize=True)
            result["logo_url"] = _save_brand_asset(root, base_url, place_id, out.getvalue(), "png")
            result["logo_on_dark"] = bool(light and transparent)
            result["color"] = result["color"] or color
            break

        if not result["logo_url"]:
            for inline_svg in _inline_svg_candidates(soup, effective_url, business_name):
                cleaned = _sanitize_svg(inline_svg)
                if cleaned is not None:
                    svg_bytes, color, light = cleaned
                    result["logo_url"] = _save_brand_asset(root, base_url, place_id, svg_bytes, "svg")
                    result["logo_on_dark"] = light
                    result["color"] = result["color"] or color
                    break

        photo_cands = _photo_candidates(soup, effective_url, set(logo_cands))
        if photo_cands:
            result["site_photos"] = _extract_real_photos(
                photo_cands, root=root, base_url=base_url, place_id=place_id, fetch=fetch,
            )
    except Exception:
        return result
    return result
