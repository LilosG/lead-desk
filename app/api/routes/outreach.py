from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.campaigns import CAMPAIGNS, DEFAULT_CAMPAIGN
from app.core.config import get_settings
from app.core.database import pool
from app.integrations.openai_search import OpenAISearchClient, OpenRouterSearchClient
from app.integrations.openrouter import OpenRouterClient
from app.integrations.openrouter_constrained import ConstrainedOutreachClient
from app.integrations.openrouter_structured import StructuredOpenRouterClient
from app.repositories.email_hosts import EmailHostRepository
from app.repositories.integrations import IntegrationRepository
from app.repositories.outreach import OutreachRepository
from app.repositories.outreach_board import OutreachBoardRepository
from app.repositories.outreach_evidence import OutreachEvidenceRepository
from app.repositories.outreach_gmail import OutreachGmailRepository
from app.schemas.outreach import (
    OutreachCreate,
    OutreachQueueResponse,
    OutreachUpdate,
    OutreachVersionAction,
)
from app.services.chatgpt_check import ChatGPTCheckService
from app.services.email_hosts import EmailHostService
from app.services.integrations import GmailIntegrationService, IntegrationConfigurationError
from app.services.outreach import (
    OutreachBlocked,
    OutreachConflict,
    OutreachIntegrationUnavailable,
    OutreachService,
)
from app.services.outreach_board import OutreachBoardService, Stage
from app.services.outreach_gmail_review import OutreachGmailReviewService


router = APIRouter(prefix='/api/outreach', tags=['outreach'])


class OutreachReviewGmailRequest(BaseModel):
    expected_version: int = Field(ge=1)
    to_address: str = Field(min_length=3, max_length=320)
    subject: str = Field(min_length=1, max_length=300)
    body: str = Field(min_length=1, max_length=20000)


def build_default_audit(place_id: str) -> None:
    from app.api.routes.audit_reports import get_service as get_audit_service

    result = get_audit_service().create_default_reports([place_id])
    if not result or result[0].get("status") != "created":
        detail = (result[0].get("detail") if result else None) or "nothing reportable"
        raise OutreachBlocked(f"couldn't build an audit for this lead: {detail}")




def build_and_publish_demo(place_id: str) -> str:
    from pathlib import Path
    from app.api.routes.demo_sites import get_service as get_demo_service
    from app.services.demo_sites import DemoSiteError

    settings = get_settings()
    svc = get_demo_service()
    existing = svc.list_for_prospect(place_id)
    for item in existing:
        if item.get("status") == "published" and item.get("public_url"):
            return item["public_url"]
    for item in existing:
        if item.get("status") == "ready_for_review":
            published = svc.publish_demo(
                str(item["id"]),
                root=Path(settings.demo_site_root),
                base_url=settings.demo_site_base_url,
            )
            return published["public_url"]
    try:
        created = svc.create_demo(
            place_id,
            template_key="premium-v4",
            services=[],
            service_areas=[],
            headline=None,
            subheadline=None,
            use_site_branding=True,
            media_root=Path(settings.demo_site_root),
            media_base_url=settings.demo_site_base_url,
        )
        published = svc.publish_demo(
            str(created["id"]),
            root=Path(settings.demo_site_root),
            base_url=settings.demo_site_base_url,
        )
        return published["public_url"]
    except DemoSiteError as exc:
        raise OutreachBlocked(f"couldn't publish preview website for this lead: {exc}") from exc


def get_service() -> OutreachService:
    settings = get_settings()
    generator = None
    if settings.openrouter_configured:
        if settings.openrouter_model == 'qwen/qwen3-30b-a3b-instruct-2507':
            generator_class = ConstrainedOutreachClient
        elif settings.openrouter_model == 'openai/gpt-5-mini':
            generator_class = StructuredOpenRouterClient
        else:
            generator_class = OpenRouterClient

        generator = generator_class(
            api_key=settings.openrouter_api_key or '',
            model=settings.openrouter_model,
        )

    gmail = None
    try:
        gmail = GmailIntegrationService(
            IntegrationRepository(pool),
            settings,
        ).gmail_client()
    except IntegrationConfigurationError:
        gmail = None

    chatgpt_check = None
    if settings.openai_api_key:
        search_client = OpenAISearchClient(api_key=settings.openai_api_key, model=settings.openai_search_model)
    elif settings.openrouter_api_key:
        search_client = OpenRouterSearchClient(api_key=settings.openrouter_api_key,
                                               model=settings.openrouter_search_model)
    else:
        search_client = None
    if search_client:
        chatgpt_check = ChatGPTCheckService(OutreachRepository(pool), search_client)

    return OutreachService(
        OutreachRepository(pool),
        chatgpt_check=chatgpt_check,
        evidence_repository=OutreachEvidenceRepository(pool),
        generator=generator,
        gmail=gmail,
        generation_model=settings.openrouter_model if generator else None,
        gmail_sender_email=settings.gmail_sender_email if gmail else None,
        audit_builder=build_default_audit,
        demo_publisher=build_and_publish_demo,
        email_hosts=get_email_hosts(),
    )


