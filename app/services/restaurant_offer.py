"""Fixed-copy outreach offer for the Restaurant Websites & GBP campaign.

Targets established restaurants (especially those on POS/platform website
builders like Toast Websites, Popmenu, BentoBox, SpotHopper, Owner.com, and
Square Online) with a zero-operational-change pitch: keep their existing POS,
ordering, and reservation links untouched while upgrading the website and
actively managing their Google Business Profile.
"""
from __future__ import annotations

import re
from typing import Any

from app.services.outreach_audit_copy import clean_business_name

PROMPT_VERSION = "restaurant_websites_v1"

PLATFORM_LABELS = {
    "toast": "Toast's website builder",
    "popmenu": "Popmenu",
    "bentobox": "BentoBox",
    "spothopper": "SpotHopper",
    "owner": "Owner.com",
    "square": "Square Online",
}

PLATFORM_SHORT = {
    "toast": "toast",
    "popmenu": "popmenu",
    "bentobox": "bentobox",
    "spothopper": "spothopper",
    "owner": "owner",
    "square": "square",
}

EVENT_LABELS = {
    "tripleseat": "Tripleseat",
    "perfectvenue": "Perfect Venue",
    "gather": "Gather",
}

RESERVATION_LABELS = {
    "opentable": "OpenTable",
    "resy": "Resy",
    "tock": "Tock",
    "sevenrooms": "SevenRooms",
}


def _safe_subject(candidate: str | None, fallback: str) -> str:
    text = re.sub(r"\s+", " ", (candidate or "").strip()).lower()
    return (text or fallback)[:60].strip()


def _facts(context: dict[str, Any]) -> dict[str, Any]:
    signals = context.get("site_signals") or {}
    stack = signals.get("hospitality_stack") or {}
    builder_key = signals.get("site_builder")
    builder_label = PLATFORM_LABELS.get(builder_key or "")
    builder_short = PLATFORM_SHORT.get(builder_key or "")
    events = [EVENT_LABELS[k] for k in (stack.get("events") or []) if k in EVENT_LABELS]
    reservations = [RESERVATION_LABELS[k] for k in (stack.get("reservations") or []) if k in RESERVATION_LABELS]

    raw_name = clean_business_name(context.get("name")) or "your restaurant"
    city = (context.get("city") or "").strip()
    owner = (context.get("owner_name") or "").strip()
    first_name = owner.split()[0] if owner else ""

    return {
        "name": raw_name,
        "city": city,
        "first_name": first_name,
        "builder_key": builder_key,
        "builder_label": builder_label,
        "builder_short": builder_short,
        "events": events,
        "reservations": reservations,
        "review_count": context.get("review_count"),
    }


def lead_summary(row: dict[str, Any]) -> str:
    """Concise board note explaining why this restaurant is prioritized."""
    signals = row.get("site_signals") or {}
    stack = signals.get("hospitality_stack") or {}
    parts: list[str] = []
    builder = signals.get("site_builder")
    if builder in PLATFORM_LABELS:
        parts.append(PLATFORM_LABELS[builder])
    events = [EVENT_LABELS[k] for k in (stack.get("events") or []) if k in EVENT_LABELS]
    if events:
        parts.append(events[0])
    res = [RESERVATION_LABELS[k] for k in (stack.get("reservations") or []) if k in RESERVATION_LABELS]
    if res:
        parts.append(res[0])
    if row.get("review_count") is not None:
        parts.append(f"{int(row['review_count']):,} reviews")
    return " · ".join(parts) if parts else "Restaurant"


def block_reason(context: dict[str, Any]) -> str | None:
    if not (context.get("name") or "").strip():
        return "Missing restaurant name"
    return None


def _with_greeting(facts: dict[str, Any], paragraphs: list[str]) -> str:
    greet = f"Hi {facts['first_name']}," if facts["first_name"] else "Hi there,"
    return "\n\n".join([greet, *paragraphs])


