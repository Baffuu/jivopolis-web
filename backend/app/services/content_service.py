"""Rich gameplay content services: branching street encounters, Raccoon Dice, Mine Grid, and Kiosks."""

from datetime import datetime, timedelta, timezone
import random
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from ..db.models import MinigameSession, User, UserBusiness, UserCooldown
from ..game_data import ITEMS
from ..game_data.encounters import STREET_ENCOUNTERS, _ENCOUNTER_MAP
from .city_events_service import get_active_event_key
from .life_service import advance_daily_quest, record_life_event
from .pass_service import advance_weekly_pass
from .user_service import add_inventory_item, award_xp, ensure_world_initialized, get_inventory_map
from .weather_service import parse_weather

BUSINESS_CATALOG: dict[str, dict[str, Any]] = {
    "shawarma_cart": {
        "key": "shawarma_cart",
        "name": "Тележка с шаурмой",
        "emoji": "🌯",
        "cost": 600,
        "hourly_income": 18,
        "bonus_desc": "Стабильная выручка в любом квартале",
    },
    "coffee_corner": {
        "key": "coffee_corner",
        "name": "Кофе-точка 71.0",
        "emoji": "☕",
        "cost": 950,
        "hourly_income": 28,
        "bonus_desc": "Шанс получить стаканчик кофе при сборе",
    },
    "arcade_booth": {
        "key": "arcade_booth",
        "name": "Мини-зал автоматов",
        "emoji": "🕹",
        "cost": 1500,
        "hourly_income": 45,
        "bonus_desc": "+30% к выручке в ивент «Жаркая Башня»",
    },
}

_DICE_MULTS = [1.0, 1.37, 1.95, 2.78, 3.95, 5.60]
_MINE_TILE_COUNT = 20
_MINE_TRAP_COUNT = 4
_MINE_ENTRY_COST = 50
_MINE_CASH_MAP = {"cobble": 10, "iron": 20, "gold": 35, "gem": 60, "topaz": 100}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


async def _get_session(
    db: AsyncSession, user_id: int, kind: str
) -> MinigameSession | None:
    return (
        await db.execute(
            select(MinigameSession).where(
                MinigameSession.user_id == user_id,
                MinigameSession.kind == kind,
            )
        )
    ).scalar_one_or_none()


async def _set_session(
    db: AsyncSession, user_id: int, kind: str, data: dict[str, Any]
) -> MinigameSession:
    row = await _get_session(db, user_id, kind)
    if row is None:
        row = MinigameSession(user_id=user_id, kind=kind, state_json=data)
        db.add(row)
    else:
        row.state_json = data
        flag_modified(row, "state_json")
    await db.flush()
    return row


async def _delete_session(db: AsyncSession, user_id: int, kind: str) -> None:
    row = await _get_session(db, user_id, kind)
    if row is not None:
        await db.delete(row)


# ---------------------------------------------------------------------------
# 1. Branching Street Encounters
# ---------------------------------------------------------------------------


async def get_active_encounter(db: AsyncSession, player: User) -> dict[str, Any] | None:
    row = await _get_session(db, player.telegram_id, "encounter")
    if row is None:
        return None
    enc_key = row.state_json.get("key")
    return _ENCOUNTER_MAP.get(enc_key) if enc_key else None


async def start_encounter(db: AsyncSession, player: User) -> dict[str, Any]:
    if player.travel_finishes_at and player.travel_destination:
        if _ensure_aware(player.travel_finishes_at) > _utc_now():
            raise HTTPException(status_code=400, detail="Вы в пути — дождитесь прибытия")

    existing = await get_active_encounter(db, player)
    if existing is not None:
        return existing

    now = _utc_now()
    cd = (
        await db.execute(
            select(UserCooldown).where(
                UserCooldown.user_id == player.telegram_id,
                UserCooldown.action_key == "encounter",
            )
        )
    ).scalar_one_or_none()
    if cd and _ensure_aware(cd.ready_at) > now:
        rem = int((_ensure_aware(cd.ready_at) - now).total_seconds())
        raise HTTPException(
            status_code=400, detail=f"Новая встреча на улице через {rem} сек."
        )

    world = await ensure_world_initialized(db)
    wcode = int(parse_weather(world.weather_code, 0))
    pool = []
    for e in STREET_ENCOUNTERS:
        places = e.get("places")
        wcodes = e.get("weather_codes")
        if places and player.current_place not in places:
            continue
        if wcodes and wcode not in wcodes:
            continue
        pool.append(e)
    # Double weight for specialized district/weather scenes so they feel memorable!
    special = [e for e in pool if e.get("places") or e.get("weather_codes")]
    weighted = pool + special if special else pool
    enc = random.choice(weighted or STREET_ENCOUNTERS)
    await _set_session(
        db, player.telegram_id, "encounter", {"key": enc["key"], "place": player.current_place}
    )
    await db.commit()
    return enc


