from __future__ import annotations

import base64
import binascii
import hashlib
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import uuid4

import requests
from PIL import Image, UnidentifiedImageError

from app.repositories.demo_media import DemoMediaRepository
from app.repositories.prospects import ProspectRepository
from pipeline import verticals as vertical_config


PROMPT_VERSION = "demo-media-v7"
OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"
MAX_IMAGE_WIDTH = 2000
WEBP_QUALITY = 84

# Curated multi-angle scene pools so two prospects in the same town don't get
# identical photography, and clicking "Generate another" cycles angles cleanly.
# Index 0 in each pool is the canonical archetype shot.
NICHE_SCENE_POOLS: dict[str, tuple[str, ...]] = {
    "restaurant": (
        "an inviting, design-forward restaurant dining room at evening service prep with warm ambient pendant light, crisp linen tables, glassware and plated seasonal food in the foreground",
        "an atmospheric wood-and-stone restaurant bar and dining room with warm backlit shelving, crafted cocktails in crystal glassware on the counter and soft evening glow",
        "an intimate private dining table set for an evening gathering with warm candlelight, artisan ceramics, wine glasses and freshly plated dishes",
    ),
    "home_service": (
        "a beautiful, well-kept home with the real tools and work of a {category} in the foreground",
        "an architecturally clean residential exterior and courtyard at golden hour showcasing meticulous {category} craftsmanship",
        "a bright, freshly upgraded residential interior space reflecting high-craft {category} work in natural daylight",
    ),
    "medical_aesthetic": (
        "a serene, high-end treatment suite with soft textures, plants and natural light",
        "an architectural luxury med-spa reception and consultation lounge with travertine stone, warm oak and diffused morning light",
        "a calm, minimalist aesthetic studio suite with linen upholstery, brushed brass accents and soft daylight",
    ),
    "dental": (
        "a bright, modern, design-led dental studio with warm wood and natural light",
        "a calm architectural dental lounge and operatory suite with floor-to-ceiling windows, warm oak cabinetry and soft daylight",
        "a sleek contemporary dental studio interior with clean sculptural surfaces, indoor greenery and inviting morning light",
    ),
    "real_estate": (
        "a striking, inviting home exterior with a lit entry and landscaped approach",
        "an architectural custom home twilight exterior with warm interior light spilling onto a stone terrace and manicured courtyard",
        "a sun-drenched, design-forward living room and indoor-outdoor patio framing views of a sought-after residential neighborhood",
    ),
    "legal": (
        "a refined law office with warm wood, leather, books and city light through the windows",
        "a modern architectural conference room in a private law firm with walnut paneling, glass walls and natural daylight",
        "a quiet executive legal library and consultation suite with tailored furnishings and soft late-afternoon light",
    ),
    "wellness_health": (
        "a calm, modern treatment studio with natural materials and soft daylight",
        "an airy movement and chiropractic wellness suite with light oak floors, clean treatment tables and diffused sunlight",
        "a tranquil holistic clinic interior with warm plaster walls, natural greenery and serene daylight",
    ),
    "auto": (
        "a spotless, well-lit auto repair bay with a car on the lift and professional equipment",
        "a pristine modern European and domestic automotive service studio with polished concrete floors, diagnostic equipment and crisp overhead lighting",
        "a clean, organized precision mechanical bay with professional tool chests and a vehicle positioned for inspection",
    ),
    "generic_local_business": (
        "the welcoming, beautifully kept interior of a {category}",
        "a bright, architecturally polished storefront and interior workspace of a {category} in soft natural light",
    ),
}

