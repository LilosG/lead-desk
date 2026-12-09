"""What the Outreach page shows: each prospect's stage, and the next thing to do."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from math import ceil
from typing import Any, Literal

import requests

from app.campaigns import BEFORE_THEY_SELL, CAMPAIGNS, COMMERCIAL_ELECTRIC_PERMITS, EV_PERMITS, PERMIT_CAMPAIGNS, PERMIT_JOB_LABELS, RESTAURANT_WEBSITES, WEBSITE_PREVIEW, get_campaign
from app.core.config import Settings, get_settings
from app.integrations.gmail import GmailDraftClient, GmailDraftError, GmailReadScopeMissingError
from app.repositories.outreach_board import OutreachBoardRepository
from app.repositories.outreach_gmail import OutreachGmailRepository
from app.services import bts_offer, cep_offer, restaurant_offer, waas_offer
from app.services.email_angles import angle_label, angle_options
from app.services.email_hosts import PROVIDERS, EmailHostService, describe
from app.services.outreach import (
    FOLLOW_UP_GAPS,
    OutreachIntegrationUnavailable,
    looks_like_email,
    uses_old_copy,
)

Stage = Literal[
    "to_prep", "verify", "call", "review", "attention",
    "in_gmail", "contacted", "replied", "closed",
]
STAGES: tuple[str, ...] = (
    "to_prep", "verify", "call", "review", "attention",
    "in_gmail", "contacted", "replied", "closed",
)



_DT_FIELDS = (
    "gmail_draft_created_at", "gmail_draft_left_at", "contacted_at",
    "updated_at", "cooldown_until", "last_touch_at",
)


def _hydrate_row_datetimes(row: dict[str, Any]) -> dict[str, Any]:
    out = dict(row)
    for k in _DT_FIELDS:
        val = out.get(k)
        if isinstance(val, str) and val:
            out[k] = datetime.fromisoformat(val)
    return out


def cooldown_note(row: dict[str, Any]) -> str | None:
    until = row.get("cooldown_until")
    if not until or row.get("stage") not in {"to_prep", "review", "attention"}:
        return None
    return f"Already in {row.get('cooldown_campaign')} outreach. Wait until {until:%b} {until.day}"


def follow_up_due_at(row: dict[str, Any]) -> datetime | None:
    """When the next follow-up can go, or None if there's nothing to schedule."""
    next_email = int(row.get("follow_ups_drafted") or 0) + 2
    last = row.get("last_touch_at") or row.get("contacted_at")
    if row.get("follow_up_open") or next_email not in FOLLOW_UP_GAPS or last is None:
        return None
    return last + timedelta(days=FOLLOW_UP_GAPS[next_email])


def follow_up_is_due(row: dict[str, Any], now: datetime | None = None) -> bool:
    due = follow_up_due_at(row)
    return (row.get("stage") == "contacted" and due is not None
            and (now or datetime.now(timezone.utc)) >= due)


def follow_up_step(row: dict[str, Any], now: datetime | None = None) -> str:
    """Where this lead's sequence stands, for contacted leads."""
    drafted = int(row.get("follow_ups_drafted") or 0)
    if row.get("follow_up_open"):
        return f"Follow-up {drafted} is in Gmail. Review and send it"
    if drafted + 2 not in FOLLOW_UP_GAPS:
        return "No reply after 3 emails. Call them or archive"
    due = follow_up_due_at(row)
    if due is None:
        return "Waiting for a reply"
    if (now or datetime.now(timezone.utc)) >= due:
        return f"Follow-up {drafted + 1} is due"
    return f"Waiting for a reply. Follow-up {drafted + 1} on {due:%b} {due.day}"