async def resolve_encounter(
    db: AsyncSession, player: User, choice_id: str
) -> tuple[User, str, list[str]]:
    row = await _get_session(db, player.telegram_id, "encounter")
    if row is None:
        raise HTTPException(status_code=404, detail="Активная встреча не найдена")
    enc = _ENCOUNTER_MAP.get(row.state_json.get("key", ""))
    if enc is None:
        await _delete_session(db, player.telegram_id, "encounter")
        await db.commit()
        raise HTTPException(status_code=404, detail="Сцена устарела")

    choice = next((c for c in enc["choices"] if c["id"] == choice_id), None)
    if choice is None:
        raise HTTPException(status_code=400, detail="Неизвестный вариант ответа")

    cost = int(choice.get("cost", 0))
    if cost > 0 and player.balance < cost:
        raise HTTPException(status_code=400, detail=f"Нужно ${cost} для этого варианта")
    if cost > 0:
        player.balance -= cost

    events: list[str] = []
    outcome_text = ""
    ek = enc["key"]
    r = player.race

    if ek == "saxophonist":
        if choice_id == "tip":
            await award_xp(db, player, 6)
            if random.random() < 0.45:
                await add_inventory_item(db, player.telegram_id, "metrotoken", 2)
                outcome_text = "Саксофонист улыбнулся и сунул вам пару старых жетонов метро (+6 XP, 2 жетона)!"
            else:
                await add_inventory_item(db, player.telegram_id, "coffee", 1)
                outcome_text = "Джаз удался на славу — бариста напротив угостил кофе (+6 XP, ☕ Кофе)!"
        elif choice_id == "dance":
            cash = int(random.randint(18, 42) * (1.5 if r == "🐱" else 1.0))
            player.balance += cash
            await award_xp(db, player, 3)
            outcome_text = f"Прохожие зааплодировали вашему шагу — доля выручки +${cash} (+3 XP)!"
        else:
            player.health = min(100, player.health + 8)
            await award_xp(db, player, 2)
            outcome_text = "Тёплый джаз снял усталость (+8 HP, +2 XP)."
    elif ek == "mystery_stall":
        if choice_id == "buy_box":
            roll = random.random()
            if roll < 0.28:
                await add_inventory_item(db, player.telegram_id, "lootbox", 1)
                outcome_text = "В коробке оказался редкий 📦 Лутбокс!"
            elif roll < 0.65:
                player.balance += 75
                outcome_text = "Внутри пачка редких марок — перепродали соседу за +$75!"
            else:
                await add_inventory_item(db, player.telegram_id, "apple", 2)
                await add_inventory_item(db, player.telegram_id, "chocolate", 1)
                outcome_text = "Внутри оказался паёк путника: 2 яблока и шоколадка!"
            await award_xp(db, player, 3)
        elif choice_id == "haggle":
            if r == "🦝" or random.random() < 0.55:
                player.balance += 25
                await award_xp(db, player, 4)
                outcome_text = "Торг удался! Енот уважительно кивнул и докинул +$25 сверху (+4 XP)!"
            else:
                loss = min(player.balance, 15)
                player.balance -= loss
                outcome_text = f"Енот надул вас на мелкой монете (-${loss}). Зато наука!"
        else:
            await award_xp(db, player, 2)
            outcome_text = "Вы спокойно прошли мимо сомнительной сделки (+2 XP)."
    elif ek == "ghost_tram":
        if choice_id == "photo":
            cash = 65 if r == "🦉" else 45
            player.balance += cash
            await award_xp(db, player, 4)
            outcome_text = f"Редакция 71.0 FM в восторге от снимка: +${cash} и +4 XP!"
        elif choice_id == "hop_in":
            if random.random() < 0.58:
                player.balance += 90
                await award_xp(db, player, 5)
                outcome_text = "На сиденье лежал забытый конверт старого контролёра: +$90, +5 XP!"
            else:
                player.health = max(10, player.health - 10)
                await award_xp(db, player, 3)
                outcome_text = "Трамвай резко исчез за углом — вы жестко приземлились (-10 HP, +3 XP)!"
        else:
            item = random.choice(["metrotoken", "iron"])
            await add_inventory_item(db, player.telegram_id, item, 1)
            await award_xp(db, player, 2)
            outcome_text = f"У рельсов нашлось: {ITEMS[item].emoji if item in ITEMS else '⛓'} (+2 XP)!"
    elif ek == "crypto_whisper":
        if choice_id == "bet_40":
            if random.random() < 0.52:
                player.balance += 110
                await award_xp(db, player, 4)
                outcome_text = "Инсайд сработал! Вы сорвали +$110 (+4 XP)!"
            else:
                await award_xp(db, player, 2)
                outcome_text = "Курс дёрнулся не туда — $40 ушли в воздух (+2 XP за урок)."
        elif choice_id == "eavesdrop":
            await award_xp(db, player, 3)
            if r == "🐶":
                player.balance += 25
                outcome_text = "Чуткий нюх вывел на забытую купюру у обменника: +$25, +3 XP!"
            else:
                outcome_text = "Вы услышали полезный слух о КотоБите и намотали на ус (+3 XP)."
        else:
            cash = random.randint(12, 25)
            player.balance += cash
            await award_xp(db, player, 2)
            outcome_text = f"Шутка зашла — прохожий угостил мелочью на чай: +${cash} (+2 XP)!"
    elif ek == "stray_kitten":
        if choice_id == "climb":
            player.balance += 30
            if r == "🐸":
                player.health = min(100, player.health + 10)
            await award_xp(db, player, 5)
            outcome_text = "Котёнок спасён! Жители собрали вам +$30 благодарности (+5 XP)!"
        elif choice_id == "feed":
            await add_inventory_item(db, player.telegram_id, "milk", 1)
            await award_xp(db, player, 6)
            outcome_text = "Соседи растрогались и дали бутылку свежего молока (+6 XP)!"
        else:
            player.balance += 20
            await award_xp(db, player, 3)
            outcome_text = "Слаженная команда с пледом сработала идеально (+$20, +3 XP)!"
    elif ek == "abandoned_case":
        if choice_id == "police":
            player.balance += 50
            await award_xp(db, player, 4)
            outcome_text = "Дежурный поблагодарил за честность: +$50 премии и +4 XP!"
        elif choice_id == "pry":
            if random.random() < 0.56:
                await add_inventory_item(db, player.telegram_id, "lootbox", 1)
                await award_xp(db, player, 4)
                outcome_text = "Замок щёлкнул — внутри редкий 📦 Лутбокс (+4 XP)!"
            else:
                fine = min(player.balance, 20)
                player.balance -= fine
                outcome_text = f"Внутри сработала краска и рядом оказался патруль (-${fine})!"
        else:
            cash = random.randint(35, 65)
            player.balance += cash
            await award_xp(db, player, 3)
            outcome_text = f"Запыхавшийся хозяин отблагодарил от души: +${cash} (+3 XP)!"
    elif ek == "token_collector":
        if choice_id == "trade_tokens":
            await add_inventory_item(db, player.telegram_id, "metrotoken", 3)
            await add_inventory_item(db, player.telegram_id, "regtraintoken", 1)
            await award_xp(db, player, 3)
            outcome_text = "Выгодно! Получено: 3 жетона метро и 1 билет на электричку (+3 XP)."
        elif choice_id == "quiz_him":
            if r == "🦉" or random.random() < 0.55:
                player.balance += 40
                await award_xp(db, player, 4)
                outcome_text = "Точно в год чеканки! Ворон отсыпал +$40 (+4 XP)!"
            else:
                await award_xp(db, player, 2)
                outcome_text = "Немного промахнулись, но узнали классную байку (+2 XP)."
        else:
            player.balance += 15
            await award_xp(db, player, 3)
            outcome_text = "Душевная беседа о старых кварталах (+$15, +3 XP)."
    elif ek == "pizza_shortcut":
        if choice_id == "guide":
            player.balance += 32
            await award_xp(db, player, 3)
            outcome_text = "Курьер успел к двери и скинул +$32 чаевых (+3 XP)!"
        elif choice_id == "help_carry":
            cash = 65 if r == "🐶" else 45
            player.balance += cash
            player.health = min(100, player.health + 10)
            await award_xp(db, player, 4)
            outcome_text = f"Доставили горячей! +${cash}, кусок пиццы (+10 HP) и +4 XP!"
        else:
            player.balance += 18
            await award_xp(db, player, 2)
            outcome_text = "Курьер просигналил на прощание (+$18, +2 XP)."
    else:
        # Weather & district specialized encounters (10 new scenes)
        bonus_hit = choice.get("race_bonus") == r
        cash = random.randint(24, 48) + (18 if bonus_hit else 0)
        xp_gain = random.randint(3, 5)
        player.balance += cash
        if choice_id in {"share_tea", "step_back", "skip_stone", "rest_tunnel", "listen_warm", "tune_back", "taste_both"}:
            player.health = min(100, player.health + 9)
        if choice_id in {"grab_tin", "open_bottle", "bribe_bread"} and random.random() < (0.65 if bonus_hit else 0.4):
            loot = "lootbox" if choice_id == "grab_tin" else "seashell"
            await add_inventory_item(db, player.telegram_id, loot, 1)
            extra = " и находка в рюкзак!"
        elif choice_id == "dig_cart":
            ore = "gold" if (r == "🐶" or random.random() < 0.35) else "iron"
            await add_inventory_item(db, player.telegram_id, ore, 1)
            extra = f" и руда ({ore})!"
        elif choice_id == "help_find_track":
            await add_inventory_item(db, player.telegram_id, "metrotoken", 1)
            extra = " и жетон метро!"
        else:
            extra = "!"
        await award_xp(db, player, xp_gain)
        outcome_text = f"+${cash}, +{xp_gain} XP{extra}"

    now = _utc_now()
    cd = (
        await db.execute(
            select(UserCooldown).where(
                UserCooldown.user_id == player.telegram_id,
                UserCooldown.action_key == "encounter",
            )
        )
    ).scalar_one_or_none()
    next_ready = now + timedelta(seconds=45)
    if cd is None:
        db.add(UserCooldown(user_id=player.telegram_id, action_key="encounter", ready_at=next_ready))
    else:
        cd.ready_at = next_ready

    await _delete_session(db, player.telegram_id, "encounter")
    await advance_daily_quest(db, player.telegram_id, "street_life", 1)
    record_life_event(db, player.telegram_id, "life", f"{enc['emoji']} {enc['title']}: {outcome_text}")
    events.append(f"{enc['emoji']} {outcome_text}")
    await db.commit()
    await db.refresh(player)
    return player, outcome_text, events


