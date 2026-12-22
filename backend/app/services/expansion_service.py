"""Expansion services: Live Chat, Friends, Direct Trade, Titles, Pets, Garage, Conveyor, Fish Journal & Arc 2."""

from datetime import datetime, timedelta, timezone
import random
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import and_, desc, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from ..db.models import (
    ChatMessage,
    DirectTrade,
    Friendship,
    LifeEvent,
    MinigameSession,
    User,
    UserCooldown,
    UserFishJournal,
    UserGarage,
    UserPet,
    UserStoryState,
)
from ..game_data import ITEMS
from ..game_data.arc2 import ARC2_CHAPTERS, ARC2_ORDER
from ..game_data.story import STORY_NPCS
from .club_service import has_pass_1945
from .life_service import advance_daily_quest, record_life_event
from .pass_service import advance_weekly_pass
from .realtime_service import broker
from .user_service import add_inventory_item, award_xp, get_inventory_map

# ---------------------------------------------------------------------------
# Catalogs
# ---------------------------------------------------------------------------

PET_CATALOG: dict[str, dict[str, Any]] = {
    "kitten": {"key": "kitten", "name": "Дворовый Котёнок", "emoji": "🐱", "cost": 280, "perk": "+$8 бонус к подработкам и ларьку"},
    "corgi": {"key": "corgi", "name": "Корги-Сыщик", "emoji": "🐶", "cost": 350, "perk": "+2 XP за кормёжку и прогулки"},
    "raven": {"key": "raven", "name": "Ворон-Связной", "emoji": "🐦‍⬛", "cost": 420, "perk": "Шанс найти жетон при кормёжке"},
    "froglet": {"key": "froglet", "name": "Лягушонок-Рыбак", "emoji": "🐸", "cost": 320, "perk": "+5 HP при отдыхе и заботе"},
}

GARAGE_CARS: dict[str, dict[str, Any]] = {
    "scooter": {"key": "scooter", "name": "Городской самокат", "emoji": "🛴", "min_level": 1, "base_pay": 18},
    "taxi_pro": {"key": "taxi_pro", "name": "Ночной кэб Котая", "emoji": "🚕", "min_level": 4, "base_pay": 32},
    "red_car": {"key": "red_car", "name": "Красный седан", "emoji": "🚗", "item_req": "red_car", "base_pay": 55},
    "blue_car": {"key": "blue_car", "name": "Синий универсал", "emoji": "🚙", "item_req": "blue_car", "base_pay": 70},
    "racing_car": {"key": "racing_car", "name": "Гоночный болид", "emoji": "🏎️", "item_req": "racing_car", "base_pay": 95},
}

FISH_SPECIES = ["seashell", "blue_fish", "tropical_fish", "blowfish", "shrimp"]
FISH_MILESTONES: list[dict[str, Any]] = [
    {"count": 2, "title": "Любитель пирса", "money": 150, "xp": 6, "items": {"fishing_rod": 2}},
    {"count": 4, "title": "Мастер тони", "money": 320, "xp": 12, "items": {"lootbox": 1}},
    {"count": 5, "title": "Король Морского", "money": 650, "xp": 20, "items": {"gold_medal": 1, "walrus": 1}},
]

TITLE_DEFS: dict[str, dict[str, Any]] = {
    "novice": {"key": "novice", "label": "Житель Вокзальной", "desc": "Выдан всем при въезде"},
    "tower_5": {"key": "tower_5", "label": "Боец Башни", "desc": "Пройти 5 этажей Башни арены"},
    "duelist": {"key": "duelist", "label": "Мастер Дуэлей", "desc": "Одержать 3 победы в уличных дуэлях"},
    "fish_master": {"key": "fish_master", "label": "Король Морского", "desc": "Поймать все 5 видов улова"},
    "story_hero": {"key": "story_hero", "label": "Герой 19:45", "desc": "Пройти «Дело о Нулевой ветке»"},
    "port_captain": {"key": "port_captain", "label": "Капитан Причала", "desc": "Пройти арку №2 «Тайна Старого Порта»"},
    "radio_keeper": {"key": "radio_keeper", "label": "Хранитель Эфира", "desc": "Пройти арку №3 «Последний Рейс 71.0 FM»"},
}

