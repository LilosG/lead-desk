"""Fixed-copy outreach offer for the Restaurant Websites & GBP campaign.

Targets established restaurants (especially those on POS/platform website
builders like Toast Websites, Popmenu, BentoBox, SpotHopper, Owner.com, and
Square Online) with a zero-operational-change pitch: keep their existing POS,
ordering, and reservation links untouched while upgrading the front-end site
and actively managing their Google Business Profile.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any

from app.services.outreach_audit_copy import clean_business_name

PLATFORM_LABELS = {
    "toast": "Toast's website builder",
    "popmenu": "Popmenu",
    "bentobox": "BentoBox",
    "spothopper": "SpotHopper",
    "owner": "Owner.com",
    "square": "Square Online",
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


def _pick(seed: str, slot: str, options: tuple[str, ...]) -> str:
    digest = hashlib.sha256(f"{seed}:{slot}".encode()).digest()
    return options[int.from_bytes(digest[:4], "big") % len(options)]


def _safe_subject(candidate: str | None, fallback: str) -> str:
    text = re.sub(r"\s+", " ", (candidate or "").strip())
    return (text or fallback)[:60].strip()


def _facts(context: dict[str, Any]) -> dict[str, Any]:
    signals = context.get("site_signals") or {}
    stack = signals.get("hospitality_stack") or {}
    builder_key = signals.get("site_builder")
    builder_label = PLATFORM_LABELS.get(builder_key or "")
    events = [EVENT_LABELS[k] for k in (stack.get("events") or []) if k in EVENT_LABELS]
    reservations = [RESERVATION_LABELS[k] for k in (stack.get("reservations") or []) if k in RESERVATION_LABELS]

    raw_name = clean_business_name(context.get("name")) or "your restaurant"
    city = (context.get("city") or "").strip()
    owner = (context.get("owner_name") or "").strip()
    first_name = owner.split()[0] if owner else ""
    seed = str(context.get("place_id") or raw_name)

    return {
        "name": raw_name,
        "city": city,
        "first_name": first_name,
        "seed": seed,
        "builder_key": builder_key,
        "builder_label": builder_label,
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
            f"I was looking at {f['name']}'s website and noticed it's running on {builder}. "
            "Those platform builders are convenient, but they cap local Google rankings and mobile speed."
        )
        note = f"Decouple from {builder} without touching POS/backend"
    else:
        opener = (
            f"I was looking at {f['name']}'s website and Google Business Profile. "
            "Most busy restaurants leave high-intent local search traffic and private event inquiries on the table because their front-end site and GBP aren't built for search."
        )
        note = "Custom front-end + GBP without operational changes"

    backend_line = (
        f"Nothing changes on your backend—you keep your POS, menus, and {res_tool} links exactly as they are."
        if res_tool
        else "Nothing changes on your backend—you keep your POS, online ordering, and reservation links exactly as they are."
    )
    proof = (
        "I work with 6 restaurants where we moved their front-end onto a fast custom site and actively manage their Google Business Profile (reviews, posts, menus, photos). "
        f"{backend_line} Most of them have seen event and group leads jump over 100%, alongside higher direct reservations and organic traffic."
    )
    ask = _pick(f["seed"], "ask_decouple", (
        "Would you be open to seeing the before-and-after numbers from those 6 restaurants?",
        "Want me to send over a quick breakdown of what we changed for those 6 restaurants?",
    ))
    subj = _safe_subject(f"{f['name']} website + google", "quick question on your website")
    return subj, [opener, proof, ask], note


def _event_leads(f: dict[str, Any]) -> tuple[str, list[str], str]:
    event_tool = f["events"][0] if f["events"] else None
    if event_tool:
        opener = (
            f"I noticed {f['name']} uses {event_tool} for private events and group inquiries. "
            "For most of the restaurants I work with, private dining and group bookings are the highest-margin revenue—but their website builder holds back the Google searches that feed those inquiries."
        )
        note = f"Private event lead lift ({event_tool} detected)"
    else:
        opener = (
            f"Quick question about {f['name']}—are you actively looking to grow private dining, group bookings, or catering inquiries this year?"
        )
        note = "Private dining & group event lead lift"

    proof = (
        "Across the 6 restaurants I manage, replacing slow platform website builders with a fast custom front-end and active Google Business Profile management drove over a 100% increase in event and group leads—with zero changes to their POS, menus, or reservation system."
    )
    ask = "Happy to share the exact numbers and show what we'd fix on your setup. Worth a quick look?"
    subj = _safe_subject(f"{f['name']} private events", "private event leads")
    return subj, [opener, proof, ask], note


def _gbp_visibility(f: dict[str, Any]) -> tuple[str, list[str], str]:
    city_part = f" in {f['city']}" if f["city"] else ""
    opener = (
        f"I came across {f['name']}{city_part} on Google Maps—great reputation already. "
        "Most restaurants with strong reviews still miss a huge chunk of high-intent searches because their Google Business Profile isn't actively managed and their website builder slows down mobile rankings."
    )
    proof = (
        "I handle both for 6 restaurants: active GBP management (review replies, weekly posts, menu/hours/photo updates, citations) paired with a fast custom front-end site that plugs straight into their existing POS and reservation links. "
        "Result has been higher local rankings, more direct reservations, and 100%+ growth in group/event leads."
    )
    ask = "Open to a quick 2-minute summary of the biggest visibility wins I spotted for your profile?"
    subj = _safe_subject(f"{f['name']} google maps", "google maps visibility")
    return subj, [opener, proof, ask], "Active GBP management + fast front-end"


def _speed_audit(f: dict[str, Any]) -> tuple[str, list[str], str]:
    builder = f["builder_label"]
    target = builder if builder else "standard restaurant website builders"
    opener = (
        f"Most {target} are built to support operations, not Google rankings—so mobile load times and local SEO take a hit."
    )
    proof = (
        "For the 6 restaurants I work with, we kept their POS, ordering, and reservation links untouched and just swapped the customer-facing front-end to a fast custom site + managed their Google Business Profile. "
        "Organic traffic, direct reservations, and event/group leads (up 100%+ for most) all climbed without changing a single thing for their staff."
    )
    ask = f"Want me to send a quick side-by-side of how {f['name']}'s current site compares on mobile speed and local search?"
    subj = _safe_subject(f"{f['name']} mobile speed", "quick site speed note")
    return subj, [opener, proof, ask], f"Mobile speed & SEO vs {target}"


_ANGLES = {
    "platform_decouple": _platform_decouple,
    "event_leads": _event_leads,
    "gbp_visibility": _gbp_visibility,
    "speed_audit": _speed_audit,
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
            f"Just bumping this in case it got buried during service—happy to send over the before-and-after metrics from the 6 restaurants I work with (100%+ lift in event/group leads, zero POS or backend changes).",
            f"Worth sending over for {name}?",
        ]
    else:
        paragraphs = [
            f"Last note from me—if growing high-intent local search traffic and private event leads for {name} without touching your POS or staff workflow is ever on the radar, just reply and I'll send the breakdown.",
        ]
    return _with_greeting(facts, paragraphs)