# ---------------------------------------------------------------------------
# 2. Raccoon Dice ("Енотьи кости") Push-Your-Luck Minigame
# ---------------------------------------------------------------------------


async def get_dice_state(db: AsyncSession, player: User) -> dict[str, Any]:
    row = await _get_session(db, player.telegram_id, "dice")
    if row is None:
        return {"active": False}
    return {"active": True, **row.state_json}


async def start_dice_game(
    db: AsyncSession, player: User, stake: int
) -> tuple[User, dict[str, Any], list[str]]:
    if stake not in (20, 50, 100):
        raise HTTPException(status_code=400, detail="Ставка: $20, $50 или $100")
    if player.balance < stake:
        raise HTTPException(status_code=400, detail=f"Недостаточно средств (нужно ${stake})")
    existing = await _get_session(db, player.telegram_id, "dice")
    if existing is not None:
        return player, {"active": True, **existing.state_json}, ["Игра уже идёт — бросайте кости или заберите банк!"]

    player.balance -= stake
    state = {
        "stake": stake,
        "rolls": 0,
        "bank": stake,
        "last_dice": [],
        "multiplier": 1.0,
    }
    await _set_session(db, player.telegram_id, "dice", state)
    await db.commit()
    await db.refresh(player)
    return player, {"active": True, **state}, [f"🎲 Ставка ${stake} принята! Бросайте кости — единица сжигает банк."]


