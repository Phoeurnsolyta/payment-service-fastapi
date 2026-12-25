from fastapi import APIRouter, Depends, Request

from app.clients.bakong_client import BakongClient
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

@router.post("/renew-token", response_model=BakongAPIResponse)
async def renew_token(
    _: AuthenticatedUser = Depends(get_current_user),
    bakong: BakongClient = Depends(get_bakong),
):
    return await bakong.renew_token()

@router.post("/deeplink", response_model=BakongAPIResponse)
async def generate_deeplink(
    body: GenerateDeeplinkRequest,
    _: AuthenticatedUser = Depends(get_current_user),
    bakong: BakongClient = Depends(get_bakong),
):
    return await bakong.generate_deeplink_by_qr(
        body.qr,
        body.sourceInfo.appIconUrl,
        body.sourceInfo.appName,
        body.sourceInfo.appDeepLinkCallback,
    )


@router.post("/check-md5", response_model=BakongAPIResponse)
async def check_md5(
    body: CheckByMd5Request,
    _: AuthenticatedUser = Depends(get_current_user),
    bakong: BakongClient = Depends(get_bakong),
):
    return await bakong.check_transaction_by_md5(body.md5)


@router.post("/check-hash", response_model=BakongAPIResponse)
async def check_hash(
    body: CheckByHashRequest,
    _: AuthenticatedUser = Depends(get_current_user),
    bakong: BakongClient = Depends(get_bakong),
):
    return await bakong.check_transaction_by_hash(body.hash)


@router.post("/check-short-hash", response_model=BakongAPIResponse)
async def check_short_hash(
    body: CheckByShortHashRequest,
    _: AuthenticatedUser = Depends(get_current_user),
    bakong: BakongClient = Depends(get_bakong),
):
    return await bakong.check_transaction_by_short_hash(body.hash, body.amount, body.currency)


@router.post("/check-account", response_model=BakongAPIResponse)
async def check_account(
    body: CheckBakongAccountRequest,
    _: AuthenticatedUser = Depends(get_current_user),
    bakong: BakongClient = Depends(get_bakong),
):
    return await bakong.check_bakong_account(body.accountId)


@router.post("/check-instruction-ref", response_model=BakongAPIResponse)
async def check_instruction_ref(
    body: CheckByInstructionRefRequest,
    _: AuthenticatedUser = Depends(get_current_user),
    bakong: BakongClient = Depends(get_bakong),
):
    return await bakong.check_transaction_by_instruction_ref(body.instructionRef)


@router.post("/check-external-ref", response_model=BakongAPIResponse)
async def check_external_ref(
    body: CheckByExternalRefRequest,
    _: AuthenticatedUser = Depends(get_current_user),
    bakong: BakongClient = Depends(get_bakong),
):
    return await bakong.check_transaction_by_external_ref(body.externalRef)


@router.post("/check-md5-list", response_model=BakongAPIResponse)
async def check_md5_list(
    body: Md5ListRequest,
    _: AuthenticatedUser = Depends(get_current_user),
    bakong: BakongClient = Depends(get_bakong),
):
    return await bakong.check_transaction_by_md5_list(body.md5_list)


@router.post("/check-hash-list", response_model=BakongAPIResponse)
async def check_hash_list(
    body: HashListRequest,
    _: AuthenticatedUser = Depends(get_current_user),
    bakong: BakongClient = Depends(get_bakong),
):
    return await bakong.check_transaction_by_hash_list(body.hash_list)