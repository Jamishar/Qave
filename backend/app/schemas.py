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


class DailyReportRow(BaseModel):
    date: str
    unique_clients: int
    stamps: int
    redeems: int


class AdminReportResponse(BaseModel):
    period: Literal["day", "month", "quarter", "year", "all"]
    label: str
    unique_clients: int
    new_users: int
    stamps: int
    redeems: int
    daily: list[DailyReportRow]


class AdminUserItem(BaseModel):
    id: int
    telegram_id: int
    first_name: str | None = None
    last_name: str | None = None
    username: str | None = None
    role: str
    barista_name: str | None = None
    stamps_count: int
    free_coffees: int
    total_stamps: int = 0
    last_visit_at: datetime | None = None
    created_at: datetime | None = None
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
    role: Literal["barista", "admin"]
    barista_name: str | None
    is_protected: bool = False


class InviteCreateRequest(BaseModel):
    barista_name: str = Field(..., min_length=1, max_length=64)
    role: Literal["barista", "admin"] = "barista"


class InviteCreateResponse(BaseModel):
    token: str
    role: Literal["barista", "admin"]
    barista_name: str
    invite_url: str
    expires_at: datetime


class BroadcastAcceptedResponse(BaseModel):
    status: str = "accepted"
    message: str = "Рассылка запущена в фоне"


class BroadcastItem(BaseModel):
    id: int
    text: str
    has_image: bool
    delivered_count: int
    blocked_count: int
    status: str
    created_at: datetime
    updated_at: datetime | None = None


class BroadcastsPageResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[BroadcastItem]


class BroadcastEditRequest(BaseModel):
    text: str = Field(default="", max_length=4096)