FRAME_DEFS: dict[str, dict[str, Any]] = {
    "default": {"key": "default", "label": "Тушь", "css": "border-[#07060b]"},
    "gold": {"key": "gold", "label": "Золотой комикс", "css": "border-[#ffbe3b] shadow-[0_0_12px_rgba(255,190,59,0.5)]"},
    "mint": {"key": "mint", "label": "Мятный неон", "css": "border-[#36c98e] shadow-[0_0_12px_rgba(54,201,142,0.5)]"},
    "crimson": {"key": "crimson", "label": "Алый ринг", "css": "border-[#ef4459] shadow-[0_0_12px_rgba(239,68,89,0.55)]"},
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# 1. Titles & Frames
# ---------------------------------------------------------------------------


async def get_titles_overview(db: AsyncSession, player: User) -> dict[str, Any]:
    fj = await db.get(UserFishJournal, player.telegram_id)
    unique_fish = len((fj.catches_json or {}) if fj else {})
    st = await db.get(UserStoryState, player.telegram_id)
    arc2_done = bool(st and (st.choices_json or {}).get("arc2_done"))

    unlocked_titles = ["novice"]
    if player.tower_best_floor >= 5:
        unlocked_titles.append("tower_5")
    if player.duel_wins >= 3:
        unlocked_titles.append("duelist")
    if unique_fish >= 5:
        unlocked_titles.append("fish_master")
    if player.story_ending_key:
        unlocked_titles.append("story_hero")
    if arc2_done:
        unlocked_titles.append("port_captain")

    unlocked_frames = ["default"]
    if player.level >= 3:
        unlocked_frames.append("mint")
    if player.story_ending_key or arc2_done:
        unlocked_frames.append("gold")
    if player.duel_wins >= 2 or player.tower_best_floor >= 5:
        unlocked_frames.append("crimson")

    return {
        "active_title": player.title_key or "novice",
        "active_frame": player.frame_key or "default",
        "mood_status": player.mood_status or "",
        "titles": [{**t, "unlocked": k in unlocked_titles} for k, t in TITLE_DEFS.items()],
        "frames": [{**f, "unlocked": k in unlocked_frames} for k, f in FRAME_DEFS.items()],
    }


async def update_title_frame_mood(
    db: AsyncSession,
    player: User,
    title_key: str | None = None,
    frame_key: str | None = None,
    mood_status: str | None = None,
) -> tuple[User, dict[str, Any], list[str]]:
    ov = await get_titles_overview(db, player)
    if title_key is not None:
        ok = {t["key"] for t in ov["titles"] if t["unlocked"]}
        if title_key not in ok:
            raise HTTPException(status_code=400, detail="Этот титул ещё не открыт")
        player.title_key = title_key
    if frame_key is not None:
        ok_f = {f["key"] for f in ov["frames"] if f["unlocked"]}
        if frame_key not in ok_f:
            raise HTTPException(status_code=400, detail="Эта рамка ещё не открыта")
        player.frame_key = frame_key
    if mood_status is not None:
        player.mood_status = mood_status.strip()[:80] or None
    await db.commit()
    await db.refresh(player)
    return player, await get_titles_overview(db, player), ["✨ Профиль и титул обновлены!"]


# ---------------------------------------------------------------------------
# 2. Live City & District Chat (SSE-backed)
# ---------------------------------------------------------------------------


async def list_chat_messages(
    db: AsyncSession, channel: str = "global", limit: int = 40
) -> list[dict[str, Any]]:
    ch = channel.strip()[:64] or "global"
    rows = (
        await db.execute(
            select(ChatMessage)
            .where(ChatMessage.channel == ch)
            .order_by(desc(ChatMessage.id))
            .limit(limit)
        )
    ).scalars().all()
    rows.reverse()
    user_ids = list({r.user_id for r in rows})
    club_ids: set[int] = set()
    if user_ids:
        us = (await db.execute(select(User).where(User.telegram_id.in_(user_ids)))).scalars().all()
        club_ids = {u.telegram_id for u in us if has_pass_1945(u)}
    return [
        {
            "id": r.id,
            "channel": r.channel,
            "user_id": r.user_id,
            "nickname": r.nickname,
            "race": r.race,
            "title_label": r.title_label,
            "is_club": r.user_id in club_ids,
            "text": r.text,
            "created_at": _ensure_aware(r.created_at).isoformat(),
        }
        for r in rows
    ]


async def send_chat_message(
    db: AsyncSession, player: User, channel: str, text: str
) -> dict[str, Any]:
    clean = " ".join(text.strip().split())[:240]
    if not clean:
        raise HTTPException(status_code=400, detail="Сообщение пустое")
    ch = "global" if channel == "global" else player.current_place[:64]

    last = (
        await db.execute(
            select(ChatMessage)
            .where(ChatMessage.user_id == player.telegram_id)
            .order_by(desc(ChatMessage.id))
            .limit(1)
        )
    ).scalar_one_or_none()
    if last and (_utc_now() - _ensure_aware(last.created_at)).total_seconds() < 2:
        raise HTTPException(status_code=400, detail="Не так быстро — подождите пару секунд")

    title_label = TITLE_DEFS.get(player.title_key or "", {}).get("label") if player.title_key else None
    msg = ChatMessage(
        channel=ch,
        user_id=player.telegram_id,
        nickname=player.nickname,
        race=player.race,
        title_label=title_label,
        text=clean,
    )
    db.add(msg)
    await db.commit()
    await db.refresh(msg)
    payload = {
        "id": msg.id,
        "channel": msg.channel,
        "user_id": msg.user_id,
        "nickname": msg.nickname,
        "race": msg.race,
        "title_label": msg.title_label,
        "is_club": has_pass_1945(player),
        "text": msg.text,
        "created_at": _ensure_aware(msg.created_at).isoformat(),
    }
    broker.publish_global("chat_message", {"message": payload})
    return payload


# ---------------------------------------------------------------------------
# 3. Friends & Safe Direct 1-on-1 Trade
# ---------------------------------------------------------------------------


def _pair(a: int, b: int) -> tuple[int, int]:
    return (a, b) if a < b else (b, a)


async def list_friends(db: AsyncSession, player: User) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(Friendship).where(
                or_(
                    Friendship.user_a_id == player.telegram_id,
                    Friendship.user_b_id == player.telegram_id,
                )
            )
        )
    ).scalars().all()
    ids = [r.user_b_id if r.user_a_id == player.telegram_id else r.user_a_id for r in rows]
    if not ids:
        return []
    users = (await db.execute(select(User).where(User.telegram_id.in_(ids)))).scalars().all()
    return [
        {
            "telegram_id": u.telegram_id,
            "nickname": u.nickname,
            "race": u.race,
            "level": u.level,
            "current_place": u.current_place if u.profile_type == "public" else None,
            "mood_status": u.mood_status or "",
        }
        for u in users
    ]