async def roll_dice(
    db: AsyncSession, player: User
) -> tuple[User, dict[str, Any], list[str]]:
    row = await _get_session(db, player.telegram_id, "dice")
    if row is None:
        raise HTTPException(status_code=404, detail="Сначала сделайте ставку")
    st = dict(row.state_json)
    d1, d2 = random.randint(1, 6), random.randint(1, 6)
    st["last_dice"] = [d1, d2]

    if d1 == 1 or d2 == 1:
        lost = int(st["stake"])
        await _delete_session(db, player.telegram_id, "dice")
        await award_xp(db, player, 1)
        await db.commit()
        await db.refresh(player)
        return (
            player,
            {"active": False, "busted": True, "last_dice": [d1, d2], "payout": 0},
            [f"💥 Выпало [{d1} · {d2}] — перебор! Ставка ${lost} ушла енотам (+1 XP)."],
        )

    rolls = int(st["rolls"]) + 1
    mult = _DICE_MULTS[min(rolls, len(_DICE_MULTS) - 1)]
    st["rolls"] = rolls
    st["multiplier"] = mult
    st["bank"] = int(round(int(st["stake"]) * mult))
    await _set_session(db, player.telegram_id, "dice", st)
    await db.commit()
    await db.refresh(player)
    return (
        player,
        {"active": True, **st},
        [f"🎲 Выпало [{d1} · {d2}]! Банк вырос до ${st['bank']} (×{mult:.2f}). Забрать или рискнуть?"],
    )


