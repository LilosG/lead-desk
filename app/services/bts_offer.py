"""Before They Sell emails: four cold-email angles (A/B/C/D test) for the people
who act on seller signals: agents and teams, brokerages, investors and flippers,
and developers.

Every first touch is plain text, link-free and under 90 words, and ends on the
same low-effort ask (a sample weekly briefing), so the A/B/C/D results measure
the angle and nothing else. The briefing link goes out only after a reply.

Copy states only what the product does (docs in LilosG/territory-signals): public
and owner records matched to parcels, scored by published rules, a weekly ranked
list, drafted outreach a person approves, no per-lead pricing. No numbers, no
results, no client names. SB 9 / SB 79 are California law, so they appear only
for California leads.
"""
from __future__ import annotations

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

PROMPT_VERSION = "bts-offer-v1"
LABEL = "Before They Sell"
SAMPLE_BRIEFING_URL = "https://beforetheysell.com/sample-briefing"
MAX_SUBJECT = 40


@dataclass(frozen=True)
class Segment:
    label: str        # board and verification note
    owners: str       # what the ranked list holds
    signals: str      # three record types this audience acts on
    sourcing: str     # who to ask for when there's no contact name
    ask: str


_AGENT_SIGNALS = ("a remodel permit on a home owned 20+ years, a short-term rental license "
                  "that lapsed, a project that stalled")
_INVESTOR_SIGNALS = ("long-held absentee rentals, permits that stalled and expired, "
                     "short-term rental licenses that were pulled")
_DEVELOPER_SIGNALS_CA = ("lots well above the area median, estimated SB 9 and SB 79 eligibility, "
                         "demolition and lot-split permits")
_DEVELOPER_SIGNALS = ("lots well above the area median, long ownership, "
                      "demolition and lot-split permits")
_ASK = "Want me to send you a sample weekly briefing so you can see what it looks like?"

