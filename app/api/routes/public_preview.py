"""Token-protected public preview-pack generator for lilosgrowth.com."""
from __future__ import annotations

import logging
import os
import secrets
from pathlib import Path
from typing import Any
from uuid import uuid4

from bs4 import BeautifulSoup
from fastapi import APIRouter, Header, HTTPException, status
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.database import pool
from app.repositories.demo_sites import DemoSiteRepository
from app.repositories.prospects import ProspectRepository
from app.services.demo_autofill import suggested_services
from app.services.demo_brand import extract_brand, ingest_external_photos
from app.services.demo_copywriter import DemoCopyError, write_demo_copy, write_inferred_services_and_copy
from app.services.demo_design import STYLES
from app.services.demo_media import DemoMediaError, DemoMediaRepository, DemoMediaService
from app.services.demo_site_renderer_v3 import niche_copy
from app.services.demo_sites import showcase_reviews
from app.services.demo_sites import DemoSiteError, DemoSiteService
from pipeline import verticals as vertical_config

logger = logging.getLogger(__name__)


router = APIRouter(prefix="/api/public", tags=["public-preview"])

_PRIMARY_TYPE_TO_VERTICAL: dict[str, str] = {
    "electrician": "electrician",
    "plumber": "plumber",
    "hvac_contractor": "hvac",
    "roofing_contractor": "roofing",
    "general_contractor": "handyman",
    "handyman": "handyman",
    "painter": "handyman",
    "landscaper": "landscaping",
    "dentist": "dentist",
    "dental_clinic": "dentist",
    "chiropractor": "chiropractor",
    "medical_spa": "med_spa",
    "spa": "med_spa",
    "beauty_salon": "med_spa",
    "lawyer": "personal_injury_attorney",
    "attorney": "personal_injury_attorney",
    "car_repair": "auto_repair",
    "auto_repair": "auto_repair",
    "real_estate_agency": "real_estate_brokerage",
    "real_estate_agent": "real_estate_agent",
    "restaurant": "restaurant",
    "italian_restaurant": "restaurant",
    "mexican_restaurant": "restaurant",
    "american_restaurant": "restaurant",
    "cafe": "restaurant",
    "bar": "restaurant",
    "bakery": "restaurant",
}

_SECOND_STYLE: dict[str, str] = {
    "industrial": "bold",
    "bold": "industrial",
    "clean": "soft",
    "soft": "clean",
    "editorial": "soft",
    "architectural": "industrial",
}


class PublicPlacePayload(BaseModel):
    place_id: str = Field(min_length=4, max_length=160)
    name: str = Field(min_length=1, max_length=200)
    formatted_address: str | None = Field(default=None, max_length=320)
    street: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=60)
    phone: str | None = Field(default=None, max_length=60)
    website_url: str | None = Field(default=None, max_length=500)
    google_maps_uri: str | None = Field(default=None, max_length=500)
    primary_type: str | None = Field(default=None, max_length=120)
    primary_type_display: str | None = Field(default=None, max_length=120)
    editorial_summary: str | None = Field(default=None, max_length=600)
    rating: float | None = None
    review_count: int | None = None
    lat: float | None = None
    lng: float | None = None
    weekday_descriptions: list[str] = Field(default_factory=list)
    reviews: list[dict[str, Any]] = Field(default_factory=list)
    photo_urls: list[str] = Field(default_factory=list)
    prefetched_html: str | None = Field(default=None, max_length=600_000)


class PublicLeadContact(BaseModel):
    contact_name: str | None = Field(default=None, max_length=140)
    email: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=60)


class PublicPreviewPackRequest(BaseModel):
    place: PublicPlacePayload
    lead: PublicLeadContact = Field(default_factory=PublicLeadContact)


