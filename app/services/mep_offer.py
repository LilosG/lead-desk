"""MyElectricalPermit.com contractor emails: 4 distinct cold-email angles (A/B/C/D test),
zero links, zero em-dashes, clean brand recall by name, and AutoCAD (.dwg + .dxf) + site photo value props.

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

PROMPT_VERSION = "mep-offer-v4"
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


def _safe_subject(candidate: str | None, fallback: str) -> str:
    low = (candidate or "").lower().strip()
    return low if low and len(low) <= MAX_SUBJECT else fallback.lower()


def _pick(seed: str, slot: str, options: tuple[str, ...]) -> str:
    digest = hashlib.sha256(f"{seed}:{slot}".encode("utf-8")).hexdigest()
    return options[int(digest, 16) % len(options)]


def _pro_starter(ctx: dict[str, Any]) -> tuple[str, list[str]]:
    """Angle 1: Drafter fee & AutoCAD (.dwg/.dxf) + site photo packet with license title block."""
    city, short, seed = ctx["city"], ctx["short"], ctx["seed"]
    focus = _mep_job_focus(ctx) or "EV chargers and 200A panel upgrades"
    where = f" in {city}" if city else ""
    subject = _pick(seed, "p_subj", (
        _safe_subject(f"{city} permit cad files" if city else None, "electrical permit cad files"),
        _safe_subject(f"cad plans for {short}", "electrical permit cad files"),
    ))
    opener = _pick(seed, "p_open", (
        f"Saw {short} handles {focus}{where}. Quick question: still paying $300 to $500+ to a CAD drafter for routine permit plans?",
        f"Noticed {short} does {focus}{where}. Still paying CAD drafters hundreds per job for site plans and load calcs?",
    ))
    what = (
        f"{BRAND_NAME} generates the full permit PDF, labeled site photo sheets, and editable "
        "AutoCAD (.dwg and .dxf) files in minutes with your company name and license number in "
        "the title block. No subscription."
    )
    ask = _pick(seed, "p_ask", (
        "Got a live job coming up? Reply and I will set you up with 1 free packet credit to test a real address.",
        "Want to test it on an upcoming address? Reply here and I will send over 1 free packet credit.",
    ))
    return subject, [opener, what, ask]


def _ahj_checklist(ctx: dict[str, Any]) -> tuple[str, list[str]]:
    """Angle 2: Local building department submittal + site photos + editable AutoCAD (.dwg/.dxf)."""
    city, short, seed = ctx["city"], ctx["short"], ctx["seed"]
    focus = _mep_job_focus(ctx) or "residential service upgrades and EV chargers"
    where = f" in {city}" if city else ""
    dept = f"the {city} building department" if city else "the building department"
    subject = _pick(seed, "a_subj", (
        _safe_subject(f"{city} submittals" if city else None, "electrical submittals"),
        _safe_subject(f"permits at {short}", "electrical permit drawings"),
    ))
    opener = f"Saw {short} handles {focus}{where}."
    question = _pick(seed, "a_q", (
        f"When {dept} asks for a scaled site plan, single-line diagram, NEC 220 load calc, and panel photos, are you drafting those in-house or waiting on a drafter?",
        f"How does {short} put together site plans, single-line diagrams, NEC 220 calcs, and site photos when {dept} wants a complete submittal?",
    ))
    what = (
        f"We built {BRAND_NAME} to compile the submittal PDF, captioned site photo sheets, and "
        "editable AutoCAD (.dwg and .dxf) files with your license on the title block in under 5 "
        "minutes. Want 1 free credit to test on your next job?"
    )
    return subject, [opener, question, what]


def _panel_closer(ctx: dict[str, Any]) -> tuple[str, list[str]]:
    """Angle 3: 100A-to-200A panel upgrade & EV bid closer with NEC 220 + CAD/photo packet."""
    city, short, seed = ctx["city"], ctx["short"], ctx["seed"]
    where = f" in {city}" if city else ""
    subject = _pick(seed, "c_subj", (
        _safe_subject(f"{city} panel upgrades" if city else None, "nec 220 load calcs"),
        "nec 220 load calcs",
    ))
    hook = _pick(seed, "c_hook", (
        f"When {short} quotes a 100A-to-200A service upgrade or EV charger{where}, handing the homeowner a clean NEC 220 load calc and panel schedule closes bids faster and covers the submittal.",
        f"On 100A-to-200A panel upgrades and EV charger quotes{where}, a clean NEC 220 load calc and panel schedule helps win the job and sets up the city permit.",
    ))
    what = (
        f"{BRAND_NAME} turns one address into the permit PDF, site photo sheets, and editable "
        "AutoCAD (.dwg and .dxf) drawings with your company and license in the title block, pay per "
        "job with no monthly fee."
    )
    ask = "Want 1 free credit to run an upcoming address?"
    return subject, [hook, what, ask]


def _night_drafting(ctx: dict[str, Any]) -> tuple[str, list[str]]:
    """Angle 4: Stop burning evenings on permit drawings or paying outside CAD drafters."""
    city, short, seed = ctx["city"], ctx["short"], ctx["seed"]
    where = f" in {city}" if city else ""
    subject = _pick(seed, "n_subj", (
        _safe_subject(f"permit plans at {short}", "residential permit plans"),
        _safe_subject(f"{city} permit plans" if city else None, "residential permit plans"),
    ))
    hook = _pick(seed, "n_hook", (
        f"Most electrical shops{where} either burn evenings drawing permit plans or pay $300 to $500+ to outside CAD drafters.",
        f"Spending evenings on permit drawings or waiting on outside CAD drafters{where} eats into billable time fast.",
    ))
    what = (
        f"{BRAND_NAME} is a pay-per-packet tool (no subscription) that compiles the site plan, "
        "single-line diagram, NEC 220 load calc, site photo sheets, UL cut sheets, and editable "
        "AutoCAD (.dwg and .dxf) files in minutes for your review and sign-off."
    )
    ask = "Want me to send over 1 free credit so you can test a real address and see the CAD and PDF sheets?"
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
    note = "No links or attachments; send free credit link + $89 3-for-1 starter pack details after they reply."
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
            f"Last ping on this. If you are all set on permit drawings right now, no worries. "
            f"Whenever a 200A upgrade, subpanel, or EV job{f' in {city}' if city else ''} hits your desk "
            "and you do not want to pay a CAD drafter or spend the evening drafting, reply here and I will "
            f"drop you a free {BRAND_NAME} credit to try it."
        ]
        return _with_greeting(facts, paragraphs)

    if facts["first_name"]:
        paragraphs = [
            f"Quick bump in case you are out on jobs today. Happy to send 1 free {BRAND_NAME} "
            f"credit (no card, no subscription) so you can test a real{for_city} address and see "
            "the single-line, NEC 220 calc, site photos, and AutoCAD (.dwg and .dxf) files with "
            "your license on the title block.",
            "Want me to send that over?",
        ]
    else:
        paragraphs = [
            f"Quick bump on this. Who handles residential permit submittals at {short}? "
            f"Happy to send them 1 free{for_city} {BRAND_NAME} credit (no subscription) to test "
            "on a live job (PDF, site photos, and AutoCAD .dwg and .dxf)."
        ]
    return _with_greeting(facts, paragraphs)
