from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    nickname: str | None = Field(default=None, max_length=64)
    race: str = "🐱"
    inviter_id: int | None = Field(default=None, ge=1, le=9_223_372_036_854_775_807)


class UpdateProfileRequest(BaseModel):
    nickname: str | None = Field(default=None, min_length=1, max_length=64)
    bio: str | None = Field(default=None, max_length=500)
    profile_type: Literal["public", "private"] | None = None
    nonick_cmds: bool | None = None
    race: str | None = None
    is_ready: bool | None = None
    notifications_enabled: bool | None = None
    photo_file_id: str | None = Field(default=None, max_length=256)
    reset_nickname: bool = False
    clear_bio: bool = False
    clear_photo: bool = False


class MaskRequest(BaseModel):
    item_key: str | None = None


class UseItemRequest(BaseModel):
    item_key: str


class ShowcaseRequest(BaseModel):
    item_keys: list[str] = Field(default_factory=list, max_length=4)


class PlayerResponse(BaseModel):
    telegram_id: int
    nickname: str
    bio: str
    race: str
    mask_item_key: str | None
    display_emoji: str
    profile_type: str
    nonick_cmds: bool
    balance: int
    health: int
    level: int
    xp: int
    current_level_xp: int = 0
    next_level_xp: int | None
    is_dead: bool = False
    is_imprisoned: bool = False
    prison_seconds_left: int = 0
    oscar_purchases: int
    current_place: str
    metro_line: int
    travel_destination: str | None
    travel_transport: str | None
    travel_finishes_at: datetime | None
    delivery_place: str | None
    delivery_deadline_at: datetime | None
    prison_until: datetime | None
    clan_id: int | None
    rank: int
    is_ready: bool = True
    notifications_enabled: bool = True
    photo_file_id: str | None = None
    inviter_id: int | None = None
    created_at: datetime | None = None
    last_seen_at: datetime | None = None
    total_jackpots: int = 0
    gears_today: int = 0
    tower_floor: int = 1
    tower_best_floor: int = 0
    tower_hp: int = 100
    tower_run_wins: int = 0
    duel_wins: int = 0
    duel_losses: int = 0
    story_ending_key: str | None = None
    story_title: str | None = None
    story_perk_label: str | None = None
    showcase_items: list[str] = Field(default_factory=list)
    title_key: str | None = None
    frame_key: str | None = None
    mood_status: str | None = None
    pass_1945_active: bool = False
    pass_1945_until: datetime | None = None
    login_streak: int = 0
    active_buff_key: str | None = None
    active_buff_label: str | None = None
    active_buff_until: datetime | None = None
    gear_tool_key: str | None = None
    gear_charm_key: str | None = None
    is_admin: bool = False


class AuthMeResponse(BaseModel):
    registered: bool
    telegram_id: int
    telegram_name: str
    player: PlayerResponse | None = None
    bot_username: str | None = None
    is_admin: bool = False


class InventoryEntryResponse(BaseModel):
    item_key: str
    quantity: int
    ru_name: str
    emoji: str
    type: str | None
    type_param: int | None = None
    cost: int
    description: str | None
    limited_stock_left: int | None = None


class AchievementEntryResponse(BaseModel):
    key: str
    ru_name: str
    description: str
    category: str
    money_reward: int
    xp_reward: int
    special_reward: str | None
    completion_progress: int
    progress: int
    unlocked: bool
    unlocked_at: datetime | None


class LeaderboardEntryResponse(BaseModel):
    telegram_id: int
    nickname: str
    race: str
    photo_file_id: str | None = None
    display_emoji: str
    balance: int
    level: int


class StartTravelRequest(BaseModel):
    mode: str
    destination: str


class SwitchLineRequest(BaseModel):
    line_index: int


class BuyTicketRequest(BaseModel):
    item_key: str
    quantity: int = Field(default=1, ge=1, le=50)


class TravelActionResponse(BaseModel):
    player: PlayerResponse
    crashed: bool = False
    events: list[str] = Field(default_factory=list)


class ShopBuyRequest(BaseModel):
    shop_key: str
    item_key: str
    quantity: int = Field(default=1, ge=1, le=50)


class OscarBuyRequest(BaseModel):
    item_key: str


class SellStateRequest(BaseModel):
    item_key: str
    quantity: int = Field(default=1, ge=1, le=500)


class MarketListRequest(BaseModel):
    item_key: str
    quantity: int = Field(default=1, ge=1, le=100)
    price: int = Field(ge=1, le=10_000_000)


class CryptoTradeRequest(BaseModel):
    crypto_key: str
    side: Literal["buy", "sell"]
    quantity: int = Field(default=1, ge=1, le=1000)


class BankDonateRequest(BaseModel):
    amount: int = Field(ge=1, le=1_000_000)


class ActionResultResponse(BaseModel):
    player: PlayerResponse
    events: list[str] = Field(default_factory=list)
    treasury: int | None = None