def _infer_vertical(primary_type: str | None, types_text: str = "") -> str:
    pt = (primary_type or "").lower().strip()
    if pt in _PRIMARY_TYPE_TO_VERTICAL:
        return _PRIMARY_TYPE_TO_VERTICAL[pt]
    combined = f"{pt} {types_text}".lower()
    if any(k in combined for k in ("restaurant", "cafe", "bakery", "bistro", "pizzeria", "bar_and_grill")):
        return "restaurant"
    if "electric" in combined:
        return "electrician"
    if "plumb" in combined:
        return "plumber"
    if "hvac" in combined or "air_conditioning" in combined or "heating" in combined:
        return "hvac"
    if "roof" in combined:
        return "roofing"
    if "dent" in combined:
        return "dentist"
    if "chiro" in combined:
        return "chiropractor"
    if "spa" in combined or "salon" in combined:
        return "med_spa"
    if "law" in combined or "attorney" in combined:
        return "personal_injury_attorney"
    if "auto_repair" in combined or "car_repair" in combined or "mechanic" in combined:
        return "auto_repair"
    if "real_estate" in combined:
        return "real_estate_agent"
    if "landscap" in combined or "lawn" in combined:
        return "landscaping"
    if "handyman" in combined or "home_improvement" in combined:
        return "handyman"
    # Open vertical: preserve actual normalized primary_type instead of forcing "handyman"
    try:
        return vertical_config.normalize_vertical_key(pt or types_text or "local_business")
    except ValueError:
        return "local_business"


def _extract_meta_summary(prefetched_html: str | None) -> str | None:
    if not prefetched_html:
        return None
    try:
        soup = BeautifulSoup(prefetched_html[:120_000], "html.parser")
        for attrs in ({"name": "description"}, {"property": "og:description"}):
            tag = soup.find("meta", attrs=attrs)
            content = " ".join(str((tag.get("content") if tag else "") or "").split())
            if len(content) >= 24:
                return content[:300]
        h1 = soup.find("h1")
        if h1:
            txt = " ".join(h1.get_text(" ", strip=True).split())
            if len(txt) >= 12:
                return txt[:200]
    except Exception:
        return None
    return None




def _fallback_about(
    place: PublicPlacePayload,
    vertical: str,
    reviews: list[dict[str, str]],
) -> str:
    """Build a factual, non-empty about paragraph from verified listing and review facts."""
    city = (place.city or "").strip()
    cat = (
        (place.primary_type_display or "").strip()
        or vertical.replace("_", " ").title()
    )
    where = f" in {city}" if city else ""
    parts: list[str] = [
        f"{place.name.strip()} provides {cat.lower()} support{where} with a focus on clear communication and dependable execution."
    ]
    if place.rating is not None and place.review_count:
        parts.append(
            f"Rated {float(place.rating):.1f} across {int(place.review_count)} Google reviews."
        )
    snippets: list[str] = []
    for r in reviews:
        txt = " ".join(str(r.get("text") or "").split()).strip()
        if not txt or len(txt) < 20:
            continue
        first_sentence = txt.split(".")[0].strip()
        if 20 <= len(first_sentence) <= 130:
            snippets.append(first_sentence)
        if len(snippets) >= 2:
            break
    if snippets:
        parts.append(f"Clients highlight {snippets[0].lower()}.")
    return " ".join(parts)[:420]


