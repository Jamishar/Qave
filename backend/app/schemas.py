from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class RewardTierItem(BaseModel):
    tier: int
    min_spent_uzs: int
    title: str
    drinks_description: str


class RewardTierUpdateRequest(BaseModel):
    min_spent_uzs: int = Field(..., ge=0, le=50_000_000)
    title: str = Field(..., min_length=1, max_length=64)
    drinks_description: str = Field(default="", max_length=500)


class CouponItem(BaseModel):
    id: int
    tier: int
    title: str
    drinks_description: str
    created_at: datetime


class UserProfileResponse(BaseModel):
    id: int
    telegram_id: int
    first_name: str | None = None
    last_name: str | None = None
    username: str | None = None
    created_at: datetime | None = None
    role: Literal["client", "barista", "manager", "director", "admin"]
    barista_name: str | None = None
    stamps_count: int
    stamps_target: int = 6
    current_cycle_spent_uzs: int = 0
    free_coffees: int
    coupons: list[CouponItem] = []
    tiers: list[RewardTierItem] = []
    is_shift_open: bool = True
    coffee_shop_name: str


class ClientHistoryItem(BaseModel):
    id: int
    action: Literal["stamp", "redeem", "adjust_plus", "adjust_minus"]
    amount_uzs: int = 0
    created_at: datetime


class QRTokenResponse(BaseModel):
    token: UUID
    expires_at: datetime
    ttl_seconds: int


class TokenRequest(BaseModel):
    token: UUID


class StampRequest(BaseModel):
    token: UUID
    amount_uzs: int = Field(default=0, ge=0, le=50_000_000)
    count: int = Field(default=1, ge=1, le=20)


class RedeemRequest(BaseModel):
    token: UUID
    coupon_id: int


class ScannedClientResponse(BaseModel):
    client_id: int
    telegram_id: int
    stamps_count: int
    stamps_target: int = 6
    current_cycle_spent_uzs: int = 0
    free_coffees: int
    coupons: list[CouponItem] = []


class ActionResultResponse(BaseModel):
    status: str = "ok"
    action: Literal["stamp", "redeem"]
    client_id: int
    stamps_count: int
    stamps_added: int = 1
    current_cycle_spent_uzs: int = 0
    free_coffees: int
    earned_free_coffee: bool = False
    earned_tier: RewardTierItem | None = None


class BroadcastClickRequest(BaseModel):
    broadcast_id: int


class AdminStatsResponse(BaseModel):
    today_clients: int
    today_stamps: int
    today_redeems: int
    today_adjust_plus: int = 0
    today_adjust_minus: int = 0


class DailyReportRow(BaseModel):
    date: str
    unique_clients: int
    stamps: int
    redeems: int
    adjust_plus: int = 0
    adjust_minus: int = 0


class AdminReportResponse(BaseModel):
    period: Literal["day", "month", "quarter", "year", "all"]
    label: str
    unique_clients: int
    new_users: int
    stamps: int
    redeems: int
    adjust_plus: int = 0
    adjust_minus: int = 0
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
    current_cycle_spent_uzs: int = 0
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
    role: Literal["barista", "manager", "director", "admin"]
    barista_name: str | None
    is_protected: bool = False


class InviteCreateRequest(BaseModel):
    barista_name: str = Field(..., min_length=1, max_length=64)
    role: Literal["barista", "manager", "director", "admin"] = "barista"


class InviteCreateResponse(BaseModel):
    token: str
    role: Literal["barista", "manager", "director", "admin"]
    barista_name: str
    invite_url: str
    expires_at: datetime


class RenameStaffRequest(BaseModel):
    barista_name: str = Field(..., min_length=1, max_length=64)


class ShiftTransactionItem(BaseModel):
    id: int
    action: Literal["stamp", "redeem", "adjust_plus", "adjust_minus"]
    client_id: int
    client_label: str
    barista_id: int
    barista_name: str
    amount_uzs: int = 0
    created_at: datetime


class ShiftStatusUpdateRequest(BaseModel):
    is_open: bool


class ShiftSummaryResponse(BaseModel):
    is_shift_open: bool = True
    shift_updated_by_name: str | None = None
    shift_updated_at: datetime | None = None
    today_stamps: int
    today_redeems: int
    today_adjust_plus: int = 0
    today_adjust_minus: int = 0
    transactions: list[ShiftTransactionItem]


class AdjustStampsRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=64)
    delta: Literal[-1, 1]
    count: int = Field(default=1, ge=1, le=20)
    amount_uzs: int = Field(default=0, ge=0, le=50_000_000)


class AdjustStampsResponse(BaseModel):
    client_id: int
    client_label: str
    stamps_count: int
    free_coffees: int
    stamps_delta: int = 1


class ShiftClientDetailResponse(BaseModel):
    id: int
    telegram_id: int
    first_name: str | None = None
    last_name: str | None = None
    username: str | None = None
    role: str
    barista_name: str | None = None
    stamps_count: int
    stamps_target: int = 6
    current_cycle_spent_uzs: int = 0
    free_coffees: int
    coupons: list[CouponItem] = []
    total_stamps: int = 0
    last_visit_at: datetime | None = None
    created_at: datetime | None = None
    is_blocked: bool = False


class BroadcastAcceptedResponse(BaseModel):
    status: str = "accepted"
    message: str = "Рассылка запущена в фоне"


class BroadcastItem(BaseModel):
    id: int
    author_name: str = "Система"
    source_slot: str | None = None
    text: str
    has_image: bool
    delivered_count: int
    blocked_count: int
    clicks_count: int = 0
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


class AutoBroadcastSlotItem(BaseModel):
    slot_time: str
    text: str
    has_image: bool
    is_enabled: bool
    updated_by_name: str | None = None
    updated_at: datetime | None = None