async def add_friend(
    db: AsyncSession, player: User, target_id: int
) -> tuple[list[dict[str, Any]], list[str]]:
    if target_id == player.telegram_id:
        raise HTTPException(status_code=400, detail="Нельзя добавить себя в друзья")
    target = await db.get(User, target_id)
    if target is None or target.is_banned:
        raise HTTPException(status_code=404, detail="Игрок не найден")
    a, b = _pair(player.telegram_id, target_id)
    existing = (
        await db.execute(
            select(Friendship).where(Friendship.user_a_id == a, Friendship.user_b_id == b)
        )
    ).scalar_one_or_none()
    if existing is None:
        db.add(Friendship(user_a_id=a, user_b_id=b))
        await db.commit()
        broker.publish_user(
            target_id,
            "social_update",
            {"kind": "friend", "toast": f"🤝 {player.nickname} добавил вас в друзья!"},
        )
    return await list_friends(db, player), [f"🤝 {target.nickname} теперь в списке друзей!"]


async def remove_friend(
    db: AsyncSession, player: User, target_id: int
) -> tuple[list[dict[str, Any]], list[str]]:
    a, b = _pair(player.telegram_id, target_id)
    existing = (
        await db.execute(
            select(Friendship).where(Friendship.user_a_id == a, Friendship.user_b_id == b)
        )
    ).scalar_one_or_none()
    if existing:
        await db.delete(existing)
        await db.commit()
    return await list_friends(db, player), ["Удалён из друзей"]


async def list_direct_trades(db: AsyncSession, player: User) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(DirectTrade)
            .where(
                or_(
                    DirectTrade.sender_id == player.telegram_id,
                    DirectTrade.receiver_id == player.telegram_id,
                )
            )
            .order_by(desc(DirectTrade.id))
            .limit(15)
        )
    ).scalars().all()
    out: list[dict[str, Any]] = []
    for t in rows:
        sender = await db.get(User, t.sender_id)
        receiver = await db.get(User, t.receiver_id)
        out.append(
            {
                "id": t.id,
                "sender_id": t.sender_id,
                "sender_name": sender.nickname if sender else str(t.sender_id),
                "receiver_id": t.receiver_id,
                "receiver_name": receiver.nickname if receiver else str(t.receiver_id),
                "offer_item_key": t.offer_item_key,
                "offer_item_name": ITEMS[t.offer_item_key].ru_name if t.offer_item_key in ITEMS else t.offer_item_key,
                "offer_item_qty": t.offer_item_qty,
                "offer_cash": t.offer_cash,
                "request_item_key": t.request_item_key,
                "request_item_name": ITEMS[t.request_item_key].ru_name if t.request_item_key in ITEMS else t.request_item_key,
                "request_item_qty": t.request_item_qty,
                "request_cash": t.request_cash,
                "status": t.status,
            }
        )
    return out


