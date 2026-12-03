from datetime import datetime

from psycopg_pool import ConnectionPool


# MX records rarely change, but a business can move to Google or Microsoft.
CACHE_DAYS = 30


class EmailHostRepository:
    def __init__(self, pool: ConnectionPool):
        self.pool = pool

    def providers(self, domains: list[str]) -> dict[str, str]:
        if not domains:
            return {}
        with self.pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    select domain, provider from email_hosts
                    where domain = any(%s)
                      and checked_at > now() - interval '{CACHE_DAYS} days'
                    """,
                    (domains,),
                )
                return {r["domain"]: r["provider"] for r in cur.fetchall()}

    def save(self, found: dict[str, tuple[str, str | None]]) -> None:
        if not found:
            return
        with self.pool.connection() as conn:
            with conn.cursor() as cur:
                cur.executemany(
                    """
                    insert into email_hosts (domain, provider, mx_host, checked_at)
                    values (%s, %s, %s, now())
                    on conflict (domain) do update
                      set provider = excluded.provider,
                          mx_host = excluded.mx_host,
                          checked_at = now()
                    """,
                    [(d, p, mx) for d, (p, mx) in found.items()],
                )

    def drafts_since(self, sender_email: str, since: datetime) -> int:
        with self.pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    select count(*) as n from sender_drafts
                    where lower(sender_email) = lower(%s) and created_at >= %s
                    """,
                    (sender_email, since),
                )
                return int(cur.fetchone()["n"])

    def record_draft(self, sender_email: str, queue_id: str | None) -> None:
        with self.pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "insert into sender_drafts (sender_email, queue_id) values (%s, %s::uuid)",
                    (sender_email, queue_id),
                )
