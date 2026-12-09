"""The email angles each campaign can send, and how a lead gets one."""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass
from typing import Any

from app.campaigns import BEFORE_THEY_SELL, COMMERCIAL_ELECTRIC_PERMITS, EV_PERMITS, MY_ELECTRICAL_PERMIT, RESTAURANT_WEBSITES, SEO_WEBSITES, WEBSITE_PREVIEW

ROTATE = "rotate"
BEST = "best"


@dataclass(frozen=True)
class Angle:
    key: str
    label: str
    summary: str


ANGLES: dict[str, tuple[Angle, ...]] = {
    EV_PERMITS: (
        Angle("sample", "Sample packet", "City-specific permit checklist + offers a 1-page sample. No link."),
        Angle("project", "Project + routing", "Asks about upcoming jobs and who handles permitting. No link."),
        Angle("origin", "Origin story", "Peer contractor story about passing on permit-heavy jobs until drawing time dropped. No link."),
    ),
    MY_ELECTRICAL_PERMIT: (
        Angle("pro_starter", "CAD Drafter + Sample PDF", "Contrasts outside CAD drafter delays + offers sample 200A PDF & AutoCAD (.dwg/.dxf) with their title block. No link."),
        Angle("ahj_checklist", "Local AHJ + Sample Packet", "Asks how they handle local building dept site plans/NEC 220 + offers sample submittal packet & AutoCAD. No link."),
        Angle("panel_closer", "200A Upgrade + Test Address", "Focuses on 100A-to-200A service upgrade submittals + offers a sample packet on an address they are quoting. No link."),
        Angle("night_drafting", "Evening Relief + Sample PDF", "Contrasts evening drafting & outside drafters with 5-minute plans + offers sample PDF with their title block. No link."),
    ),
    RESTAURANT_WEBSITES: (
        Angle("platform_decouple", "POS Builder Decouple", "Calls out POS/platform website builder + 6-restaurant proof + zero backend/POS changes."),
        Angle("event_leads", "Event & Group Leads", "Leads with 100%+ private dining/group event lead lift (tailored to Tripleseat when detected)."),
        Angle("gbp_visibility", "GBP + Local Visibility", "Leads with active GBP management + fast custom front-end driving direct reservations."),
        Angle("short_proof", "Short Proof Question", "45-word peer note with 6-restaurant proof + zero POS changes + direct interest question."),
    ),
    COMMERCIAL_ELECTRIC_PERMITS: (
        Angle("cad_drafter", "CAD Drafter + Sample PDF", "Contrasts outside CAD drafter turnaround with 5-minute commercial PDF + AutoCAD (.dwg/.dxf). No link."),
        Angle("local_ahj", "Local Plan Check + .DWG", "Asks how they handle local commercial plan check site plans & calcs + offers sample packet. No link."),
        Angle("scope_fit", "Trade Code Bottleneck", "Tailors NEC 600/Title 24 (Signs), NEC 440 (RTU HVAC), or NEC 220.87 (3-Phase/EV) + offers test address sample. No link."),
        Angle("rollout_speed", "Estimator Time + Cut Sheets", "Hits estimator drafting time, vendor PDF merge & native AutoCAD (.dwg/.dxf) + offers sample packet. No link."),
    ),
    BEFORE_THEY_SELL: (
        Angle("before_listing", "Before the listing", "Zero-risk drop offering 3 to 5 live 1-page parcel briefs from local public records before the MLS. No link."),
        Angle("signal_question", "Signal question", "Asks how they catch a specific local trigger (remodel permit, lapsed rental, SB 9/79) today and offers live briefs. No link."),
        Angle("monday_list", "Precision farming", "Contrasts blind door-knocking, cold lists, or manual GIS work with a targeted Monday briefing and 1-page dossiers. No link."),
        Angle("not_leads", "Private territory", "Contrasts recycled shared portals and raw exports with a private territory feed, readable rules, and exclusivity. No link."),
    ),
    WEBSITE_PREVIEW: (
        Angle("built_for_you", "Built for you", "Leads with their Google reviews + live preview.lilosgrowth.com link + 48hr domain launch."),
        Angle("local_calls", "Capture local calls", "Connects Google review traffic to mobile conversion + live preview link + top-bar claim."),
        Angle("direct_waas", "Direct $99/mo WaaS", "Contrasts $3k+ upfront agency fees with $99/mo all-in subscription + live preview link."),
    ),
    SEO_WEBSITES: (
        Angle("chatgpt_pick", "ChatGPT pick", "Names competitors ChatGPT recommends in their city and offers the exact prompt and breakdown. No link."),
        Angle("competitor_gap", "Competitor gap", "Shows why the #1 local competitor is capturing Google and AI search calls and offers a side-by-side. No link."),
        Angle("website_draft", "Website / Maps fix", "Flags a broken GBP link (offers screenshot fix) or SSL/mobile/speed issue (offers live preview link). No link."),
    ),
}