def get_gmail_review_service() -> OutreachGmailReviewService:
    settings = get_settings()
    integration = GmailIntegrationService(IntegrationRepository(pool), settings)
    try:
        gmail = integration.gmail_client()
    except IntegrationConfigurationError as exc:
        raise OutreachIntegrationUnavailable(str(exc)) from exc
    if gmail is None:
        raise OutreachIntegrationUnavailable('Gmail draft integration is not configured')

    repository = OutreachRepository(pool)
    outreach = get_service()
    return OutreachGmailReviewService(
        outreach=outreach,
        repository=repository,
        gmail_repository=OutreachGmailRepository(pool),
        gmail=gmail,
    )


@router.get('/integrations')
def integration_status() -> dict:
    settings = get_settings()
    result = get_service().integration_status()
    gmail_status = GmailIntegrationService(
        IntegrationRepository(pool),
        settings,
    ).status()
    result['gmail_account_email'] = gmail_status.get('account_email')
    result['gmail_connection_mode'] = (
        'oauth'
        if gmail_status.get('connected')
        else 'legacy_env'
        if settings.gmail_legacy_configured
        else None
    )
    return result


@router.get('/candidates')
def list_candidates(limit: int = Query(default=100, ge=1, le=250)) -> dict:
    return get_service().list_candidates(limit=limit)


def get_board_service() -> OutreachBoardService:
    gmail = None
    try:
        gmail = GmailIntegrationService(IntegrationRepository(pool), get_settings()).gmail_client()
    except IntegrationConfigurationError:
        gmail = None
    return OutreachBoardService(
        OutreachBoardRepository(pool),
        gmail_repository=OutreachGmailRepository(pool),
        gmail=gmail,
        email_hosts=get_email_hosts(),
    )


def get_email_hosts() -> EmailHostService:
    settings = get_settings()
    return EmailHostService(
        EmailHostRepository(pool),
        rules=settings.sender_audience_rules,
        caps=settings.sender_daily_caps,
    )


def known_campaign(campaign: str) -> str:
    if campaign not in CAMPAIGNS:
        raise HTTPException(status_code=404, detail='campaign not found')
    return campaign


@router.get('/campaigns')
def list_campaigns() -> dict:
    return {'campaigns': get_board_service().campaigns()}


@router.get('/campaigns/{campaign}/results')
def campaign_results(campaign: str) -> dict:
    service = get_board_service()
    return {
        'results': service.campaign_results(known_campaign(campaign)),
        'angles': service.angle_results(campaign),
    }


@router.get('/board')
def outreach_board(
    stage: Stage = 'to_prep',
    campaign: str = Query(default=DEFAULT_CAMPAIGN, max_length=40),
    q: str | None = Query(default=None, max_length=120),
    vertical: str | None = Query(default=None, max_length=100),
    market: str | None = Query(default=None, max_length=120),
    qualified_only: bool = False,
    recipients: Literal['inbox', 'all', 'google', 'microsoft', 'other'] = 'inbox',
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
) -> dict:
    return get_board_service().board(
        campaign=known_campaign(campaign), stage=stage, q=q, vertical=vertical, market=market,
        qualified_only=qualified_only, recipients=recipients, page=page, page_size=page_size,
    )


@router.get('/items/{item_id}')
def get_outreach_item(item_id: UUID) -> dict:
    result = get_board_service().item(str(item_id))
    if result is None:
        raise HTTPException(status_code=404, detail='outreach item not found')
    return result


@router.post('/gmail/sync')
def sync_gmail_drafts() -> dict:
    """Move prospects on once their draft has left Gmail's Drafts folder."""
    try:
        return get_board_service().sync_gmail()
    except OutreachIntegrationUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


class NotSentRequest(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=50)


@router.post('/bulk/not-sent')
def mark_not_sent(payload: NotSentRequest) -> dict:
    """Undo Contacted for drafts that were deleted from Gmail instead of sent."""
    return get_board_service().reopen_unsent(payload.ids)


@router.get('/readiness/{place_id}')
def outreach_readiness(
    place_id: str,
    campaign: str = Query(default=DEFAULT_CAMPAIGN, max_length=40),
) -> dict:
    result = get_service().candidate_readiness(place_id, known_campaign(campaign))

    if result is None:
        raise HTTPException(status_code=404, detail='prospect not found')

    return result


