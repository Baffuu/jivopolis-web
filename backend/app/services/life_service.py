from datetime import datetime, timedelta, timezone
import random
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from sqlalchemy.orm.attributes import flag_modified

from ..db.models import DailyQuestState, LifeEvent, User, UserCooldown, UserHome
from ..game_data import HELLOS, ITEMS, RANDOM_TEXTS, RESOURCES
from .pass_service import advance_weekly_pass
from .user_service import (
    add_inventory_item,
    award_xp,
    get_inventory_map,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def record_life_event(
    db: AsyncSession, user_id: int | None, category: str, text: str
) -> None:
    """Append a personal or city-wide chronicle entry inside the current transaction."""
    clean = text.strip()[:495]
    if clean:
        db.add(LifeEvent(user_id=user_id, category=category, text=clean))


DAILY_QUEST_DEFS: list[dict[str, Any]] = [
    {
        "key": "street_life",
        "title": "Выйти в люди",
        "description": "Прогуляйтесь по улице или прокатитесь по делам 2 раза",
        "target": 2,
        "reward_money": 18,
        "reward_xp": 4,
        "reward_item": None,
    },
    {
        "key": "work_shift",
        "title": "Трудовой день",
        "description": "Поучаствуйте в квизе, шахте, доставке пиццы или бое на Арене",
        "target": 1,
        "reward_money": 25,
        "reward_xp": 6,
        "reward_item": None,
    },
    {
        "key": "citizen_pulse",
        "title": "Жизнь в городе",
        "description": "Сделайте покупку, приготовьте еду дома или помогите другому жителю",
        "target": 1,
        "reward_money": 22,
        "reward_xp": 5,
        "reward_item": "lootbox",
    },
]

_QUEST_MAP = {q["key"]: q for q in DAILY_QUEST_DEFS}


async def ensure_daily_quests(db: AsyncSession, user_id: int) -> list[DailyQuestState]:
    """Ensure today's 3 daily objectives exist for the player."""
    day_key = _utc_now().strftime("%Y-%m-%d")
    rows = (
        await db.execute(
            select(DailyQuestState).where(
                DailyQuestState.user_id == user_id,
                DailyQuestState.day_key == day_key,
            )
        )
    ).scalars().all()
    existing = {r.quest_key: r for r in rows}
    dirty = False
    for q in DAILY_QUEST_DEFS:
        if q["key"] not in existing:
            row = DailyQuestState(
                user_id=user_id,
                day_key=day_key,
                quest_key=q["key"],
                progress=0,
                target=q["target"],
                claimed=False,
            )
            db.add(row)
            existing[q["key"]] = row
            dirty = True
    if dirty:
        await db.flush()
    return [existing[q["key"]] for q in DAILY_QUEST_DEFS]


async def advance_daily_quest(
    db: AsyncSession, user_id: int, quest_key: str, delta: int = 1
) -> None:
    """Increment progress on an active daily quest, weekly pass, and clan goals."""
    if quest_key not in _QUEST_MAP:
        return
    rows = await ensure_daily_quests(db, user_id)
    for r in rows:
        if r.quest_key == quest_key and not r.claimed:
            r.progress = min(r.target, r.progress + delta)
            break
    pass_metric = {
        "street_life": "explore",
        "work_shift": "work",
        "citizen_pulse": "social",
    }.get(quest_key)
    if pass_metric:
        await advance_weekly_pass(db, user_id, pass_metric, delta)
    if quest_key == "work_shift":
        user_row = await db.get(User, user_id)
        if user_row and user_row.clan_id:
            from .clan_service import advance_clan_weekly_goal

            await advance_clan_weekly_goal(db, user_row.clan_id, "city_work", delta, points=6 * delta)


async def list_daily_quests(db: AsyncSession, user_id: int) -> list[dict[str, Any]]:
    rows = await ensure_daily_quests(db, user_id)
    await db.commit()
    out: list[dict[str, Any]] = []
    for r in rows:
        qdef = _QUEST_MAP[r.quest_key]
        out.append(
            {
                "key": r.quest_key,
                "title": qdef["title"],
                "description": qdef["description"],
                "progress": r.progress,
                "target": r.target,
                "completed": r.progress >= r.target,
                "claimed": r.claimed,
                "reward_money": qdef["reward_money"],
                "reward_xp": qdef["reward_xp"],
                "reward_item": qdef["reward_item"],
            }
        )
    return out


async def claim_daily_quest(
    db: AsyncSession, player: User, quest_key: str
) -> tuple[User, list[str]]:
    if quest_key not in _QUEST_MAP:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Задание не найдено")
    rows = await ensure_daily_quests(db, player.telegram_id)
    row = next(r for r in rows if r.quest_key == quest_key)
    if row.claimed:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Награда уже получена")
    if row.progress < row.target:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Задание ещё не выполнено")

    qdef = _QUEST_MAP[quest_key]
    row.claimed = True
    ending = getattr(player, "story_ending_key", None)
    q_mult = 1.15 if ending == "secret" else 1.10 if ending == "people" else 1.0
    cash = int(round(qdef["reward_money"] * q_mult))
    player.balance += cash
    await award_xp(db, player, qdef["reward_xp"])

    parts = [f"+${cash}", f"+{qdef['reward_xp']} XP"]
    if qdef["reward_item"]:
        await add_inventory_item(db, player.telegram_id, qdef["reward_item"], 1)
        idef = ITEMS[qdef["reward_item"]]
        parts.append(f"{idef.emoji} {idef.ru_name}")

    msg = f"🎯 Дело дня «{qdef['title']}» выполнено: {', '.join(parts)}!"
    record_life_event(db, player.telegram_id, "quest", msg)
    await db.commit()
    await db.refresh(player)
    return player, [msg]


async def get_life_feed(db: AsyncSession, player: User, limit: int = 24) -> dict[str, Any]:
    """Return personalized chronicle + city news + daily quests + radio dispatch."""
    events_rows = (
        await db.execute(
            select(LifeEvent)
            .where(or_(LifeEvent.user_id == player.telegram_id, LifeEvent.user_id.is_(None)))
            .order_by(desc(LifeEvent.id))
            .limit(limit)
        )
    ).scalars().all()
    quests = await list_daily_quests(db, player.telegram_id)
    home = await get_home_info(db, player)

    seed_idx = (player.telegram_id + _utc_now().hour) % len(RANDOM_TEXTS)
    hello = HELLOS[(player.telegram_id + _utc_now().day) % len(HELLOS)]
    return {
        "greeting": f"{hello}, {player.nickname}!",
        "dispatch": RANDOM_TEXTS[seed_idx],
        "quests": quests,
        "home": home,
        "chronicle": [
            {
                "id": e.id,
                "is_global": e.user_id is None,
                "category": e.category,
                "text": e.text,
                "created_at": e.created_at.isoformat(),
            }
            for e in events_rows
        ],
    }


async def explore_street(db: AsyncSession, player: User) -> tuple[User, list[str]]:
    """Interactive street encounter playable on ANY stop so no street is ever dead."""
    if player.travel_finishes_at is not None and player.travel_destination:
        if _ensure_aware(player.travel_finishes_at) > _utc_now():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Вы находитесь в пути — дождитесь прибытия",
            )

    now = _utc_now()
    cd = (
        await db.execute(
            select(UserCooldown).where(
                UserCooldown.user_id == player.telegram_id,
                UserCooldown.action_key == "explore",
            )
        )
    ).scalar_one_or_none()
    if cd and _ensure_aware(cd.ready_at) > now:
        rem = int((_ensure_aware(cd.ready_at) - now).total_seconds())
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Переведите дух ещё {rem} сек. перед следующей прогулкой",
        )
    next_ready = now + timedelta(seconds=60)
    if cd is None:
        db.add(UserCooldown(user_id=player.telegram_id, action_key="explore", ready_at=next_ready))
    else:
        cd.ready_at = next_ready

    inv = await get_inventory_map(db, player.telegram_id)
    has_vest = inv.get("vest", 0) > 0
    has_gun = inv.get("gun", 0) > 0
    cat_bonus = 1.15 if player.race == "🐱" else 1.0
    dog_lucky = player.race == "🐶"

    roll = random.randint(1, 100)
    events: list[str] = []

    if roll <= 32:
        cash = int(max(1, round(random.randint(2, 4) * cat_bonus)))
        player.balance += cash
        await award_xp(db, player, 1)
        lines = [
            f"🪙 На остановке «{player.current_place}» вы помогли донести сумки и получили +${cash} (+1 XP)!",
            f"🗞 У киоска вы нашли забытую сдачу под лавочкой: +${cash} (+1 XP)!",
            f"🎷 Уличный музыкант поделился выручкой за подтанцовку: +${cash} (+1 XP)!",
        ]
        events.append(random.choice(lines))
    elif roll <= 56 or (dog_lucky and roll <= 68):
        item_pool = ["apple", "doughnut", "tea", "cookie", "cobble", "seashell", "metrotoken", "chocolate"]
        if any(w in player.current_place for w in ("Мор", "Причал", "Озер")):
            item_pool.extend(["shrimp", "seashell"])
        elif any(w in player.current_place for w in ("Роща", "Дерев", "Глинян")):
            item_pool.extend(["milk", "clover"])
        if dog_lucky and random.random() < 0.35:
            item_pool.extend(["shrimp", "iron", "brick"])
        found_key = random.choice(item_pool)
        if found_key in ITEMS:
            item_label = f"{ITEMS[found_key].emoji} {ITEMS[found_key].ru_name}"
        elif found_key in RESOURCES:
            res_emoji = {"cobble": "🪨", "iron": "⛓"}.get(found_key, "🪨")
            item_label = f"{res_emoji} {RESOURCES[found_key].ru_name}"
        else:
            found_key = "apple"
            item_label = f"{ITEMS['apple'].emoji} {ITEMS['apple'].ru_name}"
        await add_inventory_item(db, player.telegram_id, found_key, 1)
        await award_xp(db, player, 1)
        events.append(
            f"🔎 Осматривая район «{player.current_place}», вы нашли: {item_label} (+1 XP)!"
        )
    elif roll <= 74:
        hp_gain = random.randint(4, 9)
        prev = player.health
        player.health = min(100, player.health + hp_gain)
        actual = player.health - prev
        await award_xp(db, player, 2)
        events.append(
            f"🐱 Вы погладили дворового кота на «{player.current_place}». На душе теплее (+{actual} ❤️, +2 XP)!"
        )
    elif roll <= 90:
        if has_gun or has_vest:
            prize = random.randint(3, 7)
            player.balance += prize
            await award_xp(db, player, 2)
            gear_txt = "пистолет" if has_gun else "бронежилет"
            events.append(
                f"🕶 К вам пристал уличный енот-рэкетир, но увидел {gear_txt} и поспешно откупился: +${prize} (+2 XP)!"
            )
        elif player.race == "🐱" and random.random() < 0.5:
            await award_xp(db, player, 2)
            events.append("😼 Гопники попытались стрельнуть мелочь, но кошачья грация увела вас дворами (+2 XP)!")
        else:
            steal = min(player.balance, random.randint(1, 3))
            player.balance -= steal
            await award_xp(db, player, 1)
            events.append(
                f"🦝 Из кустов выскочил Большой Шлёпа, потребовал на макароны и унёс ${steal} (+1 XP за опыт жизни)."
            )
    else:
        jack = int(round(random.randint(7, 14) * cat_bonus))
        player.balance += jack
        await award_xp(db, player, 3)
        events.append(f"🎟 Старый лотерейный билет под фонарём оказался выигрышным: +${jack}, +3 XP!")

    await advance_daily_quest(db, player.telegram_id, "street_life", 1)
    record_life_event(db, player.telegram_id, "life", events[0])
    await db.commit()
    await db.refresh(player)
    return player, events


