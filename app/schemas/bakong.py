from decimal import Decimal
from typing import Any
from pydantic import BaseModel, Field

class SourceInfo(BaseModel):
    appIconUrl: str
    appName: str
    appDeepLinkCallback: str


class GenerateDeeplinkRequest(BaseModel):
    qr: str
    sourceInfo: SourceInfo


class CheckByMd5Request(BaseModel):
    md5: str = Field(..., min_length=32, max_length=32)


class CheckByHashRequest(BaseModel):
    hash: str = Field(..., min_length=64, max_length=64)


class CheckByShortHashRequest(BaseModel):
    hash: str = Field(..., min_length=8, max_length=8)
    amount: float = Field(..., gt=0)
    currency: str = Field(..., pattern="^(USD|KHR)$")


class CheckBakongAccountRequest(BaseModel):
    accountId: str


class CheckByInstructionRefRequest(BaseModel):
    instructionRef: str = Field(..., min_length=1, max_length=35)


class CheckByExternalRefRequest(BaseModel):
    externalRef: str = Field(..., min_length=1, max_length=35)


class Md5ListRequest(BaseModel):
    md5_list: list[str] = Field(..., min_length=1, max_length=50)


class HashListRequest(BaseModel):
    hash_list: list[str] = Field(..., min_length=1, max_length=50)


class BakongTransactionData(BaseModel):
    hash: str | None = None
    fromAccountId: str | None = None
    toAccountId: str | None = None
    currency: str | None = None
    amount: Decimal | None = None
    description: str | None = None
    createdDateMs: float | None = None
    acknowledgedDateMs: float | None = None


class BakongAPIResponse(BaseModel):
    responseCode: int
    responseMessage: str | None = None
    errorCode: int | None = None
    data: Any = None