async def cashout_dice(
    db: AsyncSession, player: User
) -> tuple[User, dict[str, Any], list[str]]:
    row = await _get_session(db, player.telegram_id, "dice")
    if row is None:
        raise HTTPException(status_code=404, detail="Нет активной партии в кости")
    st = dict(row.state_json)
    if int(st["rolls"]) < 1:
        raise HTTPException(status_code=400, detail="Сделайте хотя бы один бросок!")
    payout = int(st["bank"])
    player.balance += payout
    xp_gain = 1 if int(st["rolls"]) >= 2 else 0
    if xp_gain:
        await award_xp(db, player, xp_gain)
    await advance_weekly_pass(db, player.telegram_id, "work", 1)
    await _delete_session(db, player.telegram_id, "dice")
    await db.commit()
    await db.refresh(player)
    xp_note = f" (+{xp_gain} XP)" if xp_gain else ""
    return (
        player,
        {"active": False, "busted": False, "payout": payout, "last_dice": st.get("last_dice", [])},
        [f"🏆 Забрали банк из «Енотьих костей»: +${payout}{xp_note}!"],
    )


# ---------------------------------------------------------------------------
# 3. Mine Grid ("Сапёр в Шахте") 5x4 Excavation Game
# ---------------------------------------------------------------------------


def _public_mine_state(st: dict[str, Any]) -> dict[str, Any]:
    revealed = set(int(x) for x in st.get("revealed", []))
    board = st.get("board", [])
    show_all = bool(st.get("ended", False))
    cells = [
        board[i] if (i in revealed or show_all) else "hidden"
        for i in range(_MINE_TILE_COUNT)
    ]
    return {
        "active": not show_all,
        "cells": cells,
        "revealed_count": len(revealed),
        "cash_bank": int(st.get("cash_bank", 0)),
        "items_bank": dict(st.get("items_bank", {})),
        "ended": show_all,
        "busted": bool(st.get("busted", False)),
    }


async def get_mine_grid_state(db: AsyncSession, player: User) -> dict[str, Any]:
    row = await _get_session(db, player.telegram_id, "mine_grid")
    if row is None:
        return {"active": False, "cells": ["hidden"] * _MINE_TILE_COUNT, "cash_bank": 0, "items_bank": {}}
    return _public_mine_state(row.state_json)