# ---------------------------------------------------------------------------
# Personal Home & Cooking System (gives brick/window/door/shrimp real purpose)
# ---------------------------------------------------------------------------

HOME_RECIPES: dict[str, dict[str, Any]] = {
    "fried_shrimp": {
        "title": "Жареная креветка",
        "ingredients": {"shrimp": 1},
        "output": "fried_shrimp",
        "output_qty": 1,
        "min_level": 1,
        "desc": "Та самая креветка с плиты: «не забудьте пожарить!» (+40 HP)",
    },
    "fish_bento": {
        "title": "Морское бенто",
        "ingredients": {"blue_fish": 1, "rice": 1},
        "output": "bento",
        "output_qty": 2,
        "min_level": 2,
        "desc": "Сытный ужин из свежего улова (+50 HP за порцию)",
    },
    "sweet_coffee": {
        "title": "Утренний кофе с молоком",
        "ingredients": {"milk": 1, "chocolate": 1},
        "output": "coffee",
        "output_qty": 2,
        "min_level": 1,
        "desc": "Бодрящий домашний напиток с фермы",
    },
    "celebration_cake": {
        "title": "Праздничный торт",
        "ingredients": {"milk": 1, "chocolate": 1, "cookie": 1},
        "output": "cake",
        "output_qty": 1,
        "min_level": 2,
        "desc": "Коронный десерт для себя или подарка другу",
    },
}