RETIRED_LABELS: dict[str, dict[str, str]] = {
    EV_PERMITS: {
        "free_packet": "Free packet", "time_back": "Hours back", "guarantee": "30-day guarantee",
        "who_pulls": "Submittal checklist", "drawings": "EV & panel permits", "desk_work": "Permit desk work",
        "pro_starter": "Pro 1-free + 3-for-1",
    },
    MY_ELECTRICAL_PERMIT: {},
    COMMERCIAL_ELECTRIC_PERMITS: {},
    BEFORE_THEY_SELL: {},
    RESTAURANT_WEBSITES: {},
    WEBSITE_PREVIEW: {},
    SEO_WEBSITES: {
        "audit_attached": "Audit attached", "leader_vs_you": "Leader vs you",
        "ai_search": "AI / ChatGPT search", "competitor": "Competitor gap", "local_gap": "Local gap",
        "free_homepage": "Website mockup", "chatgpt_profile": "ChatGPT profile",
    },
}

ROTATION = {
    EV_PERMITS: ("sample", "project", "origin"),
    MY_ELECTRICAL_PERMIT: ("pro_starter", "ahj_checklist", "panel_closer", "night_drafting"),
    COMMERCIAL_ELECTRIC_PERMITS: ("cad_drafter", "local_ahj", "scope_fit", "rollout_speed"),
    BEFORE_THEY_SELL: ("before_listing", "signal_question", "monday_list", "not_leads"),
    RESTAURANT_WEBSITES: ("platform_decouple", "event_leads", "gbp_visibility", "short_proof"),
    WEBSITE_PREVIEW: ("built_for_you", "local_calls", "direct_waas"),
    SEO_WEBSITES: ("chatgpt_pick", "competitor_gap", "website_draft"),
}


_PROFILE_ANGLE = Angle(
    "chatgpt_profile",
    "ChatGPT profile",
    "Offers to check and walk through claiming their ChatGPT business profile. No link.",
)


def profile_offer_enabled() -> bool:
    return False


def angle_options(campaign: str) -> list[dict[str, Any]]:
    angles = list(ANGLES[campaign])
    if campaign == SEO_WEBSITES and profile_offer_enabled():
        angles.append(_PROFILE_ANGLE)
    return [asdict(angle) for angle in angles]


def angle_label(campaign: str, key: str | None) -> str:
    for angle in ANGLES[campaign]:
        if angle.key == key:
            return angle.label
    return RETIRED_LABELS.get(campaign, {}).get(key or "", "Original email")


def stable_pick(place_id: str, options: tuple[str, ...]) -> str:
    """The same lead always lands on the same option."""
    return options[int(hashlib.sha256(place_id.encode()).hexdigest(), 16) % len(options)]


def is_known(campaign: str, key: str) -> bool:
    if campaign == SEO_WEBSITES and key == _PROFILE_ANGLE.key:
        return True
    return any(angle.key == key for angle in ANGLES[campaign])


def resolve_angle(campaign: str, place_id: str, requested: str | None, current: str | None) -> str:
    """A chosen angle wins, then the lead's existing one, then the rotation."""
    if requested and requested != ROTATE:
        return requested
    if current and not requested and is_known(campaign, current):
        return current
    return stable_pick(place_id, ROTATION[campaign])
