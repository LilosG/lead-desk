"""Before They Sell: who gets it, what each angle says, and how it sits beside the
other campaigns. Copy checks are unit tests; the board and sequence run on SQL."""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import psycopg
import pytest
from psycopg_pool import ConnectionPool

PIPELINE = Path(__file__).resolve().parents[2] / "pipeline"
if str(PIPELINE) not in sys.path:
    sys.path.insert(0, str(PIPELINE))

import config as market_config  # noqa: E402
import scoring as S  # noqa: E402
import verticals as vertical_config  # noqa: E402
from discover import wrong_vertical  # noqa: E402
from enrich import SiteFindings  # noqa: E402
from store import PostgresStore  # noqa: E402

from app.campaigns import (  # noqa: E402
    BEFORE_THEY_SELL, BEFORE_THEY_SELL_VERTICALS, CAMPAIGNS, EV_PERMITS, SEO_WEBSITES,
)
from app.integrations.gmail import GmailDraftResult  # noqa: E402
from app.repositories.outreach import OutreachRepository  # noqa: E402
from app.repositories.outreach_board import OutreachBoardRepository  # noqa: E402
from app.repositories.outreach_gmail import OutreachGmailRepository  # noqa: E402
from app.services import bts_offer, permit_offer  # noqa: E402
from app.services.email_angles import ANGLES, ROTATION, resolve_angle  # noqa: E402
from app.services.outreach import (  # noqa: E402
    CAN_SPAM_FOOTER, OutreachBlocked, OutreachService, footer_for, uses_old_copy,
)
from app.services.outreach_audit_copy import name_led_first_name  # noqa: E402
from app.services.outreach_board import OutreachBoardService, gmail_block_reason, lead_note  # noqa: E402

ANGLE_KEYS = [a.key for a in ANGLES[BEFORE_THEY_SELL]]
CONTACTS = {
    "real_estate_agent": ("Jessica Moreno, Realtor | Compass", "info@jmhomes.com", "Jessica"),
    "real_estate_brokerage": ("Pacific Coast Realty Group", "mark@pcrg.com", "Mark"),
    "real_estate_investor": ("SoCal Home Buyers LLC", "info@socalhb.com", None),
    "real_estate_developer": ("Ridgeline Development Inc", "info@ridgeline.com", None),
}


def _ctx(vertical: str, *, city: str | None = "San Diego", state: str | None = "CA", **changes) -> dict:
    name, email, _ = CONTACTS[vertical]
    return {"place_id": f"ctx-{vertical}", "vertical": vertical, "name": name, "to_address": email,
            "city": city, "state": state, "campaign_key": BEFORE_THEY_SELL, **changes}


# --- copy ---

@pytest.mark.parametrize("vertical", BEFORE_THEY_SELL_VERTICALS)
@pytest.mark.parametrize("angle", ANGLE_KEYS)
@pytest.mark.parametrize("city,state", [("San Diego", "CA"), ("Scottsdale", "AZ"), (None, None)])
def test_every_first_touch_is_short_link_free_and_ends_on_the_one_ask(vertical, angle, city, state):
    written = bts_offer.write_email(_ctx(vertical, city=city, state=state), angle)
    body, subject = written["body"], written["subject"]
    assert len(body.split()) <= 90
    assert 0 < len(subject) <= 40 and subject == subject.lower()
    assert "http" not in body and "www." not in body and ".com" not in body
    assert "None" not in body + subject
    last_line = body.splitlines()[-1].lower()
    assert body.endswith("?") and any(k in last_line for k in ("brief", "example", "briefing", "sheet", "list", "parcel", "send", "look", "see", "address", "sample", "open", "want", "worth"))
    assert "—" not in body and "–" not in body
    expected = CONTACTS[vertical][2]
    assert body.startswith(f"Hi {expected},\n\n") if expected else not body.startswith("Hi ")