async def create_direct_trade(
    db: AsyncSession,
    sender: User,
    target_id: int,
    offer_item_key: str | None = None,
    offer_item_qty: int = 0,
    offer_cash: int = 0,
    request_item_key: str | None = None,
    request_item_qty: int = 0,
    request_cash: int = 0,
) -> tuple[list[dict[str, Any]], list[str]]:
    if target_id == sender.telegram_id:
        raise HTTPException(status_code=400, detail="Нельзя торговать с собой")
    target = await db.get(User, target_id)
    if target is None or target.is_banned:
        raise HTTPException(status_code=404, detail="Получатель не найден")
    if (offer_cash < 0 or request_cash < 0) or (offer_item_qty < 0 or request_item_qty < 0):
        raise HTTPException(status_code=400, detail="Некорректные значения обмена")
    if offer_cash == 0 and request_cash == 0 and not offer_item_key and not request_item_key:
        raise HTTPException(status_code=400, detail="Укажите хотя бы один предмет или сумму")
    if offer_cash > sender.balance:
        raise HTTPException(status_code=400, detail="Не хватает денег для предложения")
    if offer_item_key:
        if offer_item_key not in ITEMS or offer_item_qty < 1:
            raise HTTPException(status_code=400, detail="Некорректный предмет предложения")
        inv = await get_inventory_map(db, sender.telegram_id)
        if inv.get(offer_item_key, 0) < offer_item_qty:
            raise HTTPException(status_code=400, detail="Не хватает предмета в рюкзаке")
    if request_item_key and (request_item_key not in ITEMS or request_item_qty < 1):
        raise HTTPException(status_code=400, detail="Некорректный запрашиваемый предмет")

    trade = DirectTrade(
        sender_id=sender.telegram_id,
        receiver_id=target_id,
        offer_item_key=offer_item_key or None,
        offer_item_qty=offer_item_qty if offer_item_key else 0,
        offer_cash=offer_cash,
        request_item_key=request_item_key or None,
        request_item_qty=request_item_qty if request_item_key else 0,
        request_cash=request_cash,
        status="pending",
    )
    db.add(trade)
    await db.commit()
    broker.publish_user(
        target_id,
        "social_update",
        {"kind": "trade", "toast": f"🤝 {sender.nickname} предлагает прямой обмен!"},
    )
    return await list_direct_trades(db, sender), [f"🤝 Предложение обмена отправлено {target.nickname}!"]


async def respond_direct_trade(
    db: AsyncSession, player: User, trade_id: int, accept: bool
) -> tuple[User, list[dict[str, Any]], list[str]]:
    trade = await db.get(DirectTrade, trade_id)
    if trade is None or trade.status != "pending":
        raise HTTPException(status_code=404, detail="Обмен не найден или уже закрыт")
    if player.telegram_id not in (trade.sender_id, trade.receiver_id):
        raise HTTPException(status_code=403, detail="Вы не участник этого обмена")

    if player.telegram_id == trade.sender_id:
        trade.status = "cancelled"
        await db.commit()
        return player, await list_direct_trades(db, player), ["Обмен отменён"]

    if not accept:
        trade.status = "declined"
        await db.commit()
        return player, await list_direct_trades(db, player), ["Обмен отклонён"]

    sender = await db.get(User, trade.sender_id)
    if sender is None:
        trade.status = "declined"
        await db.commit()
        raise HTTPException(status_code=404, detail="Отправитель не найден")

    s_inv = await get_inventory_map(db, sender.telegram_id)
    r_inv = await get_inventory_map(db, player.telegram_id)
    if sender.balance < trade.offer_cash:
        raise HTTPException(status_code=400, detail="У отправителя больше нет нужной суммы")
    if player.balance < trade.request_cash:
        raise HTTPException(status_code=400, detail="У вас недостаточно средств для обмена")
    if trade.offer_item_key and s_inv.get(trade.offer_item_key, 0) < trade.offer_item_qty:
        raise HTTPException(status_code=400, detail="У отправителя уже нет этого предмета")
    if trade.request_item_key and r_inv.get(trade.request_item_key, 0) < trade.request_item_qty:
        raise HTTPException(status_code=400, detail="У вас нет запрашиваемого предмета")

    sender.balance -= trade.offer_cash
    player.balance += trade.offer_cash
    player.balance -= trade.request_cash
    sender.balance += trade.request_cash
    if trade.offer_item_key and trade.offer_item_qty > 0:
        await add_inventory_item(db, sender.telegram_id, trade.offer_item_key, -trade.offer_item_qty)
        await add_inventory_item(db, player.telegram_id, trade.offer_item_key, trade.offer_item_qty)
    if trade.request_item_key and trade.request_item_qty > 0:
        await add_inventory_item(db, player.telegram_id, trade.request_item_key, -trade.request_item_qty)
        await add_inventory_item(db, sender.telegram_id, trade.request_item_key, trade.request_item_qty)

    trade.status = "accepted"
    record_life_event(db, sender.telegram_id, "social", f"🤝 Прямой обмен с {player.nickname} завершён!")
    record_life_event(db, player.telegram_id, "social", f"🤝 Прямой обмен с {sender.nickname} завершён!")
    await db.commit()
    await db.refresh(player)
    broker.publish_user(
        sender.telegram_id,
        "social_update",
        {"kind": "trade", "toast": f"✅ {player.nickname} принял ваш обмен!"},
    )
    return player, await list_direct_trades(db, player), ["✅ Безопасный обмен успешно завершён!"]