HOME_TIERS: dict[int, dict[str, Any]] = {
    1: {
        "name": "Своя комната",
        "rest_hp": 35,
        "cash_cost": 1200,
        "materials": {"brick": 5, "window": 2, "door": 1},
    },
    2: {
        "name": "Уютная квартира с кухней",
        "rest_hp": 55,
        "cash_cost": 3600,
        "materials": {"brick": 14, "window": 6, "door": 4},
    },
    3: {
        "name": "Особняк Живополиса",
        "rest_hp": 80,
        "cash_cost": 10800,
        "materials": {"brick": 40, "window": 18, "door": 12},
    },
}

HOME_DECOR_CATALOG: list[dict[str, Any]] = [
    {
        "key": "neon_lamp",
        "name": "Неоновая лампа 19:45",
        "perk": "+10 HP к отдыху дома",
        "cash_cost": 220,
        "materials": {"brick": 2, "iron": 3},
    },
    {
        "key": "cozy_carpet",
        "name": "Ковёр Котая",
        "perk": "-4 мин. к перерыву сна",
        "cash_cost": 300,
        "materials": {"brick": 3, "cobble": 10},
    },
    {
        "key": "espresso_bar",
        "name": "Кофе-станция",
        "perk": "+1 порция напитков и тортов",
        "cash_cost": 450,
        "materials": {"window": 2, "iron": 2},
    },
    {
        "key": "trophy_shelf",
        "name": "Полка трофеев",
        "perk": "+10% к продажам на Рынке",
        "cash_cost": 650,
        "materials": {"window": 2, "door": 1, "iron": 2},
    },
]
_HOME_DECOR_MAP = {d["key"]: d for d in HOME_DECOR_CATALOG}


