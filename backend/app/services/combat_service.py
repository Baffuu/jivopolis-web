from datetime import datetime, timedelta, timezone
import random
from typing import Any, Literal

from fastapi import HTTPException, status
from sqlalchemy import desc, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from ..db.models import ArenaSeasonHistory, ArenaTowerRun, LifeEvent, StreetDuel, User
from ..game_data import ITEMS
from .city_events_service import get_active_event_key
from .notify_service import notify_player_if_enabled
from .pass_service import advance_weekly_pass
from .realtime_service import broker
from .user_service import add_inventory_item, award_xp, ensure_world_initialized, get_inventory_map

TOWER_MILESTONES: list[dict[str, Any]] = [
    {
        "floor": 3,
        "title": "Разведчик арены",
        "money": 120,
        "items": {"lootbox": 1},
        "reward_label": "+$120 и 1 лутбокс",
    },
    {
        "floor": 5,
        "title": "Бронза Башни",
        "money": 200,
        "items": {"bronze_medal": 1},
        "reward_label": "+$200 и Бронзовая медаль",
    },
    {
        "floor": 10,
        "title": "Хитрый претендент",
        "money": 450,
        "items": {"fox": 1},
        "reward_label": "+$450 и маска Лиса",
    },
    {
        "floor": 15,
        "title": "Серебряный боец",
        "money": 700,
        "items": {"silver_medal": 1},
        "reward_label": "+$700 и Серебряная медаль",
    },
    {
        "floor": 25,
        "title": "Вожак арены",
        "money": 1200,
        "items": {"gold_medal": 1, "wolf": 1},
        "reward_label": "+$1200, Золотая медаль и маска Волка",
    },
    {
        "floor": 50,
        "title": "Легенда Живополиса",
        "money": 3000,
        "items": {"robot": 1, "lootbox": 2},
        "reward_label": "+$3000, маска Робота и 2 лутбокса",
    },
]

MoveType = Literal["quick", "heavy", "guard", "trick"]
_VALID_MOVES: set[str] = {"quick", "heavy", "guard", "trick"}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def compute_fighter_profile(race: str, inv: dict[str, int]) -> dict[str, Any]:
    """Derive combat modifiers cleanly from race perks and combat gear in backpack."""
    atk = 0
    defense = 0
    trick_bonus = 0
    heavy_bonus = 0
    guard_bonus = 0
    badges: list[str] = []

    if inv.get("gun", 0) > 0:
        atk += 4
        badges.append("🔫 Пистолет (+4 атака)")
    if inv.get("knife", 0) > 0 or inv.get("pickaxe", 0) > 0 or inv.get("screwdriver", 0) > 0:
        atk += 2
        badges.append("🛠 Инструмент (+2 ближний)")
    if inv.get("vest", 0) > 0:
        defense += 5
        badges.append("🦺 Бронежилет (-5 урон)")
    if inv.get("ninja", 0) > 0:
        trick_bonus += 4
        badges.append("🥷 Ниндзя (+4 финт)")

    max_hp = 115 if race == "🐸" else 100
    crit_chance = 0.22 if race == "🐱" else 0.10
    if race == "🐶":
        heavy_bonus += 4
    elif race == "🦝":
        trick_bonus += 3
    elif race == "🦉":
        guard_bonus += 3

    return {
        "max_hp": max_hp,
        "atk_bonus": atk,
        "def_bonus": defense,
        "crit_chance": crit_chance,
        "heavy_bonus": heavy_bonus,
        "trick_bonus": trick_bonus,
        "guard_bonus": guard_bonus,
        "badges": badges,
    }


def _validate_move_energy(move: str, energy: int) -> MoveType:
    if move not in _VALID_MOVES:
        raise HTTPException(status_code=400, detail="Неизвестный приём боя")
    if move == "heavy" and energy < 2:
        raise HTTPException(
            status_code=400, detail="Для сокрушительного выпада нужно 2⚡ энергии"
        )
    if move == "trick" and energy < 1:
        raise HTTPException(status_code=400, detail="Для хитрого финта нужна 1⚡ энергия")
    return move  # type: ignore[return-value]


def _choose_bot_move(
    style: str,
    bot_energy: int,
    opp_energy: int,
    rng: random.Random | None = None,
) -> MoveType:
    r = rng or random
    available: list[MoveType] = ["quick", "guard"]
    if bot_energy >= 1:
        available.append("trick")
    if bot_energy >= 2:
        available.append("heavy")

    weights: dict[MoveType, float] = {
        "quick": 3.0,
        "guard": 2.2,
        "heavy": 3.4 if bot_energy >= 2 else 0.0,
        "trick": 2.6 if bot_energy >= 1 else 0.0,
    }
    if style == "aggressive":
        weights["heavy"] *= 1.8
        weights["quick"] *= 1.3
    elif style == "tank":
        weights["guard"] *= 2.0
    elif style == "trickster":
        weights["trick"] *= 2.0
        if opp_energy >= 2:
            weights["trick"] *= 1.5
    if opp_energy >= 2 and "trick" in available:
        weights["trick"] += 1.2

    pop = [m for m in available]
    w = [max(0.1, weights[m]) for m in pop]
    return r.choices(pop, weights=w, k=1)[0]


_MOVE_RU: dict[MoveType, str] = {
    "quick": "👊 Быстрый удар",
    "heavy": "🔥 Сокрушительный выпад",
    "guard": "🛡 Железный блок",
    "trick": "🦊 Хитрый финт",
}


