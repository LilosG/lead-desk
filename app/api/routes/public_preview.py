"""Token-protected public preview-pack generator for lilosgrowth.com."""
from __future__ import annotations

import os
import secrets
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Header, HTTPException, status
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.database import pool
from app.repositories.demo_sites import DemoSiteRepository
from app.repositories.prospects import ProspectRepository
from app.services.demo_design import STYLES
from app.services.demo_sites import DemoSiteError, DemoSiteService
from pipeline import verticals as vertical_config

router = APIRouter(prefix="/api/public", tags=["public-preview"])

_PRIMARY_TYPE_TO_VERTICAL: dict[str, str] = {
    "electrician": "electrician",
    "plumber": "plumber",
    "hvac_contractor": "hvac",
    "roofing_contractor": "roofing",
    "general_contractor": "handyman",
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
    rating: float | None = None
    review_count: int | None = None
    lat: float | None = None
    lng: float | None = None
    weekday_descriptions: list[str] = Field(default_factory=list)
    reviews: list[dict[str, Any]] = Field(default_factory=list)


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
    if "restaurant" in combined or "food" in combined or "cafe" in combined:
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
    if "auto" in combined or "car_" in combined:
        return "auto_repair"
    if "real_estate" in combined:
        return "real_estate_agent"
    if "landscap" in combined or "lawn" in combined:
        return "landscaping"
    return "handyman"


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
        "rating": place.rating,
        "userRatingCount": place.review_count,
        "reviews": place.reviews,
        "source": "lilosgrowth_public_preview",
    }
    emails = [lead.email.strip().lower()] if (lead.email and "@" in lead.email) else []

    with pool.connection() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute("select 1 from businesses where place_id = %s", (place.place_id,))
                exists = cur.fetchone() is not None
                if not exists:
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
                    cur.execute(
                        """
                        update businesses
                        set
                            website_url = coalesce(businesses.website_url, %s),
                            phone = coalesce(businesses.phone, %s),
                            hours_json = coalesce(businesses.hours_json, %s),
                            street = coalesce(businesses.street, %s),
                            google_maps_uri = coalesce(businesses.google_maps_uri, %s)
                        where place_id = %s
                        """,
                        (
                            place.website_url,
                            place.phone or lead.phone,
                            Jsonb(hours_json) if hours_json else None,
                            place.street,
                            place.google_maps_uri,
                            place.place_id,
                        ),
                    )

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
        # 1. Recommended / Auto-Matched build (runs extract_brand once & caches real photos/services)
        first = service.create_demo(
            payload.place.place_id,
            template_key="premium-v4",
            services=[],
            service_areas=[],
            headline=None,
            subheadline=None,
            use_site_branding=True,
            media_root=root,
            media_base_url=base_url,
        )
        pub_first = service.publish_demo(first["id"], root=root, base_url=base_url)
        primary_style = str((first.get("brand_snapshot") or {}).get("style") or "bold")

        # Pick 2 distinct companion architectures so all 3 options look completely different
        second_style = _SECOND_STYLE.get(primary_style, "bold")
        third_style = "architectural" if primary_style != "architectural" and second_style != "architectural" else "clean"

        # Reuse extracted content, photos, brand & heritage so options 2 & 3 render instantaneously
        c_snap = first.get("content_snapshot") or {}
        b_snap = first.get("brand_snapshot") or {}
        s_snap = first.get("source_snapshot") or {}
        reused_brand: dict[str, Any] = {
            "color": b_snap.get("brand_color"),
            "logo_url": b_snap.get("logo_url"),
            "logo_on_dark": bool(b_snap.get("logo_on_dark")),
            "source": b_snap.get("brand_source"),
            "established_year": s_snap.get("established_year"),
            "is_commercial": bool(s_snap.get("is_commercial")),
        }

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
                precomputed_brand=reused_brand,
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