def lead_note(row: dict[str, Any], campaign: str) -> str | None:
    """Why this lead sits where it does in this campaign's list."""
    if campaign == RESTAURANT_WEBSITES:
        return restaurant_offer.lead_summary(row)
    if campaign == WEBSITE_PREVIEW:
        return waas_offer.lead_summary(row)
    if campaign == COMMERCIAL_ELECTRIC_PERMITS:
        trade = cep_offer.resolve_trade(row)
        revs = [f"{int(row['review_count']):,} reviews"] if row.get('review_count') is not None else []
        return ' · '.join([trade.label, *revs])
    if campaign in PERMIT_CAMPAIGNS:
        jobs = [slug for slug in row.get("permit_jobs") or [] if slug in PERMIT_JOB_LABELS]
        if not jobs and row.get("ev_strength"):
            jobs = ["ev_charger"]  # read before permit_jobs was recorded
        if not jobs:
            proof = ["Mentions permit work" if row.get("permit_eligible") else "No permit work on site"]
        else:
            proof = [", ".join(PERMIT_JOB_LABELS[slug] for slug in jobs),
                     f"{len(jobs)} job type{'' if len(jobs) == 1 else 's'}"]
        brands = ", ".join((row.get("ev_brands") or [])[:2])
        parts = [*proof, brands, f"{row['review_count']} reviews" if row.get("review_count") else None]
        return " · ".join(p for p in parts if p)
    notes = [f"{int(row['review_count']):,} reviews"] if row.get("review_count") is not None else []
    if campaign == BEFORE_THEY_SELL:
        segment = bts_offer.SEGMENTS.get(row.get("vertical") or "")
        return " · ".join([segment.label, *notes] if segment else notes) or None
    if row.get("permit_eligible") and row.get("stage") == "to_prep":
        notes.append("Shows permit work: pitch Permit Packets first")
    return " · ".join(notes) if notes else None


def next_step(row: dict[str, Any], now: datetime | None = None) -> str:
    """One plain instruction for this prospect."""
    stage = row.get("stage")
    waiting = cooldown_note(row)
    if waiting:
        return waiting
    if stage == "to_prep":
        if not get_campaign(row.get("campaign_key")).uses_audit:
            return "Draft the email"
        if row.get("has_audit"):
            return "Audit ready. Draft the email"
        return "Build the audit and draft the email"
    if stage == "verify":
        return "Open the site, then mark it checked or add an email"
    if stage == "call":
        return "Call them, or add an email to move them to email"
    if stage == "review":
        if not row.get("has_draft", bool(row.get("body"))):
            return "Generate the email draft"
        return "Read the draft, then create the Gmail draft"
    if stage == "attention":
        if row.get("status") == "no_outreach_finding":
            return "Nothing verified to write about. Rebuild the audit or archive"
        return row.get("verification_note") or "The claim failed verification. Regenerate the draft"
    if stage == "in_gmail":
        return "Review and send it from Gmail"
    if stage == "contacted":
        return follow_up_step(row, now)
    if stage == "replied":
        return "Reply in Gmail"
    return "Closed"


def gmail_block_reason(item: dict[str, Any], *, gmail_connected: bool) -> str | None:
    """Why Create Gmail draft can't run yet. None means it can."""
    if not gmail_connected:
        return "Gmail isn't connected. Connect it in Settings."
    if item.get("channel") != "email":
        return "This is a phone lead. Add an email on the prospect page to draft one."
    if item.get("gmail_draft_id"):
        return "A Gmail draft already exists for this prospect."
    if item.get("gmail_draft_pending"):
        return "A Gmail draft is still being confirmed. Refresh in a moment."
    if item.get("suppressed"):
        return "This address is on the do-not-contact list."
    if not (item.get("to_address") or "").strip():
        return "Add a recipient address first."
    if not looks_like_email(item["to_address"]):
        return "That isn't a complete email address. Fix it in the To field."
    if not item.get("subject") or not item.get("body"):
        return "There's no draft yet. Click Generate draft first."
    if item.get("verification_status") not in {"verified", "not_required"}:
        return "The claim in this draft failed verification. Regenerate the draft."
    if uses_old_copy(item):
        return "This draft has the old email. Click Regenerate draft to update it."
    campaign = get_campaign(item.get("campaign_key"))
    if item.get("claim_signal") != campaign.claim_signal:
        if campaign.uses_audit:
            return "This draft has no audit behind it. Click Regenerate draft to build one and attach it."
        return "Click Regenerate draft to write this campaign's email."
    return cooldown_note(item)


