"""MyElectricalPermit.com contractor emails: 4 distinct cold-email angles (A/B/C/D test),
zero links, zero em-dashes, spam-safe phrasing, and low-friction sample-PDF / test-address CTAs.

Deterministic phrasing variants inside each angle prevent identical copy across
electricians in the same city while keeping A/B/C/D angle tracking intact.
"""
from __future__ import annotations

import hashlib
from typing import Any

from app.campaigns import permit_city
from app.services.outreach_audit_copy import (
    clean_business_name,
    contact_first_name,
    short_name,
)
from app.services.permit_offer import electrician_block, evidence_note, permit_evidence, shown_jobs

PROMPT_VERSION = "mep-offer-v5"
LABEL = "MyElectricalPermit.com"
BRAND_NAME = "MyElectricalPermit"
MAX_SUBJECT = 40


def block_reason(context: dict[str, Any]) -> str | None:
    return electrician_block(LABEL, context)


_MEP_JOB_PHRASES = {
    "ev_charger": "EV chargers",
    "service_upgrade": "200A panel upgrades",
    "subpanel": "subpanels",
    "generator_ess": "backup generators",
    "appliance_circuit": "240V circuits",
}


def _joined(items: list[str]) -> str:
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    return f"{', '.join(items[:-1])} and {items[-1]}"


def _is_simple_ev_city(ctx: dict[str, Any]) -> bool:
    info = permit_city(ctx.get("city"), ctx.get("state"))
    return bool(info and info.get("fit") == "simple")


def _mep_job_focus(ctx: dict[str, Any]) -> str | None:
    simple_ev = _is_simple_ev_city(ctx)
    brands = [] if simple_ev else [b for b in (ctx.get("ev_brands") or []) if b][:2]
    jobs = [
        j for j in (ctx.get("jobs") or [])
        if j in _MEP_JOB_PHRASES and not (simple_ev and j == "ev_charger")
    ]
    parts: list[str] = []
    if brands:
        parts.append(f"{'/'.join(brands)} chargers")
    elif "ev_charger" in jobs:
        parts.append("EV chargers")
    for slug in jobs:
        if slug == "ev_charger":
            continue
        parts.append(_MEP_JOB_PHRASES[slug])
    return _joined(parts[:2]) if parts else None


def _default_focus(ctx: dict[str, Any]) -> str:
    if _is_simple_ev_city(ctx):
        return "200A panel upgrades and subpanels"
    return "200A panel upgrades and EV chargers"


def _safe_subject(candidate: str | None, fallback: str) -> str:
    low = (candidate or "").lower().strip()
    return low if low and len(low) <= MAX_SUBJECT else fallback.lower()


def _pick(seed: str, slot: str, options: tuple[str, ...]) -> str:
    digest = hashlib.sha256(f"{seed}:{slot}".encode("utf-8")).hexdigest()
    return options[int(digest, 16) % len(options)]


def _pro_starter(ctx: dict[str, Any]) -> tuple[str, list[str]]:
    """Angle 1: Outside CAD drafter turnaround & editable .dwg/.dxf + PDF packet."""
    city, short, seed = ctx["city"], ctx["short"], ctx["seed"]
    focus = _mep_job_focus(ctx) or _default_focus(ctx)
    where = f" in {city}" if city else ""
    for_city = f" {city}" if city else ""
    subject = _pick(seed, "p_subj", (
        _safe_subject(f"{city} permit plans" if city else None, "electrical permit plans"),
        _safe_subject(f"permit drawings for {short}", "electrical permit drawings"),
    ))
    opener = _pick(seed, "p_open", (
        f"Saw {short} handles {focus}{where}. Are you still using an outside CAD drafter when the city asks for permit plans?",
        f"Noticed {short} does {focus}{where}. Still paying an outside drafter for routine site plans and NEC 220 load calcs?",
    ))
    what = (
        f"We built {BRAND_NAME} to generate the full residential permit PDF, labeled site photo "
        "sheets, and editable AutoCAD (.dwg and .dxf) files in minutes with your company name and "
        "license number in the title block."
    )
    ask = _pick(seed, "p_ask", (
        f"Want me to send over a sample{for_city} 200A panel upgrade PDF with {short} in the title block so you can see the output?",
        f"Mind if I send over a sample{for_city} permit packet with {short} in the title block to look at?",
    ))
    return subject, [opener, what, ask]


def _ahj_checklist(ctx: dict[str, Any]) -> tuple[str, list[str]]:
    """Angle 2: Local building department submittal + site photos + editable AutoCAD."""
    city, short, seed = ctx["city"], ctx["short"], ctx["seed"]
    focus = _mep_job_focus(ctx) or _default_focus(ctx)
    where = f" in {city}" if city else ""
    for_city = f" {city}" if city else ""
    dept = f"the {city} building department" if city else "the building department"
    subject = _pick(seed, "a_subj", (
        _safe_subject(f"{city} submittals" if city else None, "electrical submittals"),
        _safe_subject(f"permits at {short}", "electrical permit drawings"),
    ))
    opener = f"Saw {short} handles {focus}{where}."
    question = _pick(seed, "a_q", (
        f"When {dept} asks for a scaled site plan, single-line diagram, and NEC 220 load calc, are you drafting those in-house or waiting on a drafter?",
        f"How does {short} put together site plans, riser diagrams, and NEC 220 calcs when {dept} wants a full submittal?",
    ))
    what = (
        f"{BRAND_NAME} compiles the submittal PDF, site photo sheets, and editable AutoCAD "
        f"(.dwg and .dxf) files with your license in the title block in under 5 minutes. "
        f"Want to see a sample{for_city} packet?"
    )
    return subject, [opener, question, what]


