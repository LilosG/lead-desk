"""The Outreach page's data: every prospect, in exactly one stage.

Queue items take their stage from v_outreach_stage. Prospects not yet in the
queue are placed by what's stopping them. Rows, tab counts and filters all come
from the one CTE, so a tab's count always matches what the tab shows.
"""
from typing import Any

from psycopg_pool import ConnectionPool

from app.campaigns import (
    BEFORE_THEY_SELL, BEFORE_THEY_SELL_VERTICALS, COMMERCIAL_ELECTRIC_PERMITS, COMMERCIAL_PERMIT_VERTICALS, COOLDOWN_DAYS, EV_PERMITS, MY_ELECTRICAL_PERMIT, RESTAURANT_VERTICALS, RESTAURANT_WEBSITES, WEBSITE_PREVIEW,
    PERMIT_CAMPAIGNS, PERMIT_GAP_DAYS, PERMIT_JOBS_SQL, get_campaign,
)

# Who the Permit Packets offer can go to. A site that doesn't show permit work
# still gets the email, worded as a question, and ranks after the shops that do.
# Cities with a simple EV permit are included: the other job types still need
# drawings there, and the email makes no city claim for them.
_PERMIT_AUDIENCE = """(
          b.vertical = 'electrician'
          and (b.primary_type = 'electrician' or 'electrician' = any(b.types)
               or b.name ~* 'electric' or jsonb_array_length(coalesce(we.site_signals -> 'permit_jobs', '[]'::jsonb)) > 0)
          and coalesce(w.qualification, '') <> 'franchise'
    )"""
# The job types the site shows, as a json array. Rows read before the
# permit_jobs signal existed have none until the backfill runs.
_PERMIT_JOBS = """(case when jsonb_typeof(we.site_signals -> 'permit_jobs') = 'array'
               then we.site_signals -> 'permit_jobs' else '[]'::jsonb end)"""
# A service page for any job type, not just a blog post that mentions it.
_SERVICE_PAGE = """(we.site_signals ->> 'ev_strength' = 'page'
               or (jsonb_typeof(we.site_signals -> 'permit_job_pages') = 'object'
                   and we.site_signals -> 'permit_job_pages' <> '{}'::jsonb))"""
# Shops that clearly sell permit work get the Permit Packets pitch before the SEO one.
# ev_service covers EV leads read before permit_jobs was recorded.
_PERMIT_ELIGIBLE = f"""(
          {_PERMIT_AUDIENCE}
          and (
                jsonb_array_length({_PERMIT_JOBS}) > 0
                or coalesce((we.site_signals ->> 'ev_service')::boolean, false)
                or concat_ws(' ', array_to_string(we.offering_titles, ' '), we.title, we.meta_description)
                   ~* %(permit_pattern)s
              )
    )"""
# MyElectricalPermit.com reuses Permit Packets prospects, except shops that
# replied there (a live conversation) or were closed out (archived or opted out).
_ENDED_IN_PERMIT_PACKETS = f"""not exists (
        select 1 from outreach_queue pq
        join v_outreach_stage ps on ps.id = pq.id
        where pq.place_id = w.place_id
          and pq.campaign_key = '{EV_PERMITS}'
          and ps.stage in ('replied', 'closed')
    )"""