async def start_mine_grid(
    db: AsyncSession, player: User
) -> tuple[User, dict[str, Any], list[str]]:
    if player.current_place != "Посёлок Горный":
        raise HTTPException(status_code=400, detail="Сапёр в Шахте находится в «Посёлок Горный»")
    if player.balance < _MINE_ENTRY_COST:
        raise HTTPException(status_code=400, detail=f"Нужно ${_MINE_ENTRY_COST} на спуск и фонарь шахтёра")

    existing = await _get_session(db, player.telegram_id, "mine_grid")
    if existing is not None:
        return player, _public_mine_state(existing.state_json), ["Спуск уже начат — копайте клетки или забирайте улов!"]

    now = _utc_now()
    cd = (
        await db.execute(
            select(UserCooldown).where(
                UserCooldown.user_id == player.telegram_id,
                UserCooldown.action_key == "mine_grid",
            )
        )
    ).scalar_one_or_none()
    if cd and _ensure_aware(cd.ready_at) > now:
        rem = int((_ensure_aware(cd.ready_at) - now).total_seconds())
        raise HTTPException(status_code=400, detail=f"Новый спуск в «Сапёр в Шахте» через {rem} сек.")
    next_ready = now + timedelta(seconds=30)
    if cd is None:
        db.add(UserCooldown(user_id=player.telegram_id, action_key="mine_grid", ready_at=next_ready))
    else:
        cd.ready_at = next_ready

    player.balance -= _MINE_ENTRY_COST
    board = ["trap"] * _MINE_TRAP_COUNT + ["topaz"] * 1 + ["gem"] * 2 + ["gold"] * 4 + ["iron"] * 5 + ["cobble"] * 4
    random.shuffle(board)
    state = {
        "board": board,
        "revealed": [],
        "cash_bank": 0,
        "items_bank": {},
        "ended": False,
        "busted": False,
    }
    await _set_session(db, player.telegram_id, "mine_grid", state)
    await db.commit()
    await db.refresh(player)
    return player, _public_mine_state(state), [f"⛏ Спуск начат (-${_MINE_ENTRY_COST})! На 20 клеток спрятаны 4 обвала."]


async def dig_mine_tile(
    db: AsyncSession, player: User, tile_index: int
) -> tuple[User, dict[str, Any], list[str]]:
    if not (0 <= tile_index < _MINE_TILE_COUNT):
        raise HTTPException(status_code=400, detail="Некорректная клетка")
    row = await _get_session(db, player.telegram_id, "mine_grid")
    if row is None:
        raise HTTPException(status_code=404, detail="Сначала начните спуск в шахту")
    st = dict(row.state_json)
    revealed = list(int(x) for x in st.get("revealed", []))
    if tile_index in revealed:
        return player, _public_mine_state(st), ["Эта клетка уже раскопана"]

    revealed.append(tile_index)
    st["revealed"] = revealed
    kind = st["board"][tile_index]
    if kind == "trap":
        st["ended"] = True
        st["busted"] = True
        pub = _public_mine_state(st)
        await _delete_session(db, player.telegram_id, "mine_grid")
        player.health = max(10, player.health - 8)
        await award_xp(db, player, 1)
        await db.commit()
        await db.refresh(player)
        return player, pub, ["💥 Обвал породы! Весь незабранный улов засыпало (-8 HP, +1 XP)."]

    label_map = {"cobble": "🪨 Булыжник", "iron": "⛓ Железо", "gold": "🪙 Золото", "gem": "💎 Самоцвет", "topaz": "🔶 Топаз"}
    gain = _MINE_CASH_MAP.get(kind, 10)
    st["cash_bank"] = int(st["cash_bank"]) + gain
    await _set_session(db, player.telegram_id, "mine_grid", st)
    await db.commit()
    await db.refresh(player)
    return player, _public_mine_state(st), [f"⛏ Найдено: {label_map.get(kind, kind)} (+${gain} в корзину)!"]


async def cashout_mine_grid(
    db: AsyncSession, player: User
) -> tuple[User, dict[str, Any], list[str]]:
    row = await _get_session(db, player.telegram_id, "mine_grid")
    if row is None:
        raise HTTPException(status_code=404, detail="Нет активного спуска")
    st = dict(row.state_json)
    cash = int(st.get("cash_bank", 0))
    revealed_cnt = len(st.get("revealed", []))
    player.balance += cash
    xp_gain = 1 if revealed_cnt >= 2 else 0
    if xp_gain:
        await award_xp(db, player, xp_gain)
    await advance_daily_quest(db, player.telegram_id, "work_shift", 1)
    st["ended"] = True
    pub = _public_mine_state(st)
    await _delete_session(db, player.telegram_id, "mine_grid")
    await db.commit()
    await db.refresh(player)
    xp_note = f", +{xp_gain} XP" if xp_gain else ""
    return player, pub, [f"🏁 Улов поднят на поверхность: +${cash}{xp_note}!"]