def resolve_combat_round(
    a_name: str,
    a_move: MoveType,
    a_hp: int,
    a_max_hp: int,
    a_energy: int,
    a_prof: dict[str, Any],
    b_name: str,
    b_move: MoveType,
    b_hp: int,
    b_max_hp: int,
    b_energy: int,
    b_prof: dict[str, Any],
    round_num: int,
) -> dict[str, Any]:
    """Resolve one simultaneous tactical round between two fighters."""
    a_e = a_energy - (2 if a_move == "heavy" else 1 if a_move == "trick" else 0)
    b_e = b_energy - (2 if b_move == "heavy" else 1 if b_move == "trick" else 0)
    a_e = max(0, a_e)
    b_e = max(0, b_e)

    def _roll_dmg(base: int, attacker: dict[str, Any], defender: dict[str, Any]) -> tuple[int, bool]:
        crit = random.random() < attacker["crit_chance"]
        raw = base + attacker["atk_bonus"] + random.randint(-2, 3)
        if crit:
            raw = int(raw * 1.35)
        reduced = max(3, raw - defender["def_bonus"])
        return reduced, crit

    dmg_to_b = 0
    dmg_to_a = 0
    heal_a = 0
    heal_b = 0
    note = ""

    # Determine tactical interaction matrix cleanly
    if a_move == "guard" and b_move == "guard":
        heal_a = 6 + a_prof["guard_bonus"]
        heal_b = 6 + b_prof["guard_bonus"]
        a_e = min(5, a_e + 2)
        b_e = min(5, b_e + 2)
        note = "Оба ушли в глухую оборону, восстановив силы и энергию."
    elif a_move == "trick" and b_move == "heavy":
        dmg_to_b, crit = _roll_dmg(27 + a_prof["trick_bonus"], a_prof, b_prof)
        b_e = max(0, b_e - 1)
        note = f"{a_name} ловко провалил выпад соперника и жёстко контратаковал!"
    elif b_move == "trick" and a_move == "heavy":
        dmg_to_a, crit = _roll_dmg(27 + b_prof["trick_bonus"], b_prof, a_prof)
        a_e = max(0, a_e - 1)
        note = f"{b_name} разгадал замах и наказал финтом!"
    elif a_move == "heavy" and b_move == "guard":
        dmg_to_b, _ = _roll_dmg(25 + a_prof["heavy_bonus"], a_prof, b_prof)
        note = f"{a_name} пробил блок сокрушительным ударом!"
    elif b_move == "heavy" and a_move == "guard":
        dmg_to_a, _ = _roll_dmg(25 + b_prof["heavy_bonus"], b_prof, a_prof)
        note = f"{b_name} проломил защиту мощным выпадом!"
    elif a_move == "guard" and b_move == "quick":
        dmg_to_a = max(2, 5 - a_prof["def_bonus"] // 2)
        dmg_to_b = 6 + a_prof["guard_bonus"]
        heal_a = 6 + a_prof["guard_bonus"]
        a_e = min(5, a_e + 2)
        b_e = min(5, b_e + 1)
        note = f"{a_name} отразил быстрый наскок щитом и огрызнулся!"
    elif b_move == "guard" and a_move == "quick":
        dmg_to_b = max(2, 5 - b_prof["def_bonus"] // 2)
        dmg_to_a = 6 + b_prof["guard_bonus"]
        heal_b = 6 + b_prof["guard_bonus"]
        b_e = min(5, b_e + 2)
        a_e = min(5, a_e + 1)
        note = f"{b_name} поймал атаку в блок и контратаковал!"
    else:
        # Resolve side A -> B
        if a_move == "quick":
            base_a = 21 if b_move == "trick" else 17
            dmg_to_b, _ = _roll_dmg(base_a, a_prof, b_prof)
            a_e = min(5, a_e + 1)
        elif a_move == "heavy":
            dmg_to_b, _ = _roll_dmg(31 + a_prof["heavy_bonus"], a_prof, b_prof)
        elif a_move == "trick":
            base_t = 14 if b_move == "guard" else 12
            dmg_to_b, _ = _roll_dmg(base_t + a_prof["trick_bonus"], a_prof, b_prof)
        elif a_move == "guard":
            heal_a = 3 if b_move == "trick" else 6 + a_prof["guard_bonus"]
            a_e = min(5, a_e + 1 if b_move == "trick" else a_e + 2)

        # Resolve side B -> A
        if b_move == "quick":
            base_b = 21 if a_move == "trick" else 17
            dmg_to_a, _ = _roll_dmg(base_b, b_prof, a_prof)
            b_e = min(5, b_e + 1)
        elif b_move == "heavy":
            dmg_to_a, _ = _roll_dmg(31 + b_prof["heavy_bonus"], b_prof, a_prof)
        elif b_move == "trick":
            base_tb = 14 if a_move == "guard" else 12
            dmg_to_a, _ = _roll_dmg(base_tb + b_prof["trick_bonus"], b_prof, a_prof)
        elif b_move == "guard":
            heal_b = 3 if a_move == "trick" else 6 + b_prof["guard_bonus"]
            b_e = min(5, b_e + 1 if a_move == "trick" else b_e + 2)

        if a_move == "quick" and b_move == "trick":
            note = f"{a_name} сбил хитрый финт быстрым ударом!"
        elif b_move == "quick" and a_move == "trick":
            note = f"{b_name} перехватил финт быстрым ударом!"
        else:
            note = "Жёсткий размен ударами на встречных курсах!"

    next_a_hp = max(0, min(a_max_hp, a_hp + heal_a - dmg_to_a))
    next_b_hp = max(0, min(b_max_hp, b_hp + heal_b - dmg_to_b))
    line = (
        f"Р.{round_num}: {_MOVE_RU[a_move]} vs {_MOVE_RU[b_move]} · "
        f"{note} ({a_name}: -{dmg_to_a}/+{heal_a} ❤️, {b_name}: -{dmg_to_b}/+{heal_b} ❤️)"
    )
    return {
        "a_hp": next_a_hp,
        "b_hp": next_b_hp,
        "a_energy": a_e,
        "b_energy": b_e,
        "dmg_to_a": dmg_to_a,
        "dmg_to_b": dmg_to_b,
        "line": line,
    }


# ---------------------------------------------------------------------------
# Infinite Arena Tower ("Башня Бойцов") + Leaderboard
# ---------------------------------------------------------------------------

_TOWER_ADJECTIVES = [
    "Железный",
    "Неуловимый",
    "Бешеный",
    "Ночной",
    "Стремительный",
    "Яростный",
    "Сумрачный",
    "Топазный",
    "Уличный",
    "Грозный",
    "Легендарный",
    "Стальной",
]
_TOWER_NOUNS: dict[str, tuple[str, str]] = {
    "🐱": ("Кот", "🐱"),
    "🐶": ("Пёс", "🐶"),
    "🦝": ("Енот", "🦝"),
    "🐸": ("Жаб", "🐸"),
    "🦉": ("Филин", "🦉"),
}
_TOWER_PLACES = [
    "с Котайского завода",
    "с Вокзальной",
    "с Морского причала",
    "из Тёмного переулка",
    "из Борисова",
    "с Площади Админов",
    "из Старокотая",
    "с Глинянки",
]
_STYLE_LABELS = {
    "aggressive": "Любит сокрушительные выпады (уязвим к финту)",
    "tank": "Копит энергию в глухом блоке (пробивается выпадом)",
    "trickster": "Ловит на контратаках-финтах (сбивается быстрым ударом)",
}


def generate_tower_enemy(floor: int, seed_val: int) -> dict[str, Any]:
    rng = random.Random(seed_val)
    is_boss = floor % 5 == 0
    race = rng.choice(list(_TOWER_NOUNS.keys()))
    noun, emoji = _TOWER_NOUNS[race]
    adj = rng.choice(_TOWER_ADJECTIVES)
    origin = rng.choice(_TOWER_PLACES)
    style = rng.choice(["aggressive", "tank", "trickster"])
    max_hp = 66 + floor * 14 + (32 if is_boss else 0)
    atk = (floor - 1) * 2 + (4 if is_boss else 0)
    title = (
        f"👑 Босс {floor} этажа · Страж Башни"
        if is_boss
        else f"Боец {floor} этажа"
    )
    name = (
        f"👑 Чемпион {adj} {noun} {origin}"
        if is_boss
        else f"{adj} {noun} {origin}"
    )
    return {
        "floor": floor,
        "name": name,
        "emoji": emoji,
        "race": race,
        "title": title,
        "style": style,
        "style_hint": _STYLE_LABELS[style],
        "is_boss": is_boss,
        "hp": max_hp,
        "max_hp": max_hp,
        "atk": atk,
        "energy": 2 if is_boss else 1,
    }


def _serialize_tower_run(run: ArenaTowerRun | None, player: User) -> dict[str, Any] | None:
    if run is None:
        return None
    return {
        "floor": run.floor,
        "round_num": run.round_num,
        "enemy_name": run.enemy_name,
        "enemy_emoji": run.enemy_emoji,
        "enemy_race": run.enemy_race,
        "enemy_title": run.enemy_title,
        "enemy_style": run.enemy_style,
        "enemy_style_hint": _STYLE_LABELS.get(run.enemy_style, ""),
        "enemy_is_boss": run.enemy_is_boss,
        "enemy_hp": run.enemy_hp,
        "enemy_max_hp": run.enemy_max_hp,
        "enemy_atk": run.enemy_atk,
        "enemy_energy": run.enemy_energy,
        "player_hp": run.player_hp,
        "player_max_hp": run.player_max_hp,
        "player_energy": run.player_energy,
        "log": list(run.log_json or []),
        "player_race": player.race,
    }


async def get_tower_leaderboard(
    db: AsyncSession, limit: int = 20
) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(User)
            .where(User.is_banned.is_(False), User.tower_best_floor > 0)
            .order_by(desc(User.tower_best_floor), desc(User.tower_floor), desc(User.level))
            .limit(limit)
        )
    ).scalars().all()
    out: list[dict[str, Any]] = []
    for idx, u in enumerate(rows, start=1):
        mask_emoji = (
            ITEMS[u.mask_item_key].emoji
            if u.mask_item_key and u.mask_item_key in ITEMS
            else None
        )
        out.append(
            {
                "place": idx,
                "telegram_id": u.telegram_id,
                "nickname": u.nickname,
                "race": u.race,
                "display_emoji": mask_emoji or u.race,
                "photo_file_id": u.photo_file_id,
                "level": u.level,
                "tower_best_floor": u.tower_best_floor,
                "tower_floor": u.tower_floor,
            }
        )
    return out


