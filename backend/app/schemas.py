from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class UserProfileResponse(BaseModel):
    id: int
    telegram_id: int
    role: Literal["client", "barista", "admin"]
    barista_name: str | None = None
    stamps_count: int
    free_coffees: int
    coffee_shop_name: str


class QRTokenResponse(BaseModel):
    token: UUID
    expires_at: datetime
    ttl_seconds: int


class TokenRequest(BaseModel):
    token: UUID


class ScannedClientResponse(BaseModel):
    client_id: int
    telegram_id: int
    stamps_count: int
    free_coffees: int


class ActionResultResponse(BaseModel):
    status: str = "ok"
    action: Literal["stamp", "redeem"]
    client_id: int
    stamps_count: int
    free_coffees: int
    earned_free_coffee: bool = False


class AdminStatsResponse(BaseModel):
    today_clients: int
    today_stamps: int
    today_redeems: int


class AdminUserItem(BaseModel):
    id: int
    telegram_id: int
    role: str
    barista_name: str | None
    stamps_count: int
    free_coffees: int
    is_blocked: bool


class AdminUsersPageResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[AdminUserItem]


class UsersExportResponse(BaseModel):
    status: str = "ok"
    message: str = "Файл отправлен в чат с ботом"


class BaristaItem(BaseModel):
    id: int
    telegram_id: int
    barista_name: str | None


class InviteCreateRequest(BaseModel):
    barista_name: str = Field(..., min_length=1, max_length=64)


class InviteCreateResponse(BaseModel):
    token: str
    barista_name: str
    invite_url: str
    expires_at: datetime


class BroadcastAcceptedResponse(BaseModel):
    status: str = "accepted"
    message: str = "Рассылка запущена в фоне"
