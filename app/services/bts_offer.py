"""Before They Sell emails: four cold-email angles (A/B/C/D test) for the people
who act on seller signals: agents and teams, brokerages, investors and flippers,
and developers.

Every first touch is plain text, link-free, em-dash-free, spam-safe, and under 90 words.
Deterministic phrasing variants inside each angle prevent identical copy across
the same brokerage domain while keeping A/B/C/D angle tracking intact.
SB 9 / SB 79 appear only for California leads.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Callable

from app.campaigns import (
    BEFORE_THEY_SELL_VERTICALS,
    REAL_ESTATE_AGENT,
    REAL_ESTATE_BROKERAGE,
    REAL_ESTATE_DEVELOPER,
    REAL_ESTATE_INVESTOR,
)
from app.services.outreach_audit_copy import (
    clean_business_name,
    contact_first_name,
    name_led_first_name,
    short_name,
)

PROMPT_VERSION = "bts-offer-v3"
LABEL = "Before They Sell"
SAMPLE_BRIEFING_URL = "https://beforetheysell.com/sample-briefing"
MAX_SUBJECT = 40


@dataclass(frozen=True)
class Segment:
    label: str        # board and verification note
    owners: str       # what the ranked briefing holds
    sourcing: str     # who to ask for when there's no contact name


SEGMENTS: dict[str, Segment] = {
    REAL_ESTATE_AGENT: Segment("Agent", "homeowners", "prospecting"),
    REAL_ESTATE_BROKERAGE: Segment("Brokerage", "homeowners", "agent production tools"),
    REAL_ESTATE_INVESTOR: Segment("Investor", "owners", "deal sourcing"),
    REAL_ESTATE_DEVELOPER: Segment("Developer", "parcels", "site acquisition"),
}


def block_reason(context: dict[str, Any]) -> str | None:
    if context.get("vertical") not in BEFORE_THEY_SELL_VERTICALS:
        return "Before They Sell is only for real estate agents, brokerages, investors and developers."
    return None


def evidence_note(context: dict[str, Any]) -> str:
    return f"Segment: {SEGMENTS[context['vertical']].label}."


def _subject(candidate: str | None, fallback: str) -> str:
    text = (candidate or "").lower().strip()
    return text if text and len(text) <= MAX_SUBJECT else fallback.lower()


def _pick(seed: str, slot: str, options: tuple[str, ...]) -> str:
    """Deterministic phrasing pick per lead so copy varies without breaking A/B/C/D tests."""
    digest = hashlib.sha256(f"{seed}:{slot}".encode("utf-8")).hexdigest()
    return options[int(digest, 16) % len(options)]


def _facts(context: dict[str, Any]) -> dict[str, Any]:
    signals = context.get("site_signals") or {}
    vertical = context["vertical"]
    name = clean_business_name(context.get("name"))
    first_name = contact_first_name(context.get("to_address"), context.get("name"), signals.get("owner_name"))
    if first_name is None and vertical == REAL_ESTATE_AGENT:
        first_name = name_led_first_name(context.get("name"))
    city = (context.get("city") or "").strip() or None
    state = (context.get("state") or "").strip().upper() or None
    seed = str(context.get("place_id") or context.get("to_address") or name or vertical)
    return {
        "vertical": vertical,
        "segment": SEGMENTS[vertical],
        "short": short_name(name),
        "city": city,
        "california": state == "CA",
        "first_name": first_name,
        "in_city": f" in {city}" if city else "",
        "city_word": f" {city}" if city else "",
        "seed": seed,
    }


Writer = Callable[[dict[str, Any]], tuple[str, list[str]]]


def _before_listing(f: dict[str, Any]) -> tuple[str, list[str]]:
    """Angle A: 3 to 5 live local addresses pulled from municipal records."""
    city, v, seed = f["city"], f["vertical"], f["seed"]

    if v == REAL_ESTATE_INVESTOR:
        subj = _pick(seed, "a_subj", (
            _subject(f"stalled permits in {city}" if city else None, "stalled permits"),
            _subject(f"{city} off-market deals" if city else None, "off-market deals"),
        ))
        hook = _pick(seed, "a_hook", (
            f"By the time a distressed owner shows up on PropStream or a wholesaler list{f['in_city']}, 30 other buyers are already calling them.",
            f"Most off-market lists{f['in_city']} come from the same national apps and get called by dozens of buyers at once.",
        ))
        what = (
            "We track local city filings those apps miss: residential permits that stalled or expired, "
            "absentee landlords letting rental licenses lapse, and tax or deed notices matched to equity and owner records."
        )
        ask = _pick(seed, "a_ask", (
            f"Want me to send over 3 stalled-permit and absentee addresses{f['in_city']} that popped up this week?",
            f"I pulled 3 off-market{f['city_word']} addresses with the permit trail and owner info. Want to see them?",
        ))
        return subj, [hook, what, ask]

    if v == REAL_ESTATE_DEVELOPER:
        subj = _pick(seed, "a_subj", (
            _subject(f"{city} infill lots" if city else None, "infill lots"),
            _subject(f"off-market teardowns in {city}" if city else None, "off-market teardowns"),
        ))
        hook = _pick(seed, "a_hook", (
            f"Finding viable infill and teardown lots{f['in_city']} before land brokers bid them up is tough right now.",
            f"Viable teardown and infill lots{f['in_city']} usually get bid up the moment a land broker shops them.",
        ))
        upzone = "SB 9 and SB 79 upzoning eligibility" if f["california"] else "upzoning and lot-split eligibility"
        what = (
            f"We screen{f['city_word']} parcels every week for oversized lots, aging structures, "
            f"long-term ownership, nearby demo or ADU permits, and {upzone} so you can reach owners directly."
        )
        ask = _pick(seed, "a_ask", (
            f"Want me to send over 3 off-market infill addresses{f['in_city']} from this week?",
            f"Open to seeing 3{f['city_word']} infill parcel sheets so you can judge how we screen them?",
        ))
        return subj, [hook, what, ask]

    if v == REAL_ESTATE_BROKERAGE:
        subj = _pick(seed, "a_subj", (
            _subject(f"{f['short']} listing pipeline", "listing pipeline"),
            _subject(f"{city} seller signals" if city else None, "seller signals"),
        ))
        hook = _pick(seed, "a_hook", (
            f"Most brokerages hand agents the same MLS tools and shared lead portals every other office{f['in_city']} uses.",
            f"Giving agents the same shared lead portals every other brokerage{f['in_city']} pays for rarely builds a listing edge.",
        ))
        what = (
            "We turn weekly local building permits, rental license lapses, zoning shifts, and ownership records "
            "into 1-page seller sheets with drafted outreach your agents control."
        )
        ask = _pick(seed, "a_ask", (
            f"We only work with one office per market. Want to see a sample Monday list{f['in_city']}?",
            f"Open to seeing a sample Monday list{f['in_city']} so you can see what your agents would get?",
        ))
        return subj, [hook, what, ask]

    # REAL_ESTATE_AGENT
    subj = _pick(seed, "a_subj", (
        _subject(f"{city} off-market" if city else None, "off-market sellers"),
        _subject(f"3 sellers in {city}" if city else None, "off-market sellers"),
    ))
    hook = _pick(seed, "a_hook", (
        f"Most agents{f['in_city']} only hear a homeowner is selling after the sign goes up, or after 5 competitors bought the same Zillow or SmartZip lead.",
        f"By the time a home{f['in_city']} hits the MLS, the seller already picked an agent, and shared portals sold that lead to five offices.",
    ))
    what = (
        "We cross-reference local building permits, lapsed rental licenses, tax notices, and ownership records "
        "every week to spot likely sellers months before they list."
    )
    ask = _pick(seed, "a_ask", (
        f"I pulled 3 addresses{f['in_city']} from this week with the map, permit trail, and owner info. Want me to send them?",
        f"Want me to send over 3 live{f['city_word']} parcel sheets from this week so you can see the public record trail?",
    ))
    return subj, [hook, what, ask]


def _signal_question(f: dict[str, Any]) -> tuple[str, list[str]]:
    """Angle B: Direct operational question on a specific municipal trigger."""
    city, v, seed = f["city"], f["vertical"], f["seed"]

    if v == REAL_ESTATE_INVESTOR:
        subj = _pick(seed, "b_subj", (
            _subject(f"absentee rentals in {city}" if city else None, "absentee rentals"),
            _subject(f"{city} landlords" if city else None, "off-market landlords"),
        ))
        hook = _pick(seed, "b_hook", (
            f"When an out-of-state landlord{f['in_city']} lets a rental license lapse or gets hit with a stalled project, how do you catch them before they call an agent?",
            f"When a long-held{f['city_word']} rental gets a permit that stalls and expires, how do you hear about it? County records, a wholesaler, or not at all?",
        ))
        what = (
            "We pull local permit logs, rental registries, tax rolls, and ownership records every week and "
            "put the top matches onto 1-page deal sheets so you are the first buyer in their mailbox."
        )
        ask = f"Want me to send over 3{f['city_word']} addresses from this week?"
        return subj, [hook, what, ask]

    if v == REAL_ESTATE_DEVELOPER:
        if f["california"]:
            subj = _subject(f"{city} sb 9 / sb 79" if city else None, "sb 9 / sb 79 sites")
            hook = (
                f"How is your team screening{f['city_word']} parcels for SB 9 lot splits "
                "and SB 79 transit-upzoning sites right now? Cross-checking zoning maps and lot sizes by hand?"
            )
        else:
            subj = _subject(f"{city} site acquisition" if city else None, "site acquisition")
            hook = (
                f"How is your team screening{f['city_word']} parcels for lot-split, infill, "
                "or redevelopment potential right now? Cross-checking zoning maps and permit logs by hand?"
            )
        what = (
            "We automate that first pass every week and send ranked 1-page parcel sheets with the "
            "zoning overlay, permit history, and owner profile already compiled."
        )
        ask = f"Want me to send over 3{f['city_word']} parcels to take a look?"
        return subj, [hook, what, ask]

    if v == REAL_ESTATE_BROKERAGE:
        subj = _pick(seed, "b_subj", (
            _subject(f"agent lead spend in {city}" if city else None, "agent lead spend"),
            _subject(f"listing data for {f['short']}", "listing data"),
        ))
        hook = (
            f"When your agents buy seller leads{f['in_city']} today, how many other "
            "brokerages are getting the exact same homeowner at the exact same time?"
        )
        what = (
            "We replace shared portals with a private weekly permit and ownership feed for your markets. "
            "Every flagged home comes with the public record trail and a 1-page sheet, with no per-lead fees."
        )
        ask = f"Worth sending over a sample{f['city_word']} list so you can see what your agents would get?"
        return subj, [hook, what, ask]

    # REAL_ESTATE_AGENT
    subj = _pick(seed, "b_subj", (
        _subject(f"remodel permits in {city}" if city else None, "remodel permits"),
        _subject(f"{city} permits" if city else None, "local permits"),
    ))
    hook = _pick(seed, "b_hook", (
        f"When a 20-year homeowner{f['in_city']} pulls a pre-sale remodel permit or lets a short-term rental license lapse, how does your team find out before another agent gets the listing?",
        f"When a long-time{f['city_word']} owner pulls a remodel permit or drops a rental license, does anyone on your team see it before the sign goes up?",
    ))
    what = (
        "We track those city filings every week, match them with equity and ownership records, "
        "and put the top addresses on 1-page sheets with drafted outreach ready to go."
    )
    ask = f"Want me to send over 3{f['city_word']} addresses that popped up this week?"
    return subj, [hook, what, ask]


def _monday_list(f: dict[str, Any]) -> tuple[str, list[str]]:
    """Angle C: Precision farming / stop blind prospecting, delivered every Monday."""
    city, v, seed = f["city"], f["vertical"], f["seed"]

    if v == REAL_ESTATE_INVESTOR:
        subj = _pick(seed, "c_subj", (
            _subject(f"{city} deal sourcing" if city else None, "deal sourcing"),
            _subject(f"off-market in {city}" if city else None, "off-market sourcing"),
        ))
        hook = _pick(seed, "c_hook", (
            f"Pulling another 5,000-row county export{f['in_city']} and cold-calling blind burns a ton of time for thin margins.",
            f"Calling through massive cold lists{f['in_city']} hoping to stumble onto a motivated seller wastes hours every week.",
        ))
        what = (
            f"Every Monday we narrow{f['city_word']} down to the off-market owners actually showing movement: "
            "expired construction permits, long-held absentee equity, tax notices, and multi-property portfolios."
        )
        ask = f"Happy to send 3 live examples{f['in_city']} if you are buying right now. Worth a look?"
        return subj, [hook, what, ask]

    if v == REAL_ESTATE_DEVELOPER:
        subj = _pick(seed, "c_subj", (
            _subject(f"stalled builds in {city}" if city else None, "stalled builds"),
            _subject(f"{city} redevelopment" if city else None, "redevelopment sites"),
        ))
        hook = (
            f"Two of the best land signals{f['in_city']} never show up on LoopNet or the MLS: owners whose "
            "remodel or build permits stalled out, and long-term owners next door to active demo and ADU projects."
        )
        what = (
            "We track both across local building departments every week and pair them with lot size, zoning, "
            "and ownership data in a single Monday list."
        )
        ask = f"Open to seeing 3 live parcel sheets from {city}?" if city else "Open to seeing 3 live parcel sheets?"
        return subj, [hook, what, ask]

    if v == REAL_ESTATE_BROKERAGE:
        subj = _pick(seed, "c_subj", (
            _subject(f"{city} seller signals" if city else None, "seller signals"),
            _subject(f"monday list for {f['short']}", "monday list"),
        ))
        hook = (
            "Getting an agent in front of a homeowner before they interview 3 other brokerages is half the battle. "
            "Giving them a concrete reason to reach out is the other half."
        )
        what = (
            f"Every Monday we surface homeowners{f['in_city']} showing real pre-market signals (remodel permits, "
            "lapsed rental licenses, tax notices, upzoning, and long tenure) on 1-page sheets your agents can act on."
        )
        ask = f"Open to seeing a sample list{f['in_city']}?"
        return subj, [hook, what, ask]

    # REAL_ESTATE_AGENT
    subj = _pick(seed, "c_subj", (
        _subject(f"{city} farming" if city else None, "territory farming"),
        _subject(f"door knocking in {city}" if city else None, "territory farming"),
    ))
    hook = _pick(seed, "c_hook", (
        f"Door-knocking whole tracts or mailing postcards to 2,000 random doors{f['in_city']} is a brutal way to hunt for listings.",
        f"Mailing or knocking entire ZIP codes{f['in_city']} hoping to catch someone ready to move burns weekends for thin results.",
    ))
    what = (
        "Every Monday we narrow a farm down to the exact homes showing real triggers right now: "
        "remodel permits on long-held homes, stalled projects, lapsed rental licenses, and high-equity absentee owners."
    )
    ask = f"Want me to send 3 live examples{f['in_city']} so you can see how targeted it gets?"
    return subj, [hook, what, ask]


def _not_leads(f: dict[str, Any]) -> tuple[str, list[str]]:
    """Angle D: Anti-recycled portals / portfolio stacking / raw export contrast / one-office lock."""
    city, v, seed = f["city"], f["vertical"], f["seed"]

    if v == REAL_ESTATE_INVESTOR:
        subj = _pick(seed, "d_subj", (
            _subject(f"multi-property owners in {city}" if city else None, "multi-property owners"),
            _subject(f"{city} off-market" if city else None, "off-market owners"),
        ))
        hook = (
            f"One of the cleanest off-market plays{f['in_city']} is catching an absentee owner with 2+ properties "
            "the moment one of their rentals stalls on a permit or drops its license."
        )
        what = (
            "We automate that cross-check every week across local municipal filings and county ownership records, "
            "turning the top matches into ready-to-work 1-page deal sheets."
        )
        ask = f"Want me to send over 3{f['city_word']} examples so you can see how we flag them?"
        return subj, [hook, what, ask]

    if v == REAL_ESTATE_DEVELOPER:
        subj = _pick(seed, "d_subj", (
            _subject(f"{city} land pipeline" if city else None, "land pipeline"),
            _subject(f"off-market sites in {city}" if city else None, "off-market sites"),
        ))
        hook = (
            "Raw GIS and county exports hand you 10,000 rows and still leave your acquisition team doing "
            "hours of manual filtering."
        )
        what = (
            f"We run a weekly parcel screen{f['in_city']} that scores lots on size, "
            "zoning or upzoning, demolition permits, and ownership tenure. You only get the top sites on 1-page sheets."
        )
        ask = f"Want me to send over 3{f['city_word']} examples to see if they fit your buy box?"
        return subj, [hook, what, ask]

    if v == REAL_ESTATE_BROKERAGE:
        subj = _pick(seed, "d_subj", (
            _subject(f"{city} off-market data" if city else None, "off-market data"),
            _subject(f"{f['short']} / {city}" if city else None, "market data"),
        ))
        hook = (
            "We only partner with one team or brokerage per market so offices are not "
            "competing against each other on the same off-market data."
        )
        what = (
            "We track local building permits, rental registries, zoning overlays, and county ownership "
            "records every week, giving your agents ranked 1-page seller sheets months before homes hit the MLS."
        )
        ask = f"Want me to send over a sample{f['city_word']} list to see if it fits {f['short']}?"
        return subj, [hook, what, ask]

    # REAL_ESTATE_AGENT
    subj = _pick(seed, "d_subj", (
        _subject(f"recycled {city} leads" if city else None, "recycled leads"),
        _subject(f"{city} listing leads" if city else None, "listing leads"),
    ))
    hook = _pick(seed, "d_hook", (
        f"Shared lead portals sell the same homeowner to five agents{f['in_city']} at once and hide behind a mystery score that never explains why they might sell.",
        f"Most paid seller leads{f['in_city']} get recycled across multiple offices with zero proof of why the owner is actually moving.",
    ))
    what = (
        "We send a private weekly list built from local permits, rental registries, zoning shifts, and ownership "
        "records so you see the exact trigger on every parcel, with no per-lead pricing."
    )
    ask = f"Want me to send 3{f['city_word']} parcel sheets so you can compare it to what you use now?"
    return subj, [hook, what, ask]


_WRITERS: dict[str, Writer] = {
    "before_listing": _before_listing,
    "signal_question": _signal_question,
    "monday_list": _monday_list,
    "not_leads": _not_leads,
}


def _with_greeting(facts: dict[str, Any], paragraphs: list[str]) -> str:
    greeting = [f"Hi {facts['first_name']},"] if facts["first_name"] else []
    return "\n\n".join([*greeting, *paragraphs])


def write_email(context: dict[str, Any], angle: str) -> dict[str, str]:
    facts = _facts(context)
    subject, paragraphs = _WRITERS[angle](facts)
    note = f"No links or attachments; send live parcel briefs + {SAMPLE_BRIEFING_URL} after they reply."
    if not facts["first_name"]:
        note += " No contact name found, so there's no greeting."
    return {"subject": subject, "body": _with_greeting(facts, paragraphs), "note": note}


def write_follow_up(context: dict[str, Any], step: int) -> str:
    facts = _facts(context)
    seg, v = facts["segment"], facts["vertical"]
    in_city = facts["in_city"]

    if step >= 3:
        if v == REAL_ESTATE_AGENT:
            paragraphs = [
                f"Assuming you are full on listings{in_city} right now, so no worries. If you ever want to see what is showing up off-market in your farm before it hits the MLS, just reply here and I will send a few addresses over."
            ]
        elif v == REAL_ESTATE_INVESTOR:
            paragraphs = [
                f"Not sure if you are still actively buying{in_city} this quarter. If not, I will stop bugging you. If you are, reply here and I will drop 3 off-market addresses in your inbox."
            ]
        elif v == REAL_ESTATE_DEVELOPER:
            paragraphs = [
                f"Last note on this. If you are hunting infill or teardown lots{in_city} over the next 6 months, reply with your target neighborhoods and I will send 3 off-market parcels over."
            ]
        else:
            paragraphs = [
                f"Who oversees {seg.sourcing} at {facts['short']}? Happy to drop a sample{facts['city_word']} weekly list in their inbox."
            ]
        return _with_greeting(facts, paragraphs)

    # Step 1 (Day 3 value bump)
    if facts["first_name"] or v == REAL_ESTATE_AGENT:
        if v == REAL_ESTATE_INVESTOR:
            paragraphs = [
                "Quick bump on this. Each sheet has the parcel map, permit or violation trail, estimated equity, and owner mailing info compiled on one page.",
                f"Want me to send 3 over{in_city}?",
            ]
        elif v == REAL_ESTATE_BROKERAGE:
            paragraphs = [
                "Quick follow-up here. Happy to send over a sample Monday list and a 1-page parcel sheet so you can see what your agents would walk into every week. Worth a look?"
            ]
        else:
            paragraphs = [
                "Circling back on this. These are not raw spreadsheets. Each property comes on a 1-page sheet with the parcel map, exact public record triggers, and owner details.",
                f"Want me to send 3 over{in_city}?",
            ]
    else:
        paragraphs = [
            f"Circling back on this. Who handles {seg.sourcing} at {facts['short']}? Happy to send them 3 live{facts['city_word']} parcel sheets showing the map, public records, and owner details on one page."
        ]
    return _with_greeting(facts, paragraphs)
