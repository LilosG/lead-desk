"""Writes demo homepage copy with the text model already used for outreach.

The model only sees facts Lead Desk has verified (listing, reviews, the lead's
own site) and every field it returns is checked: anything that states a claim
the demo can't back up (licences, years, guarantees, prices, speed, awards) or
a number that isn't the real rating or review count is dropped, and the page
uses its standard wording for that field instead.
"""
from __future__ import annotations

import json
import re
from typing import Any, Callable

import requests

OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"
LIMITS = {"headline": 70, "subheadline": 200, "about": 480, "blurb": 140}

BANNED = re.compile(
    r"licen[cs]|insured|bonded|certif|accredit|guarantee|warrant|award|voted|#\s*1|number one|"
    r"\bbest\b|cheapest|lowest|afford|discount|free\b|\$|%|price|pricing|years?\b|since\s+(19|20)\d\d|"
    r"decade|family[- ]owned|veteran|24/7|24 hours|same[- ]day|next[- ]day|within \d|minutes|"
    r"fast(est)?\b|quick(est)?\b|emergency response|on[- ]call|board[- ]certified|top[- ]rated|"
    r"trusted by|thousands|hundreds|\bwe\b|\bour\b|\bus\b",
    re.I,
)

SYSTEM_PROMPT = """You are an executive agency conversion copywriter writing the homepage for a bespoke concept website
of a real local business. The copy must feel like a high-craft custom studio build, never a generic directory blurb.

Voice & Calibration:
- Adapt rhythm to the category:
  * Trades & home service: crisp, grounded, outcome-focused (clean electrical panels, dry ceilings, comfortable rooms).
  * Restaurants & hospitality: atmospheric, sensory, welcoming (evening tables, seasonal plates, cocktails, private dinners).
  * Real estate & legal: composed, discerning, clear-eyed (local market clarity, steady representation).
  * Dental, med spa & wellness: calm, modern, reassuring (unhurried visits, natural-looking results).
- Short, punchy sentences. Concrete nouns. Zero fluff or clichés ("look no further", "one-stop shop", "your needs",
  "top-notch", "second to none", "premier", "elevate"), and no exclamation marks.

Facts: use ONLY the facts provided. Write in the third person about the business by name, never as the
business ("we", "our", "us"). Never state or imply licences, insurance, certifications, years in business,
founding dates, family ownership, awards, rankings, "best", guarantees, warranties, prices, discounts,
free offers, speed, response times, 24/7 or same-day availability, or customer counts. The only numbers
allowed are the Google rating and review count given.

Headlines: write 3 different options. Each one is a benefit-led line about the craft/experience and the place,
4 to 9 words, at most 60 characters. Do NOT put the business name in a headline, and never write a label
like "Name – City", "Category in City" or "City Category Services".
Good patterns (adapt, don't copy):
  "Electrical work done right in Fresno homes"
  "Panel upgrades and EV chargers for Fresno homes"
  "Fresno's 4.8-star choice for home electrical"
  "Wood-fired dinner and cocktails in Downtown Austin"
  "Calm, modern dental care in Austin"
  "Thoughtful buyer and seller representation in Scottsdale"

Return JSON only, with exactly these keys:
{"headlines": ["...", "...", "..."], "subheadline": "...", "about": "...",
 "service_blurbs": {"<service name exactly as given>": "..."}}
subheadline: one or two crisp sentences, at most 180 characters. Names the business, core offerings and area.
about: two or three specific sentences, at most 420 characters. Weave in concrete details praised in the reviews.
service_blurbs: one sharp line per service, at most 120 characters: the real situation it solves or what the client experiences."""

Post = Callable[..., Any]


class DemoCopyError(RuntimeError):
    pass


def _facts(facts: dict[str, Any]) -> str:
    lines = [
        f"Business: {facts['name']}",
        f"Category: {facts['category']}",
        f"City: {facts['city']}",
        f"Areas served: {', '.join(facts.get('areas') or [])}",
        f"Services (write one blurb for each, keep names exactly): {json.dumps(facts.get('services') or [])}",
        f"Their customers are called: {facts.get('audience') or 'customers'}",
    ]
    if facts.get("rating") is not None and facts.get("review_count") is not None:
        lines.append(f"Google rating: {facts['rating']:.1f} from {facts['review_count']} reviews")
    for text in (facts.get("review_texts") or [])[:3]:
        lines.append(f"Review: {text[:400]}")
    if facts.get("site_summary"):
        lines.append(f"Their current site describes them as: {facts['site_summary'][:300]}")
    return "\n".join(lines)