def _mat_label_map(inv: dict[str, int]) -> dict[str, int]:
    return {
        "brick": inv.get("brick", 0),
        "window": inv.get("window", 0),
        "door": inv.get("door", 0),
        "iron": inv.get("iron", 0),
        "cobble": inv.get("cobble", 0),
    }


async def get_home_info(db: AsyncSession, player: User) -> dict[str, Any] | None:
    home = await db.get(UserHome, player.telegram_id)
    inv = await get_inventory_map(db, player.telegram_id)
    now = _utc_now()

    if home is None:
        return {
            "owned": False,
            "district": None,
            "address": None,
            "level": 0,
            "level_name": "Без жилья (на вокзале)",
            "at_home": False,
            "rest_cooldown": 0,
            "rest_hp": 0,
            "next_tier": HOME_TIERS[1],
            "materials_owned": _mat_label_map(inv),
            "decor": [],
            "recipes": [],
        }

    tier = HOME_TIERS.get(home.level, HOME_TIERS[1])
    owned_decor = set(home.decor_json or [])
    rest_minutes = 16 if "cozy_carpet" in owned_decor else 20
    bonus_hp = 10 if "neon_lamp" in owned_decor else 0
    rest_cd = 0
    if home.last_rest_at is not None:
        ready = _ensure_aware(home.last_rest_at) + timedelta(minutes=rest_minutes)
        if ready > now:
            rest_cd = int((ready - now).total_seconds())

    recipes_out = []
    for rkey, r in HOME_RECIPES.items():
        if home.level >= r["min_level"]:
            out_def = ITEMS[r["output"]]
            ing_list = [
                {
                    "item_key": ik,
                    "ru_name": ITEMS[ik].ru_name,
                    "emoji": ITEMS[ik].emoji,
                    "need": q,
                    "have": inv.get(ik, 0),
                }
                for ik, q in r["ingredients"].items()
            ]
            recipes_out.append(
                {
                    "key": rkey,
                    "title": r["title"],
                    "desc": r["desc"],
                    "output_emoji": out_def.emoji,
                    "output_name": out_def.ru_name,
                    "output_qty": r["output_qty"],
                    "ingredients": ing_list,
                    "can_cook": all(i["have"] >= i["need"] for i in ing_list),
                }
            )

    return {
        "owned": True,
        "district": home.district,
        "address": home.address,
        "level": home.level,
        "level_name": tier["name"],
        "at_home": player.current_place == home.district,
        "rest_cooldown": rest_cd,
        "rest_hp": tier["rest_hp"] + bonus_hp,
        "rest_interval_minutes": rest_minutes,
        "next_tier": HOME_TIERS.get(home.level + 1),
        "materials_owned": _mat_label_map(inv),
        "decor": [{**d, "owned": d["key"] in owned_decor} for d in HOME_DECOR_CATALOG],
        "recipes": recipes_out,
    }