# ---------------------------------------------------------------------------
# 4. Companion Pets
# ---------------------------------------------------------------------------


async def get_pet_info(db: AsyncSession, player: User) -> dict[str, Any]:
    pet = await db.get(UserPet, player.telegram_id)
    catalog = list(PET_CATALOG.values())
    if pet is None:
        return {"owned": False, "catalog": catalog}
    pdef = PET_CATALOG.get(pet.pet_key, PET_CATALOG["kitten"])
    return {
        "owned": True,
        "pet_key": pet.pet_key,
        "name": pet.name,
        "emoji": pdef["emoji"],
        "perk": pdef["perk"],
        "hunger": pet.hunger,
        "happiness": pet.happiness,
        "catalog": catalog,
    }


async def adopt_pet(
    db: AsyncSession, player: User, pet_key: str, custom_name: str = ""
) -> tuple[User, dict[str, Any], list[str]]:
    if await db.get(UserPet, player.telegram_id) is not None:
        raise HTTPException(status_code=400, detail="У вас уже есть питомец-компаньон!")
    pdef = PET_CATALOG.get(pet_key)
    if pdef is None:
        raise HTTPException(status_code=404, detail="Питомец не найден")
    if player.balance < int(pdef["cost"]):
        raise HTTPException(status_code=400, detail=f"Нужно ${pdef['cost']}")

    player.balance -= int(pdef["cost"])
    name = custom_name.strip()[:40] or pdef["name"]
    db.add(UserPet(user_id=player.telegram_id, pet_key=pet_key, name=name, hunger=85, happiness=90))
    msg = f"{pdef['emoji']} Вы приютили компаньона «{name}» ({pdef['perk']})!"
    record_life_event(db, player.telegram_id, "life", msg)
    await db.commit()
    await db.refresh(player)
    return player, await get_pet_info(db, player), [msg]


async def feed_pet(
    db: AsyncSession, player: User, item_key: str = "apple"
) -> tuple[User, dict[str, Any], list[str]]:
    pet = await db.get(UserPet, player.telegram_id)
    if pet is None:
        raise HTTPException(status_code=404, detail="Сначала приютите питомца")
    if item_key not in ITEMS or ITEMS[item_key].type != "food":
        raise HTTPException(status_code=400, detail="Питомцев кормят едой из рюкзака")
    inv = await get_inventory_map(db, player.telegram_id)
    if inv.get(item_key, 0) < 1:
        raise HTTPException(status_code=400, detail=f"В рюкзаке нет {ITEMS[item_key].ru_name}")

    await add_inventory_item(db, player.telegram_id, item_key, -1)
    pet.hunger = min(100, pet.hunger + 25)
    pet.happiness = min(100, pet.happiness + 15)
    pet.last_fed_at = _utc_now()
    now = _utc_now()
    cd = (
        await db.execute(
            select(UserCooldown).where(
                UserCooldown.user_id == player.telegram_id,
                UserCooldown.action_key == "pet_perk",
            )
        )
    ).scalar_one_or_none()
    perk_ready = cd is None or _ensure_aware(cd.ready_at) <= now
    bonus = ""
    if perk_ready:
        ready = now + timedelta(minutes=30)
        if cd is None:
            db.add(UserCooldown(user_id=player.telegram_id, action_key="pet_perk", ready_at=ready))
        else:
            cd.ready_at = ready
        if pet.pet_key == "corgi":
            await award_xp(db, player, 2)
            bonus = " (+2 XP от Корги!)"
        elif pet.pet_key == "froglet":
            player.health = min(100, player.health + 5)
            bonus = " (+5 HP от Лягушонка!)"
        elif pet.pet_key == "raven" and random.random() < 0.35:
            await add_inventory_item(db, player.telegram_id, "metrotoken", 1)
            bonus = " (+🎫 Ворон принёс жетон!)"
        elif pet.pet_key == "kitten":
            player.balance += 8
            bonus = " (+$8 на удачу!)"
    else:
        bonus = " (бонус питомца перезаряжается)"
    await db.commit()
    await db.refresh(player)
    return player, await get_pet_info(db, player), [f"🍽 «{pet.name}» доволен и сыт!{bonus}"]