@router.get('', response_model=OutreachQueueResponse)
def list_outreach(
    status: Literal[
        'queued', 'researching', 'review_required', 'no_outreach_finding',
        'draft_ready', 'approved', 'contacted', 'replied', 'archived', 'suppressed'
    ] | None = Query(default=None),
) -> dict:
    return get_service().list_items(status=status)


@router.post('/{place_id}', status_code=201)
def queue_outreach(place_id: str, payload: OutreachCreate) -> dict:
    service = get_service()
    readiness = service.candidate_readiness(place_id)

    if readiness is None:
        raise HTTPException(status_code=404, detail='prospect not found')

    blockers = [
        reason
        for reason in readiness['reasons']
        if reason != 'Prospect is already in the outreach queue.'
    ]
    if blockers:
        raise HTTPException(
            status_code=422,
            detail='outreach readiness blocked: ' + ' '.join(blockers),
        )

    try:
        result = service.create_item(
            place_id,
            payload.channel,
            payload.to_address,
        )
    except OutreachBlocked as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if result is None:
        raise HTTPException(status_code=404, detail='prospect not found')
    return result


@router.patch('/items/{item_id}')
def update_outreach(item_id: str, payload: OutreachUpdate) -> dict:
    data = payload.model_dump(exclude_unset=True)
    expected_version = data.pop('expected_version')
    try:
        result = get_service().update_item(
            item_id,
            changes=data,
            expected_version=expected_version,
        )
    except OutreachConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except OutreachBlocked as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if result is None:
        raise HTTPException(status_code=404, detail='outreach item not found')
    return result


@router.post('/items/{item_id}/generate')
def generate_outreach_draft(item_id: str, payload: OutreachVersionAction) -> dict:
    try:
        result = get_service().generate_draft(
            item_id,
            expected_version=payload.expected_version,
            angle=payload.angle,
        )
    except OutreachConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except OutreachBlocked as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except OutreachIntegrationUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if result is None:
        raise HTTPException(status_code=404, detail='outreach item not found')
    return result


@router.post('/items/{item_id}/follow-up')
def draft_follow_up(item_id: str) -> dict:
    try:
        result = get_service().draft_follow_up(item_id)
    except OutreachBlocked as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except OutreachIntegrationUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail='outreach item not found')
    return result


@router.post('/items/{item_id}/gmail-draft')
def create_gmail_draft(item_id: str, payload: OutreachVersionAction) -> dict:
    try:
        result = get_service().create_gmail_draft(
            item_id,
            expected_version=payload.expected_version,
        )
    except OutreachConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except OutreachBlocked as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except OutreachIntegrationUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if result is None:
        raise HTTPException(status_code=404, detail='outreach item not found')
    return result


@router.post('/items/{item_id}/review-gmail-draft')
def review_and_create_gmail_draft(
    item_id: str,
    payload: OutreachReviewGmailRequest,
) -> dict:
    try:
        result = get_gmail_review_service().review_and_create(
            item_id,
            expected_version=payload.expected_version,
            to_address=payload.to_address,
            subject=payload.subject,
            body=payload.body,
        )
    except OutreachConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except OutreachBlocked as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except OutreachIntegrationUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if result is None:
        raise HTTPException(status_code=404, detail='outreach item not found')
    return result


class BulkStatusRequest(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=50)
    status: Literal[
        'queued', 'review_required', 'draft_ready', 'approved', 'contacted',
        'replied', 'archived',
    ]


class FastTrackRequest(BaseModel):
    gmail: bool = True
    campaign: str = Field(default=DEFAULT_CAMPAIGN, max_length=40)
    angle: str | None = Field(default=None, max_length=40)


@router.post('/bulk/status')
def bulk_status(payload: BulkStatusRequest) -> dict:
    from app.services.outreach_bulk import bulk_set_status

    results = bulk_set_status(get_service(), payload.ids, payload.status)
    return {'results': results, 'updated': sum(1 for r in results if r['ok'])}


@router.post('/fast-track/{place_id}')
def fast_track_prospect(place_id: str, payload: FastTrackRequest) -> dict:
    """Audit PDF, queue, draft, Draft ready and Gmail draft for one prospect."""
    from app.api.routes.audit_reports import get_service as get_audit_service
    from app.services.outreach_bulk import fast_track

    return fast_track(
        get_service(), get_audit_service(), place_id,
        gmail=payload.gmail, campaign_key=known_campaign(payload.campaign), angle=payload.angle,
    )


@router.post('/items/{item_id}/do-not-contact')
def do_not_contact(item_id: UUID) -> dict:
    """Stop all outreach to this business, in every campaign."""
    result = OutreachRepository(pool).do_not_contact(str(item_id))
    if result is None:
        raise HTTPException(status_code=404, detail='outreach item not found')
    return result