@pytest.mark.parametrize("angle", ANGLE_KEYS)
def test_the_four_angles_are_different_emails(angle):
    bodies = {bts_offer.write_email(_ctx("real_estate_agent"), key)["body"] for key in ANGLE_KEYS}
    subjects = {bts_offer.write_email(_ctx("real_estate_agent"), key)["subject"] for key in ANGLE_KEYS}
    assert len(bodies) == len(subjects) == 4


def test_each_segment_gets_its_own_wording():
    agent = bts_offer.write_email(_ctx("real_estate_agent"), "before_listing")["body"]
    broker = bts_offer.write_email(_ctx("real_estate_brokerage"), "before_listing")["body"]
    investor = bts_offer.write_email(_ctx("real_estate_investor"), "before_listing")["body"]
    developer = bts_offer.write_email(_ctx("real_estate_developer"), "before_listing")["body"]
    assert "MLS" in agent and "addresses" in agent
    assert "your agents" in broker
    assert "San Diego" in investor and "stalled" in investor
    assert "infill" in developer and "San Diego" in developer


def test_sb9_and_sb79_appear_only_for_california():
    for angle in ANGLE_KEYS:
        ca = bts_offer.write_email(_ctx("real_estate_developer"), angle)["body"]
        az = bts_offer.write_email(_ctx("real_estate_developer", city="Scottsdale", state="AZ"), angle)["body"]
        assert "SB " not in az
        if angle in ("before_listing", "signal_question"):
            assert "SB 9" in ca and "SB 79" in ca
    for vertical in ("real_estate_agent", "real_estate_brokerage", "real_estate_investor"):
        for angle in ANGLE_KEYS:
            assert "SB " not in bts_offer.write_email(_ctx(vertical), angle)["body"]


def test_copy_makes_no_number_result_or_price_claims():
    for vertical in BEFORE_THEY_SELL_VERTICALS:
        for angle in ANGLE_KEYS:
            body = bts_offer.write_email(_ctx(vertical), angle)["body"].lower()
            for banned in ("$", "%", "guarantee", "clients", "kaiser", "rachael", "proven", "free trial"):
                assert banned not in body, (vertical, angle, banned)


def test_the_follow_up_is_link_free_and_fits_the_contact():
    named = bts_offer.write_follow_up(_ctx("real_estate_brokerage"), 2)
    assert named.startswith("Hi Mark,\n\nQuick follow-up here.") and named.endswith("?")
    generic = bts_offer.write_follow_up(_ctx("real_estate_investor"), 2)
    assert generic.startswith("Circling back on this. Who handles deal sourcing at SoCal Home Buyers?")
    developer = bts_offer.write_follow_up(_ctx("real_estate_developer"), 2)
    assert "site acquisition at Ridgeline Development" in developer and "parcel sheets" in developer
    # An agent reads their own inbox, so no "who handles" line even with no name.
    agent = bts_offer.write_follow_up(_ctx("real_estate_agent", name="Coastline Realty", to_address="info@c.com"), 2)
    assert agent.startswith("Circling back on this.")
    for text in (named, generic, developer, agent):
        assert "http" not in text and "None" not in text and "—" not in text and "–" not in text


def test_an_agents_own_name_on_the_listing_becomes_the_greeting():
    assert name_led_first_name("Jessica Moreno, Realtor | Compass") == "Jessica"
    assert name_led_first_name("Mark Davis - Keller Williams") == "Mark"
    assert name_led_first_name("Kelly Realty Group") is None
    assert name_led_first_name("Pacific Coast Realty") is None
    assert name_led_first_name("Jessica") is None
    # Only agents: a brokerage named after its founder isn't the person reading.
    written = bts_offer.write_email(_ctx("real_estate_brokerage", name="Mark Davis Realty Group",
                                         to_address="office@mdrg.com"), "monday_list")
    assert not written["body"].startswith("Hi ")


# --- the service ---

