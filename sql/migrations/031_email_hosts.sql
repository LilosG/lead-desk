-- Who hosts each recipient domain's email (from its MX record), so each
-- sending inbox can be pointed at the recipients it can still reach.
create table if not exists email_hosts (
    domain text primary key,
    provider text not null,
    mx_host text,
    checked_at timestamptz not null default now(),
    constraint email_hosts_provider_valid
        check (provider in ('google', 'microsoft', 'other', 'none'))
);

-- One row per Gmail draft Lead Desk creates, by the inbox it was created in.
-- Used for per-inbox daily caps.
create table if not exists sender_drafts (
    id bigserial primary key,
    sender_email text not null,
    queue_id uuid,
    created_at timestamptz not null default now()
);

create index if not exists idx_sender_drafts_sender_created
    on sender_drafts (lower(sender_email), created_at);