class OutreachBoardService:
    def __init__(
        self,
        repository: OutreachBoardRepository,
        *,
        gmail_repository: OutreachGmailRepository,
        gmail: GmailDraftClient | None,
        settings: Settings | None = None,
        email_hosts: EmailHostService | None = None,
    ) -> None:
        self.repository = repository
        self.gmail_repository = gmail_repository
        self.gmail = gmail
        self.settings = settings or get_settings()
        self.email_hosts = email_hosts

    def recipient_hosts(self, recipients: str) -> tuple[list[str] | None, dict[str, Any]]:
        """Hosts to show for the Recipients filter, and the connected inbox's rule."""
        sender = self.gmail.sender_email if self.gmail else None
        allowed = self.email_hosts.allowed_for(sender) if self.email_hosts else None
        rule = {
            "sender": sender,
            "allowed": sorted(allowed) if allowed else None,
            "label": describe(allowed),
        }
        if recipients == "inbox":
            return (sorted(allowed) if allowed else None), rule
        if recipients in PROVIDERS:
            return [recipients], rule
        return None, rule

    def board(self, *, stage: str, page: int, page_size: int, campaign: str,
              recipients: str = "inbox", **filters: Any) -> dict[str, Any]:
        if not get_campaign(campaign).uses_audit:
            # "Qualified" is the SEO score. A campaign without an audit doesn't use it.
            filters["qualified_only"] = False
        hosts, rule = self.recipient_hosts(recipients)
        if self.email_hosts is not None and page == 1:
            # Resolve any uncached email domains on initial load (cached in email_hosts thereafter).
            unhosted = self.repository.unhosted_domains(campaign, limit=100)
            if unhosted:
                self.email_hosts.resolve(unhosted)
        data = self.repository.board(
            campaign=campaign, stage=stage, page=page, page_size=page_size, hosts=hosts, **filters,
        )
        counts = {name: int(data["counts"].get(name, 0)) for name in STAGES}
        total = counts.get(stage, 0)
        hydrated_rows = [_hydrate_row_datetimes(r) for r in data["rows"]]
        return {
            "stage": stage,
            "counts": counts,
            "items": [{**row, "next_step": next_step({**row, "campaign_key": campaign}),
                       "lead_note": lead_note(row, campaign),
                       "follow_up_due": follow_up_is_due(row)}
                      for row in hydrated_rows],
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": ceil(total / page_size) if total else 0,
            },
            "filters": {"verticals": data["verticals"], "markets": data["markets"]},
            "inbox_rule": rule,
        }

    def campaigns(self) -> list[dict[str, Any]]:
        known = [row for row in self.repository.campaigns() if row["key"] in CAMPAIGNS]
        return [{
            **row,
            "reply_rate": round(row["replied"] / row["sent"] * 100, 1) if row["sent"] else None,
            "prep_label": CAMPAIGNS[row["key"]].prep_label,
            "angles": angle_options(row["key"]),
            "uses_audit": CAMPAIGNS[row["key"]].uses_audit,
        } for row in known]

    def campaign_results(self, campaign: str) -> list[dict[str, Any]]:
        return [
            {**row, "reply_rate": round(row["replied"] / row["sent"] * 100, 1)}
            for row in self.repository.campaign_results(campaign)
        ]

    def angle_results(self, campaign: str) -> list[dict[str, Any]]:
        return [
            {"angle": angle_label(campaign, row["angle"]), "sent": row["sent"], "replied": row["replied"],
             "reply_rate": round(row["replied"] / row["sent"] * 100, 1)}
            for row in self.repository.angle_results(campaign)
        ]

    def item(self, item_id: str) -> dict[str, Any] | None:
        item = self.repository.item(item_id)
        if item is None:
            return None
        return {
            **item,
            "next_step": next_step(item),
            "gmail_block_reason": gmail_block_reason(item, gmail_connected=self.gmail is not None),
        }

    def reopen_unsent(self, item_ids: list[str]) -> dict[str, Any]:
        """Move items back to Review when their Gmail draft was deleted, not sent."""
        results = []
        for item_id in list(dict.fromkeys(item_ids))[:50]:
            ok = self.gmail_repository.reopen_unsent(item_id)
            results.append({"id": item_id, "ok": ok, "detail": None if ok else
                            "Only drafts the Gmail check marked as contacted, with no follow-up yet, can be moved back"})
        return {"reopened": sum(r["ok"] for r in results), "results": results}

    def _classify_inbound_reply(self, msg: dict[str, Any]) -> tuple[str, str]:
        """Classify an inbound message into interested, hard_no, unsubscribe, bounce, or out_of_office."""
        if msg.get("is_bounce_header"):
            return "bounce", "delivery failure header"
        if msg.get("is_auto_reply_header"):
            return "out_of_office", "auto-reply header"

        subject = str(msg.get("subject") or "")
        body = str(msg.get("body") or msg.get("snippet") or "").strip()
        combined = f"{subject}\n{body}".lower()

        if any(p in combined for p in (
            "address not found", "message not delivered", "delivery has failed",
            "user unknown", "mailbox unavailable", "550 5.1.1", "550-5.1.1",
        )):
            return "bounce", "delivery failure text"

        if any(p in combined for p in (
            "out of the office", "out of office", "away from my desk",
            "on vacation", "automatic reply", "auto-reply",
        )):
            return "out_of_office", "out-of-office text"

        api_key = getattr(self.settings, "openrouter_api_key", None)
        model = getattr(self.settings, "openrouter_model", "qwen/qwen3-30b-a3b-instruct-2507")
        if api_key and body:
            prompt = (
                "Classify this inbound email reply to a B2B cold outreach email into exactly ONE label:\n"
                "- interested: Positive reply, question, asking for sample/Loom/pricing/call, forwarding to colleague, or any ambiguous human response.\n"
                "- hard_no: Polite or blunt decline (e.g., 'no thanks', 'not interested', 'we already have someone') WITHOUT asking to be removed/unsubscribed.\n"
                "- unsubscribe: Explicit opt-out or stop request (e.g., 'unsubscribe', 'remove me', 'take us off your list', 'stop emailing').\n"
                "- bounce: Automated non-delivery / bounced email notice.\n"
                "- out_of_office: Vacation auto-responder or automated ticketing receipt.\n\n"
                "Return strict JSON only: {\"label\": \"<one_of_the_5>\", \"reason\": \"<short 3-6 word reason>\"}\n\n"
                f"Subject: {subject[:200]}\n"
                f"Body:\n{body[:1200]}"
            )
            try:
                res = requests.post(
                    "https://openrouter.ai/api/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": model,
                        "temperature": 0,
                        "max_tokens": 80,
                        "messages": [{"role": "user", "content": prompt}],
                    },
                    timeout=15.0,
                )
                if res.ok:
                    raw = res.json()["choices"][0]["message"]["content"].strip()
                    if raw.startswith("```"):
                        raw = raw.strip("`").removeprefix("json").strip()
                    parsed = json.loads(raw)
                    label = str(parsed.get("label") or "").strip().lower()
                    reason = str(parsed.get("reason") or label).strip()[:120]
                    if label in {"interested", "hard_no", "unsubscribe", "bounce", "out_of_office"}:
                        return label, reason
            except Exception:
                pass

        if any(p in combined for p in ("unsubscribe", "remove me", "take me off", "take us off", "stop emailing")):
            return "unsubscribe", "opt-out phrase"
        if any(p in combined for p in ("not interested", "no thanks", "no thank you", "all set", "we're good")):
            return "hard_no", "decline phrase"
        return "interested", "human reply"

    def sync_gmail(self) -> dict[str, Any]:
        """Find drafts that left Gmail and classify inbound replies/bounces automatically."""
        if self.gmail is None:
            raise OutreachIntegrationUnavailable("Gmail isn't connected")
        started = datetime.now(timezone.utc)
        try:
            live = self.gmail.list_draft_ids()
        except GmailDraftError as exc:
            raise OutreachIntegrationUnavailable(str(exc)) from exc
        open_items = self.gmail_repository.open_gmail_drafts(started)
        moved = sum(
            1 for item in open_items
            if item["gmail_draft_id"] not in live
            and self.gmail_repository.mark_draft_left_gmail(item["id"], item["gmail_draft_id"])
        )
        for follow_up in self.gmail_repository.open_follow_ups():
            if follow_up["gmail_draft_id"] not in live:
                self.gmail_repository.mark_follow_up_left_gmail(follow_up["id"])

        replied = 0
        closed = 0
        suppressed = 0
        reply_sync_needs_reconnect = False
        try:
            inbound = self.gmail.list_inbound_replies(days=90)
        except GmailReadScopeMissingError:
            inbound = []
            reply_sync_needs_reconnect = True

        if inbound:
            contacted = self.gmail_repository.open_contacted_items()
            by_thread: dict[str, list[dict[str, Any]]] = {}
            by_email: dict[str, list[dict[str, Any]]] = {}
            for m in inbound:
                tid = (m.get("thread_id") or "").strip()
                if tid:
                    by_thread.setdefault(tid, []).append(m)
                sender = (m.get("sender_email") or "").strip().lower()
                if sender:
                    by_email.setdefault(sender, []).append(m)
                if m.get("is_bounce_header"):
                    for rcpt in m.get("mentioned_emails") or []:
                        by_email.setdefault(rcpt.lower(), []).append(m)

            priority = {"interested": 4, "unsubscribe": 3, "bounce": 3, "hard_no": 2, "out_of_office": 1}
            for item in contacted:
                tid = (item.get("gmail_thread_id") or "").strip()
                addr = (item.get("to_address") or "").strip().lower()
                matches = []
                if tid and tid in by_thread:
                    matches.extend(by_thread[tid])
                if addr and addr in by_email:
                    matches.extend(by_email[addr])
                if not matches:
                    continue

                seen_mids: set[str] = set()
                best_label = "out_of_office"
                best_reason = ""
                best_tid = tid
                for m in matches:
                    mid = str(m.get("message_id") or "")
                    if mid and mid in seen_mids:
                        continue
                    if mid:
                        seen_mids.add(mid)
                    label, reason = self._classify_inbound_reply(m)
                    if priority.get(label, 0) >= priority.get(best_label, 0):
                        best_label = label
                        best_reason = reason
                        best_tid = best_tid or str(m.get("thread_id") or "")

                if best_label == "interested":
                    if self.gmail_repository.mark_replied_from_gmail(
                        item["id"], thread_id=best_tid, sender_email=addr or None
                    ):
                        replied += 1
                elif best_label == "hard_no":
                    if self.gmail_repository.mark_closed_from_gmail(
                        item["id"], thread_id=best_tid, sender_email=addr or None, reason=best_reason
                    ):
                        closed += 1
                elif best_label in {"unsubscribe", "bounce"}:
                    if self.gmail_repository.mark_suppressed_from_gmail(
                        item["id"],
                        thread_id=best_tid,
                        sender_email=addr or None,
                        reason=f"{best_label}: {best_reason}",
                    ):
                        suppressed += 1

        return {
            "checked": len(open_items),
            "moved_to_contacted": moved,
            "moved_to_replied": replied,
            "moved_to_closed": closed,
            "moved_to_suppressed": suppressed,
            "reply_sync_needs_reconnect": reply_sync_needs_reconnect,
        }