def _upsert_inbound_prospect(place: PublicPlacePayload, lead: PublicLeadContact) -> str:
    vertical = _infer_vertical(place.primary_type, place.primary_type_display or "")
    hours_json = {"weekdayDescriptions": place.weekday_descriptions} if place.weekday_descriptions else None
    raw_payload: dict[str, Any] = {
        "id": place.place_id,
        "displayName": {"text": place.name},
        "formattedAddress": place.formatted_address,
        "nationalPhoneNumber": place.phone,
        "websiteUri": place.website_url,
        "googleMapsUri": place.google_maps_uri,
        "primaryType": place.primary_type,
        "editorialSummary": {"text": place.editorial_summary} if place.editorial_summary else None,
        "rating": place.rating,
        "userRatingCount": place.review_count,
        "reviews": place.reviews,
        "source": "lilosgrowth_public_preview",
    }
    emails = [lead.email.strip().lower()] if (lead.email and "@" in lead.email) else []

    with pool.connection() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute("select vertical, primary_type from businesses where place_id = %s", (place.place_id,))
                existing = cur.fetchone()
                if existing is None:
                    run_id = str(uuid4())
                    market_label = ", ".join(p for p in [place.city, place.state] if p) or "Inbound Web"
                    cur.execute(
                        """
                        insert into runs (id, finished_at, geo_label, verticals, notes, status, stage)
                        values (%s, now(), %s, %s, %s, 'completed', 'finalize')
                        """,
                        (run_id, market_label, [vertical], "Inbound preview from lilosgrowth.com"),
                    )
                    cur.execute(
                        """
                        insert into businesses (
                            place_id, first_seen_run, last_seen_run, name, vertical,
                            primary_type, formatted_address, street, city, state,
                            phone, website_url, google_maps_uri, rating, review_count,
                            lat, lng, hours_json, raw_places_payload
                        )
                        values (
                            %s, %s, %s, %s, %s,
                            %s, %s, %s, %s, %s,
                            %s, %s, %s, %s, %s,
                            %s, %s, %s, %s
                        )
                        """,
                        (
                            place.place_id, run_id, run_id, place.name, vertical,
                            place.primary_type or vertical, place.formatted_address, place.street,
                            place.city, place.state, place.phone or lead.phone,
                            place.website_url, place.google_maps_uri, place.rating,
                            place.review_count or 0, place.lat, place.lng,
                            Jsonb(hours_json) if hours_json else None,
                            Jsonb(raw_payload),
                        ),
                    )
                    cur.execute(
                        """
                        insert into business_vertical_memberships (place_id, vertical, first_seen_run, last_seen_run)
                        values (%s, %s, %s, %s)
                        on conflict do nothing
                        """,
                        (place.place_id, vertical, run_id, run_id),
                    )
                else:
                    # Repair stale "handyman" fallback if actual primary_type is not a handyman
                    prev_vertical = (existing.get("vertical") or "").strip().lower()
                    repaired_vertical = (
                        vertical
                        if (not prev_vertical or (prev_vertical == "handyman" and vertical != "handyman"))
                        else existing.get("vertical")
                    )
                    cur.execute(
                        """
                        update businesses
                        set
                            vertical = %s,
                            primary_type = coalesce(%s, businesses.primary_type),
                            website_url = coalesce(%s, businesses.website_url),
                            phone = coalesce(%s, businesses.phone),
                            hours_json = coalesce(%s, businesses.hours_json),
                            street = coalesce(%s, businesses.street),
                            rating = coalesce(%s, businesses.rating),
                            review_count = coalesce(%s, businesses.review_count),
                            google_maps_uri = coalesce(%s, businesses.google_maps_uri),
                            raw_places_payload = case
                                when %s::boolean then %s
                                else businesses.raw_places_payload
                            end
                        where place_id = %s
                        """,
                        (
                            repaired_vertical,
                            place.primary_type,
                            place.website_url,
                            place.phone or lead.phone,
                            Jsonb(hours_json) if hours_json else None,
                            place.street,
                            place.rating,
                            place.review_count,
                            place.google_maps_uri,
                            bool(place.reviews),
                            Jsonb(raw_payload),
                            place.place_id,
                        ),
                    )
                    vertical = repaired_vertical or vertical

                if emails:
                    cur.execute(
                        """
                        insert into website_enrichment (place_id, is_reachable, has_ssl, emails_found, raw_psi_payload)
                        values (%s, true, true, %s, %s)
                        on conflict (place_id) do update
                        set emails_found = (
                            select array(
                                select distinct unnest(coalesce(website_enrichment.emails_found, '{}'::text[]) || excluded.emails_found)
                            )
                        )
                        """,
                        (place.place_id, emails, Jsonb({"inbound": True})),
                    )

                note_parts = ["Inbound Free Website Preview requested on lilosgrowth.com"]
                if lead.contact_name:
                    note_parts.append(f"Name: {lead.contact_name}")
                if lead.email:
                    note_parts.append(f"Email: {lead.email}")
                if lead.phone:
                    note_parts.append(f"Phone: {lead.phone}")
                note_line = " · ".join(note_parts)
                cur.execute(
                    """
                    insert into prospect_workflow (place_id, status, notes, updated_at)
                    values (%s, 'qualified', %s, now())
                    on conflict (place_id) do update
                    set notes = concat_ws(E'\n', prospect_workflow.notes, excluded.notes),
                        updated_at = now()
                    """,
                    (place.place_id, note_line),
                )
    return vertical