def _panel_closer(ctx: dict[str, Any]) -> tuple[str, list[str]]:
    """Angle 3: 100A-to-200A panel upgrade bid closer with NEC 220 + CAD packet."""
    city, short, seed = ctx["city"], ctx["short"], ctx["seed"]
    where = f" in {city}" if city else ""
    for_city = f" {city}" if city else ""
    subject = _pick(seed, "c_subj", (
        _safe_subject(f"{city} panel upgrades" if city else None, "nec 220 load calcs"),
        "nec 220 load calcs",
    ))
    hook = _pick(seed, "c_hook", (
        f"When {short} quotes a 100A-to-200A service upgrade{where}, having the scaled site plan, riser diagram, and NEC 220 load calc ready right away speeds up plan check.",
        f"On 100A-to-200A panel upgrades{where}, pulling together the site plan, load calc, and riser diagram usually slows down the permit.",
    ))
    what = (
        f"{BRAND_NAME} turns one address into the permit PDF, site photo sheets, and editable "
        "AutoCAD (.dwg and .dxf) files with your company and license in the title block, pay per "
        "job with no monthly fee."
    )
    ask = f"Got a{for_city} house address you are quoting? Reply with it and I can send you a sample packet to look over."
    return subject, [hook, what, ask]


def _night_drafting(ctx: dict[str, Any]) -> tuple[str, list[str]]:
    """Angle 4: Stop burning evenings on permit drawings or waiting on outside drafters."""
    city, short, seed = ctx["city"], ctx["short"], ctx["seed"]
    where = f" in {city}" if city else ""
    for_city = f" {city}" if city else ""
    subject = _pick(seed, "n_subj", (
        _safe_subject(f"permit plans at {short}", "residential permit plans"),
        _safe_subject(f"{city} permit plans" if city else None, "residential permit plans"),
    ))
    hook = _pick(seed, "n_hook", (
        f"Most electrical shops{where} either burn evenings drawing permit plans or wait days on outside CAD drafters.",
        f"Spending evenings on permit drawings or waiting on outside CAD drafters{where} eats into billable time fast.",
    ))
    what = (
        f"{BRAND_NAME} compiles the scaled site plan, riser diagram, NEC 220 load calc, UL cut "
        "sheets, and editable AutoCAD (.dwg and .dxf) files in minutes for your review and sign-off."
    )
    ask = f"Want me to send a sample{for_city} PDF with {short} in the title block so you can judge the quality?"
    return subject, [hook, what, ask]


_WRITERS = {
    "pro_starter": _pro_starter,
    "ahj_checklist": _ahj_checklist,
    "panel_closer": _panel_closer,
    "night_drafting": _night_drafting,
}


def _facts(context: dict[str, Any]) -> dict[str, Any]:
    signals = context.get("site_signals") or {}
    name = clean_business_name(context.get("name"))
    first_name = contact_first_name(
        context.get("to_address"), context.get("name"), signals.get("owner_name")
    )
    city = (context.get("city") or "").strip() or None
    state = (context.get("state") or "").strip().upper() or None
    seed = str(context.get("place_id") or context.get("to_address") or name or "mep")
    return {
        "name": name,
        "short": short_name(name),
        "city": city,
        "state": state,
        "first_name": first_name,
        "jobs": shown_jobs(context),
        "ev_brands": signals.get("ev_brands") or [],
        "seed": seed,
    }


def _with_greeting(facts: dict[str, Any], paragraphs: list[str]) -> str:
    greeting = [f"Hi {facts['first_name']},"] if facts["first_name"] else []
    return "\n\n".join([*greeting, *paragraphs])


def write_email(context: dict[str, Any], angle: str) -> dict[str, str]:
    facts = _facts(context)
    subject, paragraphs = _WRITERS[angle](facts)
    note = "No links or attachments; send sample PDF with their company in the title block when they reply."
    if not facts["jobs"]:
        note += " Site doesn't show permit work."
    if not facts["first_name"]:
        note += " No contact name found, so there's no greeting."
    return {"subject": subject, "body": _with_greeting(facts, paragraphs), "note": note}


def write_follow_up(context: dict[str, Any], step: int) -> str:
    facts = _facts(context)
    short, city = facts["short"], facts["city"]
    for_city = f" {city}" if city else ""

    if step >= 3:
        paragraphs = [
            f"Last note on this. If you are all set on permit drawings right now, no worries. "
            f"Whenever a 200A upgrade, subpanel, or EV job{f' in {city}' if city else ''} hits your desk "
            "and you do not want to wait on a CAD drafter, reply here and I can send over a sample "
            f"{BRAND_NAME} packet to look at."
        ]
        return _with_greeting(facts, paragraphs)

    if facts["first_name"]:
        paragraphs = [
            f"Quick bump in case you are out on jobs today. Happy to send over a sample{for_city} "
            f"{BRAND_NAME} 200A panel upgrade PDF with {short} in the title block so you can see the site plan, "
            "riser diagram, NEC 220 calc, and AutoCAD (.dwg and .dxf) layout.",
            "Want me to send that over?",
        ]
    else:
        paragraphs = [
            f"Quick bump on this. Who handles residential permit submittals at {short}? "
            f"Happy to send them a sample{for_city} {BRAND_NAME} packet (PDF + AutoCAD .dwg and .dxf) "
            "with your company in the title block."
        ]
    return _with_greeting(facts, paragraphs)