# Before They Sell goes to agents, brokerages, investors and developers only.
# The list is a module constant, never user input, so it is inlined.
_CEP_VERTICALS = ", ".join(f"'{v}'" for v in COMMERCIAL_PERMIT_VERTICALS)
_SIGN_NOISE_NAME = r"\\y(print|printing|printer|banner|banners|vinyl|wrap|wraps|decal|decals|t-?shirt|apparel|embroidery|copy|copies|custom\\s+neon|neon\\s+art|metal\\s+sign\\s+with\\s+led|wedding|notary|engraving|trophy|awards?)\\y"
_SIGN_EXTERIOR_PROOF = r"\\y(channel\\s+letters?|monument\\s+signs?|pylon\\s+signs?|storefront\\s+signs?|building\\s+signs?|cabinet\\s+signs?|exterior\\s+signs?|sign\\s+permits?|c-?45|ul\\s*48|sign\\s+installation|electric\\s+signs?)\\y"
_CEP_AUDIENCE = f"""(
          coalesce(w.qualification, '') <> 'franchise'
          and not (
                (b.vertical = 'sign_company' or b.name ~* '\\y(sign|signs|signage)\\y')
                and b.name ~* '{_SIGN_NOISE_NAME}'
                and not (
                      concat_ws(' ', array_to_string(we.offering_titles, ' '), we.title, we.meta_description)
                      ~* '{_SIGN_EXTERIOR_PROOF}'
                )
          )
          and (
                b.vertical in ({_CEP_VERTICALS})
                or b.name ~* '(channel\\s+letter|monument\\s+sign|electric\\s+sign|commercial\\s+sign|commercial\\s+electric|commercial\\s+hvac|mechanical)'
                or (
                     b.vertical = 'electrician'
                     and ({_PERMIT_JOBS} ? 'light_commercial' or b.name ~* 'commercial')
                   )
                or (
                     b.vertical = 'hvac'
                     and (
                           b.name ~* '(commercial|mechanical)'
                           or concat_ws(' ', array_to_string(we.offering_titles, ' '), we.title, we.meta_description)
                              ~* '\\y(commercial|rooftop|rtu|package\\s+unit|tenant\\s+improvement)\\y'
                         )
                   )
              )
    )"""
_BTS_AUDIENCE = "b.vertical in ({})".format(", ".join(f"'{v}'" for v in BEFORE_THEY_SELL_VERTICALS))
_RESTAURANT_AUDIENCE = "b.vertical in ({})".format(", ".join(f"'{v}'" for v in RESTAURANT_VERTICALS))
_LEAD_RULES = {
    EV_PERMITS: f"and {_PERMIT_AUDIENCE}",
    MY_ELECTRICAL_PERMIT: f"and {_PERMIT_AUDIENCE} and {_ENDED_IN_PERMIT_PACKETS}",
    COMMERCIAL_ELECTRIC_PERMITS: f"and {_CEP_AUDIENCE}",
    BEFORE_THEY_SELL: f"and {_BTS_AUDIENCE}",
    RESTAURANT_WEBSITES: f"and {_RESTAURANT_AUDIENCE}",
    WEBSITE_PREVIEW: f"and not ({_BTS_AUDIENCE})",
}


def cooldown_params() -> dict[str, Any]:
    """Values every query using cooldown_join() needs."""
    return {
        "cooldown_days": COOLDOWN_DAYS,
        "permit_gap_days": PERMIT_GAP_DAYS,
        "permit_campaigns": list(PERMIT_CAMPAIGNS),
    }


def cooldown_join(place: str, campaign: str) -> str:
    """The latest touch from another campaign, while its cooldown is running.

    A Gmail draft counts from the moment it exists: it may go out at any time.
    A reply restarts the clock, so a live conversation doesn't get a second pitch.
    Between the two permit campaigns the wait is PERMIT_GAP_DAYS, not COOLDOWN_DAYS.
    """
    last_touch = ("greatest(oq.contacted_at, oq.gmail_draft_created_at, "
                  "case when oq.status = 'replied' then oq.updated_at end)")
    gap = ("make_interval(days => case when oq.campaign_key = any(%(permit_campaigns)s) "
           f"and {campaign} = any(%(permit_campaigns)s) "
           "then %(permit_gap_days)s else %(cooldown_days)s end)")
    return f"""
        left join lateral (
            select c.name as cooldown_campaign,
                   {last_touch} + {gap} as cooldown_until
            from outreach_queue oq
            join campaigns c on c.key = oq.campaign_key
            where oq.place_id = {place}
              and oq.campaign_key <> {campaign}
              and {last_touch} + {gap} > now()
              and (oq.contacted_at is not null or oq.status not in ('archived', 'suppressed'))
            order by cooldown_until desc
            limit 1
        ) cd on true
    """


