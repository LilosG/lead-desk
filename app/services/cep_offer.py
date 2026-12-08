"""CommercialElectricPermits.com outreach copy: 4 distinct A/B/C/D cold-email angles
tailored automatically by commercial trade (Sign Shops, Commercial HVAC, Commercial Electricians).

Zero links, zero em-dashes, spam-safe phrasing, <90 words, lowercase subjects <=40 chars,
and low-friction sample-PDF + editable AutoCAD (.dwg and .dxf) CTAs.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any

from app.campaigns import (
    COMMERCIAL_ELECTRICIAN,
    COMMERCIAL_HVAC,
    COMMERCIAL_SIGN_COMPANY,
)
from app.services.outreach_audit_copy import (
    clean_business_name,
    contact_first_name,
    short_name,
)

PROMPT_VERSION = "cep-offer-v1"
LABEL = "CommercialElectricPermits.com"
BRAND_NAME = "CommercialElectricPermits"
MAX_SUBJECT = 40


@dataclass(frozen=True)
class TradeProfile:
    key: str
    label: str
    work_phrase: str
    code_hook_ca: str
    code_hook_general: str
    sample_label: str


TRADES: dict[str, TradeProfile] = {
    "sign": TradeProfile(
        key="sign",
        label="Sign shop",
        work_phrase="illuminated exterior signs and channel letters",
        code_hook_ca="NEC 600 one-line, 2025 Title 24 NRCC-LTS-01-E lighting forms, and landlord authorization sheet",
        code_hook_general="NEC 600 sign circuit one-line, sign schedule, and landlord authorization sheet",
        sample_label="illuminated sign permit packet",
    ),
    "hvac": TradeProfile(
        key="hvac",
        label="Commercial HVAC",
        work_phrase="commercial rooftop HVAC changeouts",
        code_hook_ca="NEC 440 MCA/MOCP feeder sizing, roof disconnect one-line, and 2025 Title 24 mechanical summary",
        code_hook_general="NEC 440 MCA/MOCP feeder and breaker sizing, EGC table check, and roof disconnect one-line",
        sample_label="like-for-like RTU permit packet",
    ),
    "electric": TradeProfile(
        key="electric",
        label="Commercial electrical",
        work_phrase="commercial subpanels, tenant improvements, and Level 2 EV installs",
        code_hook_ca="3-phase NEC 220.87 demand calcs, single-line diagrams, and CEC fault-current checks",
        code_hook_general="3-phase NEC 220.87 load calcs, single-line diagrams, and fault-current checks",
        sample_label="commercial 3-phase subpanel packet",
    ),
}


def resolve_trade(context: dict[str, Any]) -> TradeProfile:
    vertical = (context.get("vertical") or "").strip().lower()
    name = (context.get("name") or "").lower()
    types = [str(t).lower() for t in (context.get("types") or [])]
    primary = (context.get("primary_type") or "").lower()

    if (
        vertical == COMMERCIAL_SIGN_COMPANY
        or "sign" in vertical
        or "sign" in name
        or any("sign" in t for t in types)
    ):
        return TRADES["sign"]
    if (
        vertical in (COMMERCIAL_HVAC, "hvac")
        or "hvac" in vertical
        or "mechanical" in name
        or "air conditioning" in name
        or "heating" in name
        or "hvac" in primary
    ):
        return TRADES["hvac"]
    return TRADES["electric"]


_SIGN_NOISE_RE = re.compile(
    r"\b(print|printing|banner|banners|vinyl|wrap|wraps|decal|t-?shirt|apparel|embroidery|custom\s+neon|neon\s+art|metal\s+sign\s+with\s+led|wedding|notary|engraving|trophy)\b",
    re.I,
)
_SIGN_EXTERIOR_RE = re.compile(
    r"\b(channel\s+letters?|monument\s+signs?|pylon\s+signs?|storefront\s+signs?|building\s+signs?|cabinet\s+signs?|sign\s+permits?|c-?45|ul\s*48|sign\s+installation)\b",
    re.I,
)


def block_reason(context: dict[str, Any]) -> str | None:
    if (context.get("qualification") or "").strip().lower() == "franchise":
        return f"{LABEL} skips national franchises."
    vertical = (context.get("vertical") or "").strip().lower()
    name = (context.get("name") or "").lower()
    if _SIGN_NOISE_RE.search(name):
        site_blob = " ".join(
            str(x or "") for x in (
                context.get("title"),
                context.get("meta_description"),
                " ".join(context.get("offering_titles") or []),
            )
        )
        if not _SIGN_EXTERIOR_RE.search(site_blob):
            return f"{LABEL} skips print, banner, and consumer neon decor shops."
    allowed_verticals = {
        COMMERCIAL_SIGN_COMPANY,
        COMMERCIAL_HVAC,
        COMMERCIAL_ELECTRICIAN,
        "electrician",
        "hvac",
    }
    if vertical in allowed_verticals or any(w in vertical for w in ("sign", "hvac", "electric")):
        return None
    if any(w in name for w in ("sign", "electric", "hvac", "mechanical", "lighting")):
        return None
    return f"{LABEL} only pitches commercial sign, HVAC, and electrical contractors."


def _safe_subject(candidate: str | None, fallback: str) -> str:
    low = (candidate or "").lower().strip()
    return low if low and len(low) <= MAX_SUBJECT else fallback.lower()


def _pick(seed: str, slot: str, options: tuple[str, ...]) -> str:
    digest = hashlib.sha256(f"{seed}:{slot}".encode("utf-8")).hexdigest()
    return options[int(digest, 16) % len(options)]


def _code_hook(ctx: dict[str, Any]) -> str:
    trade: TradeProfile = ctx["trade"]
    return trade.code_hook_ca if ctx.get("state") == "CA" else trade.code_hook_general


def _cad_drafter(ctx: dict[str, Any]) -> tuple[str, list[str]]:
    """Angle 1: Outside CAD drafter / engineer turnaround vs 5-minute packet + .dwg."""
    city, short, seed, trade = ctx["city"], ctx["short"], ctx["seed"], ctx["trade"]
    where = f" in {city}" if city else ""
    for_city = f" {city}" if city else ""
    subject = _pick(seed, "c1_subj", (
        _safe_subject(f"{city} commercial permit plans" if city else None, "commercial permit plans"),
        _safe_subject(f"cad plans for {short}", "commercial permit cad files"),
    ))
    opener = _pick(seed, "c1_open", (
        f"Saw {short} handles {trade.work_phrase}{where}. Are you still waiting on outside CAD drafters when a city asks for electrical permit plans?",
        f"Noticed {short} does {trade.work_phrase}{where}. Still using an outside drafter for routine commercial electrical submittals?",
    ))
    what = (
        f"We built {BRAND_NAME} to generate the scaled aerial site plan, {_code_hook(ctx)}, "
        "and editable AutoCAD (.dwg and .dxf) files in minutes with your license in the title block."
    )
    ask = f"Want me to send over a sample{for_city} {trade.sample_label} with {short} in the title block?"
    return subject, [opener, what, ask]


def _local_ahj(ctx: dict[str, Any]) -> tuple[str, list[str]]:
    """Angle 2: Local city plan-check checklist + editable AutoCAD (.dwg/.dxf)."""
    city, short, seed, trade = ctx["city"], ctx["short"], ctx["seed"], ctx["trade"]
    where = f" in {city}" if city else ""
    for_city = f" {city}" if city else ""
    dept = f"{city} plan check" if city else "commercial plan check"
    subject = _pick(seed, "c2_subj", (
        _safe_subject(f"{city} commercial submittals" if city else None, "commercial submittals"),
        _safe_subject(f"permits at {short}", "commercial permit drawings"),
    ))
    opener = f"Saw {short} handles {trade.work_phrase}{where}."
    question = (
        f"When {dept} asks for a scaled site plan plus {_code_hook(ctx)}, are you drafting those "
        "in-house or sending them out?"
    )
    what = (
        f"{BRAND_NAME} compiles the multi-sheet submittal PDF and native AutoCAD (.dwg and .dxf) "
        f"files in under 5 minutes, pay per job with no subscription. Mind if I send a sample{for_city} packet?"
    )
    return subject, [opener, question, what]


def _scope_fit(ctx: dict[str, Any]) -> tuple[str, list[str]]:
    """Angle 3: Direct trade bottleneck (Sign NEC 600/T24, RTU NEC 440, or 3-phase NEC 220.87)."""
    city, short, seed, trade = ctx["city"], ctx["short"], ctx["seed"], ctx["trade"]
    where = f" in {city}" if city else ""
    for_city = f" {city}" if city else ""
    subj_fallback = (
        "sign permit drawings" if trade.key == "sign"
        else "rtu electrical plans" if trade.key == "hvac"
        else "commercial electrical plans"
    )
    subject = _safe_subject(f"{city} {subj_fallback}" if city else None, subj_fallback)
    hook = (
        f"On {trade.work_phrase}{where}, waiting a week on an outside drafter just to get the "
        f"electrical one-line and scaled site plan holds up installation schedules."
    )
    what = (
        f"{BRAND_NAME} turns one commercial address into the permit PDF ({_code_hook(ctx)}) "
        "plus editable AutoCAD (.dwg and .dxf) sheets ready for your review and sign-off."
    )
    ask = f"Got an upcoming{for_city} commercial address? Reply with it and I can send a sample PDF to look over."
    return subject, [hook, what, ask]


def _rollout_speed(ctx: dict[str, Any]) -> tuple[str, list[str]]:
    """Angle 4: Multi-site / fast-turnaround commercial bids & vendor PDF merge."""
    city, short, seed, trade = ctx["city"], ctx["short"], ctx["seed"], ctx["trade"]
    where = f" in {city}" if city else ""
    for_city = f" {city}" if city else ""
    subject = _pick(seed, "c4_subj", (
        _safe_subject(f"permit plans at {short}", "commercial permit plans"),
        _safe_subject(f"{city} permit cad" if city else None, "commercial permit cad"),
    ))
    hook = (
        f"Most {trade.label.lower()} teams{where} either burn estimator hours on permit drawings "
        "or wait days on outside CAD drafters for routine commercial jobs."
    )
    what = (
        f"{BRAND_NAME} generates the multi-sheet permit PDF, merges your vendor cut sheets, and "
        "exports editable AutoCAD (.dwg and .dxf) files with your company in the title block."
    )
    ask = f"Want me to send a sample{for_city} {trade.sample_label} so you can judge the sheets?"
    return subject, [hook, what, ask]


_WRITERS = {
    "cad_drafter": _cad_drafter,
    "local_ahj": _local_ahj,
    "scope_fit": _scope_fit,
    "rollout_speed": _rollout_speed,
}


def _facts(context: dict[str, Any]) -> dict[str, Any]:
    signals = context.get("site_signals") or {}
    name = clean_business_name(context.get("name"))
    first_name = contact_first_name(
        context.get("to_address"), context.get("name"), signals.get("owner_name")
    )
    city = (context.get("city") or "").strip() or None
    state = (context.get("state") or "").strip().upper() or None
    seed = str(context.get("place_id") or context.get("to_address") or name or "cep")
    return {
        "name": name,
        "short": short_name(name),
        "city": city,
        "state": state,
        "first_name": first_name,
        "trade": resolve_trade(context),
        "seed": seed,
    }


def _with_greeting(facts: dict[str, Any], paragraphs: list[str]) -> str:
    greeting = [f"Hi {facts['first_name']},"] if facts["first_name"] else []
    return "\n\n".join([*greeting, *paragraphs])


def write_email(context: dict[str, Any], angle: str) -> dict[str, str]:
    facts = _facts(context)
    subject, paragraphs = _WRITERS[angle](facts)
    trade: TradeProfile = facts["trade"]
    note = f"{trade.label} angle ({angle}); no links or attachments. Send sample {trade.sample_label} PDF on reply."
    if not facts["first_name"]:
        note += " No contact name found, so there's no greeting."
    return {"subject": subject, "body": _with_greeting(facts, paragraphs), "note": note}


def write_follow_up(context: dict[str, Any], step: int) -> str:
    facts = _facts(context)
    short, city, trade = facts["short"], facts["city"], facts["trade"]
    for_city = f" {city}" if city else ""

    if step >= 3:
        paragraphs = [
            f"Last note on this. If {short} is all set on commercial permit drawings right now, no worries. "
            f"Whenever {trade.work_phrase}{f' in {city}' if city else ''} need a fast site plan, one-line, "
            f"and editable AutoCAD (.dwg and .dxf) files, reply here and I can send over a sample {BRAND_NAME} packet."
        ]
        return _with_greeting(facts, paragraphs)

    if facts["first_name"]:
        paragraphs = [
            f"Quick bump in case you are out on a site walk. Happy to send over a sample{for_city} "
            f"{BRAND_NAME} {trade.sample_label} with {short} in the title block (multi-sheet PDF plus "
            "AutoCAD .dwg and .dxf files).",
            "Want me to send that over?",
        ]
    else:
        paragraphs = [
            f"Quick bump on this. Who handles commercial permit submittals at {short}? "
            f"Happy to send them a sample{for_city} {BRAND_NAME} {trade.sample_label} "
            "(PDF plus AutoCAD .dwg and .dxf) with your company in the title block."
        ]
    return _with_greeting(facts, paragraphs)