TRADE_SCENE_POOLS: dict[str, tuple[str, ...]] = {
    "restaurant": (
        "artisan plated seasonal dishes, wine glasses and warm tabletop lighting on a wood dining table, shallow depth of field with a softly lit dining room behind",
        "a freshly poured craft cocktail and small plates on a stone bar top with warm ambient restaurant lighting behind",
        "a beautifully set long table for private group dining with stoneware plates, glassware and warm pendant light",
    ),
    "sign_company": (
        "precision architectural dimensional metal lettering and illuminated signage hardware laid out on a clean fabrication table",
        "a sleek modern stone-and-steel commercial monument sign set in crisp landscaping outside a contemporary building at golden hour",
    ),
    "commercial_electrician": (
        "neatly dressed commercial conduit runs and a clean industrial electrical distribution panel inside a modern commercial mechanical room",
        "sleek architectural LED linear lighting and clean electrical switchgear inside a newly built commercial space",
    ),
    "commercial_hvac": (
        "a clean new commercial rooftop HVAC package unit and neat insulated ductwork on a modern commercial building in clear morning light",
        "precision commercial climate control gauges, copper lines and clean mechanical piping in a spotless mechanical room",
    ),
    "electrician": (
        "a modern home's tidy garage with a neatly wired open electrical panel and professional tools in the foreground, warm lights glowing through the house behind it",
        "a sleek wall-mounted Level 2 EV charger and neatly routed conduit in a spotless modern residential garage with warm architectural lighting",
        "warm recessed architectural ceiling lights and pendant fixtures illuminating a newly finished modern kitchen at dusk",
    ),
    "plumber": (
        "a modern kitchen with a new chrome faucet, open under-sink copper pipework and professional tools in the foreground",
        "a spotless tankless water heater installation with neatly soldered copper manifolds and shutoff valves on a clean utility wall",
        "a spa-grade residential bathroom renovation featuring brushed metal fixtures, stone tile and crisp natural light",
    ),
    "hvac": (
        "a clean new outdoor air conditioning unit beside a well-kept home, with gauges and professional tools in the foreground",
        "a high-efficiency heat pump condenser set neatly on a level pad beside clean residential landscaping in soft morning light",
        "a sleek smart thermostat on a warm plaster wall overlooking a bright, comfortable modern living space",
    ),
    "roofing": (
        "a clean new roof on a well-kept home, seen along the ridge line, with roofing tools and materials in the foreground",
        "crisp architectural shingles, copper flashing and clean valleys on a residential roofline in warm late-afternoon light",
        "seamless metal gutters and fresh fascia detailing along the eaves of a well-crafted home",
    ),
    "restoration": (
        "a bright home interior mid-restoration, with professional drying fans and equipment set out in a clean, orderly way",
        "freshly restored hardwood floors, crisp baseboards and clean painted walls in a sunlit residential room",
    ),
    "landscaping": (
        "a lush, freshly landscaped front yard with crisp edges, a stone path and healthy plants that suit the local climate",
        "a custom natural-stone patio, low-voltage pathway lighting and drought-tolerant architectural plantings at golden hour",
        "manicured turf, clean border edging and layered ornamental shrubs framing a welcoming residential entry",
    ),
    "handyman": (
        "a well-kept home interior with a freshly finished repair and a neat, well-used toolbox in the foreground",
        "custom built-in shelving, crisp trim carpentry and professional hand tools arranged neatly on a drop cloth",
    ),
    "party_rentals": (
        "an elegant outdoor event set up with tables, chairs and string lights, ready for guests",
        "a sailcloth event tent glowing at twilight with dressed banquet tables, bistro chairs and warm festoon lighting",
    ),
}

HERO_TRADE_SCENE_POOLS: dict[str, tuple[str, ...]] = {
    "restaurant": NICHE_SCENE_POOLS["restaurant"],
    "sign_company": (
        "a contemporary commercial storefront and plaza at blue hour featuring clean, unbranded architectural halo-lit facade geometry and warm interior glass",
        "a modern corporate office lobby with warm wood slat walls, stone reception desk and subtle architectural accent lighting",
    ),
    "commercial_electrician": (
        "a striking modern commercial office and retail building at blue hour with crisp architectural exterior and interior lighting glowing",
        "an expansive contemporary commercial interior with sculpted linear LED ceiling lighting and polished concrete floors",
    ),
    "commercial_hvac": (
        "a modern glass-and-brick commercial building at golden hour with clean architectural lines and comfortable lit interiors",
    ),
    "electrician": (
        "a beautiful modern home at blue hour, warm interior and landscape lighting glowing, an EV charger neatly mounted in the open, tidy garage",
        "an architectural residence at twilight with layered landscape path lighting, soffit downlights and a warm illuminated kitchen visible through glass",
        "a contemporary custom home courtyard at dusk with warm architectural sconces, step lights and glowing interior living spaces",
    ),
    "plumber": (
        "a bright, newly finished modern kitchen and open-plan living space with a polished chrome faucet",
        "a serene luxury primary bathroom with a freestanding soaking tub, walk-in glass shower, stone vanity and morning daylight",
        "an airy custom kitchen island with stone countertops, undermount sink and brushed metal fixtures in warm natural light",
    ),
    "hvac": (
        "a calm, comfortable modern living room in soft daylight, with a sleek wall-mounted mini-split unit",
        "a sun-filled modern great room with high ceilings, subtle linear supply vents and sheer curtains moving gently in comfortable air",
    ),
    "roofing": (
        "a beautiful home with a crisp new roof, photographed from the street at golden hour",
        "an architectural residence with a newly installed dimensional shingle and standing-seam metal accent roof at twilight",
    ),
    "restoration": (
        "a bright, freshly restored home interior with new floors and clean walls in soft daylight",
    ),
    "landscaping": (
        "a lush, freshly landscaped front yard and stone path leading to a welcoming home at golden hour",
        "an outdoor living courtyard with natural stone pavers, architectural plantings and subtle landscape lighting at dusk",
    ),
    "handyman": (
        "a warm, well-kept modern home interior with freshly finished trim and paint in soft daylight",
    ),
    "party_rentals": (
        "an elegant outdoor event set up with tables, chairs and string lights at dusk, ready for guests",
    ),
}