_BOARD_CTE = """
    with board as materialized (
        select
            'queue' as kind,
            q.id::text as id,
            q.place_id,
            vs.stage,
            q.status,
            q.channel,
            coalesce(q.to_address, w.emails_found[1]) as email,
            coalesce(b.phone, w.phone) as phone,
            b.name,
            b.city,
            b.vertical,
            b.market,
            w.tier,
            w.total_score,
            w.fit_score,
            w.qualification,
            w.headline_gap,
            b.review_count,
            q.subject is not null and q.body is not null as has_draft,
            q.verification_status,
            q.verification_note,
            q.gmail_draft_created_at,
            q.gmail_message_id,
            q.gmail_draft_left_at,
            q.contacted_at,
            q.updated_at,
            q.version,
            cd.cooldown_campaign,
            cd.cooldown_until,
            we.site_signals ->> 'ev_strength' as ev_strength,
            we.site_signals -> 'ev_brands' as ev_brands,
            {permit_jobs} as permit_jobs,
            {service_page} as has_service_page,
            {permit_eligible} as permit_eligible,
            coalesce(fu.drafted, 0) as follow_ups_drafted,
            coalesce(fu.open, false) as follow_up_open,
            coalesce(fu.last_sent, q.contacted_at) as last_touch_at,
            {has_audit_q} as has_audit,
            {mockup_q} as mockup_status
        from outreach_queue q
        join v_outreach_stage vs on vs.id = q.id
        join businesses b on b.place_id = q.place_id
        left join v_lead_worklist w on w.place_id = q.place_id
        left join website_enrichment we on we.place_id = q.place_id
        left join lateral (
            select count(*) as drafted,
                   bool_or(f.sent_at is null) as open,
                   max(f.sent_at) as last_sent
            from outreach_follow_ups f
            where f.queue_id = q.id and f.gmail_draft_id is not null
        ) fu on true
        {queue_cooldown}
        where q.campaign_key = %(campaign)s

        union all

        select
            'candidate',
            null,
            w.place_id,
            case
                when (b.site_checked_at is null and exists (
                    select 1 from score_evidence se
                    where se.score_id = w.score_id and se.signal = 'crawl_blocked'
                )) then 'verify'
                when cardinality(coalesce(w.emails_found, '{}'::text[])) > 0 then 'to_prep'
                else 'call'
            end,
            null,
            null,
            w.emails_found[1],
            w.phone,
            w.name,
            w.city,
            w.vertical,
            b.market,
            w.tier,
            w.total_score,
            w.fit_score,
            w.qualification,
            w.headline_gap,
            w.review_count,
            false,
            null,
            null,
            null::timestamptz,
            null,
            null::timestamptz,
            null::timestamptz,
            w.scored_at,
            null,
            cd.cooldown_campaign,
            cd.cooldown_until,
            we.site_signals ->> 'ev_strength',
            we.site_signals -> 'ev_brands',
            {permit_jobs},
            {service_page},
            {permit_eligible},
            0,
            false,
            null::timestamptz,
            {has_audit_w},
            {mockup_w}
        from v_lead_worklist w
        join businesses b on b.place_id = w.place_id
        left join website_enrichment we on we.place_id = w.place_id
        {candidate_cooldown}
        where not exists (
                select 1 from outreach_queue q
                where q.place_id = w.place_id and q.campaign_key = %(campaign)s
              )
          and not exists (
                select 1 from outreach_queue q
                where q.place_id = w.place_id and q.status = 'suppressed'
              )
          and (w.qualification is null or w.qualification <> 'no_contact')
          and (
                cardinality(coalesce(w.emails_found, '{}'::text[])) > 0
                or w.phone is not null
                or (b.site_checked_at is null and exists (
                    select 1 from score_evidence se
                    where se.score_id = w.score_id and se.signal = 'crawl_blocked'
                ))
              )
          and not exists (
                select 1 from suppression s
                where lower(s.email) = lower(coalesce(w.emails_found[1], ''))
              )
          {lead_rule}
    )
"""