async def get_tower_overview(db: AsyncSession, player: User) -> dict[str, Any]:
    run = await db.get(ArenaTowerRun, player.telegram_id)
    inv = await get_inventory_map(db, player.telegram_id)
    prof = compute_fighter_profile(player.race, inv)
    leaderboard = await get_tower_leaderboard(db)
    world = await ensure_world_initialized(db)
    arena_bonus = 1.35 if get_active_event_key(world) == "arena_hype" else 1.0
    floor = max(1, player.tower_floor)
    is_boss = floor % 5 == 0
    claimed_set = {int(x) for x in (player.tower_claimed_milestones or [])}
    milestones = [
        {
            "floor": m["floor"],
            "title": m["title"],
            "reward_label": m["reward_label"],
            "money": m["money"],
            "items": m["items"],
            "unlocked": player.tower_best_floor >= m["floor"],
            "claimed": m["floor"] in claimed_set,
        }
        for m in TOWER_MILESTONES
    ]
    return {
        "at_arena": player.current_place == "Стадион",
        "arena_season": getattr(world, "arena_season", 1) or 1,
        "tower_floor": floor,
        "tower_best_floor": player.tower_best_floor,
        "tower_hp": max(20, min(prof["max_hp"], player.tower_hp)) if floor > 1 else prof["max_hp"],
        "tower_max_hp": prof["max_hp"],
        "tower_run_wins": player.tower_run_wins,
        "next_reward_money": int(round((35 + floor * 18 + (65 if is_boss else 0)) * arena_bonus)),
        "next_reward_xp": 2 + (floor // 3) + (3 if is_boss else 0),
        "next_is_boss": is_boss,
        "event_bonus_active": arena_bonus > 1.0,
        "badges": prof["badges"],
        "milestones": milestones,
        "active_run": _serialize_tower_run(run, player),
        "leaderboard": leaderboard,
        "season_history": await get_tower_season_history(db, limit=10),
    }


async def get_tower_season_history(
    db: AsyncSession, limit: int = 12
) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(ArenaSeasonHistory)
            .order_by(desc(ArenaSeasonHistory.season))
            .limit(limit)
        )
    ).scalars().all()
    return [
        {
            "season": r.season,
            "finished_at": _ensure_aware(r.finished_at).isoformat(),
            "winners": list(r.winners_json or []),
        }
        for r in rows
    ]


