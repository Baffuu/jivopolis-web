from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    """Player account and current character state."""

    __tablename__ = "users"

    telegram_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    nickname: Mapped[str] = mapped_column(String(64))
    bio: Mapped[str] = mapped_column(String(500), default="пусто")
    race: Mapped[str] = mapped_column(String(16), default="🤔")
    mask_item_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    photo_file_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    profile_type: Mapped[str] = mapped_column(String(16), default="public")
    nonick_cmds: Mapped[bool] = mapped_column(Boolean, default=False)

    # Economy & progression
    balance: Mapped[int] = mapped_column(Integer, default=0)
    health: Mapped[int] = mapped_column(Integer, default=100)
    level: Mapped[int] = mapped_column(Integer, default=0)
    xp: Mapped[int] = mapped_column(Integer, default=0)
    oscar_purchases: Mapped[int] = mapped_column(Integer, default=0)

    # Location & active travel (replaces blocking sleep + is_in_ride)
    current_place: Mapped[str] = mapped_column(String(64), default="Вокзальная")
    metro_line: Mapped[int] = mapped_column(Integer, default=2)
    travel_destination: Mapped[str | None] = mapped_column(String(64), nullable=True)
    travel_transport: Mapped[str | None] = mapped_column(String(32), nullable=True)
    travel_finishes_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Pizza delivery job
    delivery_place: Mapped[str | None] = mapped_column(String(64), nullable=True)
    delivery_deadline_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Moderation & social
    rank: Mapped[int] = mapped_column(Integer, default=0)
    is_banned: Mapped[bool] = mapped_column(Boolean, default=False)
    is_ready: Mapped[bool] = mapped_column(Boolean, default=True)
    notifications_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    travel_notified: Mapped[bool] = mapped_column(Boolean, default=True)
    last_fight_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    prison_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    inviter_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="SET NULL"), nullable=True
    )
    clan_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("clans.telegram_chat_id", ondelete="SET NULL"),
        nullable=True,
    )

    # Counters
    gears_today: Mapped[int] = mapped_column(Integer, default=0)
    total_jackpots: Mapped[int] = mapped_column(Integer, default=0)
    tower_floor: Mapped[int] = mapped_column(Integer, default=1)
    tower_best_floor: Mapped[int] = mapped_column(Integer, default=0)
    tower_hp: Mapped[int] = mapped_column(Integer, default=100)
    tower_run_wins: Mapped[int] = mapped_column(Integer, default=0)
    tower_claimed_milestones: Mapped[list[int]] = mapped_column(JSON, default=list)
    story_ending_key: Mapped[str | None] = mapped_column(String(32), nullable=True)
    showcase_items_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    title_key: Mapped[str | None] = mapped_column(String(32), nullable=True)
    frame_key: Mapped[str | None] = mapped_column(String(32), nullable=True)
    mood_status: Mapped[str | None] = mapped_column(String(80), nullable=True)
    pass_1945_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    login_streak: Mapped[int] = mapped_column(Integer, default=0)
    last_checkin_day: Mapped[str | None] = mapped_column(String(16), nullable=True)
    active_buff_key: Mapped[str | None] = mapped_column(String(32), nullable=True)
    active_buff_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    gear_tool_key: Mapped[str | None] = mapped_column(String(32), nullable=True)
    gear_charm_key: Mapped[str | None] = mapped_column(String(32), nullable=True)
    duel_wins: Mapped[int] = mapped_column(Integer, default=0)
    duel_losses: Mapped[int] = mapped_column(Integer, default=0)

    # Timestamps
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )

    # Relationships
    inventory: Mapped[list["InventoryItem"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    achievements: Mapped[list["UserAchievement"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    cooldowns: Mapped[list["UserCooldown"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class InventoryItem(Base):
    """Normalized inventory: items, resources, and crypto balances."""

    __tablename__ = "inventory_items"
    __table_args__ = (
        UniqueConstraint("user_id", "item_key", name="uq_inventory_user_item"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    item_key: Mapped[str] = mapped_column(String(64), index=True)
    quantity: Mapped[int] = mapped_column(Integer, default=0)

    user: Mapped["User"] = relationship(back_populates="inventory")


class UserAchievement(Base):
    """Per-user achievement progress and unlock state."""

    __tablename__ = "user_achievements"
    __table_args__ = (
        UniqueConstraint("user_id", "achievement_key", name="uq_user_achievement"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    achievement_key: Mapped[str] = mapped_column(String(64))
    progress: Mapped[int] = mapped_column(Integer, default=0)
    unlocked: Mapped[bool] = mapped_column(Boolean, default=False)
    unlocked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    user: Mapped["User"] = relationship(back_populates="achievements")


class UserCooldown(Base):
    """Per-user action cooldowns (mining, fishing, milking, box, etc.)."""

    __tablename__ = "user_cooldowns"
    __table_args__ = (
        UniqueConstraint("user_id", "action_key", name="uq_user_cooldown"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    action_key: Mapped[str] = mapped_column(String(64))
    ready_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    user: Mapped["User"] = relationship(back_populates="cooldowns")


class Clan(Base):
    """Telegram group clan."""

    __tablename__ = "clans"

    telegram_chat_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    clan_type: Mapped[str] = mapped_column(String(16), default="public")
    balance: Mapped[int] = mapped_column(Integer, default=0)
    owner_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    hq_place: Mapped[str | None] = mapped_column(String(64), nullable=True)
    address: Mapped[int | None] = mapped_column(Integer, nullable=True)
    invite_link: Mapped[str | None] = mapped_column(String(256), nullable=True)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    photo_file_id: Mapped[str | None] = mapped_column(String(256), nullable=True)

    lootboxes: Mapped[int] = mapped_column(Integer, default=0)
    cows: Mapped[int] = mapped_column(Integer, default=0)

    addon_location: Mapped[bool] = mapped_column(Boolean, default=False)
    addon_gameclub: Mapped[bool] = mapped_column(Boolean, default=False)
    game_timeout: Mapped[int] = mapped_column(Integer, default=10)
    filters_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    last_box_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_lootbox_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_withdrawal_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )

    buildings: Mapped[list["ClanBuildingState"]] = relationship(
        back_populates="clan", cascade="all, delete-orphan"
    )


class ClanBuildingState(Base):
    """Buildings constructed in a clan."""

    __tablename__ = "clan_buildings"
    __table_args__ = (
        UniqueConstraint("clan_id", "building_key", name="uq_clan_building"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    clan_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("clans.telegram_chat_id", ondelete="CASCADE"),
        index=True,
    )
    building_key: Mapped[str] = mapped_column(String(64))
    level: Mapped[int] = mapped_column(Integer, default=1)

    clan: Mapped["Clan"] = relationship(back_populates="buildings")


class MarketListing(Base):
    """Player-to-player marketplace listings."""

    __tablename__ = "market_listings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    seller_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    item_key: Mapped[str] = mapped_column(String(64), index=True)
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    price: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )


class CryptoRate(Base):
    """Current and historical cryptocurrency exchange rates."""

    __tablename__ = "crypto_rates"

    crypto_key: Mapped[str] = mapped_column(String(32), primary_key=True)
    current_value: Mapped[int] = mapped_column(Integer, default=5)
    prev_value: Mapped[int | None] = mapped_column(Integer, nullable=True)
    history_json: Mapped[list[int]] = mapped_column(JSON, default=list)
    bought_volume: Mapped[int] = mapped_column(Integer, default=0)
    sold_volume: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class WorldState(Base):
    """Singleton global world state (treasury, weather, 24/7 limited stock)."""

    __tablename__ = "world_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    treasury: Mapped[int] = mapped_column(Integer, default=0)
    weather_code: Mapped[str] = mapped_column(String(16), default="0000000")
    limited_stock_json: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    active_event_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    active_event_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    arena_season: Mapped[int] = mapped_column(Integer, default=1)
    last_market_refill_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_crypto_update_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_market_cleanup_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_weather_update_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class ConsumedQuizNonce(Base):
    """Persisted consumed quiz nonces to prevent replay across restarts."""

    __tablename__ = "consumed_quiz_nonces"

    nonce: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )


class UserHome(Base):
    """Player apartment/house in a district of Jivopolis."""

    __tablename__ = "user_homes"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), primary_key=True
    )
    district: Mapped[str] = mapped_column(String(64), index=True)
    address: Mapped[int] = mapped_column(Integer, default=1)
    level: Mapped[int] = mapped_column(Integer, default=1)
    decor_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    last_rest_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )


class LifeEvent(Base):
    """Personal life log and shared city chronicle news (user_id=None for global)."""

    __tablename__ = "life_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), nullable=True, index=True
    )
    category: Mapped[str] = mapped_column(String(32), default="life", index=True)
    text: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True
    )


class DailyQuestState(Base):
    """Per-user daily life objectives (reset each UTC date)."""

    __tablename__ = "daily_quest_states"
    __table_args__ = (
        UniqueConstraint("user_id", "day_key", "quest_key", name="uq_user_daily_quest"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    day_key: Mapped[str] = mapped_column(String(16), index=True)
    quest_key: Mapped[str] = mapped_column(String(64))
    progress: Mapped[int] = mapped_column(Integer, default=0)
    target: Mapped[int] = mapped_column(Integer, default=1)
    claimed: Mapped[bool] = mapped_column(Boolean, default=False)


class BetaAllowlist(Base):
    """Dynamic closed-beta allowlist managed via bot admin commands."""

    __tablename__ = "beta_allowlist"

    telegram_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    added_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    note: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )


class UserStoryState(Base):
    """Per-player main campaign progress ('Дело о Нулевой Ветке')."""

    __tablename__ = "user_story_states"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), primary_key=True
    )
    current_step_key: Mapped[str] = mapped_column(String(64), default="act1_start")
    tokens_found: Mapped[int] = mapped_column(Integer, default=0)
    choices_json: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    completed_steps_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    ending_key: Mapped[str | None] = mapped_column(String(32), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class BotCheque(Base):
    """Inline cash cheques created via @bot $<amount>."""

    __tablename__ = "bot_cheques"

    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    creator_id: Mapped[int] = mapped_column(BigInteger, index=True)
    amount: Mapped[int] = mapped_column(Integer)
    claimed_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )


class BotInlineSlot(Base):
    """Inline P2P item offers created via @bot %<price> [-b]."""

    __tablename__ = "bot_inline_slots"

    id: Mapped[str] = mapped_column(String(24), primary_key=True)
    seller_id: Mapped[int] = mapped_column(BigInteger, index=True)
    item_key: Mapped[str] = mapped_column(String(64))
    price: Mapped[int] = mapped_column(Integer, default=0)
    buyer_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    market_listing_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )


class ArenaTowerRun(Base):
    """Active floor fight inside the infinite Arena Tower."""

    __tablename__ = "arena_tower_runs"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), primary_key=True
    )
    floor: Mapped[int] = mapped_column(Integer, default=1)
    enemy_name: Mapped[str] = mapped_column(String(128))
    enemy_emoji: Mapped[str] = mapped_column(String(16))
    enemy_race: Mapped[str] = mapped_column(String(16), default="🐱")
    enemy_title: Mapped[str] = mapped_column(String(128), default="Боец этажа")
    enemy_style: Mapped[str] = mapped_column(String(24), default="aggressive")
    enemy_is_boss: Mapped[bool] = mapped_column(Boolean, default=False)
    enemy_hp: Mapped[int] = mapped_column(Integer, default=80)
    enemy_max_hp: Mapped[int] = mapped_column(Integer, default=80)
    enemy_atk: Mapped[int] = mapped_column(Integer, default=14)
    enemy_energy: Mapped[int] = mapped_column(Integer, default=1)
    player_hp: Mapped[int] = mapped_column(Integer, default=100)
    player_max_hp: Mapped[int] = mapped_column(Integer, default=100)
    player_energy: Mapped[int] = mapped_column(Integer, default=1)
    round_num: Mapped[int] = mapped_column(Integer, default=1)
    log_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class StreetDuel(Base):
    """Turn-based PvP duel between two players on the same street/stop."""

    __tablename__ = "street_duels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    challenger_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    opponent_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    place: Mapped[str] = mapped_column(String(64))
    stake: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(24), default="pending", index=True)
    round_num: Mapped[int] = mapped_column(Integer, default=1)
    c_hp: Mapped[int] = mapped_column(Integer, default=100)
    c_max_hp: Mapped[int] = mapped_column(Integer, default=100)
    c_energy: Mapped[int] = mapped_column(Integer, default=2)
    c_move: Mapped[str | None] = mapped_column(String(24), nullable=True)
    o_hp: Mapped[int] = mapped_column(Integer, default=100)
    o_max_hp: Mapped[int] = mapped_column(Integer, default=100)
    o_energy: Mapped[int] = mapped_column(Integer, default=2)
    o_move: Mapped[str | None] = mapped_column(String(24), nullable=True)
    winner_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    log_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    turn_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )


class ArenaSeasonHistory(Base):
    """Archived podium winners for each completed Arena Tower season."""

    __tablename__ = "arena_season_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    season: Mapped[int] = mapped_column(Integer, unique=True, index=True)
    winners_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    finished_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )


class ClanWeeklyProgress(Base):
    """Cooperative weekly clan goals and District Battle leaderboard points."""

    __tablename__ = "clan_weekly_progress"
    __table_args__ = (
        UniqueConstraint("clan_id", "week_key", name="uq_clan_week"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    clan_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("clans.telegram_chat_id", ondelete="CASCADE"),
        index=True,
    )
    week_key: Mapped[str] = mapped_column(String(16), index=True)
    points: Mapped[int] = mapped_column(Integer, default=0)
    patrols: Mapped[int] = mapped_column(Integer, default=0)
    tower_wins: Mapped[int] = mapped_column(Integer, default=0)
    city_work: Mapped[int] = mapped_column(Integer, default=0)
    treasury_donate: Mapped[int] = mapped_column(Integer, default=0)
    claimed_by_json: Mapped[dict[str, list[int]]] = mapped_column(JSON, default=dict)


class WeeklyPassProgress(Base):
    """Per-player weekly challenge pass XP, counters, and claimed reward tiers."""

    __tablename__ = "weekly_pass_progress"
    __table_args__ = (
        UniqueConstraint("user_id", "week_key", name="uq_user_week_pass"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.telegram_id", ondelete="CASCADE"),
        index=True,
    )
    week_key: Mapped[str] = mapped_column(String(16), index=True)
    xp: Mapped[int] = mapped_column(Integer, default=0)
    claimed_tiers_json: Mapped[list[int]] = mapped_column(JSON, default=list)
    counters_json: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)


class MinigameSession(Base):
    """Server-authoritative active session for encounters, Raccoon Dice, and Mine Grid."""

    __tablename__ = "minigame_sessions"
    __table_args__ = (
        UniqueConstraint("user_id", "kind", name="uq_user_minigame_kind"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(32), index=True)
    state_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class UserBusiness(Base):
    """Small passive-income street kiosk owned by a player at a chosen district."""

    __tablename__ = "user_businesses"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), primary_key=True
    )
    business_type: Mapped[str] = mapped_column(String(32))
    place: Mapped[str] = mapped_column(String(64), index=True)
    level: Mapped[int] = mapped_column(Integer, default=1)
    total_earned: Mapped[int] = mapped_column(Integer, default=0)
    last_collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )


class ClanBattleHistory(Base):
    """Archived winners for each completed weekly Clan District Battle."""

    __tablename__ = "clan_battle_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    week_key: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    winners_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    finished_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )


class ChatMessage(Base):
    """Lightweight real-time city and district live chat message."""

    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    channel: Mapped[str] = mapped_column(String(64), default="global", index=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    nickname: Mapped[str] = mapped_column(String(64))
    race: Mapped[str] = mapped_column(String(16))
    title_label: Mapped[str | None] = mapped_column(String(48), nullable=True)
    text: Mapped[str] = mapped_column(String(240))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True
    )


class Friendship(Base):
    """Symmetric friendship pair (user_a_id < user_b_id)."""

    __tablename__ = "friendships"
    __table_args__ = (
        UniqueConstraint("user_a_id", "user_b_id", name="uq_friendship_pair"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_a_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    user_b_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )


class DirectTrade(Base):
    """Safe direct 1-on-1 item/cash swap between two players."""

    __tablename__ = "direct_trades"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sender_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    receiver_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    offer_item_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    offer_item_qty: Mapped[int] = mapped_column(Integer, default=0)
    offer_cash: Mapped[int] = mapped_column(Integer, default=0)
    request_item_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    request_item_qty: Mapped[int] = mapped_column(Integer, default=0)
    request_cash: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )


class UserPet(Base):
    """Companion pet living next to the player avatar with passive bonuses."""

    __tablename__ = "user_pets"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), primary_key=True
    )
    pet_key: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(48))
    hunger: Mapped[int] = mapped_column(Integer, default=80)
    happiness: Mapped[int] = mapped_column(Integer, default=80)
    last_fed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )


class UserGarage(Base):
    """Personal vehicle garage & taxi gig progression."""

    __tablename__ = "user_garages"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), primary_key=True
    )
    active_car: Mapped[str] = mapped_column(String(32), default="scooter")
    level: Mapped[int] = mapped_column(Integer, default=1)
    rides_done: Mapped[int] = mapped_column(Integer, default=0)
    last_ride_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class UserFishJournal(Base):
    """Player encyclopedia of landed sea catches & claimed collection rewards."""

    __tablename__ = "user_fish_journals"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), primary_key=True
    )
    catches_json: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    claimed_milestones_json: Mapped[list[int]] = mapped_column(JSON, default=list)


class CityRumorPost(Base):
    """Player-posted short street rumor/meme in the 'ЖивоПост' feed."""

    __tablename__ = "city_rumor_posts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    author_name: Mapped[str] = mapped_column(String(64))
    author_race: Mapped[str] = mapped_column(String(16))
    is_anonymous: Mapped[bool] = mapped_column(Boolean, default=False)
    text: Mapped[str] = mapped_column(String(220))
    likes_json: Mapped[list[int]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True
    )