SEGMENTS: dict[str, Segment] = {
    REAL_ESTATE_AGENT: Segment("Agent", "homeowners", _AGENT_SIGNALS, "prospecting", _ASK),
    REAL_ESTATE_BROKERAGE: Segment(
        "Brokerage", "homeowners", _AGENT_SIGNALS, "agent prospecting tools",
        "Want me to send a sample weekly briefing so you can see what your agents would get?",
    ),
    REAL_ESTATE_INVESTOR: Segment("Investor", "owners", _INVESTOR_SIGNALS, "deal sourcing", _ASK),
    REAL_ESTATE_DEVELOPER: Segment("Developer", "parcels", _DEVELOPER_SIGNALS, "site acquisition", _ASK),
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


def _facts(context: dict[str, Any]) -> dict[str, Any]:
    signals = context.get("site_signals") or {}
    vertical = context["vertical"]
    name = clean_business_name(context.get("name"))
    first_name = contact_first_name(context.get("to_address"), context.get("name"), signals.get("owner_name"))
    if first_name is None and vertical == REAL_ESTATE_AGENT:
        # An agent's Google profile is usually their own name.
        first_name = name_led_first_name(context.get("name"))
    city = (context.get("city") or "").strip() or None
    state = (context.get("state") or "").strip().upper() or None
    segment = SEGMENTS[vertical]
    california = state == "CA"
    if vertical == REAL_ESTATE_DEVELOPER and california:
        segment = Segment(segment.label, segment.owners, _DEVELOPER_SIGNALS_CA, segment.sourcing, segment.ask)
    return {
        "vertical": vertical,
        "segment": segment,
        "short": short_name(name),
        "city": city,
        "california": california,
        "first_name": first_name,
        "in_city": f" in {city}" if city else "",
        "city_word": f" {city}" if city else "",
    }


Writer = Callable[[dict[str, Any]], tuple[str, list[str]]]


def _before_listing(f: dict[str, Any]) -> tuple[str, list[str]]:
    """A: the first-to-know idea. Sellers leave records before they list."""
    seg, city, v = f["segment"], f["city"], f["vertical"]
    if v == REAL_ESTATE_INVESTOR:
        subject = _subject(f"{city} off-market owners" if city else None, "off-market owners")
        hook = (f"Off-market deals{f['in_city']} often show up in public records before anyone "
                f"calls the owner: {seg.signals}.")
        what = ("I built Before They Sell to match those records to each parcel and rank the owners "
                "worth a conversation every week, with the record behind each score.")
    elif v == REAL_ESTATE_DEVELOPER:
        subject = _subject(f"{city} land before it lists" if city else None, "land before it lists")
        hook = f"Development sites{f['in_city']} often show up in public records before a listing: {seg.signals}."
        what = ("I built Before They Sell to screen each parcel in a territory against those records "
                "and rank the ones worth a closer look every week, with the reason behind each score.")
    else:
        brokerage = v == REAL_ESTATE_BROKERAGE
        subject = (_subject("seller signals for your agents", "seller signals") if brokerage
                   else _subject(f"{city} sellers before they list" if city else None, "sellers before they list"))
        hook = f"Homeowners{f['in_city']} often leave a public trail before they ever call an agent: {seg.signals}."
        what = ("I built Before They Sell to match those records to each parcel in your territory and "
                + ("give your agents one ranked list each week" if brokerage
                   else "rank the likeliest sellers each week")
                + ", with the reason behind each score.")
    return subject, [hook, what, seg.ask]


def _signal_question(f: dict[str, Any]) -> tuple[str, list[str]]:
    """B: one specific record, asked as a question they can answer in a line."""
    seg, city, v = f["segment"], f["city"], f["vertical"]
    if v == REAL_ESTATE_INVESTOR:
        subject = _subject(f"stalled permits in {city}" if city else None, "stalled permits")
        hook = (f"Quick question: when a long-held{f['city_word']} rental gets a permit that stalls and "
                "expires, how do you hear about it? County records, a wholesaler, or not at all?")
        what = ("Before They Sell watches permits, rental licenses and owner records across a territory "
                "and ranks the owners worth a conversation each week, with the record behind each one.")
    elif v == REAL_ESTATE_DEVELOPER:
        if f["california"]:
            subject = _subject(f"lot splits in {city}" if city else None, "sb 9 lot splits")
            hook = (f"Quick question: how are you screening{f['city_word']} parcels for SB 9 lot splits "
                    "and SB 79 transit sites right now? Zoning, lot size and transit stops by hand?")
            what = ("Before They Sell runs that first screen across a territory every week and ranks the "
                    "parcels worth a closer look, with every eligibility call labeled as an estimate.")
        else:
            subject = _subject(f"development sites in {city}" if city else None, "development sites")
            hook = (f"Quick question: how are you screening{f['city_word']} parcels for development "
                    "potential right now? Zoning, lot size and permit history by hand?")
            what = ("Before They Sell runs that first screen across a territory every week and ranks the "
                    "parcels worth a closer look, with the record behind each one.")
    else:
        brokerage = v == REAL_ESTATE_BROKERAGE
        subject = _subject(f"remodel permits in {city}" if city else None, "remodel permits")
        who = ("do your agents hear about it before a competing brokerage does?" if brokerage
               else "does anyone on your team see it before the sign goes up?")
        hook = (f"Quick question: when a long-time{f['city_word']} owner pulls a remodel permit or lets "
                f"a rental license lapse, {who}")
        what = ("Before They Sell watches those records across your territory and turns them into a "
                "short ranked list each week, with a drafted letter for each owner.")
    return subject, [hook, what, seg.ask]


def _monday_list(f: dict[str, Any]) -> tuple[str, list[str]]:
    """C: the deliverable. What lands every Monday."""
    seg, v = f["segment"], f["vertical"]
    if v == REAL_ESTATE_INVESTOR:
        subject = "monday off-market list"
        picture = (f"What if every Monday you opened a short list of{f['city_word']} owners showing signs "
                   "they may sell, each with the record behind it?")
        what = ("That's Before They Sell. It pulls permits, rental licenses, tax rolls and owner records "
                "into one ranked view, set up for your territory.")
    elif v == REAL_ESTATE_DEVELOPER:
        subject = "monday parcel list"
        picture = (f"What if every Monday you opened a short list of{f['city_word']} parcels with "
                   "development potential, each with the lot, zoning and permit facts behind it?")
        what = ("That's Before They Sell. It pulls zoning, lot size, permits and owner records into one "
                "ranked view, set up for your territory.")
    else:
        reader = "your agents" if v == REAL_ESTATE_BROKERAGE else "you"
        subject = "monday seller list"
        picture = (f"What if every Monday {reader} opened a short list of{f['city_word']} homeowners showing "
                   "seller signals, each with the record behind the score and a drafted letter ready to approve?")
        what = ("That's Before They Sell. It pulls permits, rental licenses, tax rolls and owner records "
                "into one ranked view, set up for your territory.")
    return subject, [picture, what, seg.ask]


def _not_leads(f: dict[str, Any]) -> tuple[str, list[str]]:
    """D: the contrast. Not shared leads, not an export."""
    seg, v = f["segment"], f["vertical"]
    if v == REAL_ESTATE_DEVELOPER:
        subject = "not another parcel export"
        hook = ("Not another parcel export. Before They Sell is set up for your territory: zoning, lot "
                "size, permits and owner records matched to each parcel, scored by rules you can read, "
                "so you know why a site made the list.")
        close = "No per-lead pricing, and no owner gets contacted without your approval."
    elif v == REAL_ESTATE_INVESTOR:
        subject = "not another lead list"
        hook = ("Not another list everyone else pulled too. Before They Sell is set up for your territory: "
                "permits, rental licenses and owner records matched to each parcel, scored by rules you "
                "can read, so you know why an owner made the list.")
        close = "No per-lead pricing, and no owner gets contacted without your approval."
    else:
        subject = "not another lead list"
        hook = ("Not pitching shared leads. Before They Sell builds a team its own territory feed: public "
                "and owner records matched to each parcel, scored by rules you can read, so you know why "
                "an owner made the list.")
        approver = "an agent's" if v == REAL_ESTATE_BROKERAGE else "your"
        close = f"No per-lead pricing, and nothing goes out without {approver} approval."
    return subject, [hook, close, seg.ask]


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
    note = f"No links or attachments; send {SAMPLE_BRIEFING_URL} after they reply."
    if not facts["first_name"]:
        note += " No contact name found, so there's no greeting."
    return {"subject": subject, "body": _with_greeting(facts, paragraphs), "note": note}


def write_follow_up(context: dict[str, Any], step: int) -> str:
    facts = _facts(context)
    seg = facts["segment"]
    if facts["first_name"] or facts["vertical"] == REAL_ESTATE_AGENT:
        # An agent is the person who reads it, named or not.
        paragraph = (
            "Quick bump in case this got buried. The sample briefing shows what a week looks like: "
            f"the ranked {seg.owners}, the record behind each score and the drafted outreach. "
            "Want me to send it over?"
        )
    else:
        paragraph = (
            f"Quick bump on this. Who handles {seg.sourcing} at {facts['short']}? Happy to send them a "
            f"sample weekly briefing so they can see the ranked {seg.owners} and the record behind each score."
        )
    return _with_greeting(facts, [paragraph])