async def start_tower_floor_fight(
    db: AsyncSession, player: User
) -> tuple[User, dict[str, Any], list[str]]:
    if player.current_place != "Стадион":
        raise HTTPException(status_code=400, detail="Башня Арены находится на остановке «Стадион»")
    if player.health < 20:
        raise HTTPException(status_code=400, detail="Нужно минимум 20 ❤️ здоровья для входа в Башню")

    existing = await db.get(ArenaTowerRun, player.telegram_id)
    if existing is not None:
        return player, await get_tower_overview(db, player), [f"Бой на {existing.floor} этаже уже идёт!"]

    floor = max(1, player.tower_floor)
    inv = await get_inventory_map(db, player.telegram_id)
    prof = compute_fighter_profile(player.race, inv)
    start_hp = prof["max_hp"] if floor == 1 else max(25, min(prof["max_hp"], player.tower_hp))
    player.tower_hp = start_hp

    seed_val = random.randint(1, 2_000_000_000)
    enemy = generate_tower_enemy(floor, seed_val)
    run = ArenaTowerRun(
        user_id=player.telegram_id,
        floor=floor,
        enemy_name=enemy["name"],
        enemy_emoji=enemy["emoji"],
        enemy_race=enemy["race"],
        enemy_title=enemy["title"],
        enemy_style=enemy["style"],
        enemy_is_boss=enemy["is_boss"],
        enemy_hp=enemy["hp"],
        enemy_max_hp=enemy["max_hp"],
        enemy_atk=enemy["atk"],
        enemy_energy=enemy["energy"],
        player_hp=start_hp,
        player_max_hp=prof["max_hp"],
        player_energy=2,
        round_num=1,
        log_json=[f"🗼 Этаж {floor}: на ринг выходит {enemy['name']} ({enemy['style_hint']})!"],
    )
    db.add(run)
    await db.commit()
    await db.refresh(player)
    return player, await get_tower_overview(db, player), [f"🗼 Начат бой на {floor} этаже Башни!"]