class CityPollVote(Base):
    """One vote per player per day on the rotating Jivopolis city poll."""

    __tablename__ = "city_poll_votes"
    __table_args__ = (
        UniqueConstraint("day_key", "user_id", name="uq_poll_day_user"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    day_key: Mapped[str] = mapped_column(String(16), index=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    option_idx: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )


class CityRaidBoss(Base):
    """Daily cooperative server-wide raid boss."""

    __tablename__ = "city_raid_bosses"

    day_key: Mapped[str] = mapped_column(String(16), primary_key=True)
    boss_key: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(80))
    emoji: Mapped[str] = mapped_column(String(16))
    place: Mapped[str] = mapped_column(String(64))
    hp: Mapped[int] = mapped_column(Integer, default=1200)
    max_hp: Mapped[int] = mapped_column(Integer, default=1200)
    defeated: Mapped[bool] = mapped_column(Boolean, default=False)
    rewards_paid: Mapped[bool] = mapped_column(Boolean, default=False)
    damage_json: Mapped[dict[str, dict[str, Any]]] = mapped_column(JSON, default=dict)
    log_json: Mapped[list[str]] = mapped_column(JSON, default=list)


class UserCareer(Base):
    """Player chosen profession with levels 1..5 and shift progression."""

    __tablename__ = "user_careers"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), primary_key=True
    )
    career_key: Mapped[str] = mapped_column(String(32))
    xp: Mapped[int] = mapped_column(Integer, default=0)
    level: Mapped[int] = mapped_column(Integer, default=1)
    shifts_done: Mapped[int] = mapped_column(Integer, default=0)
    last_shift_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class UserGarden(Base):
    """Three home garden beds for growing crops and brewing buff meals."""

    __tablename__ = "user_gardens"

    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), primary_key=True
    )
    beds_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    crops_json: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)


class LotteryTicket(Base):
    """Shared daily City Lottery 19:45 ticket pool."""

    __tablename__ = "lottery_tickets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    day_key: Mapped[str] = mapped_column(String(16), index=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    nickname: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )


class LotteryHistory(Base):
    """Completed Lottery 19:45 daily draws."""

    __tablename__ = "lottery_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    day_key: Mapped[str] = mapped_column(String(16), unique=True, index=True)
    winner_id: Mapped[int] = mapped_column(BigInteger, index=True)
    winner_name: Mapped[str] = mapped_column(String(64))
    pot: Mapped[int] = mapped_column(Integer, default=0)
    tickets_count: Mapped[int] = mapped_column(Integer, default=0)
    drawn_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now
    )


class PlayerBounty(Base):
    """Player-created P2P bounty order with escrowed cash reward."""

    __tablename__ = "player_bounties"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    creator_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    creator_name: Mapped[str] = mapped_column(String(64))
    item_key: Mapped[str] = mapped_column(String(64))
    qty: Mapped[int] = mapped_column(Integer, default=1)
    reward_cash: Mapped[int] = mapped_column(Integer, default=50)
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)
    fulfilled_by_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    fulfilled_by_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True
    )


class ExpressRaceScore(Base):
    """Weekly 'Гонка Ночного Экспресса' tournament points per player."""

    __tablename__ = "express_race_scores"
    __table_args__ = (
        UniqueConstraint("week_key", "user_id", name="uq_express_week_user"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    week_key: Mapped[str] = mapped_column(String(16), index=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    nickname: Mapped[str] = mapped_column(String(64))
    race: Mapped[str] = mapped_column(String(16), default="🐱")
    points: Mapped[int] = mapped_column(Integer, default=0)
    caches_found: Mapped[int] = mapped_column(Integer, default=0)
    raid_hits: Mapped[int] = mapped_column(Integer, default=0)
    terminals_won: Mapped[int] = mapped_column(Integer, default=0)
    bounties_done: Mapped[int] = mapped_column(Integer, default=0)
