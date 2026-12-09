"""v4 demo homepage: five genuinely distinct hero & page architectures + Local SEO/AEO/GEO schema.

Facts on the page come only from the prospect's Google listing, its reviews,
its own website and what the operator confirmed in the builder. Nothing here
states licences, years in business, guarantees, prices or response times.
"""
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
    ("bold", "Full-bleed light-wash photo hero with condensed heavy display type and bento service grid. Built for trades and auto."),
    ("clean", "50/50 solid brand-block split hero with edge-to-edge photography and clinical clarity. Suits dental, legal and offices."),
    ("soft", "Full-bleed warm-mist editorial photo hero with classic Fraunces serif display type. Suits chiropractors, med spas, wellness and real estate."),
    ("editorial", "Magazine hospitality masthead with centered serif display type, 2-column hairline menu index and centered pull-quote. Built for restaurants."),
    ("architectural", "Swiss architectural split hero on crisp white canvas with hairline grid framing, metric ledger and sticky-left capabilities index."),
)
V4_TEMPLATE_OPTIONS = [
    {
        "key": V4_KEY,
        "name": "Premium homepage (recommended)",
        "description": (
            "Agency-grade homepage with a distinct hero & layout architecture matched to the niche, "
            "brand logo & colour extraction, Local SEO/AEO/GEO schema, real hours, map and Google reviews."
        ),
    },
    *(
        {
            "key": f"{V4_KEY}-{style}",
            "name": f"Premium homepage: {STYLES[style]['label']} style",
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


def hours_rows(hours: dict[str, Any] | None) -> list[tuple[str, str]]:
    lines = (hours or {}).get("weekdayDescriptions") or []
    days: list[tuple[str, str]] = []
    for line in lines:
        if not isinstance(line, str) or ":" not in line:
            continue
        day, value = line.split(":", 1)
        short = _DAY_SHORT.get(day.strip().lower())
        if short:
            days.append((short, " ".join(value.replace("\u202f", " ").replace("\u2009", " ").split())))
    if len(days) != 7:
        return []
    rows: list[tuple[str, str]] = []
    start = 0
    for index in range(1, 8):
        if index == 7 or days[index][1] != days[start][1]:
            label = days[start][0] if index - 1 == start else f"{days[start][0]}–{days[index - 1][0]}"
            rows.append((label, days[start][1]))
            start = index
    return rows


def hours_summary(rows: list[tuple[str, str]]) -> str | None:
    if not rows:
        return None
    if len(rows) == 1 and "24 hours" in rows[0][1].lower():
        return "Open 24/7"
    days: list[bool] = []
    for label, value in rows:
        first, _, last = label.partition("–")
        names = list(_DAY_SHORT.values())
        span = names.index(last or first) - names.index(first) + 1
        days.extend([value.lower() != "closed"] * span)
    open_days = [name for name, is_open in zip(_DAY_SHORT.values(), days) if is_open]
    if not open_days:
        return None
    if len(open_days) == 7:
        return "Open 7 days"
    first_open = days.index(True)
    last_open = len(days) - 1 - days[::-1].index(True)
    if all(days[first_open:last_open + 1]):
        return f"Open {open_days[0]}–{open_days[-1]}" if len(open_days) > 1 else f"Open {open_days[0]}"
    return f"Open {len(open_days)} days a week"


def _hero_hours_line(rows: list[tuple[str, str]], open_line: str | None) -> str | None:
    if rows:
        if len(rows) == 1 and "24 hours" in rows[0][1].lower():
            return "Open 24 hours · 7 days a week"
        first_open = next(((d, v) for d, v in rows if v.lower() != "closed"), None)
        if first_open:
            day_lbl, val = first_open
            if "24 hours" in val.lower():
                return f"Open 24 hours ({day_lbl})"
            val_clean = re.sub(r"^open\s+", "", val, flags=re.I)
            return f"Hours {day_lbl} {val_clean}"
    return open_line


def _schema_opening_hours(hours: dict[str, Any] | None) -> list[dict[str, Any]]:
    specs: list[dict[str, Any]] = []
    for line in (hours or {}).get("weekdayDescriptions") or []:
        if not isinstance(line, str) or ":" not in line:
            continue
        day_raw, val = line.split(":", 1)
        day_name = _DAY_SCHEMA.get(day_raw.strip().lower())
        cleaned = " ".join(val.replace("\u202f", " ").replace("\u2009", " ").split())
        if not day_name or "closed" in cleaned.lower():
            continue
        if "24 hours" in cleaned.lower():
            specs.append({"@type": "OpeningHoursSpecification", "dayOfWeek": day_name, "opens": "00:00", "closes": "23:59"})
            continue
        parts = re.split(r"\s*[–—-]\s*", cleaned, maxsplit=1)
        if len(parts) == 2:
            specs.append({
                "@type": "OpeningHoursSpecification",
                "dayOfWeek": day_name,
                "opens": parts[0].strip(),
                "closes": parts[1].strip(),
            })
    return specs


def _safe(value: object) -> str:
    return escape(str(value or ""), quote=True)


def _phone_href(phone: str | None) -> str:
    if not phone:
        return "#contact"
    digits = "".join(ch for ch in phone if ch.isdigit() or ch == "+")
    return f"tel:{digits}" if digits else "#contact"


def _join(items: list[str], limit: int) -> str:
    items = items[:limit]
    if len(items) <= 2:
        return " and ".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def _article(word: str) -> str:
    return "an" if word[:1].lower() in "aeiou" else "a"


def _possessive(name: str) -> str:
    return f"{name}'" if name.endswith("s") else f"{name}'s"


def _monogram(name: str) -> str:
    stop = {"the", "and", "inc", "llc", "co", "corp", "company", "of", "at"}
    words = [w for w in re.findall(r"[A-Za-z0-9]+", name) if w.lower() not in stop]
    if not words:
        return (name[:1] or "B").upper()
    if len(words) == 1:
        return words[0][:2].upper()
    return (words[0][0] + words[1][0]).upper()


def _lower_phrase(text: str) -> str:
    if len(text.split()) == 1:
        return text
    return " ".join(
        word if (word.isupper() and len(word) > 1) or any(ch.isupper() for ch in word[1:]) else word.lower()
        for word in text.split()
    )


def _excerpt(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(" ,.;:-") + "…"


def _quote_excerpt(text: str, limit: int = 260, floor: int = 140) -> str:
    if len(text) <= limit:
        return text
    window = text[:limit]
    ends = [m.end() for m in re.finditer(r"[.!?](?=\s)", window) if m.end() >= floor]
    if ends:
        return window[:ends[-1]]
    return _excerpt(text, limit)


def _lead_form(
    form_id: str,
    *,
    title: str,
    button: str,
    services: list[str],
    unit: str,
    profile: str | None = None,
    dark: bool = False,
) -> str:
    options = "".join(f"<option>{_safe(s)}</option>" for s in services[:6])
    is_hospitality = profile == "restaurant"
    sub = (
        "Ask about a table, private dinner or group gathering."
        if is_hospitality else "Leave your details and get a direct call back."
    )
    select_label = "Inquiry type" if is_hospitality else f"{unit.capitalize()} needed"
    details_placeholder = (
        "Preferred date, guest count or event details"
        if is_hospitality else "A few words about what you need"
    )
    return (
        f'<form class="lead-form{" on-dark" if dark else ""}" id="{form_id}" action="#" autocomplete="off">'
        f'<div class="form-head"><h3>{_safe(title)}</h3><p class="form-sub">{_safe(sub)}</p></div>'
        f'<div class="form-row">'
        f'<label>Name<input name="name" type="text" required placeholder="Your name" /></label>'
        f'<label>Phone<input name="phone" type="tel" required placeholder="(555) 555-5555" /></label>'
        f'</div>'
        f'<label>{_safe(select_label)}<select name="service">{options}<option>Something else</option></select></label>'
        f'<label>Details <span>(optional)</span><textarea name="details" rows="3" placeholder="{_safe(details_placeholder)}"></textarea></label>'
        f'<button class="btn btn-accent" type="submit">{_safe(button)}</button>'
        f'<p class="form-note" hidden>This is a concept website, so nothing was sent. On the live site, this request would go straight to the business.</p>'
        f'</form>'
    )


def _area_line(index: int, town: str, services: list[str], audience: str, profile: str | None = None) -> str:
    if profile == "restaurant":
        lines = (
            f"Welcoming {audience} from {town} for dinner, drinks and private gatherings.",
            f"A short drive from {town} for evening tables, takeout and group celebrations.",
            f"Hosting {audience} across {town} and nearby neighborhoods.",
        )
        return lines[index % len(lines)]
    picks = list(dict.fromkeys(services[(index + offset) % len(services)] for offset in range(min(2, len(services)))))
    first = _lower_phrase(picks[0])
    second = _lower_phrase(picks[1]) if len(picks) > 1 else None
    if second is None:
        return f"{first[:1].upper() + first[1:]} for {audience} in {town}."
    lines = (
        f"{first[:1].upper() + first[1:]} and {second} for {audience} in {town}.",
        f"Help across {town}, from {first} to {second}.",
        f"Serving {town} {audience} with {first}, {second} and more.",
    )
    return lines[index % len(lines)]


def _featured_review(cards: list[dict[str, str]]) -> dict[str, str]:
    def score(card: dict[str, str]) -> float:
        text = card["text"]
        letters = [ch for ch in text if ch.isalpha()]
        caps = sum(ch.isupper() for ch in letters) / max(1, len(letters))
        fits = len(_quote_excerpt(text)) == len(text)
        return abs(min(len(text), 400) - 220) + (0 if fits else 60) + (150 if caps > 0.2 else 0)
    return min(cards, key=score)


def _schema_json(
    source: dict[str, Any],
    services: list[str],
    areas: list[str],
    address: str | None,
    faqs: list[tuple[str, str]] | None = None,
) -> str:
    raw_key = str(source.get("vertical") or source.get("primary_type") or "").lower().replace(" ", "_")
    schema_type = (
        "Restaurant" if source.get("niche_profile") == "restaurant"
        else _SCHEMA_TYPE_MAP.get(raw_key, "LocalBusiness")
    )
    biz: dict[str, Any] = {
        "@type": schema_type,
        "@id": "#business",
        "name": source.get("name"),
    }
    if source.get("phone"):
        biz["telephone"] = source["phone"]
    if source.get("google_maps_uri"):
        biz["hasMap"] = source["google_maps_uri"]
    if address or source.get("city") or source.get("state"):
        addr_obj: dict[str, Any] = {"@type": "PostalAddress"}
        if source.get("street"):
            addr_obj["streetAddress"] = source["street"]
        elif address:
            addr_obj["streetAddress"] = address
        if source.get("city"):
            addr_obj["addressLocality"] = source["city"]
        if source.get("state"):
            addr_obj["addressRegion"] = source["state"]
        biz["address"] = addr_obj
    if areas:
        biz["areaServed"] = [{"@type": "City", "name": area} for area in areas[:8]]
    if services:
        biz["knowsAbout"] = services[:6]
        biz["hasOfferCatalog"] = {
            "@type": "OfferCatalog",
            "name": f"{source.get('primary_type_display') or 'Core'} Offerings",
            "itemListElement": [
                {"@type": "Offer", "itemOffered": {"@type": "Service", "name": s}}
                for s in services[:6]
            ],
        }
    hours_specs = _schema_opening_hours(source.get("hours"))
    if hours_specs:
        biz["openingHoursSpecification"] = hours_specs

    graph: list[dict[str, Any]] = [biz]
    if faqs:
        graph.append({
            "@type": "FAQPage",
            "mainEntity": [
                {
                    "@type": "Question",
                    "name": q,
                    "acceptedAnswer": {"@type": "Answer", "text": a},
                }
                for q, a in faqs
            ],
        })
    payload = {"@context": "https://schema.org", "@graph": graph}
    return json.dumps(payload, separators=(",", ":")).replace("<", "\\u003c").replace(">", "\\u003e")


def _review_cards(reviews: list[dict[str, Any]]) -> list[dict[str, str]]:
    cards = []
    for review in reviews:
        author = str(review.get("author") or "").strip()
        text = " ".join(str(review.get("text") or "").split())
        if not author or not text:
            continue
        cards.append({
            "author": author,
            "initial": author[:1].upper(),
            "photo": str(review.get("author_photo") or ""),
            "author_url": str(review.get("author_url") or ""),
            "url": str(review.get("url") or ""),
            "date": str(review.get("date") or ""),
            "rating": str(int(review.get("rating") or 5)),
            "text": text,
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
    if audience == "homeowners" and any(k in raw_type_hint for k in ("commercial", "sign")):
        audience = "business owners"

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

    # --- restrained agency navbar (clean links + plain phone number, zero clutter)
    logo_url = _safe(brand.get("logo_url"))
    if logo_url:
        chip = "logo-chip dark" if brand.get("logo_on_dark") else "logo-chip"
        brand_mark = f'<a class="{chip}" href="#top"><img src="{logo_url}" alt="{name}" /></a>'
    else:
        mono = _safe(_monogram(name_raw))
        brand_mark = (
            f'<a class="wordmark" href="#top">'
            f'<span class="monogram" aria-hidden="true">{mono}</span>'
            f'<span class="wordmark-text">{name}</span></a>'
        )

    review_cards = _review_cards(source.get("reviews") or [])
    services_nav_label = "Dining" if is_restaurant else ("Capabilities" if style == "architectural" else f"{unit.capitalize()}s")
    areas_nav_label = "Location" if is_restaurant else "Areas"
    nav_links = [
        ("#services", services_nav_label),
        ("#about", "Story" if is_restaurant else "About"),
        *([("#reviews", "Reviews")] if review_cards or has_rating else []),
        ("#contact", "Visit" if is_restaurant else "Contact"),
    ]
    nav = "".join(f'<a href="{href}">{_safe(label)}</a>' for href, label in nav_links)
    nav_phone = f'<a class="nav-phone" href="{call_href}">{phone}</a>' if phone else f'<a class="nav-phone" href="#contact">{cta_label}</a>'
    header = (
        f'<header class="site-header"><div class="wrap nav">{brand_mark}'
        f'<nav class="nav-links">{nav}</nav>{nav_phone}</div></header>'
    )

    # --- stats data -----------------------------------------------------------
    stats: list[tuple[str, str]] = []
    if rating_text:
        stats.append((f'{rating_text}<small>★</small>', "Google rating"))
    if reviews_text:
        stats.append((reviews_text, "Google reviews"))
    if open_line:
        stats.append((_safe(open_line.removeprefix("Open ")), "Hours" if is_restaurant else "Open"))
    if len(areas) > 1 and not is_restaurant:
        stats.append((str(len(areas[:8])), "Towns served"))
    elif is_restaurant and city_raw:
        stats.append((city, "Location"))
    if len(stats) < 4:
        stats.append((str(len(services[:6])), "Menus & events" if is_restaurant else f"{unit.capitalize()}s"))
    stats = stats[:4]
    stats_markup = "".join(f'<div class="stat"><strong>{value}</strong><span>{label}</span></div>' for value, label in stats)

    # --- FIVE DISTINCT HERO ARCHITECTURES -------------------------------------
    hours_dot = (
        f'<span class="hours-pill"><span class="live-dot" aria-hidden="true"></span>{_safe(hero_hours)}</span>'
        if hero_hours else ""
    )
    eyebrow_simple = f'<div class="hero-kicker">{_safe(category_raw)} in {city}</div>'

    if style == "clean":
        # 50/50 Solid Brand-Block Split Hero (Fernbrook Dental archetype)
        right_media = (
            f'<div class="split-block-media"><img src="{hero_image}" alt="{name}, {category_lower}" loading="eager" /></div>'
            if hero_image else
            f'<div class="split-block-media split-block-fallback"><div class="fallback-icon">{icon_svg(icon_name(services[0]), size=42)}</div>'
            f'<strong>{_safe(services[0])}</strong><span>{location or city}</span></div>'
        )
        hero = (
            f'{header}<section class="hero hero-color-split" id="top">'
            f'<div class="split-block-copy">{eyebrow_simple}<h1>{headline}</h1>'
            f'<p class="lead">{subheadline}</p>'
            f'<div class="hero-action-row"><a class="btn btn-white btn-lg" href="#contact">{cta_label}</a>{hours_dot}</div>'
            f'</div>{right_media}</section>'
        )
        stats_strip = '<div class="stats-spacer"></div>'
    elif style == "bold":
        # Full-Bleed Light-Wash Photo Hero + Condensed Heavy Type (Truepour Concrete archetype)
        photo = f'<img class="wash-bg" src="{hero_image}" alt="{name}, {category_lower}" loading="eager" />' if hero_image else ""
        hero = (
            f'{header}<section class="hero hero-light-wash{" has-photo" if hero_image else ""}" id="top">{photo}'
            f'<div class="wrap wash-inner"><div class="wash-copy">{eyebrow_simple}<h1>{headline}</h1>'
            f'<p class="lead">{subheadline}</p>'
            f'<div class="hero-action-row"><a class="btn btn-dark btn-lg" href="#contact">{cta_label}</a>{hours_dot}</div>'
            f'</div></div></section>'
        )
        stats_strip = (
            f'<div class="ledger-bar"><div class="wrap arch-ledger-grid" style="--n:{len(stats)}">{stats_markup}</div></div>'
            if len(stats) >= 2 else '<div class="stats-spacer"></div>'
        )
    elif style == "soft":
        # Full-Bleed Warm-Mist Editorial Photo Hero + Classic Serif (Tallgrass Chiropractic archetype)
        photo = f'<img class="wash-bg" src="{hero_image}" alt="{name}, {category_lower}" loading="eager" />' if hero_image else ""
        hero = (
            f'{header}<section class="hero hero-warm-mist{" has-photo" if hero_image else ""}" id="top">{photo}'
            f'<div class="wrap wash-inner"><div class="wash-copy">{eyebrow_simple}<h1>{headline}</h1>'
            f'<p class="lead">{subheadline}</p>'
            f'<div class="hero-action-row"><a class="btn btn-ink btn-lg" href="#contact">{cta_label}</a>{hours_dot}</div>'
            f'</div></div></section>'
        )
        stats_strip = '<div class="stats-spacer"></div>'
    elif style == "architectural":
        # Swiss Architectural Split: crisp white hairline grid left + full-bleed architectural frame right + bottom metric ledger
        right_arch_media = (
            f'<div class="arch-split-media"><img src="{hero_image}" alt="{name}, {category_lower}" loading="eager" /></div>'
            if hero_image else
            f'<div class="arch-split-media arch-split-monolith">'
            f'<div class="arch-mono-meta"><span>01 / {_safe(services[0])}</span>{icon_svg(icon_name(services[0]), size=28)}</div>'
            f'<div class="arch-mono-title"><strong>{name}</strong><span>{location or city}</span></div></div>'
        )
        ledger = (
            f'<div class="arch-ledger"><div class="wrap arch-ledger-grid" style="--n:{len(stats)}">{stats_markup}</div></div>'
            if len(stats) >= 2 else '<div class="stats-spacer"></div>'
        )
        hero = (
            f'{header}<section class="hero hero-arch-swiss" id="top">'
            f'<div class="arch-swiss-main">'
            f'<div class="arch-swiss-copy"><div class="kicker" style="margin-bottom:18px">{_safe(category_raw)} · {city}</div>'
            f'<h1>{headline}</h1><p class="lead">{subheadline}</p>'
            f'<div class="hero-action-row"><a class="btn btn-dark btn-lg" href="#contact">{cta_label}</a>'
            f'<a class="btn btn-outline btn-lg" href="#services">View capabilities</a></div>'
            f'{f"<div class=arch-hours>{hours_dot}</div>" if hours_dot else ""}'
            f'</div>{right_arch_media}</div>{ledger}</section>'
        )
        stats_strip = ""
    else:
        # Editorial Hospitality Masthead (Restaurants)
        meta_items = []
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

    # --- services / capabilities / menus (3 distinct structural layouts) ------
    services_kicker = "Menus & experiences" if is_restaurant else ("Capabilities" if style == "architectural" else f"{_safe(unit.capitalize())}s")
    cat_clean = re.sub(rf"\s+{re.escape(unit)}s?$", "", category_raw, flags=re.I).strip() or category_raw
    services_heading = (
        f"At the table at {name}" if is_restaurant else f"{_safe(cat_clean)} {_safe(unit)}s in {city}"
    )
    services_intro = (
        f"From daily service to private gatherings, here is what {name} offers. Have a question for the team? Call ahead."
        if is_restaurant else f"Here’s what {name} can help with. Don’t see what you need? Just ask."
    )

    if style == "editorial":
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
    else:
        cards = []
        use_bento = len(services[:6]) >= 5 and style == "bold"
        for index, service in enumerate(services[:6]):
            blurb = blurbs.get(service) or describe_service(service, index, unit, profile)
            featured_cls = (
                " featured-service" if (use_bento and index == 0)
                else " wide-service" if (use_bento and len(services[:6]) == 6 and index == 5)
                else ""
            )
            action_prompt = f"Ask about this {_safe(unit)}"
            cards.append(
                f'<article class="card service{featured_cls}">'
                f'<div class="service-top"><div class="icon">{icon_svg(icon_name(service))}</div>'
                f'<span class="service-idx">{index + 1:02d}</span></div>'
                f'<div class="service-copy"><h3>{_safe(service)}</h3><p>{_safe(blurb)}</p></div>'
                f'<a class="more" href="{call_href}">{action_prompt} <span aria-hidden="true">→</span></a></article>'
            )
        cols = 3 if len(cards) >= 3 else len(cards)
        services_section = (
            f'<section class="section" id="services"><div class="wrap"><div class="head">'
            f'<div><div class="kicker">{services_kicker}</div><h2>{services_heading}</h2></div>'
            f'<p>{services_intro}</p></div>'
            f'<div class="grid services-grid{" bento-grid" if use_bento else ""}" style="--cols:{cols}">{"".join(cards)}</div></div></section>'
        )

    # --- about / story --------------------------------------------------------
    if content.get("about"):
        about_text = content["about"]
    elif is_restaurant:
        about_text = (
            f"{name_raw} welcomes {audience} in {city_raw} for {_join([_lower_phrase(s) for s in services[:3]], 3)}. "
            f"Whether you are stopping in for an evening table, ordering ahead or planning a group dinner, "
            f"reach out directly with any questions."
        )
    else:
        about_text = (
            f"{name_raw} is {_article(category_raw)} {category_raw.lower()} serving {_join(areas, 4)}. "
            f"Whether you need {_join([_lower_phrase(s) for s in services[:3]], 3)}"
            f" or something else, start with a quick call to talk through your {engagement}."
        )
    points = [f"Located in {location or city}" if is_restaurant else f"Serving {_join(areas, 4)}"]
    if has_rating:
        points.append(f"Rated {rating_text} by {reviews_text} {audience} on Google")
    if open_line:
        points.append(open_line)
    points.append(f"Call {phone_raw} to connect directly" if phone_raw else f"{copy['cta']} to get started")
    point_markup = "".join(f'<li>{icon_svg("check", size=20)}<span>{_safe(p)}</span></li>' for p in points)

    if feature_image and gallery_extra:
        about_visual = (
            f'<div class="about-visual about-collage">'
            f'<img class="img-main" src="{feature_image}" alt="{name}" loading="lazy" />'
            f'<img class="img-inset" src="{gallery_extra}" alt="{name} detail" loading="lazy" />'
            f'</div>'
        )
    elif feature_image:
        about_visual = f'<div class="about-visual"><img src="{feature_image}" alt="{name} at work" loading="lazy" /></div>'
    else:
        tiles = "".join(
            f'<div class="tile"><span>{icon_svg(icon_name(s), size=26)}</span><b>{_safe(s)}</b></div>'
            for s in services[:6]
        )
        about_visual = f'<div class="about-visual about-panel"><div class="tiles">{tiles}</div></div>'

    about_kicker = "The experience" if is_restaurant else "About"
    about_heading = (
        f"A neighborhood table in {city}." if is_restaurant else f"Local {category_lower} for {city} and nearby."
    )
    about_section = (
        f'<section class="section alt" id="about"><div class="wrap split">{about_visual}'
        f'<div><div class="kicker">{about_kicker}</div><h2>{about_heading}</h2>'
        f'<p class="body">{_safe(about_text)}</p><ul class="checks">{point_markup}</ul>'
        f'<a class="btn btn-accent" href="{call_href}">{call_cta_label}</a></div></div></section>'
    )

    # --- reviews --------------------------------------------------------------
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

        if style == "editorial":
            rest_notes = "".join(
                f'<article class="ed-note"><div class="stars">{star_string(int(c["rating"]))}</div>'
                f'<p>“{_safe(_excerpt(c["text"], 220))}”</p>{who(c)}</article>'
                for c in rest
            )
            reviews_section = (
                f'<section class="section ed-reviews" id="reviews"><div class="wrap">'
                f'<div class="ed-quote-hero"><div class="kicker">Guest impressions · {rating_text} ★ ({reviews_text})</div>'
                f'<blockquote>“{_safe(_quote_excerpt(feature["text"]))}”</blockquote>{who(feature)}</div>'
                f'{f"<div class=ed-notes-grid>{rest_notes}</div>" if rest_notes else ""}'
                f'<p class="after ed-center">{all_link}</p></div></section>'
            )
        elif style == "architectural":
            all_three = [feature, *rest]
            arch_quotes = "".join(
                f'<article class="arch-quote"><div class="stars">{star_string(int(c["rating"]))}</div>'
                f'<p>“{_safe(_excerpt(c["text"], 240))}”</p>{who(c)}</article>'
                for c in all_three
            )
            reviews_section = (
                f'<section class="section" id="reviews"><div class="wrap"><div class="head">'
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
            f'<section class="section" id="reviews"><div class="wrap rating-band"><div class="score big">'
            f'<strong>{rating_text}</strong><span><span class="stars">{stars}</span>{reviews_text} Google reviews</span></div>'
            f'<div><h2>Rated {rating_text} by {_safe(audience)} on Google.</h2><p class="body">{all_link}</p></div></div></section>'
        )

    # --- process --------------------------------------------------------------
    if is_restaurant and style == "editorial":
        process_section = ""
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
        sec_cls = "section arch-process" if style == "architectural" else "section dark"
        process_section = (
            f'<section class="{sec_cls}"><div class="wrap"><div class="kicker">Getting started</div>'
            f'<h2>Simple from the first call.</h2><div class="steps">{steps_markup}</div></div></section>'
        )

    # --- areas + map ----------------------------------------------------------
    chips = "".join(f'<li>{icon_svg("pin", size=16)}{_safe(a)}</li>' for a in areas[:8])
    map_markup = ""
    if address_raw:
        query = quote_plus(f"{name_raw}, {address_raw}")
        map_markup = (
            f'<div class="map"><iframe title="Map to {name}" loading="lazy" referrerpolicy="no-referrer-when-downgrade" '
            f'src="https://maps.google.com/maps?q={_safe(query)}&amp;z=13&amp;output=embed"></iframe></div>'
        )
    if len(areas) > 1:
        area_cards = "".join(
            f'<article class="area-card"><div class="area-top">{icon_svg("pin", size=18)}'
            f'<h3>{("Guests from " + _safe(town)) if is_restaurant else (_safe(category_raw) + " in " + _safe(town))}</h3></div>'
            f'<p>{_safe(_area_line(index, town, services, audience, profile))}</p>'
            f'<a class="more" href="{call_href}">{("Directions & info" if is_restaurant else "Call about " + _safe(town))} <span aria-hidden="true">→</span></a></article>'
            for index, town in enumerate(areas[:6])
        )
        more = areas[6:8]
        more_line = f'<p class="area-more">Also welcoming {audience} from {_safe(_join(more, 2))}.</p>' if more else ""
        area_kicker = "Location & neighborhoods" if is_restaurant else "Areas served"
        area_title = (
            f"Welcoming guests from {_safe(', '.join(areas[:3]))} and nearby." if (is_restaurant and len(areas) > 3)
            else f"Welcoming guests across {_safe(_join(areas, 3))}." if is_restaurant
            else f"Serving {_safe(', '.join(areas[:3]))} and nearby." if len(areas) > 3
            else f"Serving {_safe(_join(areas, 3))}."
        )
        area_intro = (
            f"{name} is located in {city} and welcomes {_safe(audience)} from {_safe(_join(areas, 8))}."
            if is_restaurant else
            f"{name} works with {_safe(audience)} across {_safe(_join(areas, 8))}. Not sure if you’re covered? Call and ask."
        )
        areas_section = (
            f'<section class="section alt" id="areas"><div class="wrap"><div class="head"><div>'
            f'<div class="kicker">{area_kicker}</div><h2>{area_title}</h2></div>'
            f'<p>{area_intro}</p></div>'
            f'<div class="areas-layout{" with-map" if map_markup else ""}">{map_markup}'
            f'<div class="area-grid">{area_cards}</div></div>{more_line}</div></section>'
        )
    else:
        solo_heading = f"Find {name} in {city}." if is_restaurant else f"Serving {city} and nearby communities."
        solo_body = (
            address if (is_restaurant and address) else "Not sure if you’re covered? Call and ask."
        )
        areas_section = (
            f'<section class="section alt" id="areas"><div class="wrap {"split" if map_markup else "areas-solo"}">'
            f'<div><div class="kicker">{"Location" if is_restaurant else "Areas served"}</div><h2>{solo_heading}</h2>'
            f'<p class="body">{solo_body}</p><ul class="chips">{chips}</ul></div>{map_markup}</div></section>'
        )

    # --- faq ------------------------------------------------------------------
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
            (f"What {unit}s does {name_raw} offer?", f"{_join(services, 6)}. Ask about anything not listed."),
            ("How do I get started?",
             f"Call {phone_raw} to talk through your {engagement} and the next step." if phone_raw
             else f"Get in touch to talk through your {engagement} and the next step."),
        ]
    if hours:
        faqs.append((f"What are {_possessive(name_raw)} hours?", "; ".join(f"{d}: {v}" for d, v in hours) + "."))
    faq_markup = "".join(f"<details><summary>{_safe(q)}</summary><p>{_safe(a)}</p></details>" for q, a in faqs)
    faq_section = (
        f'<section class="section" id="faq"><div class="wrap split faq-split"><div><div class="kicker">FAQ</div>'
        f'<h2>Quick answers before you {"visit" if is_restaurant else "call"}.</h2></div><div class="faq">{faq_markup}</div></div></section>'
    )

    # --- contact --------------------------------------------------------------
    hours_markup = "".join(f"<li><span>{_safe(d)}</span><span>{_safe(v)}</span></li>" for d, v in hours)
    hours_card = (
        f'<div class="hours-card"><h3>{icon_svg("clock", size=20)}Hours</h3><ul>{hours_markup}</ul></div>'
        if hours else ""
    )
    contact_form = _lead_form("contact-form", title=copy["cta"], button=copy["cta"], services=services, unit=unit, profile=profile)
    contact_details = []
    if phone:
        contact_details.append(f'<a class="contact-line" href="{call_href}">{icon_svg("phone", size=20)}<span>{phone}</span></a>')
    if address:
        contact_details.append(f'<address class="contact-line">{icon_svg("pin", size=20)}<span>{address}</span></address>')
    elif location:
        contact_details.append(f'<div class="contact-line">{icon_svg("pin", size=20)}<span>{"Located in " if is_restaurant else "Serving "}{location}</span></div>')
    contact_heading = "Plan your table or event." if is_restaurant else "Ready when you are."
    contact_sub = (
        f"Reach out to {name} for table inquiries, takeout or private dining."
        if is_restaurant else f"Talk to {name} about your {_safe(engagement)}."
    )
    contact_section = (
        f'<section class="cta" id="contact"><div class="wrap cta-grid"><div><div class="kicker">{"Visit & contact" if is_restaurant else "Contact"}</div>'
        f'<h2>{contact_heading}</h2><p>{contact_sub}</p>'
        f'<div class="contact-lines">{"".join(contact_details)}</div>{hours_card}</div>'
        f'<div class="contact-form">{contact_form}</div></div></section>'
    )

    # --- footer ---------------------------------------------------------------
    foot_rating = f"<p>{stars} {rating_text} · {reviews_text} Google reviews</p>" if has_rating else ""
    foot_phone = f'<a class="foot-phone" href="{call_href}">{phone}</a>' if phone else ""
    foot_services = "".join(f"<li>{_safe(s)}</li>" for s in services[:6])
    foot_areas = "".join(f"<li>{_safe(a)}</li>" for a in areas[:6])
    footer = (
        f'<footer class="site-footer"><div class="wrap foot"><div><strong class="foot-name">{name}</strong>'
        f'<p>{_safe(category_raw)} · {location or city}</p>{foot_rating}{foot_phone}</div>'
        f'<div><h4>{services_kicker}</h4><ul>{foot_services}</ul></div>'
        f'<div><h4>{"Neighborhoods" if is_restaurant else "Areas"}</h4><ul>{foot_areas}</ul></div></div>'
        f'<div class="wrap foot-base"><span>© {date.today().year} {name}</span>'
        f'<span>Concept website by Lilos Growth. Not affiliated with or endorsed by {name}.</span></div></footer>'
    )
    mobile_call = f'<a class="mobile-call" href="{call_href}">{call_cta_label}</a>' if phone else ""

    if is_restaurant:
        main_sections = "\n".join(s for s in [
            services_section, reviews_section, about_section, areas_section, process_section, faq_section, contact_section
        ] if s)
    elif style == "architectural":
        main_sections = "\n".join(s for s in [
            services_section, reviews_section, process_section, about_section, areas_section, faq_section, contact_section
        ] if s)
    else:
        main_sections = "\n".join(s for s in [
            services_section, about_section, reviews_section, process_section, areas_section, faq_section, contact_section
        ] if s)

    launch_url = _safe(os.getenv("DEMO_CLAIM_LAUNCH_URL", "").strip())
    growth_url = _safe(os.getenv("DEMO_CLAIM_GROWTH_URL", "").strip())
    has_claim = bool(launch_url or growth_url)

    if has_claim:
        concept_bar = (
            f'<div class="concept concept-claim">'
            f'<span>Concept website prepared for {name} by Lilos Growth — launch on your domain for $99/mo.</span>'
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
:root{{--ink:{t['ink']};--ink-soft:{t['ink_soft']};--accent:{t['accent']};--surface:{t['surface']};--surface-alt:{t['surface_alt']};--dark:{t['dark']};--on-accent:{t['on_accent']};--accent-text:{t['accent_text']};--accent-dark:{t['accent_on_dark']};--accent-soft:{t['accent_soft']};--muted:{t['muted']};--line:{t['line']};--line-strong:{t['line_strong']};--muted-dark:{t['muted_on_dark']};--line-dark:{t['line_on_dark']};--hf:"{spec['heading_font']}",{heading_fallback};--bf:"{spec['body_font']}",ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;--hw:{spec['heading_weight']};--ht:{spec['heading_tracking']};--r:{spec['radius']};--rl:{spec['radius_lg']}}}
*{{box-sizing:border-box}}html{{scroll-behavior:smooth}}body{{margin:0;font-family:var(--bf);color:var(--ink);background:#fff;line-height:1.6;-webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}}a{{color:inherit;text-decoration:none}}address{{font-style:normal}}img{{display:block;max-width:100%}}h1,h2,h3{{font-family:var(--hf);font-weight:var(--hw);letter-spacing:var(--ht);line-height:1.04;margin:0;text-wrap:balance}}
.wrap{{width:min(1220px,calc(100% - 48px));margin:0 auto}}
.concept{{background:#0a0e12;color:#a8b3ba;text-align:center;font-size:12px;letter-spacing:.01em;padding:8px 14px;border-bottom:1px solid #ffffff12}}
.btn{{display:inline-flex;align-items:center;justify-content:center;gap:8px;padding:13px 24px;border-radius:var(--r);font-weight:600;font-size:15px;letter-spacing:-.01em;transition:transform .16s ease,opacity .16s ease;white-space:nowrap}}.btn:hover{{transform:translateY(-1px);opacity:.94}}.btn-lg{{padding:15px 28px;font-size:15px}}.btn-accent{{background:var(--accent);color:var(--on-accent)}}.btn-dark{{background:#14171a;color:#fff}}.btn-ink{{background:var(--ink);color:#fff}}.btn-white{{background:#fff;color:var(--ink)}}

/* --- RESTRAINED AGENCY HEADER --- */
.site-header{{position:sticky;top:0;z-index:30;padding:18px 0;background:rgba(255,255,255,.94);backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px);border-bottom:1px solid var(--line)}}
.nav{{display:flex;align-items:center;gap:32px}}.nav-links{{display:flex;gap:30px;margin-left:auto;font-weight:500;font-size:14.5px;color:var(--ink)}}.nav-links a{{opacity:.78;transition:opacity .15s ease}}.nav-links a:hover{{opacity:1}}
.nav-phone{{font-weight:600;font-size:14.5px;color:var(--ink);white-space:nowrap;padding-left:8px}}
.wordmark{{display:inline-flex;align-items:center;gap:11px;font-family:var(--bf);font-weight:700;font-size:17px;letter-spacing:-.02em;line-height:1.1;max-width:340px}}
.monogram{{width:34px;height:34px;border-radius:var(--r);background:var(--ink);color:#fff;display:grid;place-items:center;font-family:var(--bf);font-size:12px;font-weight:700;letter-spacing:.03em;flex:none}}
.logo-chip{{display:inline-flex;align-items:center;background:#fff;padding:6px 10px;border-radius:var(--r)}}.logo-chip.dark{{background:var(--dark);padding:8px 12px}}.logo-chip img{{height:68px;width:auto;max-width:260px;object-fit:contain}}

/* --- HERO SHARED ELEMENTS --- */
.hero-kicker{{font-size:13px;font-weight:500;letter-spacing:.01em;opacity:.82;margin-bottom:14px}}
.hero-action-row{{display:flex;align-items:center;flex-wrap:wrap;gap:20px;margin-top:32px}}
.hours-pill{{display:inline-flex;align-items:center;gap:8px;font-size:13.5px;font-weight:500;opacity:.88}}
.live-dot{{width:7px;height:7px;border-radius:50%;background:#34c759;flex:none}}
.kicker{{display:inline-flex;align-items:center;gap:8px;font-size:12px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--accent-text)}}
.lead{{font-size:18px;line-height:1.62;max-width:48ch;margin:0}}

/* --- HERO 1: CLEAN — 50/50 SOLID BRAND-BLOCK SPLIT (Fernbrook Dental) --- */
.hero-color-split{{display:grid;grid-template-columns:1fr 1fr;min-height:640px;background:var(--ink);color:#fff}}
.split-block-copy{{display:flex;flex-direction:column;justify-content:center;padding:84px 64px 84px max(24px,calc((100vw - 1220px)/2 + 24px))}}
.split-block-copy h1{{font-size:clamp(44px,5.2vw,68px);line-height:1.05;margin:0 0 22px;max-width:12ch}}
.split-block-copy .lead{{color:rgba(255,255,255,.84)}}
.split-block-copy .hours-pill{{color:rgba(255,255,255,.88)}}
.split-block-media{{position:relative;overflow:hidden;min-height:480px;background:var(--dark)}}
.split-block-media img{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}}
.split-block-fallback{{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;padding:48px;color:#fff}}
.fallback-icon{{width:76px;height:76px;border-radius:var(--r);background:var(--accent);color:var(--on-accent);display:grid;place-items:center}}

/* --- HERO 2: BOLD — FULL-BLEED LIGHT-WASH PHOTO + CONDENSED TYPE (Truepour Concrete) --- */
.hero-light-wash{{position:relative;min-height:660px;display:flex;align-items:center;overflow:hidden;background:var(--surface);color:var(--ink)}}
.wash-bg{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:center right}}
.hero-light-wash.has-photo:after{{content:"";position:absolute;inset:0;background:linear-gradient(90deg,#f7f7f5 0%,rgba(247,247,245,.95) 34%,rgba(247,247,245,.55) 58%,rgba(247,247,245,.04) 84%)}}
.wash-inner{{position:relative;z-index:2;padding:92px 0}}
.wash-copy{{max-width:560px}}
.hero-light-wash h1{{font-size:clamp(56px,7.2vw,96px);line-height:.95;letter-spacing:-.02em;margin:0 0 22px;max-width:11ch}}
.hero-light-wash .lead{{color:var(--muted);font-size:18px}}
.ledger-bar{{border-top:1px solid var(--line);border-bottom:1px solid var(--line);background:#fff}}

/* --- HERO 3: SOFT — FULL-BLEED WARM-MIST PHOTO + SERIF (Tallgrass Chiro) --- */
.hero-warm-mist{{position:relative;min-height:660px;display:flex;align-items:center;overflow:hidden;background:#f5f0e8;color:var(--ink)}}
.hero-warm-mist.has-photo:after{{content:"";position:absolute;inset:0;background:linear-gradient(90deg,#f5f0e8 0%,rgba(245,240,232,.93) 35%,rgba(245,240,232,.52) 60%,rgba(245,240,232,.05) 86%)}}
.hero-warm-mist h1{{font-size:clamp(46px,5.8vw,74px);line-height:1.05;margin:0 0 22px;max-width:13ch}}
.hero-warm-mist .lead{{color:var(--muted)}}

/* --- HERO 4: ARCHITECTURAL — SWISS HAIRLINE SPLIT + FULL-BLEED MEDIA --- */
.btn-outline{{border:1px solid var(--line-strong);color:var(--ink);background:#fff}}.btn-outline:hover{{border-color:var(--ink)}}
.hero-arch-swiss{{background:#fff}}
.arch-swiss-main{{display:grid;grid-template-columns:1.06fr .94fr;min-height:620px}}
.arch-swiss-copy{{display:flex;flex-direction:column;justify-content:center;padding:80px 64px 80px max(24px,calc((100vw - 1220px)/2 + 24px));border-right:1px solid var(--line)}}
.arch-swiss-copy h1{{font-size:clamp(42px,4.9vw,66px);line-height:1.03;letter-spacing:-.035em;margin:0 0 22px;max-width:13.5ch}}
.arch-swiss-copy .lead{{color:var(--muted);max-width:46ch}}
.arch-hours{{margin-top:26px;padding-top:20px;border-top:1px solid var(--line);color:var(--muted)}}
.arch-split-media{{position:relative;overflow:hidden;min-height:480px;background:var(--dark)}}
.arch-split-media img{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}}
.arch-split-monolith{{display:flex;flex-direction:column;justify-content:space-between;padding:48px;background:linear-gradient(155deg,var(--ink),var(--dark));color:#fff}}
.arch-mono-meta{{display:flex;justify-content:space-between;align-items:center;font-size:12px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--accent-dark)}}
.arch-mono-title strong{{display:block;font-family:var(--hf);font-size:34px;line-height:1.1;margin-bottom:6px}}.arch-mono-title span{{color:var(--muted-dark);font-size:14px}}

/* --- HERO 5: EDITORIAL HOSPITALITY MASTHEAD --- */
.style-editorial .site-header{{background:color-mix(in srgb,var(--surface) 94%,transparent)}}
.hero-editorial-masthead{{background:var(--surface);padding:64px 0 40px;border-bottom:1px solid var(--line)}}
.ed-hero-inner{{display:flex;flex-direction:column;align-items:center;text-align:center}}
.ed-hero-inner h1{{font-size:clamp(50px,6.8vw,88px);max-width:16ch;line-height:1.01;margin:8px 0 18px}}
.ed-hero-inner .lead{{color:var(--muted);max-width:56ch}}
.ed-meta-row{{display:flex;flex-wrap:wrap;justify-content:center;gap:14px 28px;margin-top:28px;padding-top:20px;border-top:1px solid var(--line);font-size:14px;color:var(--muted)}}
.ed-meta-row span{{display:inline-flex;align-items:center;gap:7px}}.ed-meta-row svg{{color:var(--accent-text)}}
.ed-banner{{width:100%;margin-top:42px;border-radius:var(--rl);overflow:hidden;border:1px solid var(--line-strong);aspect-ratio:21/9;background:var(--dark)}}
.ed-banner img{{width:100%;height:100%;object-fit:cover}}
.ed-banner-plate{{display:grid;place-items:center;background:linear-gradient(160deg,var(--ink),var(--dark));color:#fff;padding:48px}}
.ed-plate-inner{{text-align:center;display:grid;gap:10px}}.ed-plate-kicker{{font-size:11px;letter-spacing:.2em;text-transform:uppercase;color:var(--accent-dark)}}.ed-plate-inner strong{{font-family:var(--hf);font-size:clamp(34px,4.5vw,56px);font-weight:500}}.ed-plate-inner>span:last-child{{color:var(--muted-dark);font-size:15px}}

/* --- EDITORIAL & ARCHITECTURAL SECTIONS --- */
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

.arch-ledger{{border-top:1px solid var(--line-strong);border-bottom:1px solid var(--line);background:var(--surface)}}
.arch-ledger-grid{{display:grid;grid-template-columns:repeat(var(--n),1fr)}}
.arch-ledger-grid .stat{{border-left:1px solid var(--line);padding:24px 28px}}.arch-ledger-grid .stat:first-child{{border-left:0;padding-left:0}}
.arch-index{{display:grid;grid-template-columns:.82fr 1.18fr;gap:64px;align-items:start}}
.arch-index-left{{position:sticky;top:110px}}
.arch-index-list{{border-top:1px solid var(--line-strong)}}
.arch-row{{display:grid;grid-template-columns:46px 1fr auto;gap:20px;align-items:start;padding:28px 0;border-bottom:1px solid var(--line)}}
.arch-idx{{font-family:var(--hf);font-size:14px;font-weight:700;color:var(--accent-text);padding-top:4px}}
.arch-row-body h3{{font-size:24px;margin:0 0 8px}}.arch-row-body p{{margin:0;color:var(--muted);font-size:15px;max-width:52ch}}
.arch-arrow{{font-size:20px;color:var(--accent-text);padding-top:2px}}
.arch-quote-grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:28px;border-top:1px solid var(--line-strong);padding-top:34px}}
.arch-quote{{display:flex;flex-direction:column}}.arch-quote p{{flex:1;color:var(--ink);font-size:15.5px;line-height:1.65;margin:14px 0 22px}}.arch-quote footer{{display:flex;align-items:center;gap:12px}}
.arch-process{{background:var(--surface);border-top:1px solid var(--line);border-bottom:1px solid var(--line)}}
.arch-process .steps{{border-top:1px solid var(--line-strong);padding-top:32px;margin-top:36px}}
.arch-process .step{{background:transparent;border:0;border-radius:0;padding:0 16px 0 0}}.arch-process .step p{{color:var(--muted)}}.arch-process .num{{color:var(--accent-text);background:var(--accent-soft)}}

/* --- SHARED BODY SECTIONS --- */
.stat strong{{display:block;font-family:var(--hf);font-weight:var(--hw);font-size:31px;letter-spacing:var(--ht);line-height:1.08}}.stat small{{color:#f5a623;font-size:22px;margin-left:4px}}.stat span{{display:block;margin-top:4px;font-size:13px;font-weight:500;color:var(--muted)}}
.section{{padding:104px 0}}.section.alt{{background:var(--surface)}}.head{{display:flex;align-items:flex-end;justify-content:space-between;gap:40px;margin-bottom:48px}}.head p{{max-width:430px;color:var(--muted);margin:0;font-size:16px}}h2{{font-size:clamp(34px,4.2vw,52px);margin-top:10px;max-width:19ch}}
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
.dark{{background:var(--dark);color:#fff}}.style-soft .dark{{background:var(--accent-soft);color:var(--ink)}}.style-soft .dark .kicker,.style-soft .num{{color:var(--accent-text)}}.style-soft .step{{background:#fff;border-color:var(--line)}}.style-soft .step p{{color:var(--muted)}}.dark .kicker{{color:var(--accent-dark)}}.steps{{display:grid;grid-template-columns:repeat(3,1fr);gap:22px;margin-top:46px}}.step{{border:1px solid var(--line-dark);border-radius:var(--rl);padding:32px;background:color-mix(in srgb,#fff 4%,transparent)}}.num{{display:inline-block;font-family:var(--hf);font-size:14px;font-weight:700;letter-spacing:.08em;color:var(--accent-dark);padding:4px 10px;border-radius:999px;background:color-mix(in srgb,currentColor 12%,transparent)}}.step h3{{font-size:22px;margin:18px 0 10px}}.step p{{margin:0;color:var(--muted-dark);font-size:15px;line-height:1.6}}
.chips{{list-style:none;padding:0;margin:28px 0 0;display:flex;flex-wrap:wrap;gap:10px}}.chips li{{display:inline-flex;align-items:center;gap:8px;background:#fff;border:1px solid var(--line);border-radius:999px;padding:10px 16px;font-weight:600;font-size:14px}}.chips svg{{color:var(--accent-text)}}.map{{border-radius:var(--rl);overflow:hidden;border:1px solid var(--line);aspect-ratio:4/3;background:#e9ecee}}.map iframe{{width:100%;height:100%;border:0}}.areas-solo h2{{max-width:22ch}}
.faq-split{{align-items:start;grid-template-columns:.82fr 1.18fr}}.faq details{{border-top:1px solid var(--line);padding:22px 0}}.faq details:last-child{{border-bottom:1px solid var(--line)}}.faq summary{{cursor:pointer;list-style:none;display:flex;justify-content:space-between;align-items:center;gap:24px;font-weight:700;font-size:17px}}.faq summary::-webkit-details-marker{{display:none}}.faq summary:after{{content:"+";color:var(--accent-text);font-size:22px;line-height:1;flex:none}}.faq details[open] summary:after{{content:"–"}}.faq p{{color:var(--muted);margin:12px 40px 0 0;line-height:1.65}}
.cta{{background:linear-gradient(145deg,var(--ink),var(--dark));color:#fff;padding:100px 0}}.cta .kicker{{color:var(--accent-dark)}}.cta-grid{{display:grid;grid-template-columns:1.15fr .85fr;gap:64px;align-items:center}}.cta p{{color:var(--muted-dark);font-size:18px;margin:16px 0 0}}.contact-lines{{display:grid;gap:14px;margin:28px 0 32px}}.contact-line{{display:flex;gap:12px;align-items:center;font-size:18px;font-weight:600}}.contact-line svg{{color:var(--accent-dark);flex:none}}.hours-card{{background:color-mix(in srgb,#fff 6%,transparent);border:1px solid var(--line-dark);border-radius:var(--rl);padding:28px}}.hours-card h3{{display:flex;gap:10px;align-items:center;font-size:20px;margin-bottom:14px}}.hours-card svg{{color:var(--accent-dark)}}.hours-card ul{{list-style:none;margin:0;padding:0}}.hours-card li{{display:flex;justify-content:space-between;gap:20px;padding:10px 0;border-top:1px solid var(--line-dark);font-size:15px}}.hours-card li span:first-child{{font-weight:600}}.hours-card li span:last-child{{color:var(--muted-dark);text-align:right}}
.lead-form{{background:#fff;color:var(--ink);border-radius:var(--rl);padding:30px;border:1px solid var(--line);display:grid;gap:13px}}.form-head h3{{font-size:22px}}.lead-form .form-sub{{margin:4px 0 2px;color:var(--muted);font-size:14px}}.form-row{{display:grid;grid-template-columns:1fr 1fr;gap:10px}}.cta .lead-form p{{color:var(--muted)}}.lead-form label{{display:grid;gap:6px;font-size:13px;font-weight:600}}.lead-form label span{{font-weight:400;color:var(--muted)}}.lead-form input,.lead-form select,.lead-form textarea{{font:inherit;font-size:15px;font-weight:400;color:var(--ink);background:var(--surface);border:1px solid var(--line);border-radius:var(--r);padding:11px 13px;width:100%}}.lead-form input:focus,.lead-form select:focus,.lead-form textarea:focus{{background:#fff;outline:2px solid var(--accent);outline-offset:1px;border-color:transparent}}.lead-form textarea{{resize:vertical}}.lead-form button{{width:100%;margin-top:4px;border:0;cursor:pointer;font:inherit;font-weight:700}}.lead-form button:disabled{{opacity:.6;cursor:default}}.form-note{{margin:0;font-size:13px;color:var(--ink);background:var(--accent-soft);border-radius:var(--r);padding:10px 12px}}
.areas-layout{{display:grid;gap:24px}}.areas-layout.with-map{{grid-template-columns:1fr 1.15fr;align-items:stretch}}.areas-layout.with-map .map{{aspect-ratio:auto;min-height:100%}}.area-grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}}.areas-layout:not(.with-map) .area-grid{{grid-template-columns:repeat(3,minmax(0,1fr))}}.area-card{{background:#fff;border:1px solid var(--line);border-radius:var(--rl);padding:24px;display:flex;flex-direction:column;gap:10px}}.area-top{{display:flex;gap:10px;align-items:center}}.area-top svg{{color:var(--accent-text);flex:none}}.area-card h3{{font-size:18px;line-height:1.22}}.area-card p{{margin:0;color:var(--muted);font-size:14px;flex:1}}.area-more{{margin:24px 0 0;color:var(--muted)}}.cta .hours-card{{margin-top:28px;max-width:450px}}
.site-footer{{background:var(--dark);color:var(--muted-dark);padding:76px 0 32px;font-size:14px}}.foot{{display:grid;grid-template-columns:1.6fr 1fr 1fr;gap:48px}}.foot-name{{display:block;color:#fff;font-family:var(--hf);font-size:23px;font-weight:var(--hw)}}.foot p{{margin:8px 0 0}}.foot-phone{{display:inline-block;margin-top:16px;color:#fff;font-size:20px;font-weight:700}}.site-footer h4{{margin:0 0 14px;color:#fff;font-size:12px;letter-spacing:.14em;text-transform:uppercase}}.site-footer ul{{list-style:none;margin:0;padding:0;display:grid;gap:8px}}.foot-base{{display:flex;justify-content:space-between;flex-wrap:wrap;gap:16px;margin-top:48px;padding-top:24px;border-top:1px solid var(--line-dark);font-size:12px}}
.mobile-call{{display:none;position:fixed;z-index:40;left:12px;right:12px;bottom:12px;background:var(--accent);color:var(--on-accent);padding:15px;border-radius:var(--r);text-align:center;font-weight:700;box-shadow:0 18px 40px rgba(0,0,0,.32)}}
.concept-claim{{display:flex;align-items:center;justify-content:center;gap:14px;flex-wrap:wrap;padding:10px 16px}}.claim-trigger{{background:#fff;color:#0a0e12;border:0;border-radius:4px;padding:6px 13px;font:inherit;font-size:12px;font-weight:700;cursor:pointer;transition:opacity .15s ease}}.claim-trigger:hover{{opacity:.88}}.claim-backdrop{{position:fixed;inset:0;z-index:100;background:rgba(10,14,18,.72);backdrop-filter:blur(6px);display:grid;place-items:center;padding:20px}}.claim-backdrop[hidden]{{display:none}}.claim-dialog{{position:relative;width:min(780px,100%);max-height:92vh;overflow-y:auto;background:#fff;color:var(--ink);border-radius:14px;padding:36px;box-shadow:0 40px 90px -20px rgba(0,0,0,.55)}}.claim-close{{position:absolute;top:16px;right:18px;width:36px;height:36px;border-radius:50%;border:1px solid var(--line);background:#fff;color:var(--ink);font-size:22px;line-height:1;cursor:pointer;display:grid;place-items:center}}.claim-head h2{{font-size:clamp(26px,3.2vw,36px);margin:8px 0 8px;max-width:none}}.claim-head p{{margin:0;color:var(--muted);font-size:15px}}.claim-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:18px;margin-top:26px}}.claim-tier{{border:1px solid var(--line-strong);border-radius:10px;padding:24px;display:flex;flex-direction:column;background:var(--surface)}}.claim-tier-featured{{background:#fff;border-color:var(--ink);box-shadow:0 16px 36px -22px rgba(0,0,0,.22)}}.claim-badge{{display:inline-block;font-size:11px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin-bottom:8px}}.claim-badge-accent{{color:var(--accent-text)}}.claim-tier h3{{font-size:22px;margin:0 0 8px}}.claim-price{{display:flex;align-items:baseline;gap:4px;margin-bottom:8px}}.claim-price strong{{font-family:var(--hf);font-size:38px;line-height:1}}.claim-price span{{color:var(--muted);font-size:14px}}.claim-desc{{margin:0 0 18px;color:var(--muted);font-size:13.5px;line-height:1.5}}.claim-list{{list-style:none;padding:0;margin:0 0 22px;display:grid;gap:9px;font-size:14px;flex:1}}.claim-list li:before{{content:'✓ ';color:var(--accent-text);font-weight:700}}.claim-btn{{width:100%;text-align:center}}.claim-steps{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-top:20px;padding:16px 18px;border:1px solid var(--line);border-radius:10px;background:var(--surface)}}.claim-step span{{display:inline-block;font-size:11px;font-weight:700;letter-spacing:.08em;color:var(--accent-text);margin-bottom:4px}}.claim-step strong{{display:block;font-size:13.5px;line-height:1.3;margin-bottom:2px}}.claim-step small{{display:block;font-size:12px;color:var(--muted);line-height:1.4}}.claim-fab{{position:fixed;right:24px;bottom:24px;z-index:80;display:inline-flex;align-items:center;gap:9px;background:#0a0e12;color:#fff;border:1px solid rgba(255,255,255,.16);border-radius:999px;padding:11px 18px;font:inherit;font-size:13px;font-weight:700;cursor:pointer;box-shadow:0 14px 34px -8px rgba(0,0,0,.45);opacity:0;transform:translateY(14px);pointer-events:none;transition:opacity .22s ease,transform .22s ease,background .15s ease}}.claim-fab.is-visible{{opacity:1;transform:translateY(0);pointer-events:auto}}.claim-fab:hover{{background:#1b222a}}.claim-fab-dot{{width:8px;height:8px;border-radius:50%;background:#34c759;flex:none}}@media(max-width:768px){{.claim-steps{{grid-template-columns:1fr}}.claim-fab{{display:none}}}}.claim-foot{{margin:16px 0 0;text-align:center;font-size:12px;color:var(--muted)}}
@media(max-width:1020px){{.nav-links{{display:none}}.nav-phone{{margin-left:auto}}.hero-color-split,.arch-swiss-main,.arch-index,.split,.cta-grid,.faq-split,.rating-band{{grid-template-columns:1fr;gap:40px}}.split-block-copy,.arch-swiss-copy{{padding:56px 24px;border-right:0}}.split-block-media{{min-height:360px}}.arch-index-left{{position:static}}.ed-menu-grid,.ed-notes-grid,.arch-quote-grid{{grid-template-columns:1fr}}.reviews{{grid-template-columns:1fr}}.grid{{grid-template-columns:repeat(2,minmax(0,1fr))}}.bento-grid .featured-service{{grid-column:span 2}}.steps{{grid-template-columns:1fr}}.areas-layout.with-map{{grid-template-columns:1fr}}.areas-layout.with-map .map{{aspect-ratio:4/3}}.areas-layout:not(.with-map) .area-grid{{grid-template-columns:repeat(2,minmax(0,1fr))}}}}
@media(max-width:680px){{.wrap{{width:calc(100% - 32px)}}.wordmark{{font-size:16px;max-width:210px}}.monogram{{width:30px;height:30px;font-size:11px}}.logo-chip img{{height:52px;max-width:190px}}.hero-light-wash.has-photo:after,.hero-warm-mist.has-photo:after{{background:linear-gradient(180deg,rgba(247,247,245,.94) 0%,rgba(247,247,245,.85) 60%,rgba(247,247,245,.5) 100%)}}.wash-inner{{padding:64px 0}}.lead{{font-size:16.5px}}.btn-lg{{width:100%}}.arch-ledger-grid{{grid-template-columns:1fr 1fr}}.stat{{padding:18px}}.section{{padding:72px 0}}.head{{display:block}}.head p{{margin-top:14px}}.grid{{grid-template-columns:1fr}}.bento-grid .featured-service,.bento-grid .wide-service{{grid-column:span 1}}.bento-grid .wide-service{{display:flex;padding:26px}}.featured{{padding:30px}}.score.big strong{{font-size:80px}}.foot{{grid-template-columns:1fr 1fr}}.foot>div:first-child{{grid-column:1/-1}}.mobile-call{{display:block}}.site-footer{{padding-bottom:100px}}.ed-banner{{aspect-ratio:16/10}}.about-panel{{display:none}}.form-row{{grid-template-columns:1fr}}.area-grid,.areas-layout:not(.with-map) .area-grid{{grid-template-columns:1fr}}.lead-form{{padding:22px}}}}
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