async def play_tower_turn(
    db: AsyncSession, player: User, move_raw: str
) -> tuple[User, dict[str, Any], list[str]]:
    if player.current_place != "Стадион":
        raise HTTPException(status_code=400, detail="Вернитесь на «Стадион», чтобы продолжить бой")

    run = await db.get(ArenaTowerRun, player.telegram_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Активный бой на этаже не найден — начните этаж")

    move = _validate_move_energy(move_raw, run.player_energy)
    inv = await get_inventory_map(db, player.telegram_id)
    p_prof = compute_fighter_profile(player.race, inv)
    b_prof = {
        "atk_bonus": run.enemy_atk,
        "def_bonus": run.floor // 2 + (3 if run.enemy_is_boss else 0),
        "crit_chance": 0.16 if run.enemy_is_boss else 0.08,
        "heavy_bonus": 4 if run.enemy_style == "aggressive" else 0,
        "trick_bonus": 4 if run.enemy_style == "trickster" else 0,
        "guard_bonus": 3 if run.enemy_style == "tank" else 0,
    }
    bot_move = _choose_bot_move(run.enemy_style, run.enemy_energy, run.player_energy)
    res = resolve_combat_round(
        a_name=player.nickname,
        a_move=move,
        a_hp=run.player_hp,
        a_max_hp=run.player_max_hp,
        a_energy=run.player_energy,
        a_prof=p_prof,
        b_name=run.enemy_name,
        b_move=bot_move,
        b_hp=run.enemy_hp,
        b_max_hp=run.enemy_max_hp,
        b_energy=run.enemy_energy,
        b_prof=b_prof,
        round_num=run.round_num,
    )

    run.player_hp = res["a_hp"]
    run.enemy_hp = res["b_hp"]
    run.player_energy = res["a_energy"]
    run.enemy_energy = res["b_energy"]
    run.round_num += 1
    logs = list(run.log_json or [])
    logs.append(res["line"])
    run.log_json = logs[-14:]
    flag_modified(run, "log_json")

    events: list[str] = []
    outcome: Literal["ongoing", "won", "lost"] = "ongoing"
    timed_cap_reached = run.round_num > 15 and run.player_hp > 0 and run.enemy_hp > 0

    bot_defeated = run.enemy_hp <= 0 or (
        timed_cap_reached and (run.player_hp / max(1, run.player_max_hp)) >= (run.enemy_hp / max(1, run.enemy_max_hp))
    )
    player_defeated = not bot_defeated and (run.player_hp <= 0 or timed_cap_reached)

    if bot_defeated:
        outcome = "won"
        cleared = run.floor
        world = await ensure_world_initialized(db)
        arena_bonus = 1.35 if get_active_event_key(world) == "arena_hype" else 1.0
        ending_key = getattr(player, "story_ending_key", None)
        destroy_mult = 1.15 if ending_key == "destroy" else 1.0
        reward = int(round((35 + cleared * 18 + (65 if run.enemy_is_boss else 0)) * arena_bonus * destroy_mult))
        xp_gain = 2 + (cleared // 3) + (3 if run.enemy_is_boss else 0) + (1 if ending_key == "secret" else 0)
        player.balance += reward
        await award_xp(db, player, xp_gain)

        prev_best = player.tower_best_floor
        player.tower_best_floor = max(prev_best, cleared)
        player.tower_floor = cleared + 1
        player.tower_run_wins += 1
        # Carry over combat HP with post-floor bandage recovery
        player.tower_hp = min(run.player_max_hp, max(25, run.player_hp + 35))
        player.last_fight_at = _utc_now()

        bonus_note = " (🔥 ивент +35%!)" if arena_bonus > 1.0 else ""
        events.append(
            f"🏆 Этаж {cleared} зачищен! Приз: +${reward}{bonus_note}, +{xp_gain} XP. Доступен {player.tower_floor} этаж!"
        )
        if run.enemy_is_boss:
            await add_inventory_item(db, player.telegram_id, "lootbox", 1)
            events.append("📦 Бонус за босса этажа: Лутбокс!")
            if cleared > prev_best:
                db.add(
                    LifeEvent(
                        user_id=None,
                        category="city",
                        text=f"🗼 {player.nickname} прошёл {cleared}-й этаж Башни Живополиса!",
                    )
                )
        elif cleared > prev_best and cleared in {1, 3, 7} or (cleared > prev_best and cleared % 10 == 0):
            events.append(f"⭐ Новый личный рекорд Башни: {cleared} этаж!")

        # Grant one-time milestone trophies & masks cleanly
        claimed_list = list(player.tower_claimed_milestones or [])
        claimed_set = {int(x) for x in claimed_list}
        for ms in TOWER_MILESTONES:
            if cleared >= ms["floor"] and ms["floor"] not in claimed_set:
                claimed_set.add(ms["floor"])
                claimed_list.append(ms["floor"])
                player.balance += int(ms["money"])
                for item_k, qty in ms["items"].items():
                    await add_inventory_item(db, player.telegram_id, item_k, int(qty))
                events.append(
                    f"🏅 Трофей Башни ({ms['floor']} эт.): «{ms['title']}» — {ms['reward_label']}!"
                )
                if ms["floor"] >= 10:
                    db.add(
                        LifeEvent(
                            user_id=None,
                            category="city",
                            text=f"🏅 {player.nickname} взял трофей «{ms['title']}» ({ms['floor']} эт. Башни)!",
                        )
                    )
        player.tower_claimed_milestones = sorted(claimed_set)
        flag_modified(player, "tower_claimed_milestones")

        from .life_service import advance_daily_quest
        from .clan_service import advance_clan_weekly_goal

        await advance_daily_quest(db, player.telegram_id, "work_shift", 1)
        await advance_weekly_pass(db, player.telegram_id, "combat", 1)
        await advance_clan_weekly_goal(
            db, player.clan_id, "tower_wins", 1, points=20 if run.enemy_is_boss else 10
        )
        await db.delete(run)
    elif player_defeated:
        outcome = "lost"
        failed_floor = run.floor
        enemy_name = run.enemy_name
        player.tower_floor = 1
        player.tower_run_wins = 0
        player.tower_hp = p_prof["max_hp"]
        player.health = max(15, player.health - 10)
        await award_xp(db, player, 1)
        player.last_fight_at = _utc_now()
        events.append(
            f"💀 Поражение на {failed_floor} этаже от «{enemy_name}»! Вы сброшены на 1-й этаж (-10 ❤️, +1 XP)."
        )
        db.add(LifeEvent(user_id=player.telegram_id, category="life", text=events[0]))
        await db.delete(run)

    await db.commit()
    await db.refresh(player)
    overview = await get_tower_overview(db, player)
    overview["last_outcome"] = outcome
    overview["last_round_line"] = res["line"]
    return player, overview, events


async def finish_arena_tower_season(db: AsyncSession) -> dict[str, Any]:
    """Award Top 3 Tower climbers, announce winners, reset floors, and start next season."""
    world = await ensure_world_initialized(db)
    season = getattr(world, "arena_season", 1) or 1
    top3 = (
        await db.execute(
            select(User)
            .where(User.is_banned.is_(False), User.tower_best_floor > 0)
            .order_by(desc(User.tower_best_floor), desc(User.tower_floor), desc(User.level))
            .limit(3)
        )
    ).scalars().all()

    prizes = [
        (1500, {"gold_medal": 1, "lootbox": 2}, "🥇"),
        (900, {"silver_medal": 1, "lootbox": 1}, "🥈"),
        (500, {"bronze_medal": 1}, "🥉"),
    ]
    summary_parts: list[str] = []
    winners_archive: list[dict[str, Any]] = []
    for idx, winner in enumerate(top3):
        cash, items, medal = prizes[idx]
        winner.balance += cash
        for item_k, qty in items.items():
            await add_inventory_item(db, winner.telegram_id, item_k, qty)
        summary_parts.append(f"{medal} {winner.nickname} ({winner.tower_best_floor} эт., +${cash})")
        winners_archive.append(
            {
                "place": idx + 1,
                "telegram_id": winner.telegram_id,
                "nickname": winner.nickname,
                "race": winner.race,
                "best_floor": winner.tower_best_floor,
                "reward_cash": cash,
            }
        )
        await notify_player_if_enabled(
            winner,
            f"🏆 Итоги Сезона {season} Башни арены: вы заняли #{idx + 1} место ({winner.tower_best_floor} эт.) и получили +${cash}!",
        )

    existing_hist = (
        await db.execute(
            select(ArenaSeasonHistory).where(ArenaSeasonHistory.season == season)
        )
    ).scalar_one_or_none()
    if existing_hist is None:
        db.add(
            ArenaSeasonHistory(
                season=season,
                winners_json=winners_archive,
            )
        )

    # Reset all players' tower progress for fresh season competition
    all_users = (await db.execute(select(User))).scalars().all()
    for u in all_users:
        u.tower_floor = 1
        u.tower_best_floor = 0
        u.tower_run_wins = 0
    all_runs = (await db.execute(select(ArenaTowerRun))).scalars().all()
    for r in all_runs:
        await db.delete(r)

    world.arena_season = season + 1
    if summary_parts:
        db.add(
            LifeEvent(
                user_id=None,
                category="city",
                text=f"🏆 Сезон {season} Башни арены завершён! Призёры: {', '.join(summary_parts)}. Стартовал Сезон {season + 1}!",
            )
        )
    else:
        db.add(
            LifeEvent(
                user_id=None,
                category="city",
                text=f"🏆 Стартовал Сезон {season + 1} Башни арены — выходите на ринг за трофеями!",
            )
        )
    await db.commit()
    broker.publish_global(
        "chronicle_update", {"kind": "tower_season", "new_season": season + 1}
    )
    return {
        "finished_season": season,
        "new_season": season + 1,
        "winners": summary_parts,
    }


# ---------------------------------------------------------------------------
# Same-Street PvP Tactical Duels ("Уличные дуэли")
# ---------------------------------------------------------------------------


async def _serialize_duel(db: AsyncSession, duel: StreetDuel) -> dict[str, Any]:
    challenger = await db.get(User, duel.challenger_id)
    opponent = await db.get(User, duel.opponent_id)
    now = _utc_now()
    elapsed = int((now - _ensure_aware(duel.turn_updated_at)).total_seconds())
    return {
        "id": duel.id,
        "place": duel.place,
        "stake": duel.stake,
        "status": duel.status,
        "round_num": duel.round_num,
        "winner_id": duel.winner_id,
        "seconds_since_turn": max(0, elapsed),
        "can_force_timeout": duel.status == "active" and elapsed >= 25,
        "log": list(duel.log_json or []),
        "challenger": {
            "telegram_id": duel.challenger_id,
            "nickname": challenger.nickname if challenger else str(duel.challenger_id),
            "race": challenger.race if challenger else "🐱",
            "hp": duel.c_hp,
            "max_hp": duel.c_max_hp,
            "energy": duel.c_energy,
            "moved": duel.c_move is not None,
        },
        "opponent": {
            "telegram_id": duel.opponent_id,
            "nickname": opponent.nickname if opponent else str(duel.opponent_id),
            "race": opponent.race if opponent else "🐶",
            "hp": duel.o_hp,
            "max_hp": duel.o_max_hp,
            "energy": duel.o_energy,
            "moved": duel.o_move is not None,
        },
    }


async def _expire_stale_pending_duels(db: AsyncSession) -> None:
    cutoff = _utc_now() - timedelta(minutes=10)
    stale = (
        await db.execute(
            select(StreetDuel).where(
                StreetDuel.status == "pending",
                StreetDuel.created_at < cutoff,
            )
        )
    ).scalars().all()
    if not stale:
        return
    for d in stale:
        d.status = "expired"
        if d.stake > 0:
            if ch := await db.get(User, d.challenger_id):
                ch.balance += d.stake
    await db.commit()


async def list_player_duels(db: AsyncSession, player: User) -> dict[str, Any]:
    await _expire_stale_pending_duels(db)
    rows = (
        await db.execute(
            select(StreetDuel)
            .where(
                or_(
                    StreetDuel.challenger_id == player.telegram_id,
                    StreetDuel.opponent_id == player.telegram_id,
                )
            )
            .order_by(desc(StreetDuel.id))
            .limit(12)
        )
    ).scalars().all()

    active_duel = next((d for d in rows if d.status in ("pending", "active")), None)
    recent = [await _serialize_duel(db, d) for d in rows if d.status not in ("pending", "active")][:6]
    return {
        "active": await _serialize_duel(db, active_duel) if active_duel else None,
        "recent": recent,
    }


async def challenge_street_duel(
    db: AsyncSession, challenger: User, target_id: int, stake: int = 0
) -> tuple[User, dict[str, Any], list[str]]:
    await _expire_stale_pending_duels(db)
    now = _utc_now()
    if target_id == challenger.telegram_id:
        raise HTTPException(status_code=400, detail="Нельзя вызвать самого себя на дуэль")
    if stake < 0 or stake > 5000:
        raise HTTPException(status_code=400, detail="Ставка на дуэль: от $0 до $5 000")
    if challenger.travel_destination and challenger.travel_finishes_at and _ensure_aware(challenger.travel_finishes_at) > now:
        raise HTTPException(status_code=400, detail="Нельзя вызывать на дуэль во время поездки")
    if challenger.health < 15:
        raise HTTPException(status_code=400, detail="Слишком мало здоровья (нужно от 15 ❤️)")

    target = await db.get(User, target_id)
    if target is None or target.is_banned:
        raise HTTPException(status_code=404, detail="Игрок не найден")
    if target.profile_type == "private":
        raise HTTPException(status_code=400, detail="Игрок скрыл профиль в приватном режиме")
    if target.current_place != challenger.current_place:
        raise HTTPException(
            status_code=400,
            detail=f"Дуэль возможна только на одной улице! Вы на «{challenger.current_place}», а {target.nickname} на «{target.current_place}».",
        )
    if target.travel_destination and target.travel_finishes_at and _ensure_aware(target.travel_finishes_at) > now:
        raise HTTPException(status_code=400, detail="Соперник уже отправился в путь")
    if target.prison_until and _ensure_aware(target.prison_until) > now:
        raise HTTPException(status_code=400, detail="Соперник находится в тюрьме")
    if target.health < 15:
        raise HTTPException(status_code=400, detail="Соперник ранен и не может выйти на дуэль")

    busy_duel = (
        await db.execute(
            select(StreetDuel).where(
                StreetDuel.status.in_(["pending", "active"]),
                or_(
                    StreetDuel.challenger_id.in_([challenger.telegram_id, target_id]),
                    StreetDuel.opponent_id.in_([challenger.telegram_id, target_id]),
                ),
            )
        )
    ).scalar_one_or_none()
    if busy_duel is not None:
        raise HTTPException(
            status_code=400,
            detail="Один из бойцов уже участвует или ждёт ответа в другой дуэли",
        )

    if challenger.balance < stake:
        raise HTTPException(status_code=400, detail=f"Не хватает ${stake} для ставки")
    if target.balance < stake:
        raise HTTPException(status_code=400, detail=f"У соперника не хватает ${stake} на ставку")

    challenger.balance -= stake
    c_inv = await get_inventory_map(db, challenger.telegram_id)
    o_inv = await get_inventory_map(db, target.telegram_id)
    c_prof = compute_fighter_profile(challenger.race, c_inv)
    o_prof = compute_fighter_profile(target.race, o_inv)

    duel = StreetDuel(
        challenger_id=challenger.telegram_id,
        opponent_id=target.telegram_id,
        place=challenger.current_place,
        stake=stake,
        status="pending",
        round_num=1,
        c_hp=c_prof["max_hp"],
        c_max_hp=c_prof["max_hp"],
        c_energy=2,
        o_hp=o_prof["max_hp"],
        o_max_hp=o_prof["max_hp"],
        o_energy=2,
        log_json=[
            f"⚔️ {challenger.nickname} бросил вызов {target.nickname} на «{challenger.current_place}» (ставка: ${stake})!"
        ],
        turn_updated_at=now,
    )
    db.add(duel)
    await db.commit()
    await db.refresh(duel)
    await db.refresh(challenger)
    broker.publish_user(
        target.telegram_id,
        "duel_update",
        {
            "duel_id": duel.id,
            "status": duel.status,
            "toast": f"⚔️ {challenger.nickname} вызывает вас на дуэль ({challenger.current_place})!",
        },
    )
    broker.publish_user(
        challenger.telegram_id,
        "duel_update",
        {"duel_id": duel.id, "status": duel.status},
    )
    await notify_player_if_enabled(
        target,
        f"⚔️ {challenger.nickname} вызывает вас на дуэль на остановке «{challenger.current_place}»! Ставка: ${stake}.",
    )
    return challenger, await _serialize_duel(db, duel), [
        f"⚔️ Вызов на дуэль отправлен игроку {target.nickname} (ставка: ${stake})!"
    ]


async def respond_street_duel(
    db: AsyncSession, player: User, duel_id: int, accept: bool
) -> tuple[User, dict[str, Any], list[str]]:
    duel = await db.get(StreetDuel, duel_id)
    if duel is None:
        raise HTTPException(status_code=404, detail="Дуэль не найдена")
    if duel.status != "pending":
        raise HTTPException(status_code=400, detail="Этот вызов уже закрыт")

    challenger = await db.get(User, duel.challenger_id)
    opponent = await db.get(User, duel.opponent_id)
    if challenger is None or opponent is None:
        duel.status = "declined"
        await db.commit()
        raise HTTPException(status_code=404, detail="Участник не найден")

    # Allow challenger to cancel own pending challenge
    if player.telegram_id == duel.challenger_id:
        if accept:
            raise HTTPException(status_code=400, detail="Ждём ответа соперника")
        duel.status = "declined"
        if duel.stake > 0:
            challenger.balance += duel.stake
        duel.log_json = list(duel.log_json or []) + [f"✖ {challenger.nickname} отозвал вызов."]
        flag_modified(duel, "log_json")
        await db.commit()
        await db.refresh(player)
        broker.publish_users(
            [challenger.telegram_id, opponent.telegram_id],
            "duel_update",
            {"duel_id": duel.id, "status": duel.status},
        )
        return player, await _serialize_duel(db, duel), ["Вызов на дуэль отменён"]

    if player.telegram_id != duel.opponent_id:
        raise HTTPException(status_code=403, detail="Вы не участник этой дуэли")

    if not accept:
        duel.status = "declined"
        if duel.stake > 0:
            challenger.balance += duel.stake
        duel.log_json = list(duel.log_json or []) + [f"🏳 {opponent.nickname} отклонил дуэль."]
        flag_modified(duel, "log_json")
        await db.commit()
        await db.refresh(player)
        broker.publish_users(
            [challenger.telegram_id, opponent.telegram_id],
            "duel_update",
            {"duel_id": duel.id, "status": duel.status},
        )
        await notify_player_if_enabled(challenger, f"🏳 {opponent.nickname} отклонил ваш вызов на дуэль.")
        return player, await _serialize_duel(db, duel), ["Вы отклонили вызов на дуэль"]

    now = _utc_now()
    if challenger.current_place != duel.place or opponent.current_place != duel.place:
        duel.status = "declined"
        if duel.stake > 0:
            challenger.balance += duel.stake
        await db.commit()
        raise HTTPException(
            status_code=400,
            detail=f"Бойцы разошлись по разным остановкам — для дуэли оба должны быть на «{duel.place}»",
        )
    if opponent.balance < duel.stake:
        raise HTTPException(status_code=400, detail=f"Нужно ${duel.stake} для принятия ставки")

    opponent.balance -= duel.stake
    duel.status = "active"
    duel.round_num = 1
    duel.turn_updated_at = now
    duel.log_json = list(duel.log_json or []) + [
        f"🔥 {opponent.nickname} принял бой! Раунд 1 — выбирайте приёмы!"
    ]
    flag_modified(duel, "log_json")
    await db.commit()
    await db.refresh(player)
    broker.publish_users(
        [challenger.telegram_id, opponent.telegram_id],
        "duel_update",
        {"duel_id": duel.id, "status": duel.status},
    )
    await notify_player_if_enabled(
        challenger, f"⚔️ {opponent.nickname} принял вызов на «{duel.place}»! Сделайте первый ход."
    )
    return player, await _serialize_duel(db, duel), ["🔥 Вы приняли дуэль! Выберите первый приём."]


async def _settle_finished_duel(
    db: AsyncSession, duel: StreetDuel, challenger: User, opponent: User
) -> list[str]:
    duel.status = "finished"
    events: list[str] = []
    pot = duel.stake * 2
    if duel.c_hp <= 0 and duel.o_hp <= 0 or (
        duel.round_num > 10
        and abs((duel.c_hp / max(1, duel.c_max_hp)) - (duel.o_hp / max(1, duel.o_max_hp))) < 0.001
    ):
        duel.winner_id = None
        if duel.stake > 0:
            challenger.balance += duel.stake
            opponent.balance += duel.stake
        await award_xp(db, challenger, 4)
        await award_xp(db, opponent, 4)
        msg = f"🤝 Боевая ничья между {challenger.nickname} и {opponent.nickname} (+4 XP каждому)!"
        events.append(msg)
    else:
        c_ratio = duel.c_hp / max(1, duel.c_max_hp)
        o_ratio = duel.o_hp / max(1, duel.o_max_hp)
        c_won = duel.o_hp <= 0 or (duel.c_hp > 0 and c_ratio > o_ratio)
        winner = challenger if c_won else opponent
        loser = opponent if c_won else challenger
        duel.winner_id = winner.telegram_id
        if pot > 0:
            winner.balance += pot
        winner.duel_wins += 1
        loser.duel_losses += 1
        loser.health = max(15, loser.health - 15)
        await award_xp(db, winner, 8)
        await award_xp(db, loser, 3)
        await advance_weekly_pass(db, winner.telegram_id, "combat", 1)
        from .clan_service import advance_clan_weekly_goal

        await advance_clan_weekly_goal(db, winner.clan_id, "city_work", 1, points=12)
        prize_txt = f" (+${pot}, +8 XP)" if pot > 0 else " (+8 XP)"
        msg = f"🏆 {winner.nickname} победил {loser.nickname} в уличной дуэли на «{duel.place}»{prize_txt}!"
        events.append(msg)
        await notify_player_if_enabled(winner, msg)
        await notify_player_if_enabled(loser, f"⚔️ {msg} Вы получили +3 XP за стойкость.")

    db.add(LifeEvent(user_id=None, category="social", text=events[0]))
    logs = list(duel.log_json or [])
    logs.append(events[0])
    duel.log_json = logs[-16:]
    flag_modified(duel, "log_json")
    return events


async def submit_duel_move(
    db: AsyncSession, player: User, duel_id: int, move_raw: str, force_timeout: bool = False
) -> tuple[User, dict[str, Any], list[str]]:
    duel = await db.get(StreetDuel, duel_id)
    if duel is None:
        raise HTTPException(status_code=404, detail="Дуэль не найдена")
    if duel.status != "active":
        raise HTTPException(status_code=400, detail="Дуэль сейчас не активна")

    is_c = player.telegram_id == duel.challenger_id
    is_o = player.telegram_id == duel.opponent_id
    if not (is_c or is_o):
        raise HTTPException(status_code=403, detail="Вы не участник этой дуэли")

    challenger = await db.get(User, duel.challenger_id)
    opponent = await db.get(User, duel.opponent_id)
    if challenger is None or opponent is None:
        raise HTTPException(status_code=404, detail="Участник не найден")

    now = _utc_now()
    if force_timeout:
        my_move = duel.c_move if is_c else duel.o_move
        other_move = duel.o_move if is_c else duel.c_move
        if my_move is None:
            raise HTTPException(status_code=400, detail="Сначала выберите свой приём")
        if other_move is not None:
            pass
        else:
            elapsed = (now - _ensure_aware(duel.turn_updated_at)).total_seconds()
            if elapsed < 25:
                raise HTTPException(
                    status_code=400,
                    detail=f"Подождите ещё {max(1, int(25 - elapsed))} сек. на ответ соперника",
                )
            other_energy = duel.o_energy if is_c else duel.c_energy
            auto = _choose_bot_move("balanced", other_energy, duel.c_energy if is_c else duel.o_energy)
            if is_c:
                duel.o_move = auto
            else:
                duel.c_move = auto
    else:
        my_energy = duel.c_energy if is_c else duel.o_energy
        valid_move = _validate_move_energy(move_raw, my_energy)
        if is_c:
            if duel.c_move is not None:
                raise HTTPException(status_code=400, detail="Вы уже выбрали приём на этот раунд")
            duel.c_move = valid_move
        else:
            if duel.o_move is not None:
                raise HTTPException(status_code=400, detail="Вы уже выбрали приём на этот раунд")
            duel.o_move = valid_move
        duel.turn_updated_at = now

    events: list[str] = []
    if duel.c_move is not None and duel.o_move is not None:
        c_inv = await get_inventory_map(db, challenger.telegram_id)
        o_inv = await get_inventory_map(db, opponent.telegram_id)
        c_prof = compute_fighter_profile(challenger.race, c_inv)
        o_prof = compute_fighter_profile(opponent.race, o_inv)
        res = resolve_combat_round(
            a_name=challenger.nickname,
            a_move=duel.c_move,  # type: ignore[arg-type]
            a_hp=duel.c_hp,
            a_max_hp=duel.c_max_hp,
            a_energy=duel.c_energy,
            a_prof=c_prof,
            b_name=opponent.nickname,
            b_move=duel.o_move,  # type: ignore[arg-type]
            b_hp=duel.o_hp,
            b_max_hp=duel.o_max_hp,
            b_energy=duel.o_energy,
            b_prof=o_prof,
            round_num=duel.round_num,
        )
        duel.c_hp = res["a_hp"]
        duel.o_hp = res["b_hp"]
        duel.c_energy = res["a_energy"]
        duel.o_energy = res["b_energy"]
        duel.c_move = None
        duel.o_move = None
        duel.round_num += 1
        duel.turn_updated_at = now

        logs = list(duel.log_json or [])
        logs.append(res["line"])
        duel.log_json = logs[-16:]
        flag_modified(duel, "log_json")
        events.append(res["line"])

        if duel.c_hp <= 0 or duel.o_hp <= 0 or duel.round_num > 10:
            events.extend(await _settle_finished_duel(db, duel, challenger, opponent))
    else:
        events.append("⚡ Приём зафиксирован — ждём ход соперника!")

    await db.commit()
    await db.refresh(player)
    broker.publish_users(
        [challenger.telegram_id, opponent.telegram_id],
        "duel_update",
        {"duel_id": duel.id, "status": duel.status, "round_num": duel.round_num},
    )
    if duel.status == "finished":
        broker.publish_global("chronicle_update", {"kind": "duel_finished"})
    return player, await _serialize_duel(db, duel), events