def _has_audit(place: str) -> str:
    return (f"exists (select 1 from prospect_audit_reports ar "
            f"where ar.place_id = {place} and ar.status = 'generated')")


def _mockup(place: str) -> str:
    """'published', 'ready' (built, not yet published) or null."""
    return (f"(select case when bool_or(ds.status = 'published') then 'published' else 'ready' end "
            f"from prospect_demo_sites ds where ds.place_id = {place} "
            f"and ds.status in ('published', 'ready_for_review'))")


def board_cte(campaign: str) -> str:
    return (
        _BOARD_CTE
        .replace("{has_audit_q}", _has_audit("q.place_id"))
        .replace("{mockup_q}", _mockup("q.place_id"))
        .replace("{has_audit_w}", _has_audit("w.place_id"))
        .replace("{mockup_w}", _mockup("w.place_id"))
        .replace("{queue_cooldown}", cooldown_join("q.place_id", "%(campaign)s"))
        .replace("{candidate_cooldown}", cooldown_join("w.place_id", "%(campaign)s"))
        .replace("{lead_rule}", _LEAD_RULES.get(campaign, ""))
        .replace("{permit_jobs}", _PERMIT_JOBS)
        .replace("{service_page}", _SERVICE_PAGE)
        .replace("{permit_eligible}", _PERMIT_ELIGIBLE)
    )


_ORDER_BY = {
    "in_gmail": "gmail_draft_created_at desc nulls last",
    "contacted": ("case when follow_up_open then 2 when follow_ups_drafted >= 2 then 3 "
                  "when last_touch_at + make_interval(days => "
                  "case when follow_ups_drafted = 0 then 3 else 4 end) <= now() then 0 else 1 end, "
                  "last_touch_at"),
    "replied": "updated_at desc",
    "closed": "updated_at desc",
}
_DEFAULT_ORDER = (
    "case when qualification = 'qualified' then 0 else 1 end, "
    "total_score desc nulls last, review_count desc nulls last, name"
)
# Permit leads get pitched Permit Packets first, so they drop behind leads only SEO can reach.
_SEO_ORDER = f"case when permit_eligible then 1 else 0 end, {_DEFAULT_ORDER}"
# The SEO score rewards a weak site, which says nothing about buying permit
# automation. The best lead is a busy shop that clearly sells several permit jobs.
_EV_ORDER = (
    "case when permit_eligible then 0 else 1 end, "
    "jsonb_array_length(coalesce(permit_jobs, '[]'::jsonb)) desc, "
    "case when has_service_page then 0 else 1 end, "
    "case when jsonb_array_length(coalesce(ev_brands, '[]'::jsonb)) > 0 then 0 else 1 end, "
    "fit_score desc nulls last, review_count desc nulls last, name"
)


# The SEO score rewards a weak website, which says nothing about buying seller
# intelligence. Rank by how established and active the business is.
_BTS_ORDER = "fit_score desc nulls last, review_count desc nulls last, name"


def default_order(campaign: str) -> str:
    if campaign in (BEFORE_THEY_SELL, COMMERCIAL_ELECTRIC_PERMITS, RESTAURANT_WEBSITES):
        return _BTS_ORDER
    return _EV_ORDER if campaign in PERMIT_CAMPAIGNS else _SEO_ORDER


def hosted_cte(campaign: str) -> str:
    """The board plus who hosts each lead's email (null until looked up)."""
    return board_cte(campaign) + """,
    hosted as materialized (
        select bd.*, eh.provider as email_host
        from board bd
        left join email_hosts eh on eh.domain = lower(split_part(bd.email, '@', 2))
    )"""


def _scope(campaign: str) -> dict[str, Any]:
    return {
        "campaign": campaign,
        **cooldown_params(),
        "permit_pattern": PERMIT_JOBS_SQL,
    }


