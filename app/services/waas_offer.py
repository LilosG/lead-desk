"""Fixed-copy outreach offer for the Website Preview ($99/mo) WaaS campaign.

Every lead prepped in this campaign automatically gets a published v4 concept
website on preview.lilosgrowth.com with the 2-tier Square Claim & Launch modal.
Emails stay plain-text, under 5 sentences, with the bare preview URL on its own
line for maximum deliverability and click-through.
"""
from __future__ import annotations

import re
from typing import Any

from app.services.outreach_audit_copy import clean_business_name, contact_first_name

PROMPT_VERSION = "website_preview_v1"


def _safe_subject(candidate: str | None, fallback: str) -> str:
    text = re.sub(r"\s+", " ", (candidate or "").strip()).lower()
    return (text or fallback)[:60].strip()


def _facts(context: dict[str, Any]) -> dict[str, Any]:
    raw_name = (context.get("name") or "").strip()
    name = clean_business_name(raw_name) or raw_name or "your business"
    signals = context.get("site_signals") or {}
    first_name = contact_first_name(
        context.get("to_address"),
        raw_name,
        signals.get("owner_name"),
    )
    city = (context.get("city") or "").strip()
    reviews = int(context.get("review_count") or 0)
    rating = context.get("rating")
    rating_str = f"{float(rating):.1f}-star " if rating and float(rating) >= 4.5 else ""
    demo_url = (context.get("demo_url") or "").strip()
    has_site = bool((context.get("website_url") or "").strip())
    return {
        "name": name,
        "first_name": first_name,
        "city": city,
        "reviews": reviews,
        "rating_str": rating_str,
        "demo_url": demo_url,
        "has_site": has_site,
    }


def lead_summary(row: dict[str, Any]) -> str:
    parts: list[str] = []
    if row.get("demo_url"):
        parts.append("Live preview ready")
    elif row.get("website_url"):
        parts.append("Upgrade preview")
    else:
        parts.append("No website yet")
    if row.get("review_count") is not None:
        parts.append(f"{int(row['review_count']):,} reviews")
    return " · ".join(parts)


def block_reason(context: dict[str, Any]) -> str | None:
    if not (context.get("name") or "").strip():
        return "Missing business name"
    if not (context.get("demo_url") or "").strip():
        return "Live preview URL is missing — generate or publish the demo site first"
    return None


def evidence_note(context: dict[str, Any]) -> str:
    url = (context.get("demo_url") or "").strip()
    return f"Live v4 preview published at {url}." if url else "Live v4 preview."


def _with_greeting(facts: dict[str, Any], paragraphs: list[str]) -> str:
    greet = f"Hey {facts['first_name']}," if facts["first_name"] else "Hi there,"
    return "\n\n".join([greet, *paragraphs])


def _built_for_you(f: dict[str, Any]) -> tuple[str, list[str], str]:
    where = f" in {f['city']}" if f["city"] else ""
    if f["reviews"] >= 20:
        rep = f"has {f['reviews']:,} {f['rating_str']}Google reviews{where}"
    else:
        rep = f"has strong Google reviews{where}"
    version = "a modern version" if f["has_site"] else "a clean dedicated site"
    p1 = (
        f"I noticed {f['name']} {rep}, so I put together a working concept website "
        f"to show what {version} could look like for you:"
    )
    p2 = f["demo_url"]
    p3 = (
        "If you like it, we can connect it to your domain and have it live in 48 hours "
        "with no big upfront dev fee. Worth a quick look?"
    )
    subj = _safe_subject(f"quick mockup for {f['name']}", "website mockup")
    return subj, [p1, p2, p3], "Built-for-you mockup hook"


def _local_calls(f: dict[str, Any]) -> tuple[str, list[str], str]:
    city_customers = f"{f['city']} customers" if f["city"] else "Local customers"
    p1 = (
        f"{city_customers} usually check Google reviews and click straight to a website "
        f"before deciding who to call. I mocked up a fast, mobile-ready site for {f['name']} "
        "using your real reviews and services so you can see how it looks:"
    )
    p2 = f["demo_url"]
    p3 = (
        "You can claim and launch it on your domain right from the top bar on the preview, "
        "or reply here if you want me to tweak any text or photos first."
    )
    subj = _safe_subject(
        f"{f['name']} in {f['city']}" if f["city"] else f"{f['name']} preview",
        "website preview",
    )
    return subj, [p1, p2, p3], "Local calls + mobile conversion hook"


def _direct_waas(f: dict[str, Any]) -> tuple[str, list[str], str]:
    p1 = f"I built a ready-to-launch website preview for {f['name']}:"
    p2 = f["demo_url"]
    p3 = (
        "Instead of charging $3k+ upfront, we run these at $99/mo — custom domain setup, "
        "fast hosting, SSL, and ongoing updates included (cancel anytime). You can launch it "
        "from the top bar on the preview, or reply here if you have any questions."
    )
    subj = _safe_subject(f"{f['name']} website preview", "website preview")
    return subj, [p1, p2, p3], "Direct $99/mo WaaS price-anchor hook"


_ANGLES = {
    "built_for_you": _built_for_you,
    "local_calls": _local_calls,
    "direct_waas": _direct_waas,
}


def write_email(context: dict[str, Any], angle: str) -> dict[str, str]:
    facts = _facts(context)
    writer = _ANGLES.get(angle) or _built_for_you
    subject, paragraphs, note = writer(facts)
    return {"subject": subject, "body": _with_greeting(facts, paragraphs), "note": note}


def write_follow_up(context: dict[str, Any], step: int) -> str:
    facts = _facts(context)
    url = facts["demo_url"]
    name = facts["name"]
    if step == 2:
        paragraphs = [
            f"Quick bump in case this got buried — did you get a chance to pull up the concept site I built for {name}?",
            *([url] if url else []),
            "Happy to swap out any photos or service details before connecting it to your domain.",
        ]
    else:
        paragraphs = [
            f"Last note from me — I'll keep the preview link for {name} live for a few more days in case you want to check it out or claim it for your domain:",
            *([url] if url else []),
            "If the timing isn't right, no worries at all — just reply anytime if you want me to spin it back up later.",
        ]
    return _with_greeting(facts, paragraphs)
