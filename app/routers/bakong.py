from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.clients.bakong_client import BakongClient, BakongClientError, BakongRateLimitError
from app.core.security import AuthenticatedUser, get_current_user
from app.schemas.bakong import (
    BakongAPIResponse,
    CheckBakongAccountRequest,
    CheckByExternalRefRequest,
    CheckByHashRequest,
    CheckByInstructionRefRequest,
    CheckByMd5Request,
    CheckByShortHashRequest,
    GenerateDeeplinkRequest,
    HashListRequest,
    Md5ListRequest,
)

router = APIRouter(prefix="/api/bakong", tags=["Bakong Open API"])


def get_bakong(request: Request) -> BakongClient:
    return request.app.state.bakong_client


async def _call_bakong(coro):
    try:
        return await coro
    except BakongRateLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc
    except BakongClientError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.post("/renew-token", response_model=BakongAPIResponse)
async def renew_token(
    _: AuthenticatedUser = Depends(get_current_user),
    bakong: BakongClient = Depends(get_bakong),
):
    return await _call_bakong(bakong.renew_token())


@router.post("/deeplink", response_model=BakongAPIResponse)
async def generate_deeplink(
    body: GenerateDeeplinkRequest,
    _: AuthenticatedUser = Depends(get_current_user),
    bakong: BakongClient = Depends(get_bakong),
):
    return await _call_bakong(
        bakong.generate_deeplink_by_qr(
            body.qr,
            body.sourceInfo.appIconUrl,
            body.sourceInfo.appName,
            body.sourceInfo.appDeepLinkCallback,
        )
    )


@router.post("/check-md5", response_model=BakongAPIResponse)
async def check_md5(
    body: CheckByMd5Request,
    _: AuthenticatedUser = Depends(get_current_user),
    bakong: BakongClient = Depends(get_bakong),
):
    return await _call_bakong(bakong.check_transaction_by_md5(body.md5))


@router.post("/check-hash", response_model=BakongAPIResponse)
async def check_hash(
    body: CheckByHashRequest,
    _: AuthenticatedUser = Depends(get_current_user),
    bakong: BakongClient = Depends(get_bakong),
):
    return await _call_bakong(bakong.check_transaction_by_hash(body.hash))


@router.post("/check-short-hash", response_model=BakongAPIResponse)
async def check_short_hash(
    body: CheckByShortHashRequest,
    _: AuthenticatedUser = Depends(get_current_user),
    bakong: BakongClient = Depends(get_bakong),
):
    return await _call_bakong(
        bakong.check_transaction_by_short_hash(body.hash, body.amount, body.currency)
    )


@router.post("/check-account", response_model=BakongAPIResponse)
async def check_account(
    body: CheckBakongAccountRequest,
    _: AuthenticatedUser = Depends(get_current_user),
    bakong: BakongClient = Depends(get_bakong),
):
    return await _call_bakong(bakong.check_bakong_account(body.accountId))


@router.post("/check-instruction-ref", response_model=BakongAPIResponse)
async def check_instruction_ref(
    body: CheckByInstructionRefRequest,
    _: AuthenticatedUser = Depends(get_current_user),
    bakong: BakongClient = Depends(get_bakong),
):
    return await _call_bakong(bakong.check_transaction_by_instruction_ref(body.instructionRef))


@router.post("/check-external-ref", response_model=BakongAPIResponse)
async def check_external_ref(
    body: CheckByExternalRefRequest,
    _: AuthenticatedUser = Depends(get_current_user),
    bakong: BakongClient = Depends(get_bakong),
):
    return await _call_bakong(bakong.check_transaction_by_external_ref(body.externalRef))


@router.post("/check-md5-list", response_model=BakongAPIResponse)
async def check_md5_list(
    body: Md5ListRequest,
    _: AuthenticatedUser = Depends(get_current_user),
    bakong: BakongClient = Depends(get_bakong),
):
    return await _call_bakong(bakong.check_transaction_by_md5_list(body.md5_list))


@router.post("/check-hash-list", response_model=BakongAPIResponse)
async def check_hash_list(
    body: HashListRequest,
    _: AuthenticatedUser = Depends(get_current_user),
    bakong: BakongClient = Depends(get_bakong),
):
    return await _call_bakong(bakong.check_transaction_by_hash_list(body.hash_list))