def _payload(model: str, facts: dict[str, Any]) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": _facts(facts)},
        ],
    }
    if model.startswith("openai/gpt-5"):
        payload["max_completion_tokens"] = 1200
        payload["reasoning"] = {"effort": "minimal", "exclude": True}
    else:
        payload["max_tokens"] = 950
        payload["temperature"] = 0.55
    return payload


def _parse(content: str) -> dict[str, Any]:
    match = re.search(r"\{.*\}", content or "", re.S)
    if not match:
        raise DemoCopyError("the model returned no JSON")
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        raise DemoCopyError("the model returned invalid JSON") from exc
    if not isinstance(data, dict):
        raise DemoCopyError("the model returned an unexpected shape")
    return data


def _clean(value: Any, limit: int, allowed_numbers: set[str]) -> str | None:
    if not isinstance(value, str):
        return None
    text = " ".join(value.replace("!", ".").split()).strip().strip('"')
    if not text or len(text) > limit or BANNED.search(text):
        return None
    if any(number not in allowed_numbers for number in re.findall(r"\d+(?:[.,]\d+)?", text)):
        return None
    return text


_NAME_SUFFIXES = {"inc", "llc", "co", "corp", "corporation", "company", "ltd", "the", "and", "pllc", "pc", "pa"}


def _strong_headline(text: str, facts: dict[str, Any]) -> bool:
    lowered = text.lower()
    words = re.findall(r"[a-z0-9']+", lowered)
    if len(words) < 4:
        return False
    if re.search(r"\s[–—|-]\s|\s[|]|:\s*$", text):
        return False
    places = {w for place in [facts.get("city"), *(facts.get("areas") or [])]
              for w in re.findall(r"[a-z0-9']+", str(place or "").lower())}
    category = set(re.findall(r"[a-z]+", str(facts.get("category") or "").lower()))
    name_tokens = [
        t for t in re.findall(r"[a-z0-9']+", str(facts.get("name") or "").lower())
        if t not in _NAME_SUFFIXES and t not in places and t not in category and len(t) >= 3
    ]
    if name_tokens and name_tokens[0] in words:
        return False
    return True


def checked_copy(data: dict[str, Any], facts: dict[str, Any]) -> dict[str, Any]:
    named = " ".join([str(facts.get("name") or ""), str(facts.get("city") or ""),
                      *map(str, facts.get("areas") or []), *map(str, facts.get("services") or [])])
    allowed: set[str] = set(re.findall(r"\d+(?:[.,]\d+)?", named))
    if facts.get("rating") is not None:
        allowed |= {f"{float(facts['rating']):.1f}", str(float(facts["rating"])).rstrip("0").rstrip(".")}
    if facts.get("review_count") is not None:
        count = int(facts["review_count"])
        allowed |= {str(count), f"{count:,}"}
    result: dict[str, Any] = {}
    candidates = data.get("headlines") if isinstance(data.get("headlines"), list) else []
    for candidate in [*candidates, data.get("headline")]:
        text = _clean(candidate, LIMITS["headline"], allowed)
        if text and _strong_headline(text, facts):
            result["headline"] = text
            break
    for key in ("subheadline", "about"):
        text = _clean(data.get(key), LIMITS[key], allowed)
        if text:
            result[key] = text
    blurbs: dict[str, str] = {}
    raw = data.get("service_blurbs") if isinstance(data.get("service_blurbs"), dict) else {}
    for service in facts.get("services") or []:
        text = _clean(raw.get(service), LIMITS["blurb"], allowed)
        if text:
            blurbs[service] = text
    result["service_blurbs"] = blurbs
    return result


def write_demo_copy(
    facts: dict[str, Any],
    *,
    api_key: str,
    model: str,
    post: Post = requests.post,
    timeout: float = 45.0,
) -> dict[str, Any]:
    try:
        response = post(
            OPENROUTER_CHAT_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://lead-desk-alpha.vercel.app",
                "X-Title": "LILOs Growth Lead Desk",
            },
            json=_payload(model, facts),
            timeout=timeout,
        )
    except requests.RequestException as exc:
        raise DemoCopyError("the copy request failed") from exc
    if not response.ok:
        raise DemoCopyError(f"the text model returned HTTP {response.status_code}")
    try:
        content = response.json()["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise DemoCopyError("the text model returned no text") from exc
    result = checked_copy(_parse(content), facts)
    if not any(result.get(key) for key in ("headline", "subheadline", "about")) and not result["service_blurbs"]:
        raise DemoCopyError("none of the suggested copy passed the checks")
    result["model"] = model
    return result
