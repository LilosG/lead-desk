"""v4 demo homepage: 6 genuinely distinct full-page website architectures + Local SEO/AEO/GEO schema."""
from __future__ import annotations

import json
import os
import re
from datetime import date
from html import escape
from typing import Any
from urllib.parse import quote_plus

from app.services.demo_design import STYLES, design_tokens, icon_name, icon_svg
from app.services.demo_service_copy import describe_service
from app.services.demo_site_renderer_v3 import niche_copy, star_string

V4_KEY = "premium-v4"
_STYLE_DESCRIPTIONS = (
    ("industrial", "Full dark-obsidian industrial contractor showcase with steel grid framing, capability dossier, high-contrast proof strip, and real project gallery. Built for commercial & established trades."),
    ("bold", "High-energy residential trade layout with condensed display typography, asymmetric bento service showcase, bold accent bands, and neighborhood dispatch coverage."),
    ("clean", "Executive 50/50 brand-block split with floating glass clinical cards, side-by-side practice highlights, and bright editorial white space. Built for dental, legal & clinics."),
    ("soft", "Warm alabaster & sand atelier design with Fraunces serif display typography, pill actions, arch-framed photography, and gentle horizontal client stories."),
    ("editorial", "Magazine hospitality masthead with centered Cormorant Garamond serif typography, 2-column hairline menu ledger, pull-quote spotlight, and reservation desk."),
    ("architectural", "Swiss architectural monolith with sharp 0px hairline borders, sticky-left numbered specification index, 3-column review ledger, and blueprint precision."),
)
V4_TEMPLATE_OPTIONS = [
    {
        "key": V4_KEY,
        "name": "Premium homepage (recommended — auto-matched)",
        "description": (
            "Automatically selects the best full-page architecture for the prospect (including Dark Industrial "
            "for dark-themed or commercial contractors), pulling real brand colors, photos, heritage & reviews."
        ),
    },
    *(
        {
            "key": f"{V4_KEY}-{style}",
            "name": f"Premium homepage: {STYLES[style]['label']}",
            "description": description,
        }
        for style, description in _STYLE_DESCRIPTIONS
    ),
]
V4_KEYS = {option["key"] for option in V4_TEMPLATE_OPTIONS}


def style_override(template_key: str) -> str | None:
    suffix = template_key.removeprefix(f"{V4_KEY}-")
    return suffix if suffix != template_key and suffix in STYLES else None


_DAY_SHORT = {
    "monday": "Mon", "tuesday": "Tue", "wednesday": "Wed", "thursday": "Thu",
    "friday": "Fri", "saturday": "Sat", "sunday": "Sun",
}
_DAY_ORDER = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_DAY_SCHEMA = {
    "monday": "Monday", "tuesday": "Tuesday", "wednesday": "Wednesday",
    "thursday": "Thursday", "friday": "Friday", "saturday": "Saturday", "sunday": "Sunday",
}
_SCHEMA_TYPE_MAP = {
    "electrician": "Electrician",
    "commercial_electrician": "Electrician",
    "plumber": "Plumber",
    "hvac": "HVACBusiness",
    "commercial_hvac": "HVACBusiness",
    "roofing": "RoofingContractor",
    "roofing_contractor": "RoofingContractor",
    "landscaping": "HomeAndConstructionBusiness",
    "handyman": "HomeAndConstructionBusiness",
    "restoration": "HomeAndConstructionBusiness",
    "restaurant": "Restaurant",
    "dentist": "Dentist",
    "med_spa": "HealthAndBeautyBusiness",
    "chiropractor": "MedicalClinic",
    "personal_injury_attorney": "LegalService",
    "auto_repair": "AutoRepair",
    "real_estate_agent": "RealEstateAgent",
    "real_estate_brokerage": "RealEstateAgent",
}


def _clean_hours_val(val: str) -> str:
    return re.sub(r"\s+", " ", val.replace("\u202f", " ").replace("\u2009", " ").replace("\xa0", " ")).strip()


def _parse_weekday_lines(hours: dict[str, Any] | None) -> list[tuple[str, str]]:
    if not isinstance(hours, dict):
        return []
    lines = hours.get("weekdayDescriptions")
    if not isinstance(lines, list) or len(lines) != 7:
        return []
    parsed: list[tuple[str, str]] = []
    for raw in lines:
        if ":" not in str(raw):
            return []
        day_raw, rest = str(raw).split(":", 1)
        day_key = day_raw.strip().lower()
        if day_key not in _DAY_SHORT:
            return []
        parsed.append((day_key, _clean_hours_val(rest)))
    order_map = {k: v for k, v in parsed}
    if len(order_map) != 7:
        return []
    return [(d, order_map[d]) for d in _DAY_ORDER]


def hours_rows(hours: dict[str, Any] | None) -> list[tuple[str, str]]:
    parsed = _parse_weekday_lines(hours)
    if not parsed:
        return []
    groups: list[list[Any]] = []
    for day, val in parsed:
        if groups and groups[-1][2] == val:
            groups[-1][1] = day
        else:
            groups.append([day, day, val])
    rows: list[tuple[str, str]] = []
    for start, end, val in groups:
        label = _DAY_SHORT[start] if start == end else f"{_DAY_SHORT[start]}–{_DAY_SHORT[end]}"
        rows.append((label, val))
    return rows


def hours_summary(rows: list[tuple[str, str]]) -> str | None:
    if not rows:
        return None
    if len(rows) == 1 and "24 hours" in rows[0][1].lower():
        return "Open 24/7"
    shorts = list(_DAY_SHORT.values())
    open_indices: list[int] = []
    for label, val in rows:
        if val.lower() == "closed":
            continue
        if "–" in label:
            a, b = label.split("–", 1)
            open_indices.extend(range(shorts.index(a), shorts.index(b) + 1))
        else:
            open_indices.append(shorts.index(label))
    if not open_indices:
        return None
    if len(open_indices) == 7:
        return "Open daily"
    if open_indices == list(range(open_indices[0], open_indices[-1] + 1)):
        if len(open_indices) == 1:
            return f"Open {shorts[open_indices[0]]}"
        return f"Open {shorts[open_indices[0]]}–{shorts[open_indices[-1]]}"
    return f"Open {len(open_indices)} days a week"


def _hero_hours_line(rows: list[tuple[str, str]], open_line: str | None) -> str | None:
    if not rows:
        return None
    first_label, first_val = rows[0]
    if first_val.lower() != "closed" and "24 hours" not in first_val.lower():
        return f"{first_label} {first_val}"
    return open_line


def _to_24h(t_str: str) -> str | None:
    m = re.match(r"^(\d{1,2})(?::(\d{2}))?\s*(AM|PM)$", t_str.strip(), re.I)
    if not m:
        return None
    h = int(m.group(1))
    mins = m.group(2) or "00"
    ampm = m.group(3).upper()
    if ampm == "PM" and h != 12:
        h += 12
    elif ampm == "AM" and h == 12:
        h = 0
    return f"{h:02d}:{mins}"


def _schema_opening_hours(hours: dict[str, Any] | None) -> list[dict[str, Any]]:
    parsed = _parse_weekday_lines(hours)
    specs: list[dict[str, Any]] = []
    for day, val in parsed:
        low = val.lower()
        if low == "closed":
            continue
        if "24 hours" in low:
            specs.append({"@type": "OpeningHoursSpecification", "dayOfWeek": _DAY_SCHEMA[day], "opens": "00:00", "closes": "23:59"})
            continue
        parts = re.split(r"\s*[–-]\s*", val)
        if len(parts) == 2:
            o, c = _to_24h(parts[0]), _to_24h(parts[1])
            if o and c:
                specs.append({"@type": "OpeningHoursSpecification", "dayOfWeek": _DAY_SCHEMA[day], "opens": o, "closes": c})
    return specs


def _safe(value: object) -> str:
    return escape(str(value or ""), quote=True)


def _phone_href(phone: str | None) -> str:
    if not phone:
        return "#contact"
    digits = "".join(ch for ch in phone if ch.isdigit() or ch == "+")
    return f"tel:{digits}" if digits else "#contact"


def _join(items: list[str], limit: int) -> str:
    picked = [s for s in items[:limit] if s]
    if not picked:
        return ""
    if len(picked) == 1:
        return picked[0]
    return ", ".join(picked[:-1]) + f" and {picked[-1]}"


def _article(word: str) -> str:
    return "an" if (word or "")[:1].lower() in "aeiou" else "a"


def _possessive(name: str) -> str:
    return f"{name}’" if name.endswith("s") else f"{name}’s"


def _monogram(name: str) -> str:
    words = [w for w in re.findall(r"[A-Za-z0-9]+", name) if w.lower() not in {"the", "and", "of", "llc", "inc"}]
    if not words:
        return "LG"
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][0] + words[1][0]).upper()


def _lower_phrase(text: str) -> str:
    if text[:2].isupper():
        return text
    return text[:1].lower() + text[1:]


def _excerpt(text: str, limit: int) -> str:
    clean = " ".join(text.split())
    if len(clean) <= limit:
        return clean
    cut = clean[:limit].rsplit(" ", 1)[0].rstrip(",;:")
    return f"{cut}…"


def _quote_excerpt(text: str, limit: int = 260, floor: int = 140) -> str:
    clean = " ".join(text.split())
    if len(clean) <= limit:
        return clean
    window = clean[:limit]
    best = max(window.rfind(". "), window.rfind("! "), window.rfind("? "))
    if best >= floor - 1:
        return window[: best + 1]
    if window.endswith((".", "!", "?")) and len(window) >= floor:
        return window
    return _excerpt(clean, limit - 1)


def _lead_form(*, form_id: str, title: str, button: str, services: list[str], unit: str, profile: str | None = None) -> str:
    options = "".join(f"<option>{_safe(s)}</option>" for s in services[:6])
    select_label = "Experience" if profile == "restaurant" else f"{unit.capitalize()} needed"
    return (
        f'<form class="lead-form" id="{_safe(form_id)}" action="#" method="post">'
        f'<div class="form-head"><h3>{_safe(title)}</h3>'
        f'<p class="form-sub">Concept preview form — nothing was sent until your domain is live.</p></div>'
        f'<div class="form-row">'
        f'<label>Name<input type="text" name="name" placeholder="Your name" required /></label>'
        f'<label>Phone<input type="tel" name="phone" placeholder="(555) 000-0000" required /></label>'
        f'</div>'
        f'<label>{_safe(select_label)}<select name="service">{options}<option>Other / General inquiry</option></select></label>'
        f'<label>Project details <span>(optional)</span><textarea name="notes" rows="3" placeholder="Tell us a bit about what you need..."></textarea></label>'
        f'<button type="submit" class="btn btn-accent btn-lg">{_safe(button)}</button>'
        f'<p class="form-note" hidden>Preview demo: nothing was sent. On launch, inquiries route directly to your inbox &amp; phone.</p>'
        f'</form>'
    )


def _area_line(index: int, town: str, services: list[str], audience: str, profile: str | None = None) -> str:
    svc = _lower_phrase(services[index % len(services)])
    if profile == "restaurant":
        return f"Minutes from {town} for {svc} and group tables."
    return f"Helping {audience} in {town} with {svc} and local service calls."


def _featured_review(cards: list[dict[str, str]]) -> dict[str, str]:
    def score(card: dict[str, str]) -> float:
        text = card.get("text") or ""
        length = len(text)
        letters = [c for c in text if c.isalpha()]
        caps_ratio = (sum(1 for c in letters if c.isupper()) / len(letters)) if letters else 0.0
        fit = 100.0 if 110 <= length <= 320 else (60.0 if 60 <= length <= 480 else 15.0)
        penalty = 80.0 if caps_ratio > 0.45 else 0.0
        return fit - penalty - abs(200 - min(length, 360)) * 0.1
    return max(cards, key=score)


def _schema_json(
    source: dict[str, Any],
    services: list[str],
    areas: list[str],
    address_raw: str | None,
    faqs: list[tuple[str, str]],
) -> str:
    raw_key = str(
        source.get("vertical") or source.get("primary_type") or source.get("niche_profile") or ""
    ).lower().replace(" ", "_")
    biz_type = "Restaurant" if source.get("niche_profile") == "restaurant" else _SCHEMA_TYPE_MAP.get(raw_key, "LocalBusiness")
    biz: dict[str, Any] = {
        "@type": biz_type,
        "name": source.get("name") or "Local Business",
    }
    if source.get("phone"):
        biz["telephone"] = source["phone"]
    if source.get("google_maps_uri"):
        biz["hasMap"] = source["google_maps_uri"]
    if address_raw or source.get("city"):
        addr: dict[str, Any] = {"@type": "PostalAddress"}
        if source.get("street"):
            addr["streetAddress"] = source["street"]
        if source.get("city"):
            addr["addressLocality"] = source["city"]
        if source.get("state"):
            addr["addressRegion"] = source["state"]
        biz["address"] = addr
    if areas:
        biz["areaServed"] = [{"@type": "City", "name": a} for a in areas[:8]]
    if services:
        biz["hasOfferCatalog"] = {
            "@type": "OfferCatalog",
            "name": "Services",
            "itemListElement": [{"@type": "Offer", "itemOffered": {"@type": "Service", "name": s}} for s in services[:6]],
        }
    oh = _schema_opening_hours(source.get("hours"))
    if oh:
        biz["openingHoursSpecification"] = oh
    graph: list[dict[str, Any]] = [biz]
    if faqs:
        graph.append({
            "@type": "FAQPage",
            "mainEntity": [
                {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
                for q, a in faqs
            ],
        })
    raw_json = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False, separators=(",", ":"))
    return raw_json.replace("<", "\\u003c").replace(">", "\\u003e")