def test_only_the_real_estate_audience_can_get_it():
    service = OutreachService(object())
    with pytest.raises(OutreachBlocked, match="only for real estate agents"):
        service.write_offer_draft({**_ctx("real_estate_agent"), "vertical": "electrician"}, None)
    with pytest.raises(OutreachBlocked, match="only for electricians"):
        service.write_offer_draft({**_ctx("real_estate_agent"), "campaign_key": EV_PERMITS}, None)


def test_the_draft_is_signed_before_they_sell_and_marked_current():
    service = OutreachService(object())
    written = service.write_offer_draft(_ctx("real_estate_agent"), "best")
    assert written["angle"] in ROTATION[BEFORE_THEY_SELL]
    assert written["body"].endswith(footer_for(BEFORE_THEY_SELL))
    assert "Mike Prickett\nBefore They Sell, by Lilos Growth" in written["body"]
    assert "reply \"no thanks\"" in written["body"]
    assert written["claim_signal"] == "before_they_sell_offer"
    assert written["prompt_version"] == bts_offer.PROMPT_VERSION
    assert written["verification_note"].startswith("Segment: Agent. No links")
    assert not uses_old_copy({"claim_signal": "before_they_sell_offer",
                              "generation_prompt_version": bts_offer.PROMPT_VERSION})
    assert uses_old_copy({"claim_signal": "before_they_sell_offer", "generation_prompt_version": "bts-offer-v0"})


def test_other_campaigns_keep_the_lilos_signature():
    assert footer_for(SEO_WEBSITES) == footer_for(EV_PERMITS) == CAN_SPAM_FOOTER
    assert CAN_SPAM_FOOTER.startswith("Mike Prickett\nLilos Growth")


def test_rotation_spreads_leads_over_all_four_angles_and_is_stable():
    picks = {resolve_angle(BEFORE_THEY_SELL, f"p{i}", None, None) for i in range(60)}
    assert picks == set(ROTATION[BEFORE_THEY_SELL]) == set(ANGLE_KEYS)
    assert resolve_angle(BEFORE_THEY_SELL, "p1", None, None) == resolve_angle(BEFORE_THEY_SELL, "p1", "rotate", None)
    assert resolve_angle(BEFORE_THEY_SELL, "p1", "not_leads", "monday_list") == "not_leads"


def test_block_reason_uses_this_campaigns_claim():
    item = {"campaign_key": BEFORE_THEY_SELL, "channel": "email", "to_address": "a@b.com", "subject": "s",
            "body": "b", "verification_status": "verified", "claim_signal": "ev_permit_offer",
            "generation_prompt_version": permit_offer.PROMPT_VERSION}
    assert gmail_block_reason(item, gmail_connected=True) == "Click Regenerate draft to write this campaign's email."
    current = {**item, "claim_signal": "before_they_sell_offer", "generation_prompt_version": bts_offer.PROMPT_VERSION}
    assert gmail_block_reason(current, gmail_connected=True) is None


def test_lead_note_names_the_segment():
    assert lead_note({"vertical": "real_estate_investor", "review_count": 12}, BEFORE_THEY_SELL) == "Investor · 12 reviews"
    assert lead_note({"vertical": "real_estate_agent", "review_count": None}, BEFORE_THEY_SELL) == "Agent"


# --- discovery presets ---

def test_every_audience_niche_is_a_real_estate_preset_sweeps_can_pick():
    for vertical in BEFORE_THEY_SELL_VERTICALS:
        assert vertical in market_config.VERTICALS
        assert vertical_config.vertical_profile(vertical) == "real_estate"
        assert len(market_config.VERTICALS[vertical]["queries"]) == 3
        # Trade-noise filters never drop a real estate business.
        assert not wrong_vertical({"name": "Acme", "types": ["real_estate_agency"],
                                   "primary_type": "real_estate_agency"}, vertical)
    assert CAMPAIGNS[BEFORE_THEY_SELL].min_candidate_reviews == 5


def test_the_migration_only_adds_the_campaign_row():
    sql = (Path(__file__).resolve().parents[2] / "sql/migrations/030_before_they_sell_campaign.sql").read_text()
    assert "insert into campaigns" in sql and "'before_they_sell'" in sql
    for statement in ("alter table", "drop ", "delete ", "update outreach_queue"):
        assert statement not in sql.lower()