async def build_or_upgrade_home(
    db: AsyncSession, player: User, payment_mode: str = "cash"
) -> tuple[User, list[str]]:
    """Build level-1 home or upgrade existing home at current district."""
    if player.travel_finishes_at is not None and player.travel_destination:
        if _ensure_aware(player.travel_finishes_at) > _utc_now():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Дождитесь окончания поездки",
            )

    home = await db.get(UserHome, player.telegram_id)
    target_level = 1 if home is None else home.level + 1
    if target_level > 3:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Дом уже прокачан до максимума!")

    tier = HOME_TIERS[target_level]
    inv = await get_inventory_map(db, player.telegram_id)

    if payment_mode == "materials":
        for mat_key, req_qty in tier["materials"].items():
            if inv.get(mat_key, 0) < req_qty:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Не хватает материала: {ITEMS[mat_key].ru_name} (нужно {req_qty})",
                )
        for mat_key, req_qty in tier["materials"].items():
            await add_inventory_item(db, player.telegram_id, mat_key, -req_qty)
    else:
        cost = tier["cash_cost"]
        if player.balance < cost:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Нужно ${cost} или стройматериалы из Максимдома",
            )
        player.balance -= cost

    if home is None:
        max_addr = (
            await db.execute(
                select(func.max(UserHome.address)).where(UserHome.district == player.current_place)
            )
        ).scalar_one_or_none() or 0
        home = UserHome(
            user_id=player.telegram_id,
            district=player.current_place,
            address=max_addr + 1,
            level=1,
        )
        db.add(home)
        msg = f"🏠 Поздравляем с новосельем! «{tier['name']}» по адресу {player.current_place}, д. {home.address}."
    else:
        home.level = target_level
        home.district = player.current_place
        msg = f"🛠 Дом улучшен до уровня {target_level}: «{tier['name']}»!"

    await award_xp(db, player, 5)
    record_life_event(db, player.telegram_id, "life", msg)
    await db.commit()
    await db.refresh(player)
    return player, [msg]


