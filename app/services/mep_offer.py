"""MyElectricalPermit.com contractor emails: 4 distinct cold-email angles (A/B/C/D test),
zero links, zero em-dashes, zero DXF claims, and no 'free' in subject lines.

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

PROMPT_VERSION = "mep-offer-v3"
LABEL = "MyElectricalPermit.com"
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
    """Angle 1: Zero-risk live job test with 1 free packet credit."""
    city, short, seed = ctx["city"], ctx["short"], ctx["seed"]
    focus = _mep_job_focus(ctx) or "EV chargers and 200A panel upgrades"
    where = f" in {city}" if city else ""
    subject = _pick(seed, "p_subj", (
        _safe_subject(f"{city} permit drawings" if city else None, "electrical permit plans"),
        _safe_subject(f"permit plans for {short}", "electrical permit plans"),
    ))
    opener = _pick(seed, "p_open", (
        f"Saw {short} handles {focus}{where}.",
        f"Noticed {short} does {focus}{where}.",
    ))
    what = (
        "I built a self-serve tool that generates residential electrical permit packets in minutes "
        "(site plan, single-line, NEC 220 load calc, and cut sheets) with your company name and "
        "license number in the title block. No subscription and no sales call."
    )
    ask = _pick(seed, "p_ask", (
        "Got a live job coming up? Reply and I will set you up with 1 free packet credit to test on a real address.",
        "Want to test it on an upcoming address? Reply here and I will send over 1 free packet credit.",
    ))
    return subject, [opener, what, ask]


def _ahj_checklist(ctx: dict[str, Any]) -> tuple[str, list[str]]:
    """Angle 2: Local building department submittal question + license title block."""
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
        f"Quick question: when {dept} asks for a scaled site plan, single-line diagram, and NEC 220 load calc, are you drawing those yourself or paying an outside drafter?",
        f"Quick question: how does {short} handle scaled site plans, single-line diagrams, and NEC 220 calcs when {dept} requires a full submittal?",
    ))
    what = (
        "We built a pay-per-packet tool that builds the full submittal PDF with your license on the "
        "title block in under 5 minutes. Want 1 free credit to test it on your next job?"
    )
    return subject, [opener, question, what]


def _panel_closer(ctx: dict[str, Any]) -> tuple[str, list[str]]:
    """Angle 3: 100A-to-200A panel upgrade and NEC 220 load calc bid closer."""
    city, short, seed = ctx["city"], ctx["short"], ctx["seed"]
    where = f" in {city}" if city else ""
    subject = _pick(seed, "c_subj", (
        _safe_subject(f"{city} panel upgrades" if city else None, "nec 220 load calcs"),
        "nec 220 load calcs",
    ))
    hook = _pick(seed, "c_hook", (
        f"When {short} quotes a 100A-to-200A service upgrade or EV charger{where}, handing the homeowner a clean NEC 220 load calculation and panel schedule helps close the job faster and covers the city submittal.",
        f"On 100A-to-200A panel upgrades and EV charger quotes{where}, showing the homeowner a clean NEC 220 load calc and panel schedule closes the bid fast and satisfies the city.",
    ))
    what = (
        "Our tool turns one address into the full submittal PDF with your company name and license "
        "in the title block, pay per job with no monthly fee."
    )
    ask = "Want 1 free credit to run an upcoming address?"
    return subject, [hook, what, ask]


def _night_drafting(ctx: dict[str, Any]) -> tuple[str, list[str]]:
    """Angle 4: Stop burning evenings drafting plans or waiting on outside drafters."""
    city, short, seed = ctx["city"], ctx["short"], ctx["seed"]
    where = f" in {city}" if city else ""
    subject = _pick(seed, "n_subj", (
        _safe_subject(f"permit plans at {short}", "residential permit plans"),
        _safe_subject(f"{city} permit plans" if city else None, "residential permit plans"),
    ))
    hook = _pick(seed, "n_hook", (
        f"Most electrical shops{where} either wait days on outside drafters or burn evenings drawing residential permit plans themselves.",
        f"Waiting days on outside drafters or spending evenings putting together residential permit drawings{where} eats into billable hours fast.",
    ))
    what = (
        "We built a pay-per-packet generator (no subscription) that compiles the site plan, "
        "single-line diagram, NEC 220 load calc, and UL spec sheets in minutes, ready for your review and sign-off."
    )
    ask = "Want me to send over 1 free credit so you can run a real address and see the output?"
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
            f"Whenever a{for_city} 200A upgrade, subpanel, or EV job hits your desk and you do not "
            "want to spend the evening drafting, just reply here and I will drop you a free credit to try it."
        ]
        return _with_greeting(facts, paragraphs)

    if facts["first_name"]:
        paragraphs = [
            f"Quick bump in case you are out on jobs today. Happy to send 1 free permit credit "
            f"(no card, no subscription) so you can test a real{for_city} address and see the "
            "single-line and NEC 220 sheets with your license on the title block.",
            "Want me to send the link over?",
        ]
    else:
        paragraphs = [
            f"Quick bump on this. Who handles residential permit submittals at {short}? "
            f"Happy to send them 1 free{for_city} packet credit (no subscription) to test on a live job."
        ]
    return _with_greeting(facts, paragraphs)