def _review_cards(reviews: list[dict[str, Any]]) -> list[dict[str, str]]:
    cards: list[dict[str, str]] = []
    for r in reviews:
        text = " ".join(str(r.get("text") or "").split())
        author = str(r.get("author") or "").strip()
        if not text or not author:
            continue
        cards.append({
            "author": author,
            "initial": author[:1].upper(),
            "author_url": str(r.get("author_url") or ""),
            "photo": str(r.get("author_photo") or ""),
            "rating": str(int(r.get("rating") or 5)),
            "text": text,
            "date": str(r.get("date") or ""),
            "url": str(r.get("url") or ""),
        })
    return cards


def render_demo_site_v4(*, source: dict[str, Any], content: dict[str, Any], brand: dict[str, Any]) -> str:
    style = brand.get("style") if brand.get("style") in STYLES else "clean"
    spec = STYLES[style]
    tokens = design_tokens(brand.get("palette") or {})
    profile = source.get("niche_profile")
    is_restaurant = profile == "restaurant"
    copy = niche_copy(profile)
    unit, engagement, audience = copy["unit"], copy["engagement"], copy["audience"]
    raw_type_hint = f"{source.get('vertical') or ''} {source.get('primary_type') or ''} {source.get('primary_type_display') or ''}".lower()
    is_comm = bool(source.get("is_commercial")) or any(k in raw_type_hint for k in ("commercial", "sign", "industrial"))
    if audience == "homeowners" and is_comm:
        audience = "commercial & residential clients" if any("residential" in str(s).lower() for s in content.get("services", [])) else "business owners"

    name_raw = str(source.get("name") or "Local Business")
    name = _safe(name_raw)
    city_raw = str(source.get("city") or "your area")
    city = _safe(city_raw)
    state = _safe(source.get("state"))
    location = ", ".join(part for part in (city, state) if part)
    category_raw = str(source.get("primary_type_display") or "Local Business")
    category_lower = _safe(category_raw.lower())
    phone_raw = source.get("phone")
    phone = _safe(phone_raw)
    call_href = _safe(_phone_href(phone_raw))
    cta_label = _safe(copy["cta"])
    call_cta_label = f"Call {phone}" if phone else cta_label
    rating = source.get("rating")
    review_count = source.get("review_count")
    stars = star_string(rating)
    street = str(source.get("street") or "").strip()
    address_raw = str(source.get("address") or "").strip() if street else ""
    address = _safe(address_raw)
    hours = hours_rows(source.get("hours"))
    open_line = hours_summary(hours)
    hero_hours = _hero_hours_line(hours, open_line)
    maps_url = _safe(source.get("google_maps_uri"))
    est_year = source.get("established_year")
    est_badge = f"Since {int(est_year)}" if est_year else ""

    services = [str(s).strip() for s in content.get("services", []) if str(s).strip()] or [category_raw]
    areas = [str(a).strip() for a in content.get("service_areas", []) if str(a).strip()] or [city_raw]
    blurbs = content.get("service_blurbs") if isinstance(content.get("service_blurbs"), dict) else {}

    headline = _safe(content.get("headline") or f"{category_raw} in {city_raw}")
    subheadline = _safe(
        content.get("subheadline")
        or f"{name_raw} works with {audience} across {city_raw} and nearby communities."
    )
    hero_image = _safe(content.get("hero_image_url"))
    work_image = _safe(content.get("work_image_url"))
    secondary_image = _safe(content.get("secondary_image_url"))
    feature_image = work_image or secondary_image
    gallery_extra = secondary_image if (work_image and secondary_image and secondary_image != work_image) else ""

    has_rating = rating is not None and review_count is not None
    rating_text = f"{float(rating):.1f}" if rating is not None else ""
    reviews_text = f"{int(review_count):,}" if review_count is not None else ""

    logo_url = _safe(brand.get("logo_url"))
    if logo_url:
        chip = "logo-chip dark" if (brand.get("logo_on_dark") or style == "industrial") else "logo-chip"
        brand_mark = f'<a class="{chip}" href="#top"><img src="{logo_url}" alt="{name}" /></a>'
    else:
        mono = _safe(_monogram(name_raw))
        brand_mark = (
            f'<a class="wordmark" href="#top">'
            f'<span class="monogram" aria-hidden="true">{mono}</span>'
            f'<span class="wordmark-text">{name}</span></a>'
        )

    review_cards = _review_cards(source.get("reviews") or [])
    services_nav_label = (
        "Dining" if is_restaurant
        else "Capabilities" if style in {"architectural", "industrial"}
        else f"{unit.capitalize()}s"
    )
    nav_links = [
        ("#services", services_nav_label),
        ("#about", "Story" if is_restaurant else ("Profile" if style in {"industrial", "architectural"} else "About")),
        *([("#reviews", "Reviews")] if review_cards or has_rating else []),
        ("#areas", "Location" if is_restaurant else "Coverage"),
        ("#contact", "Visit" if is_restaurant else "Contact"),
    ]
    nav = "".join(f'<a href="{href}">{_safe(label)}</a>' for href, label in nav_links)
    nav_cta = (
        f'<a class="nav-cta" href="{call_href}">{phone}</a>'
        if phone else f'<a class="nav-cta" href="#contact">{cta_label}</a>'
    )
    top_ribbon = ""
    if style == "industrial":
        rib_left = " · ".join(p for p in [est_badge.upper(), f"{category_raw.upper()} — {(location or city_raw).upper()}"] if p)
        rib_right = open_line or (phone_raw or "Direct Dispatch")
        top_ribbon = f'<div class="ind-topbar"><div class="wrap ind-topbar-in"><span>{_safe(rib_left)}</span><span>{_safe(rib_right)}</span></div></div>'
    elif style == "bold" and (open_line or phone_raw):
        rib_left = " · ".join(p for p in [est_badge, f"Serving {_join(areas, 3)}"] if p)
        top_ribbon = f'<div class="bold-topbar"><div class="wrap ind-topbar-in"><span>{_safe(rib_left)}</span><span>{_safe(open_line or phone_raw)}</span></div></div>'

    header = (
        f'{top_ribbon}<header class="site-header"><div class="wrap nav">{brand_mark}'
        f'<nav class="nav-links">{nav}</nav>{nav_cta}</div></header>'
    )

    stats: list[tuple[str, str]] = []
    if est_year:
        stats.append((str(int(est_year)), "Established"))
    if rating_text:
        stats.append((f'{rating_text}<small>★</small>', "Google rating"))
    if reviews_text:
        stats.append((reviews_text, "Google reviews"))
    if open_line and len(stats) < 4:
        stats.append((_safe(open_line.removeprefix("Open ")), "Hours" if is_restaurant else "Schedule"))
    if len(areas) > 1 and not is_restaurant and len(stats) < 4:
        stats.append((str(len(areas[:8])), "Cities served"))
    if len(stats) < 4:
        stats.append((str(len(services[:6])), "Menus & events" if is_restaurant else f"Core {unit}s"))
    stats = stats[:4]
    stats_markup = "".join(f'<div class="stat"><strong>{value}</strong><span>{label}</span></div>' for value, label in stats)
    has_rich_stats = bool(rating_text or reviews_text or open_line or est_year or len(areas) > 1)

    hours_dot = (
        f'<span class="hours-pill"><span class="live-dot" aria-hidden="true"></span>{_safe(hero_hours)}</span>'
        if hero_hours else ""
    )
    kicker_parts = [p for p in [est_badge, f"{category_raw} in {city_raw}"] if p]
    eyebrow_simple = f'<div class="hero-kicker">{_safe(" · ".join(kicker_parts))}</div>'

    if style == "industrial":
        ind_media = (
            f'<div class="ind-hero-frame"><img src="{hero_image}" alt="{name}" loading="eager" />'
            f'{f"<img class=ind-hero-sub src={work_image} alt={name} loading=lazy />" if work_image else ""}</div>'
            if hero_image else
            f'<div class="ind-hero-frame ind-hero-blueprint"><div class="ind-bp-tag">{_safe(est_badge or category_raw)}</div>'
            f'<strong>{name}</strong><span>{_safe(" · ".join(services[:3]))}</span></div>'
        )
        hero = (
            f'{header}<section class="hero hero-industrial" id="top"><div class="wrap ind-hero-grid">'
            f'<div class="ind-hero-copy"><div class="ind-badge">{_safe(" // ".join(kicker_parts))}</div>'
            f'<h1>{headline}</h1><p class="lead">{subheadline}</p>'
            f'<div class="hero-action-row"><a class="btn btn-accent btn-lg" href="{call_href}">{call_cta_label}</a>'
            f'<a class="btn btn-ghost-dark btn-lg" href="#services">Explore capabilities →</a></div>'
            f'{f"<div class=ind-hours>{hours_dot}</div>" if hours_dot else ""}</div>'
            f'{ind_media}</div>'
            f'{f"<div class=ind-stat-strip><div class=wrap><div class=ind-stat-grid style=--n:{len(stats)}>{stats_markup}</div></div></div>" if has_rich_stats else ""}'
            f'</section>'
        )
        stats_strip = "" if has_rich_stats else '<div class="stats-spacer"></div>'
    elif style == "clean":
        right_media = (
            f'<div class="split-block-media"><img src="{hero_image}" alt="{name}, {category_lower}" loading="eager" /></div>'
            if hero_image else
            f'<div class="split-block-media split-block-fallback"><div class="fallback-icon">{icon_svg(icon_name(services[0]), size=42)}</div>'
            f'<strong>{_safe(services[0])}</strong><span>{location or city}</span></div>'
        )
        clean_pills = "".join(f'<span class="clean-pill">{icon_svg("check", size=15)}{_safe(s)}</span>' for s in services[:3])
        hero = (
            f'{header}<section class="hero hero-color-split" id="top">'
            f'<div class="split-block-copy">{eyebrow_simple}<h1>{headline}</h1>'
            f'<p class="lead">{subheadline}</p>'
            f'<div class="clean-pill-row">{clean_pills}</div>'
            f'<div class="hero-action-row"><a class="btn btn-white btn-lg" href="#contact">{cta_label}</a>{hours_dot}</div>'
            f'</div>{right_media}</section>'
        )
        stats_strip = (
            f'<div class="clean-float-stats"><div class="wrap"><div class="clean-stats-card" style="--n:{len(stats)}">{stats_markup}</div></div></div>'
            if has_rich_stats else '<div class="stats-spacer"></div>'
        )
    elif style == "bold":
        photo = f'<img class="wash-bg" src="{hero_image}" alt="{name}, {category_lower}" loading="eager" />' if hero_image else ""
        hero = (
            f'{header}<section class="hero hero-light-wash{" has-photo" if hero_image else ""}" id="top">{photo}'
            f'<div class="wrap wash-inner"><div class="wash-copy">{eyebrow_simple}<h1>{headline}</h1>'
            f'<p class="lead">{subheadline}</p>'
            f'<div class="hero-action-row"><a class="btn btn-accent btn-lg" href="{call_href}">{call_cta_label}</a>'
            f'<a class="btn btn-dark btn-lg" href="#contact">{cta_label}</a>{hours_dot}</div>'
            f'</div></div></section>'
        )
        stats_strip = (
            f'<div class="ledger-bar bold-ledger"><div class="wrap arch-ledger-grid" style="--n:{len(stats)}">{stats_markup}</div></div>'
            if has_rich_stats else '<div class="stats-spacer"></div>'
        )
    elif style == "soft":
        soft_visual = (
            f'<div class="soft-arch-photo"><img src="{hero_image}" alt="{name}, {category_lower}" loading="eager" /></div>'
            if hero_image else
            f'<div class="soft-arch-photo soft-arch-fallback"><span>{_safe(est_badge or category_raw)}</span><strong>{name}</strong><em>{location or city}</em></div>'
        )
        hero = (
            f'{header}<section class="hero hero-soft-atelier" id="top">'
            f'<div class="wrap soft-hero-grid"><div class="soft-hero-copy">{eyebrow_simple}<h1>{headline}</h1>'
            f'<p class="lead">{subheadline}</p>'
            f'<div class="hero-action-row"><a class="btn btn-ink btn-lg" href="#contact">{cta_label}</a>{hours_dot}</div></div>'
            f'{soft_visual}</div></section>'
        )
        stats_strip = '<div class="stats-spacer"></div>'
    elif style == "architectural":
        right_arch_media = (
            f'<div class="arch-split-media"><img src="{hero_image}" alt="{name}, {category_lower}" loading="eager" /></div>'
            if hero_image else
            f'<div class="arch-split-media arch-split-monolith">'
            f'<div class="arch-mono-meta"><span>01 / {_safe(services[0])}</span>{icon_svg(icon_name(services[0]), size=28)}</div>'
            f'<div class="arch-mono-title"><strong>{name}</strong><span>{location or city}</span></div></div>'
        )
        ledger = (
            f'<div class="arch-ledger"><div class="wrap arch-ledger-grid" style="--n:{len(stats)}">{stats_markup}</div></div>'
            if has_rich_stats else '<div class="stats-spacer"></div>'
        )
        hero = (
            f'{header}<section class="hero hero-arch-swiss" id="top">'
            f'<div class="arch-swiss-main">'
            f'<div class="arch-swiss-copy"><div class="kicker" style="margin-bottom:18px">{_safe(" · ".join(kicker_parts))}</div>'
            f'<h1>{headline}</h1><p class="lead">{subheadline}</p>'
            f'<div class="hero-action-row"><a class="btn btn-dark btn-lg" href="#contact">{cta_label}</a>'
            f'<a class="btn btn-outline btn-lg" href="#services">View capabilities</a></div>'
            f'{f"<div class=arch-hours>{hours_dot}</div>" if hours_dot else ""}'
            f'</div>{right_arch_media}</div>{ledger}</section>'
        )
        stats_strip = ""
    else:
        meta_items = []
        if est_badge:
            meta_items.append(f'<span>{_safe(est_badge)}</span>')
        if open_line:
            meta_items.append(f'<span>{icon_svg("clock", size=15)}{_safe(open_line)}</span>')
        if address or location:
            meta_items.append(f'<span>{icon_svg("pin", size=15)}{address or location}</span>')
        if has_rating:
            meta_items.append(f'<span class="ed-rating"><b class="stars">{stars}</b> {rating_text} ({reviews_text} Google reviews)</span>')
        ed_meta = f'<div class="ed-meta-row">{"".join(meta_items)}</div>' if meta_items else ""
        ed_banner = (
            f'<div class="ed-banner"><img src="{hero_image}" alt="{name}, {category_lower}" loading="eager" /></div>'
            if hero_image else
            f'<div class="ed-banner ed-banner-plate"><div class="ed-plate-inner">'
            f'<span class="ed-plate-kicker">{_safe(category_raw)}</span><strong>{name}</strong>'
            f'<span>{address or (location or city)}</span></div></div>'
        )
        hero = (
            f'{header}<section class="hero hero-editorial-masthead" id="top"><div class="wrap ed-hero-inner">'
            f'{eyebrow_simple}<h1>{headline}</h1><p class="lead">{subheadline}</p>'
            f'<div class="hero-action-row" style="justify-content:center"><a class="btn btn-accent btn-lg" href="#contact">{cta_label}</a></div>'
            f'{ed_meta}{ed_banner}</div></section>'
        )
        stats_strip = '<div class="stats-spacer"></div>'

    services_kicker = (
        "Menus & experiences" if is_restaurant
        else "Capabilities & scope" if style in {"architectural", "industrial"}
        else f"{_safe(unit.capitalize())}s"
    )
    cat_clean = re.sub(rf"\s+{re.escape(unit)}s?$", "", category_raw, flags=re.I).strip() or category_raw
    services_heading = (
        f"At the table at {name}" if is_restaurant
        else f"Built for {_safe(city)} projects." if style == "industrial"
        else f"{_safe(cat_clean)} {_safe(unit)}s in {city}"
    )
    services_intro = (
        f"From daily service to private gatherings, here is what {name} offers. Have a question for the team? Call ahead."
        if is_restaurant else f"Core {unit}s handled directly by {name}. Don’t see your exact scope? Call to discuss."
    )

    if style == "industrial":
        ind_cards = []
        for index, service in enumerate(services[:6]):
            blurb = blurbs.get(service) or describe_service(service, index, unit, profile)
            ind_cards.append(
                f'<article class="ind-svc-card">'
                f'<div class="ind-svc-head"><span class="ind-svc-num">// {index + 1:02d}</span>'
                f'<span class="ind-svc-icon">{icon_svg(icon_name(service), size=22)}</span></div>'
                f'<h3>{_safe(service)}</h3><p>{_safe(blurb)}</p>'
                f'<a class="ind-svc-link" href="{call_href}">Request scope <span>→</span></a></article>'
            )
        services_section = (
            f'<section class="section ind-sec-dark" id="services"><div class="wrap">'
            f'<div class="ind-sec-header"><div><div class="kicker">{services_kicker}</div><h2>{services_heading}</h2></div>'
            f'<p>{services_intro}</p></div>'
            f'<div class="ind-svc-grid">{"".join(ind_cards)}</div></div></section>'
        )
    elif style == "editorial":
        menu_rows = []
        for index, service in enumerate(services[:6]):
            blurb = blurbs.get(service) or describe_service(service, index, unit, profile)
            menu_rows.append(
                f'<article class="ed-menu-item">'
                f'<div class="ed-menu-top"><span class="ed-num">{index + 1:02d}</span><h3>{_safe(service)}</h3>'
                f'<a class="ed-link" href="{call_href}">Inquire →</a></div>'
                f'<p>{_safe(blurb)}</p></article>'
            )
        services_section = (
            f'<section class="section ed-menu-sec" id="services"><div class="wrap">'
            f'<div class="ed-sec-head"><div class="kicker">{services_kicker}</div><h2>{services_heading}</h2><p>{services_intro}</p></div>'
            f'<div class="ed-menu-grid">{"".join(menu_rows)}</div></div></section>'
        )
    elif style == "architectural":
        arch_rows = []
        for index, service in enumerate(services[:6]):
            blurb = blurbs.get(service) or describe_service(service, index, unit, profile)
            arch_rows.append(
                f'<article class="arch-row">'
                f'<span class="arch-idx">{index + 1:02d}</span>'
                f'<div class="arch-row-body"><h3>{_safe(service)}</h3><p>{_safe(blurb)}</p></div>'
                f'<a class="arch-arrow" href="{call_href}" aria-label="Ask about {_safe(service)}">→</a></article>'
            )
        services_section = (
            f'<section class="section arch-index-sec" id="services"><div class="wrap arch-index">'
            f'<div class="arch-index-left"><div class="kicker">{services_kicker}</div><h2>{services_heading}</h2>'
            f'<p class="body">{services_intro}</p>'
            f'<a class="btn btn-dark" style="margin-top:28px" href="{call_href}">{call_cta_label}</a></div>'
            f'<div class="arch-index-list">{"".join(arch_rows)}</div></div></section>'
        )
    elif style == "clean":
        clean_rows = []
        for index, service in enumerate(services[:6]):
            blurb = blurbs.get(service) or describe_service(service, index, unit, profile)
            clean_rows.append(
                f'<article class="clean-svc-card">'
                f'<div class="clean-svc-icon">{icon_svg(icon_name(service), size=24)}</div>'
                f'<div><h3>{_safe(service)}</h3><p>{_safe(blurb)}</p>'
                f'<a class="more" href="{call_href}">Schedule / inquire →</a></div></article>'
            )
        services_section = (
            f'<section class="section clean-sec" id="services"><div class="wrap">'
            f'<div class="clean-center-head"><div class="kicker">{services_kicker}</div><h2>{services_heading}</h2><p>{services_intro}</p></div>'
            f'<div class="clean-svc-grid">{"".join(clean_rows)}</div></div></section>'
        )
    elif style == "soft":
        soft_cards = []
        for index, service in enumerate(services[:6]):
            blurb = blurbs.get(service) or describe_service(service, index, unit, profile)
            soft_cards.append(
                f'<article class="soft-svc-card">'
                f'<span class="soft-num">0{index + 1}</span>'
                f'<h3>{_safe(service)}</h3><p>{_safe(blurb)}</p>'
                f'<a class="soft-link" href="{call_href}">Learn more →</a></article>'
            )
        services_section = (
            f'<section class="section soft-sec-warm" id="services"><div class="wrap">'
            f'<div class="soft-sec-head"><div class="kicker">{services_kicker}</div><h2>{services_heading}</h2><p>{services_intro}</p></div>'
            f'<div class="soft-svc-grid">{"".join(soft_cards)}</div></div></section>'
        )
    else:
        cards = []
        use_bento = len(services[:6]) >= 5
        for index, service in enumerate(services[:6]):
            blurb = blurbs.get(service) or describe_service(service, index, unit, profile)
            featured_cls = (
                " featured-service" if (use_bento and index == 0)
                else " wide-service" if (use_bento and len(services[:6]) == 6 and index == 5)
                else ""
            )
            cards.append(
                f'<article class="card service{featured_cls}">'
                f'<div class="service-top"><div class="icon">{icon_svg(icon_name(service))}</div>'
                f'<span class="service-idx">{index + 1:02d}</span></div>'
                f'<div class="service-copy"><h3>{_safe(service)}</h3><p>{_safe(blurb)}</p></div>'
                f'<a class="more" href="{call_href}">Ask about this {_safe(unit)} <span aria-hidden="true">→</span></a></article>'
            )
        cols = 3 if len(cards) >= 3 else len(cards)
        services_section = (
            f'<section class="section" id="services"><div class="wrap"><div class="head">'
            f'<div><div class="kicker">{services_kicker}</div><h2>{services_heading}</h2></div>'
            f'<p>{services_intro}</p></div>'
            f'<div class="grid services-grid{" bento-grid" if use_bento else ""}" style="--cols:{cols}">{"".join(cards)}</div></div></section>'
        )

    heritage_clause = f"Established in {int(est_year)}, " if est_year else ""
    if content.get("about"):
        about_text = content["about"]
    elif is_restaurant:
        about_text = (
            f"{heritage_clause}{name_raw} welcomes {audience} in {city_raw} for {_join([_lower_phrase(s) for s in services[:3]], 3)}. "
            f"Whether you are stopping in for an evening table, ordering ahead or planning a group dinner, "
            f"reach out directly with any questions."
        )
    else:
        about_text = (
            f"{heritage_clause}{name_raw} is {_article(category_raw)} {category_raw.lower()} serving {_join(areas, 4)}. "
            f"From {_join([_lower_phrase(s) for s in services[:3]], 3)}, "
            f"speak directly with the team to scope your {engagement}."
        )
    points = []
    if est_badge:
        points.append(f"Operating {est_badge.lower()} in {location or city_raw}")
    points.append(f"Located in {location or city_raw}" if is_restaurant else f"Serving {_join(areas, 4)}")
    if has_rating:
        points.append(f"Rated {rating_text} across {reviews_text} Google reviews")
    if open_line:
        points.append(open_line)
    points.append(f"Direct line: {phone_raw}" if phone_raw else f"{copy['cta']} online")
    point_markup = "".join(f'<li>{icon_svg("check", size=19)}<span>{_safe(p)}</span></li>' for p in points[:4])

    if feature_image and gallery_extra:
        about_visual = (
            f'<div class="about-visual about-collage">'
            f'<img class="img-main" src="{feature_image}" alt="{name}" loading="lazy" />'
            f'<img class="img-inset" src="{gallery_extra}" alt="{name} project" loading="lazy" />'
            f'</div>'
        )
    elif feature_image:
        about_visual = f'<div class="about-visual"><img src="{feature_image}" alt="{name} work" loading="lazy" /></div>'
    else:
        tiles = "".join(
            f'<div class="tile"><span>{icon_svg(icon_name(s), size=24)}</span><b>{_safe(s)}</b></div>'
            for s in services[:4]
        )
        about_visual = f'<div class="about-visual about-panel"><div class="tiles">{tiles}</div></div>'

    if style == "industrial":
        gallery_imgs = [img for img in (hero_image, work_image, secondary_image) if img]
        gal_strip = (
            f'<div class="ind-photo-strip">{"".join(f"<figure><img src={u} alt={name} loading=lazy /></figure>" for u in gallery_imgs[:3])}</div>'
            if len(gallery_imgs) >= 2 else ""
        )
        about_section = (
            f'<section class="section ind-sec-obsidian" id="about"><div class="wrap">'
            f'<div class="ind-dossier">{about_visual}'
            f'<div class="ind-dossier-copy"><div class="kicker">{_safe(est_badge or "Field profile")}</div>'
            f'<h2>Direct {category_lower} execution across {city}.</h2>'
            f'<p class="body">{_safe(about_text)}</p><ul class="checks ind-checks">{point_markup}</ul>'
            f'<a class="btn btn-accent" href="{call_href}">{call_cta_label}</a></div></div>'
            f'{gal_strip}</div></section>'
        )
    elif style == "soft":
        about_section = (
            f'<section class="section soft-about" id="about"><div class="wrap soft-about-grid">'
            f'<div><div class="kicker">{"Our story" if est_badge else "About"}</div>'
            f'<h2>Thoughtful {category_lower} care in {city}.</h2>'
            f'<p class="body">{_safe(about_text)}</p><ul class="checks">{point_markup}</ul>'
            f'<a class="btn btn-ink" href="{call_href}">{call_cta_label}</a></div>'
            f'{about_visual}</div></section>'
        )
    else:
        about_kicker = "The experience" if is_restaurant else (est_badge or "About")
        about_heading = (
            f"A neighborhood table in {city}." if is_restaurant
            else f"Trusted {category_lower} serving {city}." if style == "clean"
            else f"Local {category_lower} for {city} and nearby."
        )
        sec_bg = "section" if style == "architectural" else "section alt"
        about_section = (
            f'<section class="{sec_bg}" id="about"><div class="wrap split">{about_visual}'
            f'<div><div class="kicker">{_safe(about_kicker)}</div><h2>{about_heading}</h2>'
            f'<p class="body">{_safe(about_text)}</p><ul class="checks">{point_markup}</ul>'
            f'<a class="btn btn-accent" href="{call_href}">{call_cta_label}</a></div></div></section>'
        )

    reviews_section = ""
    if review_cards and has_rating:
        feature = _featured_review(review_cards)
        rest = [card for card in review_cards if card is not feature][:2]

        def who(card: dict[str, str]) -> str:
            avatar = f'<img src="{_safe(card["photo"])}" alt="" loading="lazy" referrerpolicy="no-referrer" />' if card["photo"] else ""
            author = (
                f'<a href="{_safe(card["author_url"])}" target="_blank" rel="noopener">{_safe(card["author"])}</a>'
                if card["author_url"] else _safe(card["author"])
            )
            posted = (
                f'<a href="{_safe(card["url"])}" target="_blank" rel="noopener">Google review</a>'
                if card["url"] else "Google review"
            )
            when = f'{_safe(card["date"])} · ' if card["date"] else ""
            return (
                f'<footer><span class="avatar">{_safe(card["initial"])}{avatar}</span>'
                f'<span><strong>{author}</strong><small>{when}{posted}</small></span></footer>'
            )

        all_link = (
            f'<a class="text-link" href="{maps_url}" target="_blank" rel="noopener">Read all {reviews_text} reviews on Google →</a>'
            if maps_url else ""
        )

        if style == "industrial":
            all_three = [feature, *rest]
            ind_quotes = "".join(
                f'<article class="ind-quote"><div class="stars">{star_string(int(c["rating"]))}</div>'
                f'<p>“{_safe(_excerpt(c["text"], 240))}”</p>{who(c)}</article>'
                for c in all_three
            )
            reviews_section = (
                f'<section class="section ind-sec-dark" id="reviews"><div class="wrap">'
                f'<div class="ind-sec-header"><div><div class="kicker">Verified reputation</div><h2>{rating_text} ★ across {reviews_text} Google reviews.</h2></div>'
                f'<div>{all_link}</div></div>'
                f'<div class="ind-quote-grid">{ind_quotes}</div></div></section>'
            )
        elif style in {"editorial", "soft"}:
            rest_notes = "".join(
                f'<article class="ed-note"><div class="stars">{star_string(int(c["rating"]))}</div>'
                f'<p>“{_safe(_excerpt(c["text"], 220))}”</p>{who(c)}</article>'
                for c in rest
            )
            reviews_section = (
                f'<section class="section ed-reviews" id="reviews"><div class="wrap">'
                f'<div class="ed-quote-hero"><div class="kicker">{"Guest impressions" if is_restaurant else "Client stories"} · {rating_text} ★ ({reviews_text})</div>'
                f'<blockquote>“{_safe(_quote_excerpt(feature["text"]))}”</blockquote>{who(feature)}</div>'
                f'{f"<div class=ed-notes-grid>{rest_notes}</div>" if rest_notes else ""}'
                f'<p class="after ed-center">{all_link}</p></div></section>'
            )
        elif style in {"architectural", "clean"}:
            all_three = [feature, *rest]
            arch_quotes = "".join(
                f'<article class="arch-quote{" clean-quote-card" if style == "clean" else ""}"><div class="stars">{star_string(int(c["rating"]))}</div>'
                f'<p>“{_safe(_excerpt(c["text"], 240))}”</p>{who(c)}</article>'
                for c in all_three
            )
            reviews_section = (
                f'<section class="section{" alt" if style == "clean" else ""}" id="reviews"><div class="wrap"><div class="head">'
                f'<div><div class="kicker">Google reviews</div><h2>What {_safe(audience)} say.</h2></div>'
                f'<div class="score"><strong>{rating_text}</strong><span><span class="stars">{stars}</span>{reviews_text} Google reviews</span></div></div>'
                f'<div class="arch-quote-grid">{arch_quotes}</div>'
                f'<p class="after">{all_link}</p></div></section>'
            )
        else:
            rest_markup = "".join(
                f'<article class="card quote"><div class="stars">{star_string(int(c["rating"]))}</div>'
                f'<p>{_safe(_excerpt(c["text"], 260))}</p>{who(c)}</article>'
                for c in rest
            )
            stack = f'<div class="quote-stack">{rest_markup}</div>' if rest else ""
            reviews_section = (
                f'<section class="section" id="reviews"><div class="wrap"><div class="head">'
                f'<div><div class="kicker">Google reviews</div><h2>What {_safe(audience)} say.</h2></div>'
                f'<div class="score"><strong>{rating_text}</strong><span><span class="stars">{stars}</span>{reviews_text} Google reviews</span></div></div>'
                f'<div class="reviews{" solo" if not rest else ""}"><article class="card quote featured">'
                f'<div class="quote-mark" aria-hidden="true">“</div>'
                f'<div class="stars">{star_string(int(feature["rating"]))}</div>'
                f'<blockquote>“{_safe(_quote_excerpt(feature["text"]))}”</blockquote>{who(feature)}</article>'
                f'{stack}</div>'
                f'<p class="after">{all_link}</p></div></section>'
            )
    elif has_rating:
        all_link = (
            f'<a class="text-link" href="{maps_url}" target="_blank" rel="noopener">Read the reviews on Google →</a>'
            if maps_url else ""
        )
        reviews_section = (
            f'<section class="section{" ind-sec-dark" if style == "industrial" else ""}" id="reviews"><div class="wrap rating-band"><div class="score big">'
            f'<strong>{rating_text}</strong><span><span class="stars">{stars}</span>{reviews_text} Google reviews</span></div>'
            f'<div><h2>Rated {rating_text} by {_safe(audience)} on Google.</h2><p class="body">{all_link}</p></div></div></section>'
        )

    if is_restaurant and style == "editorial":
        process_section = ""
    elif style == "industrial":
        steps = [
            ("Scope & site review", f"Call {phone_raw or 'our desk'} or send specs for {_lower_phrase(services[0])} and related work."),
            ("Clear project plan", f"{name_raw} outlines scheduling, site requirements and coordination."),
            ("Clean field execution", f"Work completed to spec across {city_raw} and surrounding job sites."),
        ]
        sm = "".join(
            f'<div class="ind-step"><span>0{i}</span><div><h3>{_safe(t)}</h3><p>{_safe(d)}</p></div></div>'
            for i, (t, d) in enumerate(steps, 1)
        )
        process_section = (
            f'<section class="section ind-process"><div class="wrap ind-process-grid">'
            f'<div><div class="kicker">How we work</div><h2>Straightforward project coordination.</h2></div>'
            f'<div class="ind-step-list">{sm}</div></div></section>'
        )
    elif style == "clean":
        steps = [
            ("Reach out online or by phone", f"Select the {unit} you need or call {phone_raw or 'our office'} directly."),
            ("Confirm your appointment", copy["details"]),
            ("Dedicated care & follow-through", f"{name_raw} guides you through the next step clearly."),
        ]
        sm = "".join(
            f'<div class="clean-step"><span class="clean-step-num">{i}</span><h3>{_safe(t)}</h3><p>{_safe(d)}</p></div>'
            for i, (t, d) in enumerate(steps, 1)
        )
        process_section = (
            f'<section class="section clean-process"><div class="wrap">'
            f'<div class="clean-center-head"><div class="kicker">Your visit</div><h2>What to expect when you reach out.</h2></div>'
            f'<div class="clean-steps-row">{sm}</div></div></section>'
        )
    elif style == "soft":
        steps = [
            ("Start a conversation", f"Tell {name_raw} what you are looking for."),
            ("Tailored recommendation", copy["details"]),
            ("Scheduled around you", f"Clear timing and personal attention in {city_raw}."),
        ]
        sm = "".join(
            f'<div class="soft-step"><em>0{i}</em><h3>{_safe(t)}</h3><p>{_safe(d)}</p></div>'
            for i, (t, d) in enumerate(steps, 1)
        )
        process_section = (
            f'<section class="section soft-sec-warm"><div class="wrap">'
            f'<div class="soft-sec-head"><div class="kicker">How it works</div><h2>Unhurried, personal attention from day one.</h2></div>'
            f'<div class="steps">{sm}</div></div></section>'
        )
    elif style == "architectural":
        steps = [
            ("01 / Consultation", f"Connect with {name_raw} regarding your {engagement}."),
            ("02 / Specification", copy["details"]),
            ("03 / Scheduling", f"Confirmed timeline and next steps across {city_raw}."),
        ]
        sm = "".join(f'<div class="step"><h3>{_safe(t)}</h3><p>{_safe(d)}</p></div>' for t, d in steps)
        process_section = (
            f'<section class="section arch-process"><div class="wrap"><div class="kicker">Methodology</div>'
            f'<h2>Structured from inquiry to completion.</h2><div class="steps">{sm}</div></div></section>'
        )
    else:
        steps = [
            (copy["start"], f"Start with the {unit}s above, or call to ask about anything not listed."),
            ("Share the details", copy["details"]),
            ("Get your next step", f"{name_raw} confirms timing and what happens next."),
        ]
        steps_markup = "".join(
            f'<div class="step"><span class="num">{index:02d}</span><h3>{_safe(title)}</h3><p>{_safe(text)}</p></div>'
            for index, (title, text) in enumerate(steps, start=1)
        )
        process_section = (
            f'<section class="section dark"><div class="wrap"><div class="kicker">Getting started</div>'
            f'<h2>Simple from the first call.</h2><div class="steps">{steps_markup}</div></div></section>'
        )

    chips = "".join(f'<li>{icon_svg("pin", size=16)}{_safe(a)}</li>' for a in areas[:8])
    map_markup = ""
    if address_raw:
        query = quote_plus(f"{name_raw}, {address_raw}")
        map_markup = (
            f'<div class="map"><iframe title="Map to {name}" loading="lazy" referrerpolicy="no-referrer-when-downgrade" '
            f'src="https://maps.google.com/maps?q={_safe(query)}&amp;z=13&amp;output=embed"></iframe></div>'
        )
    area_sec_cls = "section ind-sec-obsidian" if style == "industrial" else ("section" if style == "soft" else "section alt")
    if len(areas) > 1:
        area_cards = "".join(
            f'<article class="area-card"><div class="area-top">{icon_svg("pin", size=18)}'
            f'<h3>{("Guests from " + _safe(town)) if is_restaurant else (_safe(category_raw) + " in " + _safe(town))}</h3></div>'
            f'<p>{_safe(_area_line(index, town, services, audience, profile))}</p>'
            f'<a class="more" href="{call_href}">{("Directions & info" if is_restaurant else "Call about " + _safe(town))} <span aria-hidden="true">→</span></a></article>'
            for index, town in enumerate(areas[:6])
        )
        more = areas[6:8]
        more_line = f'<p class="area-more">Also covering {_safe(_join(more, 2))}.</p>' if more else ""
        area_kicker = "Location & neighborhoods" if is_restaurant else "Service territory"
        area_title = (
            f"Welcoming guests from {_safe(', '.join(areas[:3]))} and nearby." if (is_restaurant and len(areas) > 3)
            else f"Welcoming guests across {_safe(_join(areas, 3))}." if is_restaurant
            else f"Serving {_safe(', '.join(areas[:3]))} and nearby." if len(areas) > 3
            else f"Serving {_safe(_join(areas, 3))}."
        )
        area_intro = (
            f"{name} is located in {city} and welcomes {_safe(audience)} from {_safe(_join(areas, 8))}."
            if is_restaurant else
            f"{name} dispatches across {_safe(_join(areas, 8))}. Outside these towns? Call to confirm."
        )
        areas_section = (
            f'<section class="{area_sec_cls}" id="areas"><div class="wrap"><div class="head"><div>'
            f'<div class="kicker">{area_kicker}</div><h2>{area_title}</h2></div>'
            f'<p>{area_intro}</p></div>'
            f'<div class="areas-layout{" with-map" if map_markup else ""}">{map_markup}'
            f'<div class="area-grid">{area_cards}</div></div>{more_line}</div></section>'
        )
    else:
        solo_heading = f"Find {name} in {city}." if is_restaurant else f"Serving {city} and nearby communities."
        solo_body = address if (is_restaurant and address) else "Not sure if your property is in range? Call and ask."
        areas_section = (
            f'<section class="{area_sec_cls}" id="areas"><div class="wrap {"split" if map_markup else "areas-solo"}">'
            f'<div><div class="kicker">{"Location" if is_restaurant else "Areas served"}</div><h2>{solo_heading}</h2>'
            f'<p class="body">{solo_body}</p><ul class="chips">{chips}</ul></div>{map_markup}</div></section>'
        )

    if is_restaurant:
        faqs = [
            (f"Where is {name_raw} located?",
             f"{address_raw}." if address_raw else f"{name_raw} is in {location or city_raw}. Call for directions."),
            (f"What dining options does {name_raw} offer?",
             f"{_join(services, 6)}. Call ahead with any dietary or menu questions."),
            ("Can I book a group dinner or private event?",
             f"Call {phone_raw} to ask about group seating, private events or catering." if phone_raw
             else "Get in touch directly to ask about group seating, private events or catering."),
        ]
    else:
        faqs = [
            (f"What areas does {name_raw} serve?", f"{name_raw} serves {_join(areas, 6)}. Call to confirm your location."),
            (f"What {unit}s does {name_raw} handle?", f"{_join(services, 6)}. Ask about any custom scope not listed."),
            ("How do I get started?",
             f"Call {phone_raw} to talk through your {engagement} and timing." if phone_raw
             else f"Use the form below to share your {engagement} details."),
        ]
    if hours:
        faqs.append((f"What are {_possessive(name_raw)} hours?", "; ".join(f"{d}: {v}" for d, v in hours) + "."))
    faq_markup = "".join(f"<details><summary>{_safe(q)}</summary><p>{_safe(a)}</p></details>" for q, a in faqs)
    faq_heading = (
        "Common questions before you visit." if is_restaurant
        else "Project & dispatch FAQ." if style == "industrial"
        else "Frequently asked questions." if style in {"clean", "architectural"}
        else "Quick answers before you call."
    )
    faq_cls = "section ind-sec-dark" if style == "industrial" else "section"
    faq_section = (
        f'<section class="{faq_cls}" id="faq"><div class="wrap split faq-split"><div><div class="kicker">FAQ</div>'
        f'<h2>{faq_heading}</h2></div><div class="faq">{faq_markup}</div></div></section>'
    )

    hours_markup = "".join(f"<li><span>{_safe(d)}</span><span>{_safe(v)}</span></li>" for d, v in hours)
    hours_card = (
        f'<div class="hours-card"><h3>{icon_svg("clock", size=20)}Hours</h3><ul>{hours_markup}</ul></div>'
        if hours else ""
    )
    contact_form = _lead_form(form_id="contact-form", title=copy["cta"], button=copy["cta"], services=services, unit=unit, profile=profile)
    contact_details = []
    if phone:
        contact_details.append(f'<a class="contact-line" href="{call_href}">{icon_svg("phone", size=20)}<span>{phone}</span></a>')
    if address:
        contact_details.append(f'<address class="contact-line">{icon_svg("pin", size=20)}<span>{address}</span></address>')
    elif location:
        contact_details.append(f'<div class="contact-line">{icon_svg("pin", size=20)}<span>{"Located in " if is_restaurant else "Serving "}{location}</span></div>')

    contact_heading = (
        "Plan your table or event." if is_restaurant
        else f"Talk directly with {name}." if style == "industrial"
        else "Schedule your visit." if style == "clean"
        else "Begin a conversation." if style == "soft"
        else "Start a project inquiry." if style == "architectural"
        else "Ready when you are."
    )
    contact_sub = (
        f"Reach out to {name} for table inquiries, takeout or private dining."
        if is_restaurant else f"Connect with {name} regarding your {_safe(engagement)} in {city}."
    )
    cta_cls = (
        "cta cta-light-clean" if style in {"clean", "soft"}
        else "cta cta-arch" if style == "architectural"
        else "cta cta-industrial" if style == "industrial"
        else "cta"
    )
    contact_section = (
        f'<section class="{cta_cls}" id="contact"><div class="wrap cta-grid"><div><div class="kicker">{"Visit & contact" if is_restaurant else "Direct contact"}</div>'
        f'<h2>{contact_heading}</h2><p>{contact_sub}</p>'
        f'<div class="contact-lines">{"".join(contact_details)}</div>{hours_card}</div>'
        f'<div class="contact-form">{contact_form}</div></div></section>'
    )

    foot_rating = f"<p>{stars} {rating_text} · {reviews_text} Google reviews</p>" if has_rating else ""
    foot_phone = f'<a class="foot-phone" href="{call_href}">{phone}</a>' if phone else ""
    foot_services = "".join(f"<li>{_safe(s)}</li>" for s in services[:6])
    foot_areas = "".join(f"<li>{_safe(a)}</li>" for a in areas[:6])
    footer = (
        f'<footer class="site-footer"><div class="wrap foot"><div><strong class="foot-name">{name}</strong>'
        f'<p>{_safe(" · ".join(p for p in [est_badge, category_raw, location or city_raw] if p))}</p>{foot_rating}{foot_phone}</div>'
        f'<div><h4>{services_kicker}</h4><ul>{foot_services}</ul></div>'
        f'<div><h4>{"Neighborhoods" if is_restaurant else "Areas"}</h4><ul>{foot_areas}</ul></div></div>'
        f'<div class="wrap foot-base"><span>© {date.today().year} {name}</span>'
        f'<span>Concept website prepared by Lilos Growth. Not affiliated with or endorsed by {name}.</span></div></footer>'
    )
    mobile_call = f'<a class="mobile-call" href="{call_href}">{call_cta_label}</a>' if phone else ""

    if is_restaurant:
        order = [services_section, reviews_section, about_section, areas_section, faq_section, contact_section]
    elif style == "industrial":
        order = [services_section, about_section, process_section, reviews_section, areas_section, faq_section, contact_section]
    elif style == "architectural":
        order = [services_section, process_section, reviews_section, about_section, areas_section, faq_section, contact_section]
    elif style == "clean":
        order = [services_section, reviews_section, process_section, about_section, areas_section, faq_section, contact_section]
    elif style == "soft":
        order = [about_section, services_section, reviews_section, process_section, areas_section, faq_section, contact_section]
    else:
        order = [services_section, about_section, reviews_section, process_section, areas_section, faq_section, contact_section]
    main_sections = "\n".join(s for s in order if s)

    launch_url = _safe(os.getenv("DEMO_CLAIM_LAUNCH_URL", "").strip())
    growth_url = _safe(os.getenv("DEMO_CLAIM_GROWTH_URL", "").strip())
    has_claim = bool(launch_url or growth_url)

    if has_claim:
        concept_bar = (
            f'<div class="concept concept-claim">'
            f'<span>Concept website prepared for {name} by Lilos Growth — launch on your domain for $99/mo. Not affiliated with or endorsed by {name}.</span>'
            f'<button type="button" class="claim-trigger" id="open-claim-modal" data-open-claim>Claim &amp; Launch →</button>'
            f'</div>'
        )
        launch_card = (
            f'<div class="claim-tier">'
            f'<div class="claim-tier-top"><span class="claim-badge">Setup included</span><h3>Launch</h3>'
            f'<div class="claim-price"><strong>$99</strong><span>/mo</span></div>'
            f'<p class="claim-desc">First 30 days &amp; full setup covered. Live on your domain in days.</p></div>'
            f'<ul class="claim-list">'
            f'<li>Connected to your custom domain</li>'
            f'<li>Fast hosting, SSL &amp; mobile optimization</li>'
            f'<li>Lead form routed straight to your inbox</li>'
            f'<li>Basic text &amp; photo updates included</li>'
            f'</ul>'
            f'<a class="btn btn-dark claim-btn" href="{launch_url}" target="_blank" rel="noopener">Start Launch — $99/mo →</a>'
            f'</div>'
        ) if launch_url else ""
        growth_card = (
            f'<div class="claim-tier claim-tier-featured">'
            f'<div class="claim-tier-top"><span class="claim-badge claim-badge-accent">Best for local SEO</span><h3>Growth</h3>'
            f'<div class="claim-price"><strong>$199</strong><span>/mo</span></div>'
            f'<p class="claim-desc">Everything in Launch plus ongoing local search &amp; map pack growth.</p></div>'
            f'<ul class="claim-list">'
            f'<li>Everything in the Launch plan</li>'
            f'<li>Local SEO service &amp; city page expansion</li>'
            f'<li>Google Business Profile optimization</li>'
            f'<li>Priority updates &amp; ongoing support</li>'
            f'</ul>'
            f'<a class="btn btn-accent claim-btn" href="{growth_url}" target="_blank" rel="noopener">Start Growth — $199/mo →</a>'
            f'</div>'
        ) if growth_url else ""
        claim_modal = (
            f'<div class="claim-backdrop" id="claim-modal" hidden>'
            f'<div class="claim-dialog" role="dialog" aria-modal="true" aria-labelledby="claim-title">'
            f'<button type="button" class="claim-close" id="close-claim-modal" aria-label="Close">×</button>'
            f'<div class="claim-head"><div class="kicker">Website as a Service</div>'
            f'<h2 id="claim-title">Launch {name} on your domain.</h2>'
            f'<p>No large upfront dev fee. Pick a plan below to claim this site and go live.</p></div>'
            f'<div class="claim-grid">{launch_card}{growth_card}</div>'
            f'<div class="claim-steps"><div class="claim-step"><span>01</span><strong>Pick a plan</strong><small>Setup included in your first 30 days.</small></div><div class="claim-step"><span>02</span><strong>We connect your domain</strong><small>We tweak any text or photos you want.</small></div><div class="claim-step"><span>03</span><strong>Live in 48 hours</strong><small>Fast SSL hosting &amp; lead routing ready.</small></div></div><p class="claim-foot">Secure checkout via Square · Cancel anytime · Concept prepared by Lilos Growth.</p>'
            f'</div></div>'
            f'<button type="button" class="claim-fab" id="claim-fab" data-open-claim aria-label="Claim and launch this website">'
            f'<span class="claim-fab-dot" aria-hidden="true"></span>Claim this site — $99/mo →</button>'
        )
    else:
        concept_bar = f'<div class="concept">Concept website prepared by Lilos Growth for demonstration purposes. Not affiliated with or endorsed by {name}.</div>'
        claim_modal = ""

    t = tokens
    heading_fallback = 'Georgia,"Times New Roman",serif' if style in {"soft", "editorial"} else 'ui-sans-serif,system-ui,sans-serif'
    css = f"""
:root{{--ink:{t['ink']};--ink-soft:{t['ink_soft']};--accent:{t['accent']};--surface:{t['surface']};--surface-alt:{t['surface_alt']};--warm:{t['warm']};--dark:{t['dark']};--obs:{t['obsidian']};--obs-card:{t['obsidian_card']};--on-accent:{t['on_accent']};--accent-text:{t['accent_text']};--accent-dark:{t['accent_on_dark']};--accent-soft:{t['accent_soft']};--muted:{t['muted']};--line:{t['line']};--line-strong:{t['line_strong']};--muted-dark:{t['muted_on_dark']};--line-dark:{t['line_on_dark']};--hf:"{spec['heading_font']}",{heading_fallback};--bf:"{spec['body_font']}",ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;--hw:{spec['heading_weight']};--ht:{spec['heading_tracking']};--r:{spec['radius']};--rl:{spec['radius_lg']}}}
*{{box-sizing:border-box}}html{{scroll-behavior:smooth}}body{{margin:0;font-family:var(--bf);color:var(--ink);background:#fff;line-height:1.6;-webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}}a{{color:inherit;text-decoration:none}}address{{font-style:normal}}img{{display:block;max-width:100%}}h1,h2,h3{{font-family:var(--hf);font-weight:var(--hw);letter-spacing:var(--ht);line-height:1.04;margin:0;text-wrap:balance}}
.wrap{{width:min(1220px,calc(100% - 48px));margin:0 auto}}
.concept{{background:#07090c;color:#a8b3ba;text-align:center;font-size:12px;letter-spacing:.01em;padding:8px 14px;border-bottom:1px solid #ffffff14}}
.btn{{display:inline-flex;align-items:center;justify-content:center;gap:8px;padding:13px 24px;border-radius:var(--r);font-weight:600;font-size:15px;letter-spacing:-.01em;transition:transform .16s ease,opacity .16s ease;white-space:nowrap}}.btn:hover{{transform:translateY(-1px);opacity:.94}}.btn-lg{{padding:15px 28px;font-size:15px}}.btn-accent{{background:var(--accent);color:var(--on-accent)}}.btn-dark{{background:#14171a;color:#fff}}.btn-ink{{background:var(--ink);color:#fff}}.btn-white{{background:#fff;color:var(--ink)}}.btn-ghost-dark{{border:1px solid rgba(255,255,255,.24);color:#fff;background:rgba(255,255,255,.04)}}
.ind-topbar{{background:#050608;color:rgba(255,255,255,.7);font-size:11.5px;font-weight:600;letter-spacing:.12em;text-transform:uppercase;padding:8px 0;border-bottom:1px solid rgba(255,255,255,.08)}}
.bold-topbar{{background:var(--ink);color:#fff;font-size:12px;font-weight:600;padding:8px 0}}
.ind-topbar-in{{display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap}}
.site-header{{position:sticky;top:0;z-index:30;padding:18px 0;background:rgba(255,255,255,.95);backdrop-filter:blur(12px);border-bottom:1px solid var(--line)}}
.nav{{display:flex;align-items:center;gap:32px}}.nav-links{{display:flex;gap:28px;margin-left:auto;font-weight:500;font-size:14.5px;color:var(--ink)}}.nav-links a{{opacity:.8;transition:opacity .15s}}.nav-links a:hover{{opacity:1}}
.nav-cta{{font-weight:700;font-size:14px;padding:10px 18px;border-radius:var(--r);background:var(--ink);color:#fff;white-space:nowrap}}
.wordmark{{display:inline-flex;align-items:center;gap:11px;font-family:var(--bf);font-weight:700;font-size:17px;letter-spacing:-.02em;line-height:1.1;max-width:340px}}
.monogram{{width:34px;height:34px;border-radius:var(--r);background:var(--ink);color:#fff;display:grid;place-items:center;font-size:12px;font-weight:700;flex:none}}
.logo-chip{{display:inline-flex;align-items:center;background:#fff;padding:6px 10px;border-radius:var(--r)}}.logo-chip.dark{{background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.12);padding:8px 12px}}.logo-chip img{{height:68px;width:auto;max-width:260px;object-fit:contain}}
body.style-industrial{{background:var(--obs);color:#f3f5f7}}
.style-industrial .site-header{{background:rgba(10,13,18,.92);border-bottom:1px solid rgba(255,255,255,.1)}}
.style-industrial .nav-links,.style-industrial .wordmark{{color:#fff}}
.style-industrial .monogram,.style-industrial .nav-cta{{background:var(--accent);color:var(--on-accent)}}
.style-industrial .kicker{{color:var(--accent-dark)}}
.style-industrial .text-link{{color:#fff;border-color:var(--accent)}}
body.style-soft{{background:var(--warm)}}
.style-soft .site-header{{background:rgba(247,242,234,.92);border-bottom:1px solid rgba(0,0,0,.07)}}
.style-soft .nav-cta{{background:var(--accent);color:var(--on-accent)}}
body.style-architectural{{background:#fff}}
.style-architectural .site-header{{background:#fff;border-bottom:1px solid var(--ink)}}
.style-architectural .nav-cta{{background:#fff;color:var(--ink);border:1.5px solid var(--ink)}}
.hero-kicker{{font-size:13px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;opacity:.82;margin-bottom:14px}}
.hero-action-row{{display:flex;align-items:center;flex-wrap:wrap;gap:16px;margin-top:32px}}
.hours-pill{{display:inline-flex;align-items:center;gap:8px;font-size:13.5px;font-weight:500;opacity:.9}}
.live-dot{{width:7px;height:7px;border-radius:50%;background:#34c759;flex:none}}
.kicker{{display:inline-flex;align-items:center;gap:8px;font-size:12px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--accent-text)}}
.lead{{font-size:18px;line-height:1.62;max-width:48ch;margin:0}}
.hero-industrial{{background:radial-gradient(circle at 82% 18%,color-mix(in srgb,var(--accent) 22%,transparent),transparent 42%),linear-gradient(180deg,#090c10 0%,var(--obs) 100%);padding:76px 0 0;border-bottom:1px solid rgba(255,255,255,.1)}}
.ind-hero-grid{{display:grid;grid-template-columns:1.08fr .92fr;gap:56px;align-items:center;padding-bottom:68px}}
.ind-badge{{display:inline-block;font-size:11.5px;font-weight:700;letter-spacing:.16em;text-transform:uppercase;color:var(--accent-dark);border:1px solid rgba(255,255,255,.16);padding:6px 12px;margin-bottom:20px;background:rgba(255,255,255,.03)}}
.ind-hero-copy h1{{font-size:clamp(44px,5.6vw,74px);line-height:.98;margin:0 0 22px;color:#fff}}
.ind-hero-copy .lead{{color:rgba(235,240,245,.76)}}
.ind-hours{{margin-top:22px;color:rgba(255,255,255,.75)}}
.ind-hero-frame{{position:relative;border:1px solid rgba(255,255,255,.16);background:var(--obs-card);padding:10px}}
.ind-hero-frame img{{width:100%;aspect-ratio:4/3;object-fit:cover}}
.ind-hero-sub{{position:absolute;bottom:-22px;left:-24px;width:44%!important;aspect-ratio:4/3;border:4px solid var(--obs);box-shadow:0 24px 50px rgba(0,0,0,.6)}}
.ind-hero-blueprint{{min-height:380px;display:flex;flex-direction:column;justify-content:space-between;padding:38px;background:linear-gradient(145deg,var(--obs-card),#07090c)}}
.ind-bp-tag{{font-size:12px;letter-spacing:.16em;text-transform:uppercase;color:var(--accent-dark);font-weight:700}}
.ind-hero-blueprint strong{{font-family:var(--hf);font-size:38px;color:#fff}}.ind-hero-blueprint span{{color:rgba(255,255,255,.65);font-size:14px}}
.ind-stat-strip{{background:#06080b;border-top:1px solid rgba(255,255,255,.1)}}
.ind-stat-grid{{display:grid;grid-template-columns:repeat(var(--n),1fr)}}
.ind-stat-grid .stat{{padding:26px 24px;border-left:1px solid rgba(255,255,255,.1)}}.ind-stat-grid .stat:first-child{{border-left:0;padding-left:0}}
.style-industrial .stat strong{{color:#fff}}.style-industrial .stat span{{color:rgba(255,255,255,.6)}}
.ind-sec-dark{{background:var(--obs);border-bottom:1px solid rgba(255,255,255,.08)}}
.ind-sec-obsidian{{background:#07090d;border-bottom:1px solid rgba(255,255,255,.08)}}
.ind-sec-header{{display:flex;justify-content:space-between;align-items:flex-end;gap:36px;margin-bottom:48px}}.ind-sec-header p{{max-width:420px;color:rgba(255,255,255,.66);margin:0}}
.ind-svc-grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:1px;background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.12)}}
.ind-svc-card{{background:var(--obs-card);padding:34px;display:flex;flex-direction:column;gap:14px}}
.ind-svc-head{{display:flex;justify-content:space-between;align-items:center;color:var(--accent-dark);font-family:var(--hf);font-size:13px;font-weight:700;letter-spacing:.1em}}
.ind-svc-card h3{{font-size:23px;color:#fff;margin-top:6px}}.ind-svc-card p{{color:rgba(255,255,255,.68);font-size:15px;margin:0 0 12px;flex:1}}
.ind-svc-link{{font-size:13px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--accent-dark);display:inline-flex;gap:8px}}
.ind-dossier{{display:grid;grid-template-columns:1fr 1fr;gap:64px;align-items:center}}
.ind-dossier-copy .body{{color:rgba(255,255,255,.72)}}
.ind-checks li{{color:#fff}}.ind-checks svg{{color:var(--accent-dark)!important}}
.ind-photo-strip{{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:16px;margin-top:52px}}
.ind-photo-strip figure{{margin:0;border:1px solid rgba(255,255,255,.14);overflow:hidden;aspect-ratio:16/10}}.ind-photo-strip img{{width:100%;height:100%;object-fit:cover}}
.ind-process{{background:var(--obs-card);border-bottom:1px solid rgba(255,255,255,.1)}}
.ind-process-grid{{display:grid;grid-template-columns:.85fr 1.15fr;gap:56px;align-items:start}}
.ind-step-list{{display:grid;gap:20px}}
.ind-step{{display:grid;grid-template-columns:54px 1fr;gap:18px;padding:24px;background:rgba(0,0,0,.28);border:1px solid rgba(255,255,255,.1)}}
.ind-step>span{{font-family:var(--hf);font-size:22px;font-weight:700;color:var(--accent-dark)}}
.ind-step h3{{font-size:20px;color:#fff;margin-bottom:6px}}.ind-step p{{margin:0;color:rgba(255,255,255,.68);font-size:15px}}
.ind-quote-grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:20px}}
.ind-quote{{background:var(--obs-card);border:1px solid rgba(255,255,255,.12);padding:30px;display:flex;flex-direction:column}}
.ind-quote p{{color:#fff;flex:1;margin:14px 0 22px;font-size:15.5px}}.ind-quote footer{{display:flex;gap:12px;align-items:center}}.ind-quote small{{display:block;color:rgba(255,255,255,.55);font-size:12.5px}}
.style-industrial .area-card{{background:var(--obs-card);border-color:rgba(255,255,255,.12);color:#fff}}.style-industrial .area-card p{{color:rgba(255,255,255,.66)}}.style-industrial .area-top svg,.style-industrial .area-card .more{{color:var(--accent-dark)}}
.style-industrial .chips li{{background:var(--obs-card);border-color:rgba(255,255,255,.16);color:#fff}}
.style-industrial .faq details{{border-color:rgba(255,255,255,.14)}}.style-industrial .faq p{{color:rgba(255,255,255,.7)}}.style-industrial .faq summary:after{{color:var(--accent-dark)}}
.cta-industrial{{background:linear-gradient(145deg,#050608,var(--obs-card));border-top:2px solid var(--accent)}}
.hero-color-split{{display:grid;grid-template-columns:1fr 1fr;min-height:620px;background:var(--ink);color:#fff}}
.split-block-copy{{display:flex;flex-direction:column;justify-content:center;padding:80px 60px 96px max(24px,calc((100vw - 1220px)/2 + 24px))}}
.split-block-copy h1{{font-size:clamp(42px,5vw,64px);line-height:1.05;margin:0 0 20px;max-width:13ch}}
.split-block-copy .lead{{color:rgba(255,255,255,.84)}}
.clean-pill-row{{display:flex;flex-wrap:wrap;gap:8px;margin-top:22px}}
.clean-pill{{display:inline-flex;align-items:center;gap:6px;font-size:12.5px;font-weight:600;padding:6px 12px;border-radius:999px;background:rgba(255,255,255,.12);color:#fff}}
.split-block-media{{position:relative;overflow:hidden;min-height:480px;background:var(--dark)}}
.split-block-media img{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}}
.split-block-fallback{{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;padding:48px;color:#fff}}
.fallback-icon{{width:76px;height:76px;border-radius:var(--r);background:var(--accent);color:var(--on-accent);display:grid;place-items:center}}
.clean-float-stats{{margin-top:-44px;position:relative;z-index:5}}
.clean-stats-card{{display:grid;grid-template-columns:repeat(var(--n),1fr);background:#fff;border-radius:var(--rl);border:1px solid var(--line);box-shadow:0 22px 50px rgba(12,24,38,.09);padding:24px 12px}}
.clean-stats-card .stat{{padding:6px 24px;border-left:1px solid var(--line)}}.clean-stats-card .stat:first-child{{border-left:0}}
.clean-center-head{{text-align:center;max-width:660px;margin:0 auto 52px}}.clean-center-head h2{{margin:10px auto 12px;max-width:20ch}}.clean-center-head p{{color:var(--muted);margin:0}}
.clean-svc-grid{{display:grid;grid-template-columns:repeat(2,1fr);gap:22px}}
.clean-svc-card{{display:grid;grid-template-columns:56px 1fr;gap:20px;padding:30px;border-radius:var(--rl);background:var(--surface);border:1px solid var(--line)}}
.clean-svc-icon{{width:56px;height:56px;border-radius:14px;background:#fff;color:var(--accent-text);display:grid;place-items:center;box-shadow:0 8px 20px rgba(0,0,0,.05)}}
.clean-svc-card h3{{font-size:21px;margin-bottom:8px}}.clean-svc-card p{{color:var(--muted);margin:0 0 14px;font-size:15px}}
.clean-quote-card{{background:#fff;padding:28px;border-radius:var(--rl);border:1px solid var(--line)}}
.clean-process{{background:#fff;border-top:1px solid var(--line);border-bottom:1px solid var(--line)}}
.clean-steps-row{{display:grid;grid-template-columns:repeat(3,1fr);gap:28px}}
.clean-step{{text-align:center;padding:32px 26px;border-radius:var(--rl);background:var(--surface)}}
.clean-step-num{{width:42px;height:42px;border-radius:50%;background:var(--ink);color:#fff;display:inline-grid;place-items:center;font-weight:700;margin-bottom:16px}}
.clean-step h3{{font-size:20px;margin-bottom:8px}}.clean-step p{{margin:0;color:var(--muted);font-size:15px}}
.cta-light-clean{{background:var(--surface);color:var(--ink)!important;padding:100px 0;border-top:1px solid var(--line)}}
.cta-light-clean .kicker{{color:var(--accent-text)!important}}.cta-light-clean p{{color:var(--muted)!important}}
.cta-light-clean .hours-card{{background:#fff;border-color:var(--line);color:var(--ink)}}.cta-light-clean .hours-card li{{border-color:var(--line)}}.cta-light-clean .hours-card li span:last-child{{color:var(--muted)}}
.hero-light-wash{{position:relative;min-height:650px;display:flex;align-items:center;overflow:hidden;background:var(--surface);color:var(--ink)}}
.wash-bg{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:center right}}
.hero-light-wash.has-photo:after{{content:"";position:absolute;inset:0;background:linear-gradient(90deg,#f7f7f5 0%,rgba(247,247,245,.95) 36%,rgba(247,247,245,.55) 60%,rgba(247,247,245,.06) 86%)}}
.wash-inner{{position:relative;z-index:2;padding:88px 0}}
.wash-copy{{max-width:580px}}
.hero-light-wash h1{{font-size:clamp(54px,7vw,92px);line-height:.94;letter-spacing:-.02em;margin:0 0 20px;max-width:11.5ch;text-transform:uppercase}}
.hero-light-wash .lead{{color:var(--muted);font-size:18px}}
.bold-ledger{{background:var(--accent);border-top:0;border-bottom:0}}
.bold-ledger .stat strong,.bold-ledger .stat span,.bold-ledger .stat small{{color:var(--on-accent)!important}}
.bold-ledger .arch-ledger-grid .stat{{border-color:rgba(0,0,0,.14)}}
.hero-soft-atelier{{padding:72px 0 84px;background:var(--warm);border-bottom:1px solid rgba(0,0,0,.07)}}
.soft-hero-grid{{display:grid;grid-template-columns:1.05fr .95fr;gap:64px;align-items:center}}
.soft-hero-copy h1{{font-size:clamp(44px,5.5vw,72px);line-height:1.05;margin:0 0 22px;font-weight:500}}
.soft-hero-copy .lead{{color:var(--muted)}}
.soft-arch-photo{{aspect-ratio:4/4.6;border-radius:240px 240px 28px 28px;overflow:hidden;background:var(--ink);box-shadow:0 28px 60px rgba(35,25,15,.12)}}
.soft-arch-photo img{{width:100%;height:100%;object-fit:cover}}
.soft-arch-fallback{{display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;padding:44px;color:#fff;gap:12px}}
.soft-arch-fallback strong{{font-family:var(--hf);font-size:36px;font-weight:500}}.soft-arch-fallback span{{font-size:12px;letter-spacing:.18em;text-transform:uppercase;color:var(--accent-dark)}}
.soft-sec-warm{{background:#faf6ef;border-top:1px solid rgba(0,0,0,.06);border-bottom:1px solid rgba(0,0,0,.06)}}
.soft-sec-head{{max-width:620px;margin-bottom:46px}}.soft-sec-head p{{color:var(--muted);margin:12px 0 0}}
.soft-svc-grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:24px}}
.soft-svc-card{{background:#fff;border-radius:24px;padding:34px;border:1px solid rgba(0,0,0,.07);display:flex;flex-direction:column}}
.soft-num{{font-family:var(--hf);font-style:italic;font-size:20px;color:var(--accent-text);margin-bottom:14px}}
.soft-svc-card h3{{font-size:24px;margin-bottom:10px}}.soft-svc-card p{{color:var(--muted);font-size:15px;flex:1;margin:0 0 20px}}
.soft-link{{font-weight:600;font-size:14px;color:var(--ink)}}
.soft-about{{background:var(--warm)}}
.soft-about-grid{{display:grid;grid-template-columns:1.05fr .95fr;gap:68px;align-items:center}}
.soft-step{{background:#fff;border-radius:24px;padding:32px;border:1px solid rgba(0,0,0,.07)}}
.soft-step em{{font-family:var(--hf);font-size:24px;color:var(--accent-text);display:block;margin-bottom:12px}}
.soft-step h3{{font-size:22px;margin-bottom:8px}}.soft-step p{{margin:0;color:var(--muted);font-size:15px}}
.btn-outline{{border:1.5px solid var(--ink);color:var(--ink);background:#fff}}
.hero-arch-swiss{{background:#fff;border-bottom:1px solid var(--ink)}}
.arch-swiss-main{{display:grid;grid-template-columns:1.06fr .94fr;min-height:600px}}
.arch-swiss-copy{{display:flex;flex-direction:column;justify-content:center;padding:80px 64px 80px max(24px,calc((100vw - 1220px)/2 + 24px));border-right:1px solid var(--ink)}}
.arch-swiss-copy h1{{font-size:clamp(42px,4.9vw,66px);line-height:1.02;margin:0 0 22px;max-width:13.5ch}}
.arch-swiss-copy .lead{{color:var(--muted);max-width:46ch}}
.arch-hours{{margin-top:26px;padding-top:20px;border-top:1px solid var(--line);color:var(--muted)}}
.arch-split-media{{position:relative;overflow:hidden;min-height:480px;background:var(--dark)}}
.arch-split-media img{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}}
.arch-split-monolith{{display:flex;flex-direction:column;justify-content:space-between;padding:48px;background:var(--ink);color:#fff}}
.arch-mono-meta{{display:flex;justify-content:space-between;align-items:center;font-size:12px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--accent-dark)}}
.arch-mono-title strong{{display:block;font-family:var(--hf);font-size:34px;line-height:1.1;margin-bottom:6px}}.arch-mono-title span{{color:var(--muted-dark);font-size:14px}}
.cta-arch{{background:#fff!important;color:var(--ink)!important;border-top:2px solid var(--ink);padding:100px 0}}
.cta-arch .kicker{{color:var(--accent-text)!important}}.cta-arch p{{color:var(--muted)!important}}
.cta-arch .hours-card{{background:var(--surface);border-color:var(--ink);color:var(--ink)}}.cta-arch .hours-card li{{border-color:var(--line)}}.cta-arch .hours-card li span:last-child{{color:var(--muted)}}
.style-editorial .site-header{{background:color-mix(in srgb,var(--surface) 94%,transparent)}}
.hero-editorial-masthead{{background:var(--surface);padding:64px 0 44px;border-bottom:1px solid var(--line)}}
.ed-hero-inner{{display:flex;flex-direction:column;align-items:center;text-align:center}}
.ed-hero-inner h1{{font-size:clamp(50px,6.8vw,88px);max-width:16ch;line-height:1.01;margin:8px 0 18px}}
.ed-hero-inner .lead{{color:var(--muted);max-width:56ch}}
.ed-meta-row{{display:flex;flex-wrap:wrap;justify-content:center;gap:14px 28px;margin-top:28px;padding-top:20px;border-top:1px solid var(--line);font-size:14px;color:var(--muted)}}
.ed-meta-row span{{display:inline-flex;align-items:center;gap:7px}}.ed-meta-row svg{{color:var(--accent-text)}}
.ed-banner{{width:100%;margin-top:42px;border-radius:var(--rl);overflow:hidden;border:1px solid var(--line-strong);aspect-ratio:21/9;background:var(--dark)}}
.ed-banner img{{width:100%;height:100%;object-fit:cover}}
.ed-banner-plate{{display:grid;place-items:center;background:linear-gradient(160deg,var(--ink),var(--dark));color:#fff;padding:48px}}
.ed-plate-inner{{text-align:center;display:grid;gap:10px}}.ed-plate-kicker{{font-size:11px;letter-spacing:.2em;text-transform:uppercase;color:var(--accent-dark)}}.ed-plate-inner strong{{font-family:var(--hf);font-size:clamp(34px,4.5vw,56px);font-weight:500}}.ed-plate-inner>span:last-child{{color:var(--muted-dark);font-size:15px}}
.ed-sec-head{{max-width:680px;margin-bottom:44px}}.ed-sec-head p{{color:var(--muted);margin:14px 0 0;font-size:16px}}
.ed-menu-grid{{display:grid;grid-template-columns:1fr 1fr;gap:0 56px;border-top:1px solid var(--line-strong)}}
.ed-menu-item{{padding:28px 0;border-bottom:1px solid var(--line)}}
.ed-menu-top{{display:flex;align-items:baseline;gap:14px;margin-bottom:10px}}
.ed-num{{font-family:var(--bf);font-size:12px;font-weight:700;letter-spacing:.1em;color:var(--accent-text)}}
.ed-menu-top h3{{font-size:28px;font-weight:600;flex:1}}
.ed-link{{font-size:13px;font-weight:700;color:var(--accent-text);white-space:nowrap}}
.ed-menu-item p{{margin:0 0 0 32px;color:var(--muted);font-size:15px;line-height:1.62}}
.ed-reviews{{background:#fff;border-top:1px solid var(--line);border-bottom:1px solid var(--line)}}
.ed-quote-hero{{max-width:860px;margin:0 auto;text-align:center;display:flex;flex-direction:column;align-items:center}}
.ed-quote-hero blockquote{{font-family:var(--hf);font-size:clamp(28px,3.6vw,44px);line-height:1.25;margin:20px 0 28px;font-weight:500;color:var(--ink)}}
.ed-quote-hero footer{{display:inline-flex;align-items:center;gap:12px;text-align:left}}
.ed-notes-grid{{display:grid;grid-template-columns:1fr 1fr;gap:40px;margin-top:52px;padding-top:40px;border-top:1px solid var(--line)}}
.ed-note p{{color:var(--ink);font-size:16px;margin:12px 0 18px;line-height:1.65}}.ed-note footer{{display:flex;align-items:center;gap:12px}}.ed-center{{text-align:center}}
.arch-ledger{{border-top:1px solid var(--ink);background:var(--surface)}}
.arch-ledger-grid{{display:grid;grid-template-columns:repeat(var(--n),1fr)}}
.arch-ledger-grid .stat{{border-left:1px solid var(--line);padding:24px 28px}}.arch-ledger-grid .stat:first-child{{border-left:0;padding-left:0}}
.arch-index{{display:grid;grid-template-columns:.82fr 1.18fr;gap:64px;align-items:start}}
.arch-index-left{{position:sticky;top:110px}}
.arch-index-list{{border-top:1.5px solid var(--ink)}}
.arch-row{{display:grid;grid-template-columns:46px 1fr auto;gap:20px;align-items:start;padding:28px 0;border-bottom:1px solid var(--line)}}
.arch-idx{{font-family:var(--hf);font-size:14px;font-weight:700;color:var(--accent-text);padding-top:4px}}
.arch-row-body h3{{font-size:24px;margin:0 0 8px}}.arch-row-body p{{margin:0;color:var(--muted);font-size:15px;max-width:52ch}}
.arch-arrow{{font-size:20px;color:var(--ink);padding-top:2px}}
.arch-quote-grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:28px;border-top:1px solid var(--line-strong);padding-top:34px}}
.arch-quote{{display:flex;flex-direction:column}}.arch-quote p{{flex:1;color:var(--ink);font-size:15.5px;line-height:1.65;margin:14px 0 22px}}.arch-quote footer{{display:flex;align-items:center;gap:12px}}
.arch-process{{background:var(--surface);border-top:1px solid var(--ink);border-bottom:1px solid var(--ink)}}
.arch-process .steps{{border-top:1px solid var(--line-strong);padding-top:32px;margin-top:36px}}
.arch-process .step{{background:transparent;border:0;border-radius:0;padding:0 16px 0 0}}.arch-process .step p{{color:var(--muted)}}
.stat strong{{display:block;font-family:var(--hf);font-weight:var(--hw);font-size:31px;letter-spacing:var(--ht);line-height:1.08}}.stat small{{color:#f5a623;font-size:22px;margin-left:4px}}.stat span{{display:block;margin-top:4px;font-size:13px;font-weight:500;color:var(--muted)}}
.section{{padding:98px 0}}.section.alt{{background:var(--surface)}}.head{{display:flex;align-items:flex-end;justify-content:space-between;gap:40px;margin-bottom:48px}}.head p{{max-width:430px;color:var(--muted);margin:0;font-size:16px}}h2{{font-size:clamp(34px,4.2vw,52px);margin-top:10px;max-width:19ch}}
.grid{{display:grid;grid-template-columns:repeat(var(--cols,3),minmax(0,1fr));gap:22px}}
.bento-grid .featured-service{{grid-column:span 2;background:linear-gradient(145deg,var(--ink) 0%,var(--dark) 100%);color:#fff;border-color:transparent}}.bento-grid .featured-service p{{color:var(--muted-dark);font-size:16px;max-width:52ch}}.bento-grid .featured-service .icon{{background:var(--accent);color:var(--on-accent)}}.bento-grid .featured-service .more,.bento-grid .featured-service .service-idx{{color:var(--accent-dark)}}.bento-grid .featured-service h3{{font-size:28px}}
.bento-grid .wide-service{{grid-column:1/-1;display:grid;grid-template-columns:auto 1fr auto;align-items:center;gap:16px 24px;padding:26px 32px;background:var(--surface)}}.bento-grid .wide-service .service-top{{gap:16px}}.bento-grid .wide-service .service-idx{{display:none}}.bento-grid .wide-service h3{{margin:0 0 4px;font-size:22px}}.bento-grid .wide-service p{{margin:0;max-width:60ch}}.bento-grid .wide-service .more{{margin-top:0;white-space:nowrap}}
.card{{background:#fff;border:1px solid var(--line);border-radius:var(--rl);padding:32px}}.service{{display:flex;flex-direction:column;transition:transform .2s ease,border-color .2s ease}}.service:hover{{transform:translateY(-3px);border-color:var(--line-strong)}}
.service-top{{display:flex;align-items:center;justify-content:space-between;gap:12px}}.service-idx{{font-family:var(--hf);font-size:13px;font-weight:700;color:var(--muted);opacity:.7;letter-spacing:.06em}}
.icon{{width:48px;height:48px;border-radius:var(--r);display:grid;place-items:center;background:var(--accent-soft);color:var(--accent-text)}}.service h3{{font-size:23px;margin:22px 0 10px;line-height:1.18}}.service p{{color:var(--muted);font-size:15px;line-height:1.62;margin:0 0 24px}}.more{{margin-top:auto;display:inline-flex;align-items:center;gap:6px;font-weight:700;font-size:14px;color:var(--accent-text)}}
.split{{display:grid;grid-template-columns:1fr 1fr;gap:72px;align-items:center}}.about-visual img{{width:100%;aspect-ratio:5/4.5;object-fit:cover;border-radius:var(--rl)}}
.about-collage{{position:relative;padding-bottom:36px;padding-right:28px}}.about-collage .img-main{{aspect-ratio:4/3.8}}.about-collage .img-inset{{position:absolute;right:0;bottom:0;width:46%;aspect-ratio:4/3;border:6px solid var(--surface);border-radius:var(--rl)}}
.about-panel{{border-radius:var(--rl);background:linear-gradient(150deg,var(--ink),var(--dark));padding:28px}}.tiles{{display:grid;grid-template-columns:1fr 1fr;gap:14px}}.tile{{background:color-mix(in srgb,#fff 6%,transparent);border:1px solid var(--line-dark);border-radius:var(--r);padding:22px;color:#fff;min-height:130px;display:flex;flex-direction:column;justify-content:space-between;gap:16px}}.tile span{{color:var(--accent-dark)}}.tile b{{font-family:var(--hf);font-weight:var(--hw);font-size:17px;line-height:1.25}}.stats-spacer{{height:0}}.body{{color:var(--muted);font-size:17px;line-height:1.68;margin:20px 0 0}}.checks{{list-style:none;padding:0;margin:28px 0 34px;display:grid;gap:14px}}.checks li{{display:flex;gap:12px;align-items:flex-start;font-weight:500}}.checks svg{{color:var(--accent-text);flex:none;margin-top:3px}}
.score{{display:flex;align-items:center;gap:16px;background:var(--surface);padding:14px 22px;border-radius:var(--rl);border:1px solid var(--line)}}.score strong{{font-family:var(--hf);font-size:52px;line-height:1;font-weight:var(--hw)}}.score span{{color:var(--muted);font-size:14px;display:block}}.score .stars,.stars{{color:#f5a623;letter-spacing:.06em}}.score .stars{{font-size:18px}}.reviews{{display:grid;grid-template-columns:1.22fr .98fr;gap:22px}}.reviews.solo{{grid-template-columns:1fr}}.quote-stack{{display:grid;gap:22px}}.quote{{display:flex;flex-direction:column}}.quote p{{flex:1;color:var(--ink);margin:14px 0 22px;font-size:15.5px;line-height:1.65}}.featured{{position:relative;overflow:hidden;background:linear-gradient(155deg,var(--ink),var(--dark));color:#fff;border:0;padding:46px}}.quote-mark{{position:absolute;right:28px;top:8px;font-family:Georgia,serif;font-size:140px;line-height:1;color:#ffffff10;pointer-events:none}}.featured blockquote{{position:relative;flex:1;margin:18px 0 30px;font-family:var(--hf);font-size:clamp(21px,2.1vw,27px);line-height:1.36;font-weight:var(--hw);letter-spacing:-.01em}}.quote footer{{display:flex;gap:12px;align-items:center}}.avatar{{position:relative;width:44px;height:44px;border-radius:50%;overflow:hidden;display:grid;place-items:center;background:var(--accent);color:var(--on-accent);font-weight:700;flex:none}}.avatar img{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}}.quote small,.ed-note small,.arch-quote small,.ed-quote-hero small{{display:block;color:var(--muted);font-size:13px}}.featured small{{color:var(--muted-dark)}}.quote small a{{text-decoration:underline}}.after{{margin:28px 0 0}}.text-link{{display:inline-flex;align-items:center;gap:6px;font-weight:700;border-bottom:2px solid var(--accent);padding-bottom:2px;color:var(--ink)}}.rating-band{{display:grid;grid-template-columns:auto 1fr;gap:56px;align-items:center}}.score.big{{background:transparent;border:0;padding:0}}.score.big strong{{font-size:104px}}
.dark{{background:var(--dark);color:#fff}}.dark .kicker{{color:var(--accent-dark)}}.steps{{display:grid;grid-template-columns:repeat(3,1fr);gap:22px;margin-top:46px}}.step{{border:1px solid var(--line-dark);border-radius:var(--rl);padding:32px;background:color-mix(in srgb,#fff 4%,transparent)}}.num{{display:inline-block;font-family:var(--hf);font-size:14px;font-weight:700;letter-spacing:.08em;color:var(--accent-dark);padding:4px 10px;border-radius:999px;background:color-mix(in srgb,currentColor 12%,transparent)}}.step h3{{font-size:22px;margin:18px 0 10px}}.step p{{margin:0;color:var(--muted-dark);font-size:15px;line-height:1.6}}
.chips{{list-style:none;padding:0;margin:28px 0 0;display:flex;flex-wrap:wrap;gap:10px}}.chips li{{display:inline-flex;align-items:center;gap:8px;background:#fff;border:1px solid var(--line);border-radius:999px;padding:10px 16px;font-weight:600;font-size:14px}}.chips svg{{color:var(--accent-text)}}.map{{border-radius:var(--rl);overflow:hidden;border:1px solid var(--line);aspect-ratio:4/3;background:#e9ecee}}.map iframe{{width:100%;height:100%;border:0}}.areas-solo h2{{max-width:22ch}}
.faq-split{{align-items:start;grid-template-columns:.82fr 1.18fr}}.faq details{{border-top:1px solid var(--line);padding:22px 0}}.faq details:last-child{{border-bottom:1px solid var(--line)}}.faq summary{{cursor:pointer;list-style:none;display:flex;justify-content:space-between;align-items:center;gap:24px;font-weight:700;font-size:17px}}.faq summary::-webkit-details-marker{{display:none}}.faq summary:after{{content:"+";color:var(--accent-text);font-size:22px;line-height:1;flex:none}}.faq details[open] summary:after{{content:"–"}}.faq p{{color:var(--muted);margin:12px 40px 0 0;line-height:1.65}}
.cta{{background:linear-gradient(145deg,var(--ink),var(--dark));color:#fff;padding:100px 0}}.cta .kicker{{color:var(--accent-dark)}}.cta-grid{{display:grid;grid-template-columns:1.15fr .85fr;gap:64px;align-items:center}}.cta p{{color:var(--muted-dark);font-size:18px;margin:16px 0 0}}.contact-lines{{display:grid;gap:14px;margin:28px 0 32px}}.contact-line{{display:flex;gap:12px;align-items:center;font-size:18px;font-weight:600}}.contact-line svg{{color:var(--accent-dark);flex:none}}.hours-card{{background:color-mix(in srgb,#fff 6%,transparent);border:1px solid var(--line-dark);border-radius:var(--rl);padding:28px}}.hours-card h3{{display:flex;gap:10px;align-items:center;font-size:20px;margin-bottom:14px}}.hours-card svg{{color:var(--accent-dark)}}.hours-card ul{{list-style:none;margin:0;padding:0}}.hours-card li{{display:flex;justify-content:space-between;gap:20px;padding:10px 0;border-top:1px solid var(--line-dark);font-size:15px}}.hours-card li span:first-child{{font-weight:600}}.hours-card li span:last-child{{color:var(--muted-dark);text-align:right}}
.lead-form{{background:#fff;color:var(--ink);border-radius:var(--rl);padding:30px;border:1px solid var(--line);display:grid;gap:13px}}.form-head h3{{font-size:22px}}.lead-form .form-sub{{margin:4px 0 2px;color:var(--muted);font-size:14px}}.form-row{{display:grid;grid-template-columns:1fr 1fr;gap:10px}}.cta .lead-form p{{color:var(--muted)}}.lead-form label{{display:grid;gap:6px;font-size:13px;font-weight:600}}.lead-form label span{{font-weight:400;color:var(--muted)}}.lead-form input,.lead-form select,.lead-form textarea{{font:inherit;font-size:15px;font-weight:400;color:var(--ink);background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:11px 13px;width:100%}}.lead-form input:focus,.lead-form select:focus,.lead-form textarea:focus{{background:#fff;outline:2px solid var(--accent);outline-offset:1px;border-color:transparent}}.lead-form textarea{{resize:vertical}}.lead-form button{{width:100%;margin-top:4px;border:0;cursor:pointer;font:inherit;font-weight:700}}.lead-form button:disabled{{opacity:.6;cursor:default}}.form-note{{margin:0;font-size:13px;color:var(--ink);background:var(--accent-soft);border-radius:8px;padding:10px 12px}}
.areas-layout{{display:grid;gap:24px}}.areas-layout.with-map{{grid-template-columns:1fr 1.15fr;align-items:stretch}}.areas-layout.with-map .map{{aspect-ratio:auto;min-height:100%}}.area-grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}}.areas-layout:not(.with-map) .area-grid{{grid-template-columns:repeat(3,minmax(0,1fr))}}.area-card{{background:#fff;border:1px solid var(--line);border-radius:var(--rl);padding:24px;display:flex;flex-direction:column;gap:10px}}.area-top{{display:flex;gap:10px;align-items:center}}.area-top svg{{color:var(--accent-text);flex:none}}.area-card h3{{font-size:18px;line-height:1.22}}.area-card p{{margin:0;color:var(--muted);font-size:14px;flex:1}}.area-more{{margin:24px 0 0;color:var(--muted)}}.cta .hours-card{{margin-top:28px;max-width:450px}}
.site-footer{{background:#080b0f;color:var(--muted-dark);padding:76px 0 32px;font-size:14px}}.foot{{display:grid;grid-template-columns:1.6fr 1fr 1fr;gap:48px}}.foot-name{{display:block;color:#fff;font-family:var(--hf);font-size:23px;font-weight:var(--hw)}}.foot p{{margin:8px 0 0}}.foot-phone{{display:inline-block;margin-top:16px;color:#fff;font-size:20px;font-weight:700}}.site-footer h4{{margin:0 0 14px;color:#fff;font-size:12px;letter-spacing:.14em;text-transform:uppercase}}.site-footer ul{{list-style:none;margin:0;padding:0;display:grid;gap:8px}}.foot-base{{display:flex;justify-content:space-between;flex-wrap:wrap;gap:16px;margin-top:48px;padding-top:24px;border-top:1px solid var(--line-dark);font-size:12px}}
.mobile-call{{display:none;position:fixed;z-index:40;left:12px;right:12px;bottom:12px;background:var(--accent);color:var(--on-accent);padding:15px;border-radius:8px;text-align:center;font-weight:700;box-shadow:0 18px 40px rgba(0,0,0,.32)}}
.concept-claim{{display:flex;align-items:center;justify-content:center;gap:14px;flex-wrap:wrap;padding:10px 16px}}.claim-trigger{{background:#fff;color:#0a0e12;border:0;border-radius:4px;padding:6px 13px;font:inherit;font-size:12px;font-weight:700;cursor:pointer;transition:opacity .15s ease}}.claim-trigger:hover{{opacity:.88}}.claim-backdrop{{position:fixed;inset:0;z-index:100;background:rgba(10,14,18,.72);backdrop-filter:blur(6px);display:grid;place-items:center;padding:20px}}.claim-backdrop[hidden]{{display:none}}.claim-dialog{{position:relative;width:min(780px,100%);max-height:92vh;overflow-y:auto;background:#fff;color:var(--ink);border-radius:14px;padding:36px;box-shadow:0 40px 90px -20px rgba(0,0,0,.55)}}.claim-close{{position:absolute;top:16px;right:18px;width:36px;height:36px;border-radius:50%;border:1px solid var(--line);background:#fff;color:var(--ink);font-size:22px;line-height:1;cursor:pointer;display:grid;place-items:center}}.claim-head h2{{font-size:clamp(26px,3.2vw,36px);margin:8px 0 8px;max-width:none}}.claim-head p{{margin:0;color:var(--muted);font-size:15px}}.claim-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:18px;margin-top:26px}}.claim-tier{{border:1px solid var(--line-strong);border-radius:10px;padding:24px;display:flex;flex-direction:column;background:var(--surface)}}.claim-tier-featured{{background:#fff;border-color:var(--ink);box-shadow:0 16px 36px -22px rgba(0,0,0,.22)}}.claim-badge{{display:inline-block;font-size:11px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin-bottom:8px}}.claim-badge-accent{{color:var(--accent-text)}}.claim-tier h3{{font-size:22px;margin:0 0 8px}}.claim-price{{display:flex;align-items:baseline;gap:4px;margin-bottom:8px}}.claim-price strong{{font-family:var(--hf);font-size:38px;line-height:1}}.claim-price span{{color:var(--muted);font-size:14px}}.claim-desc{{margin:0 0 18px;color:var(--muted);font-size:13.5px;line-height:1.5}}.claim-list{{list-style:none;padding:0;margin:0 0 22px;display:grid;gap:9px;font-size:14px;flex:1}}.claim-list li:before{{content:'✓ ';color:var(--accent-text);font-weight:700}}.claim-btn{{width:100%;text-align:center}}.claim-steps{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-top:20px;padding:16px 18px;border:1px solid var(--line);border-radius:10px;background:var(--surface)}}.claim-step span{{display:inline-block;font-size:11px;font-weight:700;letter-spacing:.08em;color:var(--accent-text);margin-bottom:4px}}.claim-step strong{{display:block;font-size:13.5px;line-height:1.3;margin-bottom:2px}}.claim-step small{{display:block;font-size:12px;color:var(--muted);line-height:1.4}}.claim-fab{{position:fixed;right:24px;bottom:24px;z-index:80;display:inline-flex;align-items:center;gap:9px;background:#0a0e12;color:#fff;border:1px solid rgba(255,255,255,.16);border-radius:999px;padding:11px 18px;font:inherit;font-size:13px;font-weight:700;cursor:pointer;box-shadow:0 14px 34px -8px rgba(0,0,0,.45);opacity:0;transform:translateY(14px);pointer-events:none;transition:opacity .22s ease,transform .22s ease,background .15s ease}}.claim-fab.is-visible{{opacity:1;transform:translateY(0);pointer-events:auto}}.claim-fab:hover{{background:#1b222a}}.claim-fab-dot{{width:8px;height:8px;border-radius:50%;background:#34c759;flex:none}}@media(max-width:768px){{.claim-steps{{grid-template-columns:1fr}}.claim-fab{{display:none}}}}.claim-foot{{margin:16px 0 0;text-align:center;font-size:12px;color:var(--muted)}}
@media(max-width:1020px){{.nav-links{{display:none}}.nav-cta{{margin-left:auto}}.ind-hero-grid,.ind-dossier,.ind-process-grid,.soft-hero-grid,.soft-about-grid,.hero-color-split,.arch-swiss-main,.arch-index,.split,.cta-grid,.faq-split,.rating-band{{grid-template-columns:1fr;gap:40px}}.split-block-copy,.arch-swiss-copy{{padding:56px 24px;border-right:0}}.split-block-media{{min-height:360px}}.arch-index-left{{position:static}}.ed-menu-grid,.ed-notes-grid,.arch-quote-grid,.ind-quote-grid,.ind-svc-grid,.clean-svc-grid,.soft-svc-grid,.clean-steps-row{{grid-template-columns:1fr}}.reviews{{grid-template-columns:1fr}}.grid{{grid-template-columns:repeat(2,minmax(0,1fr))}}.bento-grid .featured-service{{grid-column:span 2}}.steps{{grid-template-columns:1fr}}.areas-layout.with-map{{grid-template-columns:1fr}}.areas-layout.with-map .map{{aspect-ratio:4/3}}.areas-layout:not(.with-map) .area-grid{{grid-template-columns:repeat(2,minmax(0,1fr))}}}}
@media(max-width:680px){{.wrap{{width:calc(100% - 32px)}}.wordmark{{font-size:16px;max-width:210px}}.monogram{{width:30px;height:30px;font-size:11px}}.logo-chip img{{height:52px;max-width:190px}}.hero-light-wash.has-photo:after{{background:linear-gradient(180deg,rgba(247,247,245,.94) 0%,rgba(247,247,245,.85) 60%,rgba(247,247,245,.5) 100%)}}.wash-inner{{padding:64px 0}}.lead{{font-size:16.5px}}.btn-lg{{width:100%}}.arch-ledger-grid,.ind-stat-grid,.clean-stats-card{{grid-template-columns:1fr 1fr}}.stat{{padding:18px}}.section{{padding:72px 0}}.head,.ind-sec-header{{display:block}}.head p,.ind-sec-header p{{margin-top:14px}}.grid{{grid-template-columns:1fr}}.bento-grid .featured-service,.bento-grid .wide-service{{grid-column:span 1}}.bento-grid .wide-service{{display:flex;padding:26px}}.featured{{padding:30px}}.score.big strong{{font-size:80px}}.foot{{grid-template-columns:1fr 1fr}}.foot>div:first-child{{grid-column:1/-1}}.mobile-call{{display:block}}.site-footer{{padding-bottom:100px}}.ed-banner{{aspect-ratio:16/10}}.about-panel,.ind-hero-sub{{display:none}}.form-row{{grid-template-columns:1fr}}.area-grid,.areas-layout:not(.with-map) .area-grid{{grid-template-columns:1fr}}.lead-form{{padding:22px}}}}
"""

    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<meta name="robots" content="noindex,nofollow,noarchive" />