HERO_NICHE_SCENE_POOLS: dict[str, tuple[str, ...]] = {
    "home_service": (
        "a beautiful, well-kept modern home at golden hour with warm lights glowing inside",
        "an inviting architectural home exterior at dusk with warm interior light and manicured curb appeal",
    ),
}

VALID_ROLES = {"hero", "work", "secondary"}
ROLE_ASPECT_RATIO = {
    "hero": "16:9",
    "work": "4:3",
    "secondary": "16:9",
}


class DemoMediaError(RuntimeError):
    pass


def _pick_scene(pool: tuple[str, ...], seed_key: str | None, variant_offset: int = 0) -> str:
    if not pool:
        return ""
    if not seed_key and variant_offset == 0:
        return pool[0]
    base = int(hashlib.sha256((seed_key or "").encode("utf-8")).hexdigest()[:8], 16) if seed_key else 0
    return pool[(base + variant_offset) % len(pool)]


class DemoMediaService:
    def __init__(
        self,
        prospect_repository: ProspectRepository,
        media_repository: DemoMediaRepository,
    ):
        self.prospect_repository = prospect_repository
        self.media_repository = media_repository

    def generate(
        self,
        place_id: str,
        *,
        role: str,
        api_key: str,
        model: str,
        root: Path,
        base_url: str,
        direction: str | None = None,
    ) -> dict[str, Any]:
        if role not in VALID_ROLES:
            raise DemoMediaError("invalid demo image role")
        prospect = self.prospect_repository.get_prospect(place_id)
        if prospect is None and getattr(self.prospect_repository, "pool", None) is not None:
            with self.prospect_repository.pool.connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        select place_id, name, vertical, primary_type, city, state, formatted_address
                        from businesses
                        where place_id = %s
                        """,
                        (place_id,),
                    )
                    prospect = cur.fetchone()
        if prospect is None:
            raise DemoMediaError("prospect not found")
        if not api_key:
            raise DemoMediaError("demo image generation is not configured")

        existing = [m for m in self.media_repository.list_for_prospect(place_id) if m.get("role") == role]
        prompt = self._prompt(prospect, role=role, direction=direction, variant_offset=len(existing))
        image_bytes = self._web_ready(self._request_image(
            api_key=api_key,
            model=model,
            prompt=prompt,
            aspect_ratio=ROLE_ASPECT_RATIO[role],
        ))
        prospect_key = hashlib.sha256(place_id.encode("utf-8")).hexdigest()[:16]
        media_dir = root / "_media" / prospect_key
        media_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{role}-{uuid4().hex}.webp"
        target = media_dir / filename
        target.write_bytes(image_bytes)
        relative = f"_media/{prospect_key}/{filename}"
        public_url = f"{base_url.rstrip('/')}/{relative}"

        return self.media_repository.create_media(
            place_id=place_id,
            role=role,
            source="generated",
            model=model,
            prompt_version=PROMPT_VERSION,
            prompt_text=prompt,
            storage_path=str(target),
            public_url=public_url,
        )

    def list_for_prospect(self, place_id: str) -> list[dict[str, Any]]:
        return self.media_repository.list_for_prospect(place_id)

    @staticmethod
    def _request_image(
        *,
        api_key: str,
        model: str,
        prompt: str,
        aspect_ratio: str,
    ) -> bytes:
        config = {"aspect_ratio": aspect_ratio}
        attempts = [(["image", "text"], config), (["image"], config)]
        if model.startswith("google/gemini-3"):
            attempts.insert(0, (["image", "text"], {**config, "image_size": "2K"}))
        response = None
        for modalities, image_config in attempts:
            try:
                response = requests.post(
                    OPENROUTER_CHAT_URL,
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": model,
                        "messages": [{"role": "user", "content": prompt}],
                        "modalities": modalities,
                        "image_config": image_config,
                    },
                    timeout=120,
                )
            except requests.RequestException as exc:
                raise DemoMediaError("image provider request failed") from exc
            if response.status_code != 400:
                break
        if not response.ok:
            raise DemoMediaError(f"image provider returned HTTP {response.status_code}")
        try:
            message = response.json()["choices"][0]["message"]
            url = message["images"][0]["image_url"]["url"]
            return base64.b64decode(url.split(",", 1)[1], validate=True)
        except (KeyError, IndexError, TypeError, ValueError, AttributeError, binascii.Error) as exc:
            raise DemoMediaError("image provider returned no image") from exc

    @staticmethod
    def _web_ready(image_bytes: bytes) -> bytes:
        try:
            with Image.open(BytesIO(image_bytes)) as image:
                image = image.convert("RGB")
                if image.width > MAX_IMAGE_WIDTH:
                    height = round(image.height * MAX_IMAGE_WIDTH / image.width)
                    image = image.resize((MAX_IMAGE_WIDTH, height), Image.LANCZOS)
                out = BytesIO()
                image.save(out, "WEBP", quality=WEBP_QUALITY, method=6)
                return out.getvalue()
        except (UnidentifiedImageError, OSError) as exc:
            raise DemoMediaError("image provider returned an unsupported image format") from exc

    @staticmethod
    def _prompt(
        prospect: dict[str, Any],
        *,
        role: str,
        direction: str | None,
        variant_offset: int = 0,
    ) -> str:
        category = str(prospect.get("primary_type") or "local business").replace("_", " ")
        city = str(prospect.get("city") or "")
        state = str(prospect.get("state") or "")
        location = ", ".join(part for part in (city, state) if part)
        vertical = prospect.get("vertical") or ""
        profile = vertical_config.vertical_profile(vertical)
        trade = vertical_config.normalize_vertical_key(vertical) if vertical.strip() else ""
        seed_key = str(prospect.get("place_id") or "") or None

        niche_pool = NICHE_SCENE_POOLS.get(profile, NICHE_SCENE_POOLS["generic_local_business"])
        trade_pool = TRADE_SCENE_POOLS.get(trade)
        scene = (
            _pick_scene(trade_pool, seed_key, variant_offset)
            if trade_pool else _pick_scene(niche_pool, seed_key, variant_offset).format(category=category)
        )

        hero_pool = HERO_TRADE_SCENE_POOLS.get(trade) or HERO_NICHE_SCENE_POOLS.get(profile)
        hero_scene = (
            _pick_scene(hero_pool, seed_key, variant_offset)
            if hero_pool else _pick_scene(niche_pool, seed_key, variant_offset).format(category=category)
        )

        role_direction = {
            "hero": (
                f"Wide architectural photograph of {hero_scene}. Balanced composition with detail spread "
                "across the frame, because website text covers the left side and a form covers the right. "
                "Real depth, natural architectural lines, inviting light."
            ),
            "work": f"Close, detailed editorial photograph showing the craft of {scene}, shallow depth of field.",
            "secondary": f"Wide editorial photograph of {scene}, composed from a fresh perspective.",
        }[role]
        people_rule = (
            "Show no people at all: no faces, bodies, arms or hands. "
            if role == "hero" else
            "Show no people: no faces, heads or bodies. At most a gloved hand may enter the edge of the frame. "
        )
        place = f" Fits the regional architecture and light of {location}." if location else ""
        optional = (
            f" Art direction, which takes priority over the scene described above: {direction.strip()}. "
            "If it mentions a person or a worker, show the place and the finished work instead, never the person."
            if direction and direction.strip() else ""
        )
        return (
            f"Create a photorealistic website photograph for {'an' if category[:1].lower() in 'aeiou' else 'a'} "
            f"{category}.{place} {role_direction} "
            "Do not place any business name, logo, signage, text, phone number, badge, license "
            f"number, watermark, or branded vehicle graphics in the image. {people_rule}"
            "One single continuous photograph from one camera position: never a collage, diptych, "
            "split screen, grid, inset or before-and-after. "
            "Premium editorial commercial photography, shot on a full-frame camera with a 35mm lens, "
            "tack sharp, rich natural color, subtle highlights, no stock-photo look. The photograph fills the whole frame "
            "edge to edge: no black bars, borders, gradients, vignettes, panels or darkened areas, "
            f"because the website adds its own overlay.{optional}"
        )