@router.post("/preview-pack", status_code=status.HTTP_201_CREATED)
def generate_public_preview_pack(
    payload: PublicPreviewPackRequest,
    x_public_preview_token: str | None = Header(default=None),
) -> dict[str, Any]:
    expected = (os.getenv("PUBLIC_PREVIEW_TOKEN") or "").strip()
    if not expected or not x_public_preview_token or not secrets.compare_digest(x_public_preview_token.strip(), expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid preview token")

    settings = get_settings()
    root = Path(settings.demo_site_root)
    base_url = settings.demo_site_base_url

    vertical = _upsert_inbound_prospect(payload.place, payload.lead)
    service = DemoSiteService(ProspectRepository(pool), DemoSiteRepository(pool))

    try:
        # 1. Extract website brand once (using prefetched_html if prospect's WAF blocks datacenter IPs)
        precomputed_brand = extract_brand(
            payload.place.website_url,
            place_id=payload.place.place_id,
            business_name=payload.place.name,
            root=root,
            base_url=base_url,
            prefetched_html=payload.place.prefetched_html,
        )

        # 2. Fall back to or supplement with real Google Business Profile photos so hero/gallery are never empty boxes
        site_photos = list(precomputed_brand.get("site_photos") or [])
        if len(site_photos) < 3 and payload.place.photo_urls:
            gbp_photos = ingest_external_photos(
                payload.place.photo_urls,
                place_id=payload.place.place_id,
                root=root,
                base_url=base_url,
            )
            for p_url in gbp_photos:
                if p_url not in site_photos:
                    site_photos.append(p_url)
                if len(site_photos) >= 3:
                    break
            precomputed_brand["site_photos"] = site_photos

        if (
            len(site_photos) < 3
            and settings.openrouter_configured
            and settings.demo_image_model
        ):
            media_svc = DemoMediaService(ProspectRepository(pool), DemoMediaRepository(pool))
            for role in ("hero", "work", "secondary"):
                if len(site_photos) >= 3:
                    break
                try:
                    asset = media_svc.generate(
                        payload.place.place_id,
                        role=role,
                        api_key=settings.openrouter_api_key or "",
                        model=settings.demo_image_model,
                        root=root,
                        base_url=base_url,
                    )
                    gen_url = (asset or {}).get("public_url")
                    if isinstance(gen_url, str) and gen_url and gen_url not in site_photos:
                        site_photos.append(gen_url)
                        logger.info(
                            "Generated %s preview image for place_id=%s using model=%s",
                            role,
                            payload.place.place_id,
                            settings.demo_image_model,
                        )
                except (DemoMediaError, RuntimeError, ValueError) as exc:
                    logger.warning(
                        "Failed generating %s preview image for place_id=%s: %s",
                        role,
                        payload.place.place_id,
                        exc,
                    )
            precomputed_brand["site_photos"] = site_photos

        # 3. Synthesize grounded services + agency conversion copy via AI when configured
        options = service.options_for_prospect(payload.place.place_id)
        defaults = options.get("defaults") or {}
        areas = list(defaults.get("service_areas") or [])
        scraped_svcs = [s for s in (precomputed_brand.get("scraped_services") or []) if s]
        is_preset = vertical in getattr(vertical_config, 'VERTICAL_CONFIGS', {})
        chosen_services: list[str] = (
            suggested_services(scraped_svcs, vertical)
            if scraped_svcs
            else (list(defaults.get("services") or []) if is_preset else [])
        )
        ai_headline: str | None = None
        ai_subheadline: str | None = None
        ai_about: str | None = None
        ai_blurbs: dict[str, str] = dict(precomputed_brand.get("scraped_blurbs") or {})
        reviews_for_copy = showcase_reviews(payload.place.reviews, limit=4)

        if settings.openrouter_configured:
            profile = vertical_config.vertical_profile(vertical)
            reviews = reviews_for_copy
            category_label = (
                payload.place.primary_type_display
                or (payload.place.primary_type or "Local Business").replace("_", " ").title()
            )
            facts = {
                "name": payload.place.name,
                "category": category_label,
                "city": payload.place.city or (areas[0] if areas else "your area"),
                "areas": areas,
                "services": chosen_services,
                "audience": niche_copy(profile)["audience"],
                "rating": payload.place.rating,
                "review_count": payload.place.review_count,
                "review_texts": [r["text"] for r in reviews],
                "editorial_summary": payload.place.editorial_summary,
                "site_summary": _extract_meta_summary(payload.place.prefetched_html),
            }
            try:
                if not chosen_services:
                    ai_res = write_inferred_services_and_copy(
                        facts,
                        api_key=settings.openrouter_api_key or "",
                        model=settings.demo_copy_model,
                    )
                    if ai_res.get("services"):
                        chosen_services = ai_res["services"]
                else:
                    ai_res = write_demo_copy(
                        facts,
                        api_key=settings.openrouter_api_key or "",
                        model=settings.demo_copy_model,
                        timeout=22.0,
                    )
                ai_headline = ai_res.get("headline")
                ai_subheadline = ai_res.get("subheadline")
                ai_about = ai_res.get("about")
                if ai_res.get("service_blurbs"):
                    ai_blurbs.update(ai_res["service_blurbs"])
            except DemoCopyError:
                pass

        if not ai_about:
            ai_about = _fallback_about(payload.place, vertical, reviews_for_copy)

        # 4. Recommended / Auto-Matched build
        first = service.create_demo(
            payload.place.place_id,
            template_key="premium-v4",
            services=chosen_services,
            service_areas=areas,
            headline=ai_headline,
            subheadline=ai_subheadline,
            about=ai_about,
            service_blurbs=ai_blurbs,
            use_site_branding=False,
            precomputed_brand=precomputed_brand,
            media_root=root,
            media_base_url=base_url,
        )
        pub_first = service.publish_demo(first["id"], root=root, base_url=base_url)
        primary_style = str((first.get("brand_snapshot") or {}).get("style") or "bold")

        second_style = _SECOND_STYLE.get(primary_style, "bold")
        third_style = "architectural" if primary_style != "architectural" and second_style != "architectural" else "clean"

        c_snap = first.get("content_snapshot") or {}
        previews = [
            {
                "style": primary_style,
                "label": STYLES.get(primary_style, {}).get("label", primary_style.title()),
                "badge": "Recommended Match",
                "public_url": pub_first["public_url"],
            }
        ]

        for extra_style, badge_text in ((second_style, "Option 2"), (third_style, "Option 3")):
            extra = service.create_demo(
                payload.place.place_id,
                template_key=f"premium-v4-{extra_style}",
                services=c_snap.get("services") or [],
                service_areas=c_snap.get("service_areas") or [],
                headline=c_snap.get("headline"),
                subheadline=c_snap.get("subheadline"),
                about=c_snap.get("about"),
                hero_image_url=c_snap.get("hero_image_url"),
                work_image_url=c_snap.get("work_image_url"),
                secondary_image_url=c_snap.get("secondary_image_url"),
                service_blurbs=c_snap.get("service_blurbs") or {},
                use_site_branding=False,
                precomputed_brand=precomputed_brand,
                media_root=root,
                media_base_url=base_url,
            )
            pub_extra = service.publish_demo(extra["id"], root=root, base_url=base_url)
            previews.append({
                "style": extra_style,
                "label": STYLES.get(extra_style, {}).get("label", extra_style.title()),
                "badge": badge_text,
                "public_url": pub_extra["public_url"],
            })

    except DemoSiteError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return {
        "place_id": payload.place.place_id,
        "business_name": payload.place.name,
        "city": payload.place.city,
        "state": payload.place.state,
        "vertical": vertical,
        "profile": vertical_config.vertical_profile(vertical),
        "previews": previews,
    }