async def rest_at_home(db: AsyncSession, player: User) -> tuple[User, list[str]]:
    home = await db.get(UserHome, player.telegram_id)
    if home is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="У вас пока нет дома")
    if player.current_place != home.district:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Ваш дом в районе «{home.district}» — сначала вернитесь домой",
        )
    owned_decor = set(home.decor_json or [])
    rest_minutes = 16 if "cozy_carpet" in owned_decor else 20
    bonus_hp = 10 if "neon_lamp" in owned_decor else 0
    now = _utc_now()
    if home.last_rest_at is not None:
        ready = _ensure_aware(home.last_rest_at) + timedelta(minutes=rest_minutes)
        if ready > now:
            rem = int((ready - now).total_seconds())
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Вы уже отдыхали. Следующий отдых через {rem // 60} мин. {rem % 60} сек.",
            )
    tier = HOME_TIERS.get(home.level, HOME_TIERS[1])
    prev = player.health
    player.health = min(100, player.health + tier["rest_hp"] + bonus_hp)
    gained = player.health - prev
    home.last_rest_at = now
    upkeep_fee = 40 if home.level >= 3 else (15 if home.level == 2 else 0)
    upkeep_note = ""
    if upkeep_fee > 0:
        day_key = now.strftime("%Y-%m-%d")
        paid_row = (
            await db.execute(
                select(DailyQuestState).where(
                    DailyQuestState.user_id == player.telegram_id,
                    DailyQuestState.day_key == day_key,
                    DailyQuestState.quest_key == "home_upkeep",
                )
            )
        ).scalar_one_or_none()
        if paid_row is None and player.balance >= upkeep_fee:
            player.balance -= upkeep_fee
            db.add(
                DailyQuestState(
                    user_id=player.telegram_id,
                    day_key=day_key,
                    quest_key="home_upkeep",
                    progress=1,
                    target=1,
                    claimed=True,
                )
            )
            upkeep_note = f" (коммуналка: -${upkeep_fee})"
    msg = f"🛏 Отдохнули дома ({home.district}, д. {home.address}): +{gained} ❤️{upkeep_note}"
    record_life_event(db, player.telegram_id, "life", msg)
    await db.commit()
    await db.refresh(player)
    return player, [msg]


async def cook_home_recipe(
    db: AsyncSession, player: User, recipe_key: str
) -> tuple[User, list[str]]:
    home = await db.get(UserHome, player.telegram_id)
    if home is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Нужен свой дом с кухней")
    if player.current_place != home.district:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Плита дома! Вернитесь в «{home.district}»",
        )
    recipe = HOME_RECIPES.get(recipe_key)
    if recipe is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Рецепт не найден")
    if home.level < recipe["min_level"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Нужен дом уровня {recipe['min_level']}",
        )

    inv = await get_inventory_map(db, player.telegram_id)
    for ik, req_qty in recipe["ingredients"].items():
        if inv.get(ik, 0) < req_qty:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Не хватает: {ITEMS[ik].ru_name}",
            )
    for ik, req_qty in recipe["ingredients"].items():
        await add_inventory_item(db, player.telegram_id, ik, -req_qty)

    owned_decor = set(home.decor_json or [])
    out_qty = recipe["output_qty"] + (1 if home.level >= 3 else 0)
    if "espresso_bar" in owned_decor and recipe_key in {"sweet_coffee", "celebration_cake"}:
        out_qty += 1
    await add_inventory_item(db, player.telegram_id, recipe["output"], out_qty)
    out_def = ITEMS[recipe["output"]]
    await award_xp(db, player, 2)
    await advance_daily_quest(db, player.telegram_id, "citizen_pulse", 1)
    msg = f"🍳 Приготовлено на домашней кухне: {out_def.emoji} {out_def.ru_name} x{out_qty} (+2 XP)"
    record_life_event(db, player.telegram_id, "life", msg)
    await db.commit()
    await db.refresh(player)
    return player, [msg]