# ---------------------------------------------------------------------------
# 5. Personal Garage & Taxi Gig
# ---------------------------------------------------------------------------


async def get_garage_info(db: AsyncSession, player: User) -> dict[str, Any]:
    g = await db.get(UserGarage, player.telegram_id)
    if g is None:
        g = UserGarage(user_id=player.telegram_id, active_car="scooter", level=1, rides_done=0)
        db.add(g)
        await db.commit()
        await db.refresh(g)
    inv = await get_inventory_map(db, player.telegram_id)
    cars = []
    for k, c in GARAGE_CARS.items():
        req_item = c.get("item_req")
        min_lvl = int(c.get("min_level", 0))
        unlocked = (inv.get(req_item, 0) > 0 if req_item else True) and player.level >= min_lvl
        cars.append({**c, "unlocked": unlocked, "active": g.active_car == k})
    cd_left = 0
    if g.last_ride_at:
        ready = _ensure_aware(g.last_ride_at) + timedelta(seconds=90)
        if ready > _utc_now():
            cd_left = int((ready - _utc_now()).total_seconds())
    return {
        "active_car": g.active_car,
        "level": g.level,
        "upgrade_cost": 350 * g.level if g.level < 3 else None,
        "rides_done": g.rides_done,
        "cooldown_seconds": cd_left,
        "cars": cars,
    }


async def upgrade_or_select_garage(
    db: AsyncSession, player: User, action: str, car_key: str | None = None
) -> tuple[User, dict[str, Any], list[str]]:
    info = await get_garage_info(db, player)
    g = await db.get(UserGarage, player.telegram_id)
    assert g is not None
    if action == "select":
        c = next((x for x in info["cars"] if x["key"] == car_key), None)
        if not c or not c["unlocked"]:
            raise HTTPException(status_code=400, detail="Этот транспорт ещё не открыт")
        g.active_car = str(car_key)
        msg = f"🚘 Выбран транспорт для выезда: {c['emoji']} {c['name']}"
    elif action == "upgrade":
        if g.level >= 3:
            raise HTTPException(status_code=400, detail="Гараж уже 3 уровня!")
        cost = 350 * g.level
        if player.balance < cost:
            raise HTTPException(status_code=400, detail=f"Нужно ${cost}")
        player.balance -= cost
        g.level += 1
        msg = f"🔧 Гараж прокачан до {g.level} уровня (+25% к заказам такси)!"
    else:
        raise HTTPException(status_code=400, detail="Неизвестное действие гаража")
    await db.commit()
    await db.refresh(player)
    return player, await get_garage_info(db, player), [msg]


async def run_taxi_gig(
    db: AsyncSession, player: User
) -> tuple[User, dict[str, Any], list[str]]:
    info = await get_garage_info(db, player)
    g = await db.get(UserGarage, player.telegram_id)
    assert g is not None
    if info["cooldown_seconds"] > 0:
        raise HTTPException(
            status_code=400,
            detail=f"Следующий заказ такси через {info['cooldown_seconds']} сек.",
        )
    cdef = GARAGE_CARS.get(g.active_car, GARAGE_CARS["scooter"])
    pay = int(round(cdef["base_pay"] * (1 + (g.level - 1) * 0.25))) + random.randint(0, 18)
    player.balance += pay
    g.rides_done += 1
    g.last_ride_at = _utc_now()
    await award_xp(db, player, 3)
    await advance_daily_quest(db, player.telegram_id, "work_shift", 1)
    msg = f"{cdef['emoji']} Заказ выполнен ({cdef['name']}): +${pay}, +3 XP!"
    record_life_event(db, player.telegram_id, "life", msg)
    await db.commit()
    await db.refresh(player)
    return player, await get_garage_info(db, player), [msg]


# ---------------------------------------------------------------------------
# 6. Factory Conveyor Reaction Minigame
# ---------------------------------------------------------------------------

_PARTS = ["gear", "bolt", "spark", "battery"]