# --- the board and the sequence, against real SQL ---

MARKET = "San Diego, CA, USA"


def _biz(pid: str, vertical: str, reviews: int, **kw) -> dict:
    row = {
        "place_id": pid, "name": f"{pid} Realty", "vertical": vertical, "matched_verticals": [vertical],
        "market": MARKET, "city": "San Diego", "state": "CA", "primary_type": "real_estate_agency",
        "types": ["real_estate_agency"], "business_status": "OPERATIONAL", "phone": "(619) 555-0100",
        "website_url": f"https://{pid}.example.com", "rating": 4.8, "review_count": reviews,
        "has_hours": True, "photo_count": 10, "last_review_days": 20, "recent_reviews_90d": 2,
        "is_franchise": False,
    }
    row.update(kw)
    return row


def _site(pid: str) -> SiteFindings:
    f = SiteFindings(place_id=pid)
    f.is_reachable = True
    f.has_ssl = True
    f.title = "San Diego Homes"
    f.title_length = len(f.title)
    f.meta_description = "Buying and selling homes in San Diego."
    f.h1_count = 1
    f.word_count = 800
    f.contact_page_url = f"https://{pid}.example.com/contact"
    f.emails_found = [f"hello@{pid}.example.com"]
    f.site_signals = {}
    return f


SEED = {
    "bts-agent": _biz("bts-agent", "real_estate_agent", 40),
    "bts-broker": _biz("bts-broker", "real_estate_brokerage", 6),
    "bts-investor": _biz("bts-investor", "real_estate_investor", 5),
    "bts-developer": _biz("bts-developer", "real_estate_developer", 9),
    "bts-tiny": _biz("bts-tiny", "real_estate_investor", 4),
    "bts-electric": _biz("bts-electric", "electrician", 80, primary_type="electrician", types=["electrician"]),
}
IN_CAMPAIGN = {"bts-agent", "bts-broker", "bts-investor", "bts-developer"}


@pytest.fixture(scope="module")
def pool():
    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        pytest.skip("DATABASE_URL not set; skipping Postgres-backed tests")
    store = PostgresStore(dsn)
    if not store.ping():
        pytest.skip("PostgreSQL not available")
    if store.get_active_run():
        pytest.skip("another run is active in this database")
    businesses = list(SEED.values())
    enrichment = {pid: _site(pid) for pid in SEED}
    run_id = store.start_run(MARKET, sorted({b["vertical"] for b in businesses}), 0)
    try:
        scored, baselines = S.score_all(businesses, enrichment)
        store.save_businesses(businesses, run_id)
        store.save_enrichment(enrichment)
        store.save_baselines(baselines, run_id)
        store.save_scores(scored, run_id)
        store.finish_run(run_id)
    except Exception:
        store.abandon_run(run_id, "before they sell seed failed")
        raise
    with ConnectionPool(dsn, open=True, kwargs={"row_factory": psycopg.rows.dict_row}) as connection_pool:
        yield connection_pool
        with connection_pool.connection() as conn:
            for table in ("outreach_follow_ups", "outreach_queue_events", "outreach_queue", "score_evidence",
                          "scores", "website_enrichment", "business_vertical_memberships", "businesses"):
                if table == "outreach_follow_ups":
                    conn.execute("delete from outreach_follow_ups where queue_id in "
                                 "(select id from outreach_queue where place_id like 'bts-%')")
                else:
                    conn.execute(f"delete from {table} where place_id like 'bts-%'")


@pytest.fixture(autouse=True)
def clean_queue(request):
    yield
    if "pool" not in request.fixturenames:
        return
    with request.getfixturevalue("pool").connection() as conn:
        conn.execute("delete from outreach_follow_ups where queue_id in "
                     "(select id from outreach_queue where place_id like 'bts-%')")
        conn.execute("delete from outreach_queue where place_id like 'bts-%'")