async def buy_home_decor(
    db: AsyncSession, player: User, decor_key: str, payment_mode: str = "cash"
) -> tuple[User, list[str]]:
    home = await db.get(UserHome, player.telegram_id)
    if home is None:
        raise HTTPException(status_code=400, detail="Сначала обзаведитесь домом!")
    ddef = _HOME_DECOR_MAP.get(decor_key)
    if ddef is None:
        raise HTTPException(status_code=404, detail="Предмет декора не найден")
    owned = list(home.decor_json or [])
    if decor_key in owned:
        raise HTTPException(status_code=400, detail="Этот предмет декора уже установлен")

    inv = await get_inventory_map(db, player.telegram_id)
    if payment_mode == "materials":
        for mk, qty in ddef["materials"].items():
            if inv.get(mk, 0) < qty:
                raise HTTPException(
                    status_code=400,
                    detail=f"Не хватает материала «{mk}» (нужно {qty})",
                )
        for mk, qty in ddef["materials"].items():
            await add_inventory_item(db, player.telegram_id, mk, -qty)
    else:
        cost = int(ddef["cash_cost"])
        if player.balance < cost:
            raise HTTPException(status_code=400, detail=f"Нужно ${cost} для покупки декора")
        player.balance -= cost

    owned.append(decor_key)
    home.decor_json = owned
    flag_modified(home, "decor_json")
    await award_xp(db, player, 4)
    await advance_daily_quest(db, player.telegram_id, "citizen_pulse", 1)
    msg = f"🛋 В доме установлено: {ddef['name']} ({ddef['perk']}, +4 XP)!"
    record_life_event(db, player.telegram_id, "life", msg)
    await db.commit()
    await db.refresh(player)
    return player, [msg]


# ---------------------------------------------------------------------------
# Живополис-Арена (replaces static "coming soon" stub with tactical duels)
# ---------------------------------------------------------------------------

ARENA_CHALLENGERS: list[dict[str, Any]] = [
    {
        "key": "street_cat",
        "name": "Кот-Боксёр с Переулка",
        "emoji": "🥊🐱",
        "power": 1,
        "reward": 8,
        "xp": 3,
        "medal": "bronze_medal",
        "medal_chance": 0.35,
        "desc": "Дерзкий новичок ринга. Хорошая разминка для лап.",
    },
    {
        "key": "raccoon_ninja",
        "name": "Енот-Акробат из Тёмного переулка",
        "emoji": "🥷🦝",
        "power": 2,
        "reward": 11,
        "xp": 5,
        "medal": "silver_medal",
        "medal_chance": 0.30,
        "desc": "Скользкий противник. Ценит хитрые приёмы.",
    },
    {
        "key": "owl_master",
        "name": "Сова-Магистр Арены",
        "emoji": "🏆🦉",
        "power": 3,
        "reward": 14,
        "xp": 7,
        "medal": "gold_medal",
        "medal_chance": 0.25,
        "desc": "Чемпион Стадиона. Лучше выходить с экипировкой!",
    },
]