async def start_conveyor(db: AsyncSession, player: User) -> dict[str, Any]:
    now = _utc_now()
    cd = (
        await db.execute(
            select(UserCooldown).where(
                UserCooldown.user_id == player.telegram_id,
                UserCooldown.action_key == "conveyor",
            )
        )
    ).scalar_one_or_none()
    if cd and _ensure_aware(cd.ready_at) > now:
        rem = int((_ensure_aware(cd.ready_at) - now).total_seconds())
        raise HTTPException(status_code=400, detail=f"Следующая смена на конвейере через {rem} сек.")
    ready = now + timedelta(seconds=120)
    if cd is None:
        db.add(UserCooldown(user_id=player.telegram_id, action_key="conveyor", ready_at=ready))
    else:
        cd.ready_at = ready

    seq = [random.choice(_PARTS) for _ in range(6)]
    row = (
        await db.execute(
            select(MinigameSession).where(
                MinigameSession.user_id == player.telegram_id,
                MinigameSession.kind == "conveyor",
            )
        )
    ).scalar_one_or_none()
    state = {"sequence": seq, "started_at": _utc_now().isoformat()}
    if row is None:
        db.add(MinigameSession(user_id=player.telegram_id, kind="conveyor", state_json=state))
    else:
        row.state_json = state
        flag_modified(row, "state_json")
    await db.commit()
    return {"sequence": seq, "parts": _PARTS, "time_limit_sec": 18}