# ---------------------------------------------------------------------------
# 4. District Kiosks / Mini-Business Passive Income
# ---------------------------------------------------------------------------


async def get_business_info(db: AsyncSession, player: User) -> dict[str, Any]:
    biz = await db.get(UserBusiness, player.telegram_id)
    world = await ensure_world_initialized(db)
    arena_hype = get_active_event_key(world) == "arena_hype"
    catalog = list(BUSINESS_CATALOG.values())
    if biz is None:
        return {"owned": False, "catalog": catalog}

    bdef = BUSINESS_CATALOG.get(biz.business_type, BUSINESS_CATALOG["shawarma_cart"])
    now = _utc_now()
    from .club_service import has_pass_1945

    max_hours = 24.0 if has_pass_1945(player) else 12.0
    elapsed_sec = max(0.0, (now - _ensure_aware(biz.last_collected_at)).total_seconds())
    capped_hours = min(max_hours, elapsed_sec / 3600.0)
    rate = int(bdef["hourly_income"]) * biz.level
    if biz.business_type == "arcade_booth" and arena_hype:
        rate = int(round(rate * 1.3))
    pending = int(capped_hours * rate)
    upgrade_cost = int(bdef["cost"]) * biz.level if biz.level < 3 else None
    return {
        "owned": True,
        "business_type": biz.business_type,
        "name": bdef["name"],
        "emoji": bdef["emoji"],
        "place": biz.place,
        "level": biz.level,
        "hourly_income": rate,
        "pending_cash": pending,
        "hours_ready": round(capped_hours, 2),
        "total_earned": biz.total_earned,
        "upgrade_cost": upgrade_cost,
        "catalog": catalog,
    }


async def buy_or_upgrade_business(
    db: AsyncSession, player: User, business_type: str | None = None
) -> tuple[User, dict[str, Any], list[str]]:
    biz = await db.get(UserBusiness, player.telegram_id)
    if biz is None:
        if not business_type or business_type not in BUSINESS_CATALOG:
            raise HTTPException(status_code=400, detail="Выберите тип киоска")
        bdef = BUSINESS_CATALOG[business_type]
        if player.balance < int(bdef["cost"]):
            raise HTTPException(status_code=400, detail=f"Нужно ${bdef['cost']} для открытия точки")
        player.balance -= int(bdef["cost"])
        biz = UserBusiness(
            user_id=player.telegram_id,
            business_type=business_type,
            place=player.current_place,
            level=1,
            total_earned=0,
            last_collected_at=_utc_now(),
        )
        db.add(biz)
        msg = f"{bdef['emoji']} Открыта точка «{bdef['name']}» на остановке {player.current_place}!"
    else:
        if biz.level >= 3:
            raise HTTPException(status_code=400, detail="Точка уже прокачана до 3 уровня!")
        bdef = BUSINESS_CATALOG[biz.business_type]
        cost = int(bdef["cost"]) * biz.level
        if player.balance < cost:
            raise HTTPException(status_code=400, detail=f"Нужно ${cost} для улучшения")
        player.balance -= cost
        biz.level += 1
        msg = f"⬆️ «{bdef['name']}» улучшена до уровня {biz.level}!"

    await award_xp(db, player, 4)
    record_life_event(db, player.telegram_id, "life", msg)
    await db.commit()
    await db.refresh(player)
    return player, await get_business_info(db, player), [msg]


async def collect_business_income(
    db: AsyncSession, player: User
) -> tuple[User, dict[str, Any], list[str]]:
    biz = await db.get(UserBusiness, player.telegram_id)
    if biz is None:
        raise HTTPException(status_code=404, detail="У вас пока нет своей точки")
    info = await get_business_info(db, player)
    pending = int(info["pending_cash"])
    if pending < 5:
        raise HTTPException(status_code=400, detail="Выручка ещё копится (минимум $5)")

    biz.last_collected_at = _utc_now()
    biz.total_earned += pending
    player.balance += pending
    events = [f"{info['emoji']} Снята выручка с «{info['name']}»: +${pending}!"]
    if biz.business_type == "coffee_corner" and random.random() < 0.35:
        await add_inventory_item(db, player.telegram_id, "coffee", 1)
        events.append("☕ Бонус от баристы: стаканчик кофе!")
    await db.commit()
    await db.refresh(player)
    return player, await get_business_info(db, player), events
