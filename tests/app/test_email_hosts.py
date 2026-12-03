from datetime import datetime

from app.services.email_hosts import (
    EmailHostService,
    allowed_providers,
    classify_mx,
    daily_cap,
    recipient_domain,
)


RULES = "goldpathio.com=other;trylilosgrowth.com=google,microsoft"
CAPS = "trylilosgrowth.com=5"


class FakeRepo:
    def __init__(self, known=None, drafts=0):
        self.known = dict(known or {})
        self.drafts = drafts
        self.recorded = []

    def providers(self, domains):
        return {d: self.known[d] for d in domains if d in self.known}

    def save(self, found):
        self.known.update({d: p for d, (p, _) in found.items()})

    def drafts_since(self, sender, since: datetime):
        return self.drafts

    def record_draft(self, sender, queue_id):
        self.recorded.append((sender, queue_id))


def service(**repo):
    return EmailHostService(FakeRepo(**repo), rules=RULES, caps=CAPS)


def test_mx_hosts_map_to_the_filter_that_reads_the_mail():
    assert classify_mx(["aspmx.l.google.com.", "alt1.aspmx.l.google.com."]) == "google"
    assert classify_mx(["acme-com.mail.protection.outlook.com."]) == "microsoft"
    assert classify_mx(["mx1.titan.email."]) == "other"
    assert classify_mx(["mail.notgoogle.com"]) == "other"
    assert classify_mx([]) == "none"


def test_each_sending_domain_gets_its_own_audience_and_cap():
    assert allowed_providers("mike@goldpathio.com", RULES) == {"other"}
    assert allowed_providers("mike@trylilosgrowth.com", RULES) == {"google", "microsoft"}
    assert allowed_providers("mike@lilosgrowth.com", RULES) is None
    assert daily_cap("mike@trylilosgrowth.com", CAPS) == 5
    assert daily_cap("mike@goldpathio.com", CAPS) is None
    assert recipient_domain("Owner@ACME.com ") == "acme.com"


def test_goldpath_inboxes_skip_google_and_microsoft_recipients():
    hosts = service(known={"acme.com": "google", "volt.com": "microsoft", "spark.com": "other"})
    assert "Google" in hosts.block_reason("mike@goldpathio.com", "a@acme.com")
    assert "Microsoft" in hosts.block_reason("mike@goldpathio.com", "a@volt.com")
    assert hosts.block_reason("mike@goldpathio.com", "a@spark.com") is None


def test_trylilos_reaches_google_and_microsoft_only_up_to_its_daily_cap():
    hosts = service(known={"acme.com": "google", "spark.com": "other"}, drafts=2)
    assert hosts.block_reason("mike@trylilosgrowth.com", "a@acme.com") is None
    assert "Other" in hosts.block_reason("mike@trylilosgrowth.com", "a@spark.com")
    capped = service(known={"acme.com": "google"}, drafts=5)
    assert "limit of 5" in capped.block_reason("mike@trylilosgrowth.com", "a@acme.com")


def test_no_mail_server_blocks_every_inbox():
    hosts = service(known={"dead.com": "none"})
    assert "bounce" in hosts.block_reason("mike@lilosgrowth.com", "a@dead.com")


def test_gmail_addresses_resolve_without_a_lookup():
    hosts = service()
    assert hosts.provider_for("shop@gmail.com") == "google"
    assert hosts.provider_for("shop@hotmail.com") == "microsoft"