async def finish_conveyor(
    db: AsyncSession, player: User, answers: list[str]
) -> tuple[User, dict[str, Any], list[str]]:
    row = (
        await db.execute(
            select(MinigameSession).where(
                MinigameSession.user_id == player.telegram_id,
                MinigameSession.kind == "conveyor",
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Запустите смену на конвейере")
    seq: list[str] = list(row.state_json.get("sequence", []))
    correct = sum(1 for a, b in zip(seq, answers) if a == b)
    payout = correct * 7 + (12 if correct == len(seq) else 0)
    xp_gain = 2 + (1 if correct >= 5 else 0)
    player.balance += payout
    await award_xp(db, player, xp_gain)
    await advance_daily_quest(db, player.telegram_id, "work_shift", 1)
    await db.delete(row)
    msg = f"⚙️ Конвейер завершён: {correct}/{len(seq)} точно! +${payout}, +{xp_gain} XP"
    await db.commit()
    await db.refresh(player)
    return player, {"correct": correct, "total": len(seq), "payout": payout}, [msg]


# ---------------------------------------------------------------------------
# 7. Fish Encyclopedia
# ---------------------------------------------------------------------------


async def record_fish_catch(db: AsyncSession, user_id: int, item_key: str) -> None:
    if item_key not in FISH_SPECIES:
        return
    fj = await db.get(UserFishJournal, user_id)
    if fj is None:
        fj = UserFishJournal(user_id=user_id, catches_json={}, claimed_milestones_json=[])
        db.add(fj)
        await db.flush()
    cm = dict(fj.catches_json or {})
    cm[item_key] = int(cm.get(item_key, 0)) + 1
    fj.catches_json = cm
    flag_modified(fj, "catches_json")


async def get_fish_journal(db: AsyncSession, player: User) -> dict[str, Any]:
    fj = await db.get(UserFishJournal, player.telegram_id)
    cm = dict((fj.catches_json or {}) if fj else {})
    claimed = {int(x) for x in ((fj.claimed_milestones_json or []) if fj else [])}
    species = []
    for k in FISH_SPECIES:
        idef = ITEMS.get(k)
        species.append(
            {
                "key": k,
                "name": idef.ru_name if idef else k,
                "emoji": idef.emoji if idef else "🐟",
                "caught_count": int(cm.get(k, 0)),
                "discovered": int(cm.get(k, 0)) > 0,
            }
        )
    unique_count = sum(1 for s in species if s["discovered"])
    milestones = [
        {**m, "unlocked": unique_count >= m["count"], "claimed": m["count"] in claimed}
        for m in FISH_MILESTONES
    ]
    return {"unique_count": unique_count, "total_species": len(FISH_SPECIES), "species": species, "milestones": milestones}


async def claim_fish_milestone(
    db: AsyncSession, player: User, count_req: int
) -> tuple[User, dict[str, Any], list[str]]:
    mdef = next((m for m in FISH_MILESTONES if m["count"] == count_req), None)
    if mdef is None:
        raise HTTPException(status_code=404, detail="Награда не найдена")
    fj = await db.get(UserFishJournal, player.telegram_id)
    unique_count = len((fj.catches_json or {}) if fj else {})
    claimed = {int(x) for x in ((fj.claimed_milestones_json or []) if fj else [])}
    if unique_count < count_req:
        raise HTTPException(status_code=400, detail=f"Нужно поймать {count_req} разных видов")
    if count_req in claimed:
        raise HTTPException(status_code=400, detail="Уже получено")
    assert fj is not None
    claimed.add(count_req)
    fj.claimed_milestones_json = sorted(claimed)
    flag_modified(fj, "claimed_milestones_json")
    player.balance += int(mdef["money"])
    await award_xp(db, player, int(mdef["xp"]))
    for ik, q in mdef["items"].items():
        await add_inventory_item(db, player.telegram_id, ik, int(q))
    msg = f"🐟 Трофей рыбака «{mdef['title']}»: +${mdef['money']}, +{mdef['xp']} XP!"
    await db.commit()
    await db.refresh(player)
    return player, await get_fish_journal(db, player), [msg]


# ---------------------------------------------------------------------------
# 8. Story Arc 2 («Тайна Старого Порта»)
# ---------------------------------------------------------------------------


async def get_arc2_state(db: AsyncSession, player: User) -> dict[str, Any]:
    st = await db.get(UserStoryState, player.telegram_id)
    choices = dict((st.choices_json or {}) if st else {})
    unlocked = bool(player.story_ending_key)
    done = bool(choices.get("arc2_done"))
    step_key = str(choices.get("arc2_step") or ARC2_ORDER[0])
    if done or step_key not in ARC2_CHAPTERS:
        return {
            "unlocked": unlocked,
            "is_finished": done,
            "total_chapters": len(ARC2_ORDER),
            "completed_count": len(ARC2_ORDER) if done else 0,
            "current_chapter": None,
            "can_advance": False,
            "block_reason": None if unlocked else "Сначала завершите арку №1 («Дело о Нулевой ветке»)",
        }
    spec = ARC2_CHAPTERS[step_key]
    idx = ARC2_ORDER.index(step_key)
    at_place = player.current_place in spec["required_places"]
    npc = {"key": spec["npc_key"], **STORY_NPCS[spec["npc_key"]]}
    return {
        "unlocked": unlocked,
        "is_finished": False,
        "total_chapters": len(ARC2_ORDER),
        "completed_count": idx,
        "can_advance": unlocked and at_place,
        "block_reason": (
            "Сначала завершите арку №1 («Дело о Нулевой ветке»)"
            if not unlocked
            else None
            if at_place
            else f"Отправьтесь на остановку «{spec['required_place_label']}»"
        ),
        "current_chapter": {**spec, "npc": npc},
    }


async def advance_arc2(
    db: AsyncSession, player: User, step_key: str, choice_id: str
) -> tuple[User, dict[str, Any], list[str], str]:
    if not player.story_ending_key:
        raise HTTPException(status_code=400, detail="Сначала пройдите арку №1")
    st = await db.get(UserStoryState, player.telegram_id)
    if st is None:
        st = UserStoryState(user_id=player.telegram_id, current_step_key="epilogue", tokens_found=5, choices_json={})
        db.add(st)
        await db.flush()
    choices = dict(st.choices_json or {})
    if choices.get("arc2_done"):
        raise HTTPException(status_code=400, detail="Арка №2 уже завершена!")
    curr = str(choices.get("arc2_step") or ARC2_ORDER[0])
    if step_key != curr:
        raise HTTPException(status_code=400, detail="Эта глава сейчас неактивна")
    spec = ARC2_CHAPTERS[curr]
    if player.current_place not in spec["required_places"]:
        raise HTTPException(status_code=400, detail=f"Нужно быть на «{spec['required_place_label']}»")
    ch = next((c for c in spec["choices"] if c["id"] == choice_id), None)
    if ch is None:
        raise HTTPException(status_code=400, detail="Неизвестный вариант ответа")

    player.balance += int(ch.get("money", 0))
    await award_xp(db, player, int(ch.get("xp", 0)))
    for ik, q in (ch.get("items") or {}).items():
        await add_inventory_item(db, player.telegram_id, ik, int(q))

    events: list[str] = []
    if spec["next_step"] == "done":
        choices["arc2_done"] = "1"
        player.title_key = "port_captain"
        db.add(LifeEvent(user_id=None, category="city", text=f"⚓ {player.nickname} прошёл «Тайну Старого Порта» и получил титул «Капитан Причала»!"))
        events.append("⚓ Финал Арки №2! Получен титул «Капитан Причала», +$650, +35 XP и трофеи!")
    else:
        choices["arc2_step"] = spec["next_step"]
        events.append(f"📖 Арка №2 · «{spec['title']}» пройдена ({ch['hint']})!")

    st.choices_json = choices
    flag_modified(st, "choices_json")
    await advance_weekly_pass(db, player.telegram_id, "work", 1)
    await db.commit()
    await db.refresh(player)
    return player, await get_arc2_state(db, player), events, str(ch["reply"])
