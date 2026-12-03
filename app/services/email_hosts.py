"""Who hosts a recipient's email, and which recipients each sending inbox may reach.

Placement tests showed the goldpathio.com inboxes landing in spam at Google and
Microsoft but not elsewhere. The MX record tells us who filters a recipient's
mail, so each inbox can be pointed at the recipients it can still reach:

    SENDER_AUDIENCE_RULES="goldpathio.com=other;trylilosgrowth.com=google,microsoft"
    SENDER_DAILY_CAPS="trylilosgrowth.com=5"

A sender domain with no rule may email anyone and has no cap.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Iterable
from zoneinfo import ZoneInfo

import dns.exception
import dns.resolver

from app.repositories.email_hosts import EmailHostRepository


PROVIDERS = ("google", "microsoft", "other")
PROVIDER_LABELS = {"google": "Google", "microsoft": "Microsoft", "other": "Other", "none": "No mail server"}
LOCAL_TZ = ZoneInfo("America/Los_Angeles")

# Mailbox domains whose host is known without a lookup.
_KNOWN = {
    "gmail.com": "google", "googlemail.com": "google",
    "outlook.com": "microsoft", "hotmail.com": "microsoft", "live.com": "microsoft",
    "msn.com": "microsoft",
}
_GOOGLE_MX = ("google.com", "googlemail.com")
_MICROSOFT_MX = ("outlook.com", "hotmail.com", "outlook.cn")


def recipient_domain(address: str | None) -> str | None:
    if not address or "@" not in address:
        return None
    domain = address.rsplit("@", 1)[1].strip().strip(".").lower()
    return domain or None


def classify_mx(hosts: Iterable[str]) -> str:
    names = [h.strip().rstrip(".").lower() for h in hosts if h and h.strip()]
    if not names or names == [""]:
        return "none"
    if any(n == s or n.endswith("." + s) for n in names for s in _GOOGLE_MX):
        return "google"
    if any(n == s or n.endswith("." + s) for n in names for s in _MICROSOFT_MX):
        return "microsoft"
    return "other"


def lookup(domain: str, *, timeout: float = 3.0) -> tuple[str, str | None] | None:
    """(provider, first MX host), or None when DNS couldn't answer (try again later)."""
    if domain in _KNOWN:
        return _KNOWN[domain], None
    resolver = dns.resolver.Resolver()
    resolver.lifetime = timeout
    try:
        answer = resolver.resolve(domain, "MX")
    except dns.resolver.NXDOMAIN:
        return "none", None
    except dns.resolver.NoAnswer:
        # No MX: mail falls back to the domain's own address (RFC 5321), if it has one.
        try:
            resolver.resolve(domain, "A")
            return "other", domain
        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
            return "none", None
        except dns.exception.DNSException:
            return None
    except dns.exception.DNSException:
        return None
    records = sorted(answer, key=lambda r: r.preference)
    hosts = [str(r.exchange) for r in records]
    if hosts == ["."]:  # Null MX: the domain accepts no mail.
        return "none", None
    return classify_mx(hosts), hosts[0].rstrip(".").lower() if hosts else None


def _parse_rules(raw: str | None) -> dict[str, str]:
    rules: dict[str, str] = {}
    for part in (raw or "").split(";"):
        if "=" not in part:
            continue
        key, value = part.split("=", 1)
        if key.strip():
            rules[key.strip().lower()] = value.strip().lower()
    return rules


def allowed_providers(sender_email: str | None, raw_rules: str | None) -> set[str] | None:
    """Recipient hosts this inbox may email, or None for everyone."""
    domain = recipient_domain(sender_email)
    rule = _parse_rules(raw_rules).get(domain or "")
    if not rule:
        return None
    allowed = {p.strip() for p in rule.split(",") if p.strip() in PROVIDERS}
    return allowed or None


def daily_cap(sender_email: str | None, raw_caps: str | None) -> int | None:
    domain = recipient_domain(sender_email)
    value = _parse_rules(raw_caps).get(domain or "")
    try:
        cap = int(value) if value else None
    except ValueError:
        return None
    return cap if cap and cap > 0 else None


def describe(allowed: set[str] | None) -> str:
    if not allowed:
        return "everyone"
    return " and ".join(PROVIDER_LABELS[p] for p in PROVIDERS if p in allowed)


class EmailHostService:
    def __init__(self, repository: EmailHostRepository, *, rules: str | None, caps: str | None) -> None:
        self.repository = repository
        self.rules = rules
        self.caps = caps

    def resolve(self, domains: Iterable[str]) -> dict[str, str]:
        """Provider per domain, looking up (and caching) any not yet known."""
        wanted = sorted({d for d in domains if d})
        known = self.repository.providers(wanted)
        missing = [d for d in wanted if d not in known]
        if missing:
            with ThreadPoolExecutor(max_workers=min(32, len(missing))) as pool:
                found = dict(zip(missing, pool.map(lookup, missing)))
            fresh = {d: r for d, r in found.items() if r is not None}
            self.repository.save(fresh)
            known.update({d: r[0] for d, r in fresh.items()})
        return known

    def provider_for(self, address: str | None) -> str | None:
        domain = recipient_domain(address)
        if not domain:
            return None
        return self.resolve([domain]).get(domain)

    def allowed_for(self, sender_email: str | None) -> set[str] | None:
        return allowed_providers(sender_email, self.rules)

    def block_reason(self, sender_email: str | None, to_address: str | None) -> str | None:
        """Why this inbox shouldn't email this recipient right now, or None."""
        provider = self.provider_for(to_address)
        if provider == "none":
            return (f"{recipient_domain(to_address)} has no mail server, so this email would bounce. "
                    "Skip this lead or find another address.")
        allowed = self.allowed_for(sender_email)
        if allowed is not None:
            if provider is None:
                return "Couldn't check who hosts this recipient's email. Try again in a minute."
            if provider not in allowed:
                return (f"{sender_email} is set to email {describe(allowed)}-hosted recipients only, "
                        f"and this one is on {PROVIDER_LABELS[provider]}. Connect an inbox set for "
                        f"{PROVIDER_LABELS[provider]} recipients to send this one.")
        cap = daily_cap(sender_email, self.caps)
        if cap is not None and sender_email:
            start = datetime.now(LOCAL_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
            if self.repository.drafts_since(sender_email, start) >= cap:
                return (f"{sender_email} has hit today's limit of {cap} emails while it builds "
                        "reputation. It resets at midnight.")
        return None

    def record_draft(self, sender_email: str | None, queue_id: str | None) -> None:
        if sender_email:
            self.repository.record_draft(sender_email, queue_id)