@pytest.fixture
def board(pool):
    return OutreachBoardService(OutreachBoardRepository(pool), gmail_repository=OutreachGmailRepository(pool),
                                gmail=None)


def _rows(board_service, campaign, stage="to_prep"):
    data = board_service.board(campaign=campaign, stage=stage, page=1, page_size=100,
                               q="bts-", vertical=None, market=None, qualified_only=False)
    return {row["place_id"]: row for row in data["items"]}


def test_the_board_lists_the_four_segments_from_five_reviews(board):
    rows = _rows(board, BEFORE_THEY_SELL)
    assert set(rows) == IN_CAMPAIGN
    assert rows["bts-investor"]["lead_note"] == "Investor · 5 reviews"
    assert rows["bts-agent"]["next_step"] == "Draft the email"


def test_the_other_campaigns_are_unchanged(board):
    assert set(_rows(board, EV_PERMITS)) == {"bts-electric"}
    # SEO still needs 25 reviews from a candidate.
    assert set(_rows(board, SEO_WEBSITES)) == {"bts-agent", "bts-electric"}


def test_the_campaign_is_listed_with_its_angles(board):
    rows = {row["key"]: row for row in board.campaigns()}
    assert rows[BEFORE_THEY_SELL]["name"] == "Before They Sell"
    assert [a["key"] for a in rows[BEFORE_THEY_SELL]["angles"]] == ANGLE_KEYS
    assert rows[BEFORE_THEY_SELL]["uses_audit"] is False


def test_a_draft_is_written_from_the_queue_without_ai(pool, board):
    outreach = OutreachService(OutreachRepository(pool))
    item = outreach.create_item("bts-developer", "email", None, BEFORE_THEY_SELL)
    outreach.generate_draft(item["id"], expected_version=item["version"], angle="signal_question")
    written = outreach.repository.get_item(item["id"])
    assert written["angle"] == "signal_question"
    assert written["subject"] == "san diego sb 9 / sb 79"
    assert "Before They Sell, by Lilos Growth" in written["body"]
    assert written["claim_signal"] == "before_they_sell_offer"
    assert set(_rows(board, BEFORE_THEY_SELL, "review")) == {"bts-developer"}


def test_contact_here_holds_the_seo_pitch_for_30_days(pool, board):
    outreach = OutreachService(OutreachRepository(pool))
    item = outreach.create_item("bts-agent", "email", None, BEFORE_THEY_SELL)
    with pool.connection() as conn:
        conn.execute("update outreach_queue set status = 'contacted', contacted_at = now() where id = %s::uuid",
                     (item["id"],))
    assert "Already in Before They Sell outreach" in (outreach.cooldown_block("bts-agent", SEO_WEBSITES) or "")


class Gmail:
    def __init__(self):
        self.created = []

    def find_draft_by_message_id(self, message_id):
        return None

    def create_draft(self, **kwargs):
        self.created.append(kwargs)
        return GmailDraftResult(draft_id=f"fu{len(self.created)}", message_id=f"m{len(self.created)}")


def test_the_day_3_follow_up_is_signed_before_they_sell(pool):
    with pool.connection() as conn:
        item = conn.execute(
            """insert into outreach_queue (place_id, channel, to_address, campaign_key, status, subject,
                                           contacted_at, angle)
               values ('bts-broker', 'email', 'mark@bts-broker.example.com', 'before_they_sell', 'contacted',
                       'remodel permits in san diego', %s, 'signal_question')
               returning id::text as id""",
            (datetime.now(timezone.utc) - timedelta(days=4),)).fetchone()["id"]
    gmail = Gmail()
    OutreachService(OutreachRepository(pool), gmail=gmail).draft_follow_up(item)
    body = gmail.created[0]["body"]
    assert body.startswith("Hi Mark,\n\nQuick follow-up here.")
    assert "Before They Sell, by Lilos Growth" in body and "http" not in body