async def get_arena_status(db: AsyncSession, player: User) -> dict[str, Any]:
    now = _utc_now()
    cd = (
        await db.execute(
            select(UserCooldown).where(
                UserCooldown.user_id == player.telegram_id,
                UserCooldown.action_key == "arena",
            )
        )
    ).scalar_one_or_none()
    cooldown = 0
    if cd and _ensure_aware(cd.ready_at) > now:
        cooldown = int((_ensure_aware(cd.ready_at) - now).total_seconds())
    inv = await get_inventory_map(db, player.telegram_id)
    return {
        "at_arena": player.current_place == "Стадион",
        "cooldown": cooldown,
        "is_ready": player.is_ready,
        "bonuses": {
            "gun": inv.get("gun", 0) > 0,
            "vest": inv.get("vest", 0) > 0,
            "ninja": inv.get("ninja", 0) > 0,
        },
        "challengers": ARENA_CHALLENGERS,
    }


async def fight_arena(
    db: AsyncSession, player: User, opponent_key: str, stance: str = "strike"
) -> tuple[User, dict[str, Any], list[str]]:
    if player.current_place != "Стадион":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Арена находится на остановке «Стадион»",
        )
    if player.health < 20:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Слишком мало здоровья для боя (нужно от 20 ❤️)",
        )
    challenger = next((c for c in ARENA_CHALLENGERS if c["key"] == opponent_key), None)
    if challenger is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Соперник не найден")

    now = _utc_now()
    cd = (
        await db.execute(
            select(UserCooldown).where(
                UserCooldown.user_id == player.telegram_id,
                UserCooldown.action_key == "arena",
            )
        )
    ).scalar_one_or_none()
    if cd and _ensure_aware(cd.ready_at) > now:
        rem = int((_ensure_aware(cd.ready_at) - now).total_seconds())
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Перерыв между боями на Арене: ещё {rem} сек.",
        )

    next_ready = now + timedelta(seconds=90)
    if cd is None:
        db.add(UserCooldown(user_id=player.telegram_id, action_key="arena", ready_at=next_ready))
    else:
        cd.ready_at = next_ready

    inv = await get_inventory_map(db, player.telegram_id)
    win_chance = 0.68 - (challenger["power"] - 1) * 0.14
    if inv.get("gun", 0) > 0:
        win_chance += 0.10
    if inv.get("vest", 0) > 0:
        win_chance += 0.10
    if inv.get("ninja", 0) > 0:
        win_chance += 0.12
    # Tactical RPS flavor bonus against opponent archetypes
    if (
        (opponent_key == "street_cat" and stance == "guard")
        or (opponent_key == "raccoon_ninja" and stance == "trick")
        or (opponent_key == "owl_master" and stance == "strike")
    ):
        win_chance += 0.12
    win_chance = min(0.92, max(0.25, win_chance))

    won = random.random() < win_chance
    events: list[str] = []
    medal_won: str | None = None

    if won:
        reward = challenger["reward"]
        player.balance += reward
        await award_xp(db, player, challenger["xp"])
        player.last_fight_at = now
        events.append(
            f"🥊 Победа над «{challenger['name']}»! Приз: +${reward}, +{challenger['xp']} XP"
        )
        if random.random() < challenger["medal_chance"]:
            mkey = challenger["medal"]
            await add_inventory_item(db, player.telegram_id, mkey, 1)
            medal_won = ITEMS[mkey].ru_name
            events.append(f"🏅 Получена награда Арены: {ITEMS[mkey].emoji} {medal_won}!")
        if challenger["power"] == 3:
            record_life_event(
                db, None, "city", f"🏟 {player.nickname} одолел Сову-Магистра на Живополис-Арене!"
            )
    else:
        dmg = random.randint(10, 22)
        if inv.get("vest", 0) > 0:
            dmg = max(4, dmg // 2)
        player.health = max(5, player.health - dmg)
        await award_xp(db, player, 1)
        player.last_fight_at = now
        events.append(
            f"😵 Соперник «{challenger['name']}» оказался хитрее (-{dmg} ❤️, +1 XP за стойкость)"
        )

    await advance_daily_quest(db, player.telegram_id, "work_shift", 1)
    record_life_event(db, player.telegram_id, "life", events[0])
    await db.commit()
    await db.refresh(player)
    return player, {"won": won, "medal": medal_won}, events
