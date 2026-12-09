from app.campaigns import WEBSITE_PREVIEW, get_campaign
from app.services import waas_offer
from app.services.email_angles import angle_options, resolve_angle


def _ctx(**overrides):
    base = {
        "place_id": "ChIJ_moorpark_123",
        "campaign_key": WEBSITE_PREVIEW,
        "name": "Moorpark Electric Inc.",
        "city": "Thousand Oaks",
        "review_count": 48,
        "rating": 4.9,
        "website_url": "https://moorparkelectric.example",
        "to_address": "mike@moorparkelectric.example",
        "demo_url": "https://preview.lilosgrowth.com/moorpark-electric-inc-a854b5/",
        "site_signals": {"owner_name": "Mike"},
    }
    base.update(overrides)
    return base


def test_campaign_and_angles_registered():
    camp = get_campaign(WEBSITE_PREVIEW)
    assert camp.claim_signal == "website_preview_offer"
    opts = angle_options(WEBSITE_PREVIEW)
    assert [o["key"] for o in opts] == ["built_for_you", "local_calls", "direct_waas"]
    picked = resolve_angle(WEBSITE_PREVIEW, "ChIJ_test", "rotate", None)
    assert picked in {"built_for_you", "local_calls", "direct_waas"}


def test_all_three_angles_include_bare_preview_url_and_personalized_copy():
    for angle in ("built_for_you", "local_calls", "direct_waas"):
        res = waas_offer.write_email(_ctx(), angle)
        assert res["subject"]
        lines = res["body"].splitlines()
        assert "https://preview.lilosgrowth.com/moorpark-electric-inc-a854b5/" in lines
        assert "Moorpark Electric" in res["body"]
        assert res["body"].startswith("Hey Mike,")


def test_blocks_when_preview_url_missing():
    assert waas_offer.block_reason(_ctx(demo_url="")) is not None
    assert waas_offer.block_reason(_ctx()) is None


def test_follow_ups_step_2_and_3_include_preview_link():
    fu1 = waas_offer.write_follow_up(_ctx(), 2)
    fu2 = waas_offer.write_follow_up(_ctx(), 3)
    assert "https://preview.lilosgrowth.com/moorpark-electric-inc-a854b5/" in fu1
    assert "https://preview.lilosgrowth.com/moorpark-electric-inc-a854b5/" in fu2