class OutreachBoardRepository:
    def __init__(self, pool: ConnectionPool):
        self.pool = pool

    @staticmethod
    def _filters(
        *,
        campaign: str,
        q: str | None,
        vertical: str | None,
        market: str | None,
        qualified_only: bool,
        hosts: list[str] | None = None,
    ) -> tuple[str, dict[str, Any]]:
        where = ["true"]
        params = _scope(campaign)
        if hosts:
            # Phone-only leads stay visible; emailable leads must be on a host this inbox may reach.
            where.append("(email is null or email_host = any(%(hosts)s))")
            params["hosts"] = hosts
        if q:
            where.append("(name ilike %(q)s or city ilike %(q)s or email ilike %(q)s or phone ilike %(q)s)")
            params["q"] = f"%{q}%"
        if vertical:
            where.append("vertical = %(vertical)s")
            params["vertical"] = vertical
        if market:
            where.append("market = %(market)s")
            params["market"] = market
        # Review floor for leads not yet in the queue, set per campaign. Permit
        # shops whose site shows permit work count from 10 reviews.
        min_reviews = int(get_campaign(campaign).min_candidate_reviews)
        where.append(f"(kind <> 'candidate' or coalesce(review_count, 0) >= {min_reviews} or ({campaign in PERMIT_CAMPAIGNS} and coalesce(review_count, 0) >= 10 and jsonb_array_length(coalesce(permit_jobs, '[]'::jsonb)) > 0))")

        if qualified_only:
            # Only narrows the list to work next; later stages are already committed to.
            where.append("(stage <> 'to_prep' or qualification = 'qualified')")
        return " and ".join(where), params

    def board(
        self,
        *,
        campaign: str,
        stage: str,
        q: str | None,
        vertical: str | None,
        market: str | None,
        qualified_only: bool,
        page: int,
        page_size: int,
        hosts: list[str] | None = None,
    ) -> dict[str, Any]:
        where, params = self._filters(
            campaign=campaign, q=q, vertical=vertical, market=market, qualified_only=qualified_only,
            hosts=hosts,
        )
        order = _ORDER_BY.get(stage, default_order(campaign))
        if stage == "to_prep":
            # Leads held by another campaign's cooldown can't be drafted yet, so they go last.
            # Then leads you've already started (audit built or mockup made) come first.
            order = ("case when cooldown_until is not null then 1 else 0 end, "
                     f"case when has_audit or mockup_status is not null then 0 else 1 end, {order}")
        cte = hosted_cte(campaign)
        combined_query = f"""
            {cte},
            filtered as materialized (
                select *
                from hosted
                where {where}
            ),
            page_rows as (
                select *
                from filtered
                where stage = %(stage)s
                order by {order}
                limit %(limit)s offset %(offset)s
            ),
            stage_counts as (
                select coalesce(jsonb_object_agg(stage, cnt), '{{}}'::jsonb) as counts
                from (
                    select stage, count(*) as cnt
                    from filtered
                    group by stage
                ) sc
            ),
            board_facets as (
                select
                    coalesce(array_agg(distinct vertical order by vertical)
                        filter (where vertical is not null), '{{}}'::text[]) as verticals,
                    coalesce(array_agg(distinct market order by market)
                        filter (where market is not null), '{{}}'::text[]) as markets
                from board
            )
            select
                coalesce((select jsonb_agg(to_jsonb(pr)) from page_rows pr), '[]'::jsonb) as rows_json,
                (select counts from stage_counts) as counts_json,
                (select verticals from board_facets) as verticals,
                (select markets from board_facets) as markets
        """
        with self.pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(combined_query, {
                    **params, "stage": stage, "limit": page_size,
                    "offset": (page - 1) * page_size,
                })
                res = cur.fetchone()
        return {
            "rows": res["rows_json"] or [],
            "counts": res["counts_json"] or {},
            "verticals": res["verticals"] or [],
            "markets": res["markets"] or [],
        }

    def unhosted_domains(self, campaign: str, limit: int = 400) -> list[str]:
        """Email domains across active prospects/queue items not yet cached in email_hosts."""
        query = """
            with raw_emails as (
                select q.to_address as email
                from outreach_queue q
                where q.campaign_key = %(campaign)s and q.to_address like '%%@%%'
                union
                select coalesce(b.manual_email, we.emails_found[1]) as email
                from businesses b
                left join website_enrichment we on we.place_id = b.place_id
                where coalesce(b.manual_email, we.emails_found[1]) like '%%@%%'
            ),
            domains as (
                select distinct lower(split_part(email, '@', 2)) as domain
                from raw_emails
            )
            select d.domain
            from domains d
            left join email_hosts eh on eh.domain = d.domain
            where d.domain <> '' and eh.domain is null
            limit %(limit)s
        """
        with self.pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, {"campaign": campaign, "limit": limit})
                return [r["domain"] for r in cur.fetchall() if r["domain"]]

    def item(self, item_id: str) -> dict[str, Any] | None:
        query = f"""
            select
                q.id::text as id, q.place_id, q.channel, q.status, q.to_address,
                q.subject, q.body, q.claim_signal, q.verification_status,
                q.verification_note, q.generation_model, q.draft_generated_at,
                q.gmail_draft_id, q.gmail_message_id, q.gmail_draft_created_at,
                q.gmail_draft_left_at, q.contacted_at, q.version, q.updated_at,
                q.campaign_key, q.angle, q.generation_prompt_version,
                b.name, b.city, vs.stage, cd.cooldown_campaign, cd.cooldown_until,
                exists (
                    select 1 from gmail_draft_operations o
                    where o.queue_id = q.id and o.state = 'pending'
                ) as gmail_draft_pending,
                exists (
                    select 1 from suppression s
                    where lower(s.email) = lower(coalesce(q.to_address, ''))
                ) as suppressed
            from outreach_queue q
            join v_outreach_stage vs on vs.id = q.id
            join businesses b on b.place_id = q.place_id
            {cooldown_join("q.place_id", "q.campaign_key")}
            where q.id = %(id)s::uuid
        """
        with self.pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, {"id": item_id, **cooldown_params()})
                return cur.fetchone()

    def campaigns(self) -> list[dict[str, Any]]:
        query = """
            select
                c.key, c.name, c.description,
                count(q.id) filter (where q.contacted_at is not null
                                       or q.status in ('contacted', 'replied')) as sent,
                count(q.id) filter (where q.status = 'replied') as replied,
                count(q.id) filter (where q.status = 'suppressed') as opted_out
            from campaigns c
            left join outreach_queue q on q.campaign_key = c.key
            where c.active
            group by c.key, c.name, c.description, c.sort_order
            order by c.sort_order
        """
        with self.pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query)
                return cur.fetchall()

    def angle_results(self, campaign: str) -> list[dict[str, Any]]:
        query = """
            select
                q.angle,
                count(*) as sent,
                count(*) filter (where q.status = 'replied') as replied
            from outreach_queue q
            where q.campaign_key = %s
              and (q.contacted_at is not null or q.status in ('contacted', 'replied'))
            group by 1
            order by sent desc
        """
        with self.pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (campaign,))
                return cur.fetchall()

    def campaign_results(self, campaign: str) -> list[dict[str, Any]]:
        query = """
            select
                coalesce(b.market, 'No market') as market,
                coalesce(b.vertical, 'unknown') as vertical,
                count(*) as sent,
                count(*) filter (where q.status = 'replied') as replied
            from outreach_queue q
            join businesses b on b.place_id = q.place_id
            where q.campaign_key = %s
              and (q.contacted_at is not null or q.status in ('contacted', 'replied'))
            group by 1, 2
            order by sent desc, market, vertical
        """
        with self.pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(query, (campaign,))
                return cur.fetchall()