<meta name="referrer" content="no-referrer" />
<title>{name} | {_safe(category_raw)} in {location or city}</title>
<meta name="description" content="{name}, {category_lower} in {location or city}. {_safe(services_kicker)}, areas served, reviews and how to get in touch." />
<link rel="preconnect" href="https://fonts.googleapis.com" />
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?{spec['font_query']}&amp;display=swap" />
<script type="application/ld+json">{_schema_json(source, services, areas, address_raw or None, faqs)}</script>
<style>{css}</style>
</head>
<body class="style-{style}">
{concept_bar}
{hero}
{stats_strip}
<main>
{main_sections}
</main>
{footer}
{mobile_call}
<script>document.querySelectorAll("form.lead-form").forEach(function(f){{f.addEventListener("submit",function(e){{e.preventDefault();f.querySelector(".form-note").hidden=false;f.querySelector("button").disabled=true;}});}});</script>
{claim_modal}
<script>(function(){{var m=document.getElementById("claim-modal"),c=document.getElementById("close-claim-modal"),f=document.getElementById("claim-fab");if(!m)return;document.querySelectorAll("[data-open-claim]").forEach(function(b){{b.addEventListener("click",function(){{m.hidden=false;}});}});if(c)c.addEventListener("click",function(){{m.hidden=true;}});m.addEventListener("click",function(e){{if(e.target===m)m.hidden=true;}});document.addEventListener("keydown",function(e){{if(e.key==="Escape")m.hidden=true;}});if(f){{var sync=function(){{f.classList.toggle("is-visible",window.scrollY>260);}};window.addEventListener("scroll",sync,{{passive:true}});sync();}}}})();</script>
</body>
</html>'''