def _platform_decouple(f: dict[str, Any]) -> tuple[str, list[str], str]:
    builder = f["builder_label"]
    res_tool = f["reservations"][0] if f["reservations"] else None
    if builder:
        opener = (
            f"Saw {f['name']} is using {builder} for the main website. "
            "It works fine for running the restaurant, but it usually holds back Google rankings."
        )
        subj = _safe_subject(f"{f['name']} {f['builder_short']} site", f"{f['name']} website")
        note = f"Mobile mockup hook ({builder})"
    else:
        opener = (
            f"Was looking at {f['name']} on my phone and noticed the site takes a bit to load, "
            "which usually holds back local Google rankings."
        )
        subj = _safe_subject(f"{f['name']} website", "quick website note")
        note = "Mobile mockup hook"

    backend_line = (
        f"Nothing changed on their POS, menus, or {res_tool} links."
        if res_tool
        else "Nothing changed on their POS, menus, or reservation links."
    )
    proof = (
        "I moved 6 restaurants off platform builders onto fast standalone sites and took over their Google profiles. "
        f"{backend_line} Most saw event and group leads more than double."
    )
    ask = f"Want me to send over a quick mobile mockup of what a faster version of {f['name']} could look like?"
    return subj, [opener, proof, ask], note


def _event_leads(f: dict[str, Any]) -> tuple[str, list[str], str]:
    event_tool = f["events"][0] if f["events"] else None
    if event_tool:
        opener = (
            f"Noticed {f['name']} runs private events through {event_tool}. "
            "With the 6 restaurants I work with, private parties are their best margin, "
            "but their website builder was holding back the Google searches that bring those inquiries in."
        )
        proof = (
            f"We rebuilt just the website and manage their Google profile while leaving their POS and {event_tool} alone. "
            "Most saw event and group leads more than double."
        )
        note = f"Real numbers hook ({event_tool})"
    else:
        opener = (
            "With the 6 restaurants I work with, private dining and group bookings are their best margin, "
            "but their website builder was holding back the Google searches that bring those inquiries in."
        )
        proof = (
            "We rebuilt just the website and manage their Google profile while leaving their POS, menus, and reservation links alone. "
            "Most saw event and group leads more than double."
        )
        note = "Real numbers hook (private events)"

    ask = "Want to see the before and after numbers from those 6 spots?"
    subj = _safe_subject(f"private events at {f['name']}", "private events")
    return subj, [opener, proof, ask], note


def _gbp_visibility(f: dict[str, Any]) -> tuple[str, list[str], str]:
    city_part = f"{f['city']} " if f["city"] else "local "
    if f["review_count"]:
        opener = (
            f"{f['name']} already has {int(f['review_count']):,} Google reviews, which is the hard part. "
            f"Most busy spots with that kind of reputation still miss out on {city_part}searches "
            "because their Google profile sits untouched and their site builder is slow on phones."
        )
    else:
        opener = (
            f"Most busy spots miss out on {city_part}searches "
            "because their Google profile sits untouched and their site builder is slow on phones."
        )
    proof = (
        "I manage Google profiles and fast websites for 6 restaurants without changing their POS or ordering setup. "
        "Direct reservations and group leads more than doubled for most of them."
    )
    ask = "Open to seeing 3 quick things I spotted on your Google profile?"
    subj = _safe_subject(f"{f['name']} google profile", "google profile")
    return subj, [opener, proof, ask], "3 quick GBP fixes hook"


def _short_proof(f: dict[str, Any]) -> tuple[str, list[str], str]:
    body = (
        "I work with 6 restaurants where we replaced their POS website builder with a fast site "
        "and manage their Google profile. Zero changes to their POS, menus, or staff workflow, "
        "and most saw group and event leads more than double."
    )
    ask = f"Are you trying to bring in more private events or direct reservations at {f['name']} this year?"
    subj = _safe_subject(f"quick question, {f['name']}", "quick question")
    return subj, [body, ask], "Direct peer question hook"


_ANGLES = {
    "platform_decouple": _platform_decouple,
    "event_leads": _event_leads,
    "gbp_visibility": _gbp_visibility,
    "short_proof": _short_proof,
}


def write_email(context: dict[str, Any], angle: str) -> dict[str, str]:
    facts = _facts(context)
    writer = _ANGLES.get(angle) or _platform_decouple
    subject, paragraphs, note = writer(facts)
    return {"subject": subject, "body": _with_greeting(facts, paragraphs), "note": note}


def write_follow_up(context: dict[str, Any], step: int) -> str:
    facts = _facts(context)
    name = facts["name"]
    if step == 1:
        paragraphs = [
            "Just bumping this up in case it got buried during service. Happy to send over the before and after numbers from those 6 restaurants.",
            "Worth taking a look?",
        ]
    else:
        paragraphs = [
            f"Last note from me. If bringing in more private events and direct bookings for {name} without touching your POS is ever on the list, just reply here and I'll send the breakdown.",
        ]
    return _with_greeting(facts, paragraphs)
