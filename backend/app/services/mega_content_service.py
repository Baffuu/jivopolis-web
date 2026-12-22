"""Mega content pack: Co-op Raid Boss, Black Market, Blackjack 21, Archive Memory, Careers, Home Garden & Buffs, Lottery 19:45 & Arc 3."""

from datetime import datetime, timedelta, timezone
import random
from typing import Any

from fastapi import HTTPException
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from ..db.models import (
    CityRaidBoss,
    DailyQuestState,
    ExpressRaceScore,
    LotteryHistory,
    LotteryTicket,
    MinigameSession,
    PlayerBounty,
    User,
    UserCareer,
    UserCooldown,
    UserGarden,
    UserStoryState,
)
from ..game_data import ITEMS, RESOURCES
from ..game_data.arc3 import ARC3_CHAPTERS, ARC3_ORDER
from ..game_data.story import STORY_NPCS
from .club_service import has_pass_1945
from .life_service import record_life_event
from .pass_service import advance_weekly_pass
from .realtime_service import broker
from .user_service import add_inventory_item, award_xp, get_inventory_map


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _today_key() -> str:
    return _utc_now().strftime("%Y-%m-%d")


def _ensure_aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _has_active_buff(player: User, buff_key: str, now: datetime | None = None) -> bool:
    ref = now or _utc_now()
    until = getattr(player, "active_buff_until", None)
    if not until or getattr(player, "active_buff_key", None) != buff_key:
        return False
    return _ensure_aware(until) > ref


def _income_mult(player: User) -> float:
    m = 1.10 if has_pass_1945(player) else 1.0
    if _has_active_buff(player, "income_15"):
        m += 0.15
    return m


# ---------------------------------------------------------------------------
# 1. Cooperative City Raid Boss
# ---------------------------------------------------------------------------

RAID_BOSSES = [
    {"key": "mecha_raccoon", "name": "Меха-Енот 3000", "emoji": "🤖", "place": "Вокзальная", "max_hp": 1200},
    {"key": "giant_pigeon", "name": "Гигантский Голубь ТЦ МиГ", "emoji": "🕊", "place": "ТЦ МиГ", "max_hp": 1350},
    {"key": "snow_yeti", "name": "Снежный Йети Котая", "emoji": "🦍", "place": "Стадион", "max_hp": 1500},
]

RAID_MOVES: dict[str, dict[str, Any]] = {
    "quick": {"label": "Быстрый", "min": 42, "max": 68, "hp_cost": 4},
    "heavy": {"label": "Выпад", "min": 75, "max": 115, "hp_cost": 9},
    "trick": {"label": "Финт", "min": 55, "max": 130, "hp_cost": 6},
    "guard": {"label": "Блок-удар", "min": 32, "max": 52, "hp_cost": 0},
}


async def _ensure_raid_boss(db: AsyncSession) -> CityRaidBoss:
    day_key = _today_key()
    boss = await db.get(CityRaidBoss, day_key)
    if boss is None:
        seed = sum(ord(ch) for ch in day_key)
        bdef = RAID_BOSSES[seed % len(RAID_BOSSES)]
        boss = CityRaidBoss(
            day_key=day_key,
            boss_key=bdef["key"],
            name=bdef["name"],
            emoji=bdef["emoji"],
            place=bdef["place"],
            hp=bdef["max_hp"],
            max_hp=bdef["max_hp"],
            damage_json={},
            log_json=[f"🚨 На «{bdef['place']}» замечен рейд-босс: {bdef['name']}!"],
        )
        db.add(boss)
        await db.commit()
        await db.refresh(boss)
    return boss


def _serialize_raid(boss: CityRaidBoss, viewer_id: int) -> dict[str, Any]:
    dmg_map = boss.damage_json or {}
    board = sorted(
        [
            {
                "user_id": int(uid),
                "nickname": info.get("nickname", "Житель"),
                "race": info.get("race", "🐱"),
                "damage": int(info.get("damage", 0)),
                "hits": int(info.get("hits", 0)),
            }
            for uid, info in dmg_map.items()
        ],
        key=lambda x: x["damage"],
        reverse=True,
    )
    mine = dmg_map.get(str(viewer_id), {})
    hits_used = int(mine.get("hits", 0))
    return {
        "day_key": boss.day_key,
        "boss_key": boss.boss_key,
        "name": boss.name,
        "emoji": boss.emoji,
        "place": boss.place,
        "hp": max(0, boss.hp),
        "max_hp": boss.max_hp,
        "defeated": boss.defeated,
        "my_damage": int(mine.get("damage", 0)),
        "my_hits": hits_used,
        "max_hits": 6,
        "hits_left": max(0, 6 - hits_used),
        "leaderboard": board[:10],
        "log": list(boss.log_json or [])[-8:],
    }


async def get_raid_boss(db: AsyncSession, player: User) -> dict[str, Any]:
    boss = await _ensure_raid_boss(db)
    return _serialize_raid(boss, player.telegram_id)


async def attack_raid_boss(
    db: AsyncSession, player: User, move: str
) -> tuple[User, dict[str, Any], list[str]]:
    if move not in RAID_MOVES:
        raise HTTPException(status_code=400, detail="Неизвестный приём")
    boss = await _ensure_raid_boss(db)
    if boss.defeated:
        raise HTTPException(status_code=400, detail="Босс уже побеждён — новый появится завтра!")
    if player.health < 15:
        raise HTTPException(status_code=400, detail="Мало здоровья (нужно хотя бы 15 HP)")

    dmg_map = dict(boss.damage_json or {})
    entry = dict(dmg_map.get(str(player.telegram_id), {"nickname": player.nickname, "race": player.race, "damage": 0, "hits": 0}))
    if int(entry["hits"]) >= 6:
        raise HTTPException(status_code=400, detail="Вы уже использовали все 6 атак по боссу сегодня")

    mdef = RAID_MOVES[move]
    raw_dmg = random.randint(mdef["min"], mdef["max"])
    if _has_active_buff(player, "raid_25"):
        raw_dmg = int(round(raw_dmg * 1.25))
    career = await db.get(UserCareer, player.telegram_id)
    if career and career.career_key == "guard":
        raw_dmg = int(round(raw_dmg * (1.0 + 0.05 * career.level)))
    if getattr(player, "gear_tool_key", None) == "pickaxe":
        raw_dmg = int(round(raw_dmg * 1.10))
    if getattr(player, "gear_charm_key", None) == "gold_medal":
        raw_dmg = int(round(raw_dmg * 1.12))
    dmg = min(raw_dmg, boss.hp)

    boss.hp = max(0, boss.hp - dmg)
    hp_loss = int(mdef["hp_cost"])
    if getattr(player, "gear_charm_key", None) == "silver_medal" and hp_loss > 0:
        hp_loss = max(1, hp_loss - 2)
    player.health = max(1, player.health - hp_loss)
    entry["nickname"] = player.nickname
    entry["race"] = player.race
    entry["damage"] = int(entry["damage"]) + dmg
    entry["hits"] = int(entry["hits"]) + 1
    dmg_map[str(player.telegram_id)] = entry
    boss.damage_json = dmg_map
    flag_modified(boss, "damage_json")

    log = list(boss.log_json or [])
    log.append(f"{player.race} {player.nickname} ({mdef['label']}): -{dmg} HP боссу")
    events: list[str] = [f"💥 Вы нанесли {dmg} урона «{boss.name}»!"]

    # Instant participation reward
    hit_cash = int(round(random.randint(12, 22) * _income_mult(player)))
    player.balance += hit_cash
    xp_gain = 4 + (1 if _has_active_buff(player, "xp_10") else 0)
    await award_xp(db, player, xp_gain)
    await advance_weekly_pass(db, player.telegram_id, "combat", 1)
    await add_express_points(db, player, "raid_hits", 12)

    if boss.hp <= 0 and not boss.rewards_paid:
        boss.defeated = True
        boss.rewards_paid = True
        ranked = sorted(dmg_map.items(), key=lambda kv: int(kv[1].get("damage", 0)), reverse=True)
        total_dmg = max(1, sum(int(kv[1].get("damage", 0)) for kv in ranked))
        pool = 400
        for rank_idx, (uid_s, info) in enumerate(ranked):
            uid = int(uid_s)
            u_row = await db.get(User, uid)
            if u_row is None:
                continue
            share = max(50, int(round(pool * (int(info.get("damage", 0)) / total_dmg))))
            u_row.balance += share
            if rank_idx < 3:
                await add_inventory_item(db, uid, "lootbox", 1)
                if rank_idx == 0:
                    await add_inventory_item(db, uid, "gold_medal", 1)
            record_life_event(db, uid, "combat", f"🏆 Рейд «{boss.name}» повержен! Доля банка: +${share}")
        log.append(f"🏆 Босс побеждён! Участники разделили ${pool} и лутбоксы!")
        events.append(f"🏆 {boss.name} побеждён! Вы получили долю банка и трофей!")
        broker.publish_global("chronicle_update", {"toast": f"🏆 Рейд-босс «{boss.name}» повержен!"})

    boss.log_json = log[-16:]
    flag_modified(boss, "log_json")
    await db.commit()
    await db.refresh(player)
    return player, _serialize_raid(boss, player.telegram_id), events


# ---------------------------------------------------------------------------
# 2. Rotating Secret Black Market (2-hour windows + Hot Demand)
# ---------------------------------------------------------------------------

BM_DEAL_POOL = [
    {"item_key": "lootbox", "qty": 1, "discount": 0.30},
    {"item_key": "metrotoken", "qty": 4, "discount": 0.25},
    {"item_key": "tramtoken", "qty": 2, "discount": 0.25},
    {"item_key": "pickaxe", "qty": 3, "discount": 0.25},
    {"item_key": "pill", "qty": 1, "discount": 0.30},
    {"item_key": "fishing_rod", "qty": 2, "discount": 0.25},
]

HOT_DEMAND_POOL = [
    {"item_key": "iron"},
    {"item_key": "blue_fish"},
    {"item_key": "seashell"},
    {"item_key": "shrimp"},
    {"item_key": "apple"},
    {"item_key": "cobble"},
]


def _bm_window_key() -> tuple[str, int]:
    now = _utc_now()
    slot_2h = now.hour // 2
    next_hr = (slot_2h + 1) * 2
    end = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=next_hr - now.hour)
    return f"{now.strftime('%Y-%m-%d')}-{slot_2h:02d}", max(0, int((end - now).total_seconds()))


def _bm_items(window_key: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rng = random.Random(sum(ord(c) * (i + 1) for i, c in enumerate(window_key)))
    deals = rng.sample(BM_DEAL_POOL, 3)
    hot = rng.choice(HOT_DEMAND_POOL)
    return deals, hot


async def get_black_market(db: AsyncSession, player: User) -> dict[str, Any]:
    wkey, secs_left = _bm_window_key()
    deals, hot = _bm_items(wkey)
    inv = await get_inventory_map(db, player.telegram_id)
    career = await db.get(UserCareer, player.telegram_id)
    extra_disc = 0.05 if (career and career.career_key == "trader") else 0.0
    night_bonus = 0.05 if _utc_now().hour >= 18 or _utc_now().hour < 6 else 0.0

    qkeys = [f"bm_{wkey}_{i}" for i in range(len(deals))]
    bought_rows = (
        await db.execute(
            select(DailyQuestState).where(
                DailyQuestState.user_id == player.telegram_id,
                DailyQuestState.quest_key.in_(qkeys),
            )
        )
    ).scalars().all()
    bought_set = {r.quest_key for r in bought_rows if r.claimed}

    out_deals: list[dict[str, Any]] = []
    for i, d in enumerate(deals):
        ik = d["item_key"]
        idef = ITEMS.get(ik)
        unit_cost = max(1, idef.cost) if (idef and idef.cost > 0) else 50
        base_cost = unit_cost * int(d["qty"])
        total_disc = min(0.40, d["discount"] + extra_disc + night_bonus)
        price = max(10, int(round(base_cost * (1.0 - total_disc))))
        out_deals.append(
            {
                "slot": i,
                "item_key": ik,
                "name": idef.ru_name if idef else ik,
                "emoji": idef.emoji if idef else "📦",
                "qty": d["qty"],
                "price": price,
                "discount_pct": int(round(total_disc * 100)),
                "bought": f"bm_{wkey}_{i}" in bought_set,
            }
        )

    hik = hot["item_key"]
    hdef = ITEMS.get(hik) or RESOURCES.get(hik)
    if hik in RESOURCES:
        base_sell = max(1, RESOURCES[hik].cost)
    elif hik in ITEMS and ITEMS[hik].cost > 0:
        base_sell = max(1, int(ITEMS[hik].cost // 1.5))
    else:
        base_sell = 10
    hot_price = max(1, int(round(base_sell * 1.30)))
    return {
        "window_key": wkey,
        "seconds_left": secs_left,
        "night_bonus_active": night_bonus > 0,
        "deals": out_deals,
        "hot_demand": {
            "item_key": hik,
            "name": hdef.ru_name if hdef else hik,
            "emoji": getattr(hdef, "emoji", "⛓"),
            "price_each": hot_price,
            "have": inv.get(hik, 0),
        },
    }


async def buy_black_market_deal(
    db: AsyncSession, player: User, slot: int
) -> tuple[User, dict[str, Any], list[str]]:
    bm = await get_black_market(db, player)
    deal = next((d for d in bm["deals"] if d["slot"] == slot), None)
    if deal is None:
        raise HTTPException(status_code=404, detail="Лот не найден")
    if deal["bought"]:
        raise HTTPException(status_code=400, detail="Вы уже выкупили этот лот в текущее окно")
    if player.balance < deal["price"]:
        raise HTTPException(status_code=400, detail=f"Не хватает ${deal['price']}")

    player.balance -= deal["price"]
    await add_inventory_item(db, player.telegram_id, deal["item_key"], int(deal["qty"]))
    qk = f"bm_{bm['window_key']}_{slot}"
    db.add(DailyQuestState(user_id=player.telegram_id, day_key=_today_key(), quest_key=qk, progress=1, target=1, claimed=True))
    msg = f"🕶 Куплено с рук: {deal['emoji']} {deal['name']} ×{deal['qty']} за ${deal['price']} (-{deal['discount_pct']}%)"
    record_life_event(db, player.telegram_id, "life", msg)
    await db.commit()
    await db.refresh(player)
    return player, await get_black_market(db, player), [msg]


async def sell_hot_demand(
    db: AsyncSession, player: User, qty: int = 1
) -> tuple[User, dict[str, Any], list[str]]:
    qty = max(1, min(50, int(qty)))
    bm = await get_black_market(db, player)
    hot = bm["hot_demand"]
    if hot["have"] < qty:
        raise HTTPException(status_code=400, detail="В рюкзаке не хватает товара")
    await add_inventory_item(db, player.telegram_id, hot["item_key"], -qty)
    payout = int(hot["price_each"]) * qty
    player.balance += payout
    await award_xp(db, player, min(10, qty))
    msg = f"🔥 Сдано по горячему спросу: {hot['name']} ×{qty} за +${payout}!"
    await db.commit()
    await db.refresh(player)
    return player, await get_black_market(db, player), [msg]


# ---------------------------------------------------------------------------
# 3. Blackjack 21 ("21 у Енота")
# ---------------------------------------------------------------------------

_CARDS = ["2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K", "A"]
_SUITS = ["♠", "♥", "♦", "♣"]


def _hand_value(cards: list[str]) -> int:
    total = 0
    aces = 0
    for c in cards:
        rank = c[:-1]
        if rank in ("J", "Q", "K"):
            total += 10
        elif rank == "A":
            total += 11
            aces += 1
        else:
            total += int(rank)
    while total > 21 and aces > 0:
        total -= 10
        aces -= 1
    return total


def _bj_public(sess: MinigameSession | None) -> dict[str, Any]:
    if sess is None:
        return {"active": False}
    d = sess.state_json or {}
    active = bool(d.get("active", False))
    dealer_cards = list(d.get("dealer", []))
    shown_dealer = [dealer_cards[0], "??"] if (active and len(dealer_cards) >= 2) else dealer_cards
    return {
        "active": active,
        "stake": d.get("stake", 20),
        "player_cards": d.get("player", []),
        "player_total": _hand_value(d.get("player", [])),
        "dealer_cards": shown_dealer,
        "dealer_total": _hand_value(shown_dealer) if not active else None,
        "result": d.get("result"),
        "payout": d.get("payout", 0),
    }


async def get_blackjack(db: AsyncSession, player: User) -> dict[str, Any]:
    sess = (
        await db.execute(
            select(MinigameSession).where(
                MinigameSession.user_id == player.telegram_id, MinigameSession.kind == "blackjack"
            )
        )
    ).scalar_one_or_none()
    return _bj_public(sess)


async def start_blackjack(
    db: AsyncSession, player: User, stake: int
) -> tuple[User, dict[str, Any], list[str]]:
    if stake not in (20, 50, 100):
        raise HTTPException(status_code=400, detail="Ставка может быть 20, 50 или 100")
    if player.balance < stake:
        raise HTTPException(status_code=400, detail=f"Для ставки нужно ${stake}")

    now = _utc_now()
    cd = (
        await db.execute(
            select(UserCooldown).where(
                UserCooldown.user_id == player.telegram_id,
                UserCooldown.action_key == "blackjack",
            )
        )
    ).scalar_one_or_none()
    if cd and _ensure_aware(cd.ready_at) > now:
        rem = int((_ensure_aware(cd.ready_at) - now).total_seconds())
        raise HTTPException(status_code=400, detail=f"Следующая раздача через {rem} сек.")
    ready = now + timedelta(seconds=15)
    if cd is None:
        db.add(UserCooldown(user_id=player.telegram_id, action_key="blackjack", ready_at=ready))
    else:
        cd.ready_at = ready

    player.balance -= stake
    deck = [f"{r}{s}" for r in _CARDS for s in _SUITS]
    random.shuffle(deck)
    p_cards = [deck.pop(), deck.pop()]
    d_cards = [deck.pop(), deck.pop()]
    data: dict[str, Any] = {
        "active": True,
        "stake": stake,
        "deck": deck,
        "player": p_cards,
        "dealer": d_cards,
        "result": None,
        "payout": 0,
    }
    events: list[str] = []
    if _hand_value(p_cards) == 21:
        if _hand_value(d_cards) == 21:
            player.balance += stake
            data["active"] = False
            data["result"] = "Ничья (21:21)"
            data["payout"] = stake
            events.append("🤝 У обоих Блэкджек (21:21) — ставка вернулась!")
        else:
            payout = int(round(stake * 2.5))
            player.balance += payout
            await _award_blackjack_xp(db, player, 2)
            data["active"] = False
            data["result"] = "Блэкджек!"
            data["payout"] = payout
            events.append(f"🃏 Блэкджек! Вы выиграли +${payout}!")

    sess = (
        await db.execute(
            select(MinigameSession).where(
                MinigameSession.user_id == player.telegram_id, MinigameSession.kind == "blackjack"
            )
        )
    ).scalar_one_or_none()
    if sess is None:
        sess = MinigameSession(user_id=player.telegram_id, kind="blackjack", state_json=data)
        db.add(sess)
    else:
        sess.state_json = data
        flag_modified(sess, "state_json")
    await db.commit()
    await db.refresh(player)
    return player, _bj_public(sess), events


async def _award_blackjack_xp(db: AsyncSession, player: User, xp_gain: int) -> None:
    day_key = _today_key()
    row = (
        await db.execute(
            select(DailyQuestState).where(
                DailyQuestState.user_id == player.telegram_id,
                DailyQuestState.day_key == day_key,
                DailyQuestState.quest_key == "bj_xp_wins",
            )
        )
    ).scalar_one_or_none()
    if row is None:
        row = DailyQuestState(user_id=player.telegram_id, day_key=day_key, quest_key="bj_xp_wins", progress=0, target=5, claimed=False)
        db.add(row)
    if row.progress < 5:
        row.progress += 1
        await award_xp(db, player, xp_gain)


async def action_blackjack(
    db: AsyncSession, player: User, act: str
) -> tuple[User, dict[str, Any], list[str]]:
    sess = (
        await db.execute(
            select(MinigameSession).where(
                MinigameSession.user_id == player.telegram_id, MinigameSession.kind == "blackjack"
            )
        )
    ).scalar_one_or_none()
    if sess is None or not (sess.state_json or {}).get("active"):
        raise HTTPException(status_code=400, detail="Сначала начните партию")

    data = dict(sess.state_json)
    deck = list(data["deck"])
    p_cards = list(data["player"])
    d_cards = list(data["dealer"])
    stake = int(data["stake"])
    events: list[str] = []

    if act == "double":
        if len(p_cards) != 2 or player.balance < stake:
            raise HTTPException(status_code=400, detail="Удвоить нельзя (нужен баланс или только старт)")
        player.balance -= stake
        stake *= 2
        data["stake"] = stake
        p_cards.append(deck.pop())
        act = "stand"
    elif act == "hit":
        p_cards.append(deck.pop())

    p_val = _hand_value(p_cards)
    if p_val > 21:
        data.update({"active": False, "result": "Перебор!", "payout": 0})
        events.append("💥 Перебор! Енот забрал ставку.")
    elif act == "stand":
        while _hand_value(d_cards) < 17:
            d_cards.append(deck.pop())
        d_val = _hand_value(d_cards)
        if d_val > 21 or p_val > d_val:
            payout = stake * 2
            player.balance += payout
            await _award_blackjack_xp(db, player, 2)
            data.update({"active": False, "result": f"Победа ({p_val}:{d_val})!", "payout": payout})
            events.append(f"🎉 Победа в 21 ({p_val} против {d_val}): +${payout}!")
        elif p_val == d_val:
            player.balance += stake
            data.update({"active": False, "result": f"Ничья ({p_val}:{d_val})", "payout": stake})
            events.append("🤝 Ничья — ставка вернулась.")
        else:
            data.update({"active": False, "result": f"Енот победил ({d_val}:{p_val})", "payout": 0})
            events.append(f"🦝 Дилер оказался ближе к 21 ({d_val} против {p_val}).")

    data["deck"] = deck
    data["player"] = p_cards
    data["dealer"] = d_cards
    sess.state_json = data
    flag_modified(sess, "state_json")
    await db.commit()
    await db.refresh(player)
    return player, _bj_public(sess), events


# ---------------------------------------------------------------------------
# 4. Archive Memory Game ("Архивное Мемори", 12 tiles / 6 pairs)
# ---------------------------------------------------------------------------

_MEM_SYMBOLS = ["☕", "🌯", "🚇", "📻", "🔑", "🐟"]


async def _is_mem_free(db: AsyncSession, uid: int) -> bool:
    row = (
        await db.execute(
            select(DailyQuestState).where(
                DailyQuestState.user_id == uid,
                DailyQuestState.day_key == _today_key(),
                DailyQuestState.quest_key == "memory_free",
            )
        )
    ).scalar_one_or_none()
    return row is None


def _mem_public(sess: MinigameSession | None, free_ok: bool) -> dict[str, Any]:
    if sess is None:
        return {"active": False, "free_available": free_ok, "cost": 0 if free_ok else 10, "tiles": []}
    d = sess.state_json or {}
    board: list[str] = d.get("board", [])
    matched: list[int] = d.get("matched", [])
    open_idxs: list[int] = d.get("open", [])
    tiles = [
        {"idx": i, "emoji": board[i] if (i in matched or i in open_idxs) else None, "matched": i in matched}
        for i in range(len(board))
    ]
    return {
        "active": bool(d.get("active", False)),
        "free_available": free_ok,
        "cost": 0 if free_ok else 10,
        "tiles": tiles,
        "flips": d.get("flips", 0),
        "won": d.get("won", False),
    }


async def get_memory(db: AsyncSession, player: User) -> dict[str, Any]:
    sess = (
        await db.execute(
            select(MinigameSession).where(
                MinigameSession.user_id == player.telegram_id, MinigameSession.kind == "memory"
            )
        )
    ).scalar_one_or_none()
    return _mem_public(sess, await _is_mem_free(db, player.telegram_id))


async def start_memory(db: AsyncSession, player: User) -> tuple[User, dict[str, Any], list[str]]:
    free_ok = await _is_mem_free(db, player.telegram_id)
    cost = 0 if free_ok else 10
    if player.balance < cost:
        raise HTTPException(status_code=400, detail="Для игры нужно $10")
    if cost > 0:
        now = _utc_now()
        cd = (
            await db.execute(
                select(UserCooldown).where(
                    UserCooldown.user_id == player.telegram_id,
                    UserCooldown.action_key == "memory",
                )
            )
        ).scalar_one_or_none()
        if cd and _ensure_aware(cd.ready_at) > now:
            rem = int((_ensure_aware(cd.ready_at) - now).total_seconds())
            raise HTTPException(status_code=400, detail=f"Следующая партия в Мемори через {rem} сек.")
        ready = now + timedelta(seconds=300)
        if cd is None:
            db.add(UserCooldown(user_id=player.telegram_id, action_key="memory", ready_at=ready))
        else:
            cd.ready_at = ready
        player.balance -= cost
    else:
        db.add(DailyQuestState(user_id=player.telegram_id, day_key=_today_key(), quest_key="memory_free", progress=1, target=1, claimed=True))

    board = _MEM_SYMBOLS * 2
    random.shuffle(board)
    data = {"active": True, "board": board, "matched": [], "open": [], "flips": 0, "won": False, "was_free": cost == 0}
    sess = (
        await db.execute(
            select(MinigameSession).where(
                MinigameSession.user_id == player.telegram_id, MinigameSession.kind == "memory"
            )
        )
    ).scalar_one_or_none()
    if sess is None:
        sess = MinigameSession(user_id=player.telegram_id, kind="memory", state_json=data)
        db.add(sess)
    else:
        sess.state_json = data
        flag_modified(sess, "state_json")
    await db.commit()
    await db.refresh(player)
    return player, _mem_public(sess, False), ["🗂 Архивное Мемори началось — найдите все 6 пар!"]


async def flip_memory(
    db: AsyncSession, player: User, idx: int
) -> tuple[User, dict[str, Any], list[str]]:
    sess = (
        await db.execute(
            select(MinigameSession).where(
                MinigameSession.user_id == player.telegram_id, MinigameSession.kind == "memory"
            )
        )
    ).scalar_one_or_none()
    if sess is None or not (sess.state_json or {}).get("active"):
        raise HTTPException(status_code=400, detail="Сначала начните партию")
    data = dict(sess.state_json)
    board: list[str] = data["board"]
    matched = list(data["matched"])
    open_idxs = list(data["open"])
    if not (0 <= idx < len(board)) or idx in matched:
        return player, _mem_public(sess, await _is_mem_free(db, player.telegram_id)), []

    if len(open_idxs) >= 2:
        open_idxs = []
    if idx not in open_idxs:
        open_idxs.append(idx)
        data["flips"] = int(data["flips"]) + 1

    events: list[str] = []
    if len(open_idxs) == 2:
        a, b = open_idxs
        if board[a] == board[b]:
            matched.extend([a, b])
            open_idxs = []
            if len(matched) == len(board):
                flips = int(data["flips"])
                was_free = bool(data.get("was_free", False))
                bonus = flips <= 18
                if was_free:
                    base_cash = 75 if bonus else 45
                    xp_gain = 4 if bonus else 2
                else:
                    base_cash = 45 if bonus else 25
                    xp_gain = 2 if bonus else 1
                cash = int(round(base_cash * _income_mult(player)))
                player.balance += cash
                await award_xp(db, player, xp_gain)
                if was_free and bonus:
                    await add_inventory_item(db, player.telegram_id, "metrotoken", 1)
                data["active"] = False
                data["won"] = True
                events.append(f"🧠 Все пары собраны за {flips} ходов! +${cash}, +{xp_gain} XP{' + жетон!' if (was_free and bonus) else ''}")

    data["matched"] = matched
    data["open"] = open_idxs
    sess.state_json = data
    flag_modified(sess, "state_json")
    await db.commit()
    await db.refresh(player)
    return player, _mem_public(sess, await _is_mem_free(db, player.telegram_id)), events


# ---------------------------------------------------------------------------
# 5. Careers & Professions (5 specializations, levels 1..5)
# ---------------------------------------------------------------------------

CAREER_DEFS: dict[str, dict[str, Any]] = {
    "courier": {"key": "courier", "name": "Курьер Котая", "emoji": "🛵", "perk": "+$12 к сменам и подработкам за уровень"},
    "mechanic": {"key": "mechanic", "name": "Механик Депо", "emoji": "🔧", "perk": "Бонус ремонта и +$14 за смену"},
    "fisher": {"key": "fisher", "name": "Капитан Пристани", "emoji": "🎣", "perk": "+$15 и шанс жетона на смене"},
    "guard": {"key": "guard", "name": "Охранник Арены", "emoji": "🛡", "perk": "+5% урона по рейд-боссу за уровень"},
    "trader": {"key": "trader", "name": "Уличный Брокер", "emoji": "💼", "perk": "Доп. скидка -5% на Чёрном рынке"},
}


async def _serialize_career(player: User, row: UserCareer | None) -> dict[str, Any]:
    cd = 0
    if row and row.last_shift_at:
        cd = max(0, int((_ensure_aware(row.last_shift_at) + timedelta(seconds=60) - _utc_now()).total_seconds()))
    return {
        "chosen": row is not None,
        "career_key": row.career_key if row else None,
        "name": CAREER_DEFS[row.career_key]["name"] if row else None,
        "emoji": CAREER_DEFS[row.career_key]["emoji"] if row else None,
        "perk": CAREER_DEFS[row.career_key]["perk"] if row else None,
        "level": row.level if row else 0,
        "xp": row.xp if row else 0,
        "next_xp": (row.level * 50) if (row and row.level < 5) else None,
        "shifts_done": row.shifts_done if row else 0,
        "cooldown_seconds": cd,
        "catalog": list(CAREER_DEFS.values()),
    }


async def get_career(db: AsyncSession, player: User) -> dict[str, Any]:
    return await _serialize_career(player, await db.get(UserCareer, player.telegram_id))


async def select_career(
    db: AsyncSession, player: User, career_key: str
) -> tuple[User, dict[str, Any], list[str]]:
    if career_key not in CAREER_DEFS:
        raise HTTPException(status_code=400, detail="Неизвестная профессия")
    row = await db.get(UserCareer, player.telegram_id)
    if row is None:
        row = UserCareer(user_id=player.telegram_id, career_key=career_key, xp=0, level=1, shifts_done=0)
        db.add(row)
        msg = f"{CAREER_DEFS[career_key]['emoji']} Вы начали карьеру: {CAREER_DEFS[career_key]['name']}!"
    elif row.career_key == career_key:
        raise HTTPException(status_code=400, detail="Эта профессия уже выбрана")
    else:
        if player.balance < 150:
            raise HTTPException(status_code=400, detail="Смена профессии стоит $150")
        player.balance -= 150
        row.career_key = career_key
        msg = f"{CAREER_DEFS[career_key]['emoji']} Переквалификация в «{CAREER_DEFS[career_key]['name']}» (-$150)"
    await db.commit()
    await db.refresh(player)
    return player, await _serialize_career(player, row), [msg]


async def do_career_shift(
    db: AsyncSession, player: User
) -> tuple[User, dict[str, Any], list[str]]:
    row = await db.get(UserCareer, player.telegram_id)
    if row is None:
        raise HTTPException(status_code=400, detail="Сначала выберите профессию")
    now = _utc_now()
    if row.last_shift_at:
        rem = int((_ensure_aware(row.last_shift_at) + timedelta(seconds=60) - now).total_seconds())
        if rem > 0:
            raise HTTPException(status_code=400, detail=f"Следующая смена через {rem} сек.")

    base = 22 + row.level * 6
    cash = int(round(base * _income_mult(player)))
    if getattr(player, "gear_tool_key", None) == "fishing_rod":
        cash = int(round(cash * 1.15))
    player.balance += cash
    row.shifts_done += 1
    row.xp += 15
    row.last_shift_at = now
    lvl_up = False
    while row.level < 5 and row.xp >= row.level * 50:
        row.xp -= row.level * 50
        row.level += 1
        lvl_up = True
    shift_xp = 4 if getattr(player, "gear_tool_key", None) == "phone" else 3
    await award_xp(db, player, shift_xp)
    await advance_weekly_pass(db, player.telegram_id, "work", 1)
    await add_express_points(db, player, "raid_hits", 8)
    if row.career_key == "fisher" and random.random() < 0.35:
        await add_inventory_item(db, player.telegram_id, "metrotoken", 1)
    msg = f"💼 Проф. смена завершена: +${cash}, +15 стажа{' · УРОВЕНЬ ПОВЫШЕН!' if lvl_up else ''}"
    record_life_event(db, player.telegram_id, "work", msg)
    await db.commit()
    await db.refresh(player)
    return player, await _serialize_career(player, row), [msg]


# ---------------------------------------------------------------------------
# 6. Home Garden & Buff Meals
# ---------------------------------------------------------------------------

CROPS: dict[str, dict[str, Any]] = {
    "mint": {"key": "mint", "name": "Мята", "emoji": "🌿", "grow_sec": 120, "cost": 15},
    "coffee_bean": {"key": "coffee_bean", "name": "Кофе-зёрна", "emoji": "🫘", "grow_sec": 180, "cost": 25},
    "night_pepper": {"key": "night_pepper", "name": "Ночной перец", "emoji": "🌶", "grow_sec": 240, "cost": 35},
}

BUFF_MEALS: dict[str, dict[str, Any]] = {
    "income_15": {"key": "income_15", "name": "Раф Бодрости", "emoji": "☕", "crop": "coffee_bean", "need": 1, "perk": "+15% к доходам на 30 мин"},
    "xp_10": {"key": "xp_10", "name": "Мятный настой", "emoji": "🍵", "crop": "mint", "need": 1, "perk": "+20 HP и +10% XP на 30 мин"},
    "raid_25": {"key": "raid_25", "name": "Острый Ночной Суп", "emoji": "🍲", "crop": "night_pepper", "need": 1, "perk": "+25% урон по рейд-боссу на 30 мин"},
}


async def _ensure_garden(db: AsyncSession, uid: int) -> UserGarden:
    row = await db.get(UserGarden, uid)
    if row is None:
        row = UserGarden(user_id=uid, beds_json=[{}, {}, {}], crops_json={})
        db.add(row)
        await db.commit()
        await db.refresh(row)
    return row


def _serialize_garden(row: UserGarden) -> dict[str, Any]:
    now = _utc_now()
    beds_out: list[dict[str, Any]] = []
    for i, b in enumerate((row.beds_json or [{}, {}, {}])[:3]):
        ck = b.get("crop_key")
        ready_at_s = b.get("ready_at")
        if not ck or not ready_at_s:
            beds_out.append({"idx": i, "empty": True})
        else:
            ready_at = _ensure_aware(datetime.fromisoformat(ready_at_s))
            sec_left = max(0, int((ready_at - now).total_seconds()))
            cdef = CROPS[ck]
            beds_out.append(
                {
                    "idx": i,
                    "empty": False,
                    "crop_key": ck,
                    "name": cdef["name"],
                    "emoji": cdef["emoji"],
                    "seconds_left": sec_left,
                    "ready": sec_left == 0,
                }
            )
    return {
        "beds": beds_out,
        "crops": dict(row.crops_json or {}),
        "seed_catalog": list(CROPS.values()),
        "meals": list(BUFF_MEALS.values()),
    }


async def get_garden(db: AsyncSession, player: User) -> dict[str, Any]:
    return _serialize_garden(await _ensure_garden(db, player.telegram_id))


async def plant_bed(
    db: AsyncSession, player: User, bed_idx: int, crop_key: str
) -> tuple[User, dict[str, Any], list[str]]:
    if not (0 <= bed_idx < 3) or crop_key not in CROPS:
        raise HTTPException(status_code=400, detail="Неверная грядка или семена")
    cdef = CROPS[crop_key]
    if player.balance < cdef["cost"]:
        raise HTTPException(status_code=400, detail=f"Семена стоят ${cdef['cost']}")
    row = await _ensure_garden(db, player.telegram_id)
    beds = list(row.beds_json or [{}, {}, {}])
    if beds[bed_idx].get("crop_key"):
        raise HTTPException(status_code=400, detail="Эта грядка уже занята")
    player.balance -= cdef["cost"]
    ready_at = _utc_now() + timedelta(seconds=cdef["grow_sec"])
    beds[bed_idx] = {"crop_key": crop_key, "ready_at": ready_at.isoformat()}
    row.beds_json = beds
    flag_modified(row, "beds_json")
    await db.commit()
    await db.refresh(player)
    return player, _serialize_garden(row), [f"🌱 Посажено: {cdef['emoji']} {cdef['name']} ({cdef['grow_sec'] // 60} мин.)"]


async def harvest_bed(
    db: AsyncSession, player: User, bed_idx: int
) -> tuple[User, dict[str, Any], list[str]]:
    if not (0 <= bed_idx < 3):
        raise HTTPException(status_code=400, detail="Неверная грядка")
    row = await _ensure_garden(db, player.telegram_id)
    beds = list(row.beds_json or [{}, {}, {}])
    b = beds[bed_idx]
    ck = b.get("crop_key")
    if not ck:
        raise HTTPException(status_code=400, detail="На грядке пусто")
    ready_at = _ensure_aware(datetime.fromisoformat(b["ready_at"]))
    if ready_at > _utc_now():
        raise HTTPException(status_code=400, detail="Урожай ещё зреет")
    crops = dict(row.crops_json or {})
    qty = 2 if random.random() < 0.35 else 1
    crops[ck] = crops.get(ck, 0) + qty
    beds[bed_idx] = {}
    row.beds_json = beds
    row.crops_json = crops
    flag_modified(row, "beds_json")
    flag_modified(row, "crops_json")
    await award_xp(db, player, 3)
    await db.commit()
    await db.refresh(player)
    return player, _serialize_garden(row), [f"🧺 Собрано: {CROPS[ck]['emoji']} {CROPS[ck]['name']} ×{qty} (+3 XP)!"]


async def brew_buff_meal(
    db: AsyncSession, player: User, meal_key: str
) -> tuple[User, dict[str, Any], list[str]]:
    if meal_key not in BUFF_MEALS:
        raise HTTPException(status_code=400, detail="Неизвестное блюдо")
    mdef = BUFF_MEALS[meal_key]
    row = await _ensure_garden(db, player.telegram_id)
    crops = dict(row.crops_json or {})
    if crops.get(mdef["crop"], 0) < mdef["need"]:
        raise HTTPException(status_code=400, detail="Не хватает свежего урожая с огорода")
    crops[mdef["crop"]] -= mdef["need"]
    row.crops_json = crops
    flag_modified(row, "crops_json")
    player.active_buff_key = meal_key
    player.active_buff_until = _utc_now() + timedelta(minutes=30)
    if meal_key == "xp_10":
        player.health = min(100, player.health + 20)
    await db.commit()
    await db.refresh(player)
    return player, _serialize_garden(row), [f"{mdef['emoji']} Приготовлено: {mdef['name']}! ({mdef['perk']})"]


# ---------------------------------------------------------------------------
# 7. City Lottery 19:45
# ---------------------------------------------------------------------------

LOTTERY_TICKET_PRICE = 25
LOTTERY_SEED = 0


def _calc_lottery_pot(ticket_count: int) -> int:
    if ticket_count <= 0:
        return 0
    return max(1, int(round(ticket_count * LOTTERY_TICKET_PRICE * 0.90)))


async def get_lottery(db: AsyncSession, player: User) -> dict[str, Any]:
    day_key = _today_key()
    rows = (
        await db.execute(select(LotteryTicket).where(LotteryTicket.day_key == day_key))
    ).scalars().all()
    my_count = sum(1 for r in rows if r.user_id == player.telegram_id)
    last = (
        await db.execute(select(LotteryHistory).order_by(desc(LotteryHistory.id)).limit(1))
    ).scalar_one_or_none()
    return {
        "day_key": day_key,
        "ticket_price": LOTTERY_TICKET_PRICE,
        "pot": _calc_lottery_pot(len(rows)),
        "total_tickets": len(rows),
        "my_tickets": my_count,
        "max_per_day": 5,
        "last_winner": (
            {
                "day_key": last.day_key,
                "winner_name": last.winner_name,
                "pot": last.pot,
                "tickets_count": last.tickets_count,
            }
            if last
            else None
        ),
    }


async def draw_lottery(db: AsyncSession, day_key: str | None = None) -> dict[str, Any] | None:
    target_day = day_key or _today_key()
    already = (
        await db.execute(select(LotteryHistory).where(LotteryHistory.day_key == target_day))
    ).scalar_one_or_none()
    if already is not None:
        return {
            "day_key": already.day_key,
            "winner_id": already.winner_id,
            "winner_name": already.winner_name,
            "pot": already.pot,
            "tickets_count": already.tickets_count,
        }
    tickets = (
        await db.execute(select(LotteryTicket).where(LotteryTicket.day_key == target_day))
    ).scalars().all()
    if not tickets:
        return None
    winner_ticket = random.choice(tickets)
    pot = _calc_lottery_pot(len(tickets))
    winner = await db.get(User, winner_ticket.user_id)
    if winner is not None:
        winner.balance += pot
    hist = LotteryHistory(
        day_key=target_day,
        winner_id=winner_ticket.user_id,
        winner_name=winner_ticket.nickname,
        pot=pot,
        tickets_count=len(tickets),
    )
    db.add(hist)
    msg = f"🎟 Лотерея 19:45 ({target_day}): выиграл {winner_ticket.nickname} — +${pot}!"
    record_life_event(db, None, "city", msg)
    record_life_event(db, winner_ticket.user_id, "quest", f"🏆 Вы выиграли Лотерею 19:45! +${pot}")
    await db.commit()
    broker.publish_global("chronicle_update", {"toast": msg})
    return {
        "day_key": target_day,
        "winner_id": winner_ticket.user_id,
        "winner_name": winner_ticket.nickname,
        "pot": pot,
        "tickets_count": len(tickets),
    }


async def draw_lottery_if_due(db: AsyncSession) -> None:
    today = _today_key()
    old_days = list(
        set(
            (
                await db.execute(
                    select(LotteryTicket.day_key).where(LotteryTicket.day_key < today)
                )
            ).scalars().all()
        )
    )
    for d in old_days:
        await draw_lottery(db, d)


async def buy_lottery_ticket(
    db: AsyncSession, player: User
) -> tuple[User, dict[str, Any], list[str]]:
    info = await get_lottery(db, player)
    if info["my_tickets"] >= 5:
        raise HTTPException(status_code=400, detail="Лимит 5 билетов в день")
    if player.balance < LOTTERY_TICKET_PRICE:
        raise HTTPException(status_code=400, detail="Билет стоит $25")
    player.balance -= LOTTERY_TICKET_PRICE
    db.add(LotteryTicket(day_key=info["day_key"], user_id=player.telegram_id, nickname=player.nickname))
    await db.commit()
    await db.refresh(player)
    return player, await get_lottery(db, player), [f"🎟 Куплен билет лотереи 19:45! Банк теперь ${_calc_lottery_pot(info['total_tickets'] + 1)}"]


# ---------------------------------------------------------------------------
# 8. Story Arc 3 ('Последний Рейс 71.0 FM', 5 chapters)
# ---------------------------------------------------------------------------


async def get_arc3_state(db: AsyncSession, player: User) -> dict[str, Any]:
    st = await db.get(UserStoryState, player.telegram_id)
    choices = dict(st.choices_json or {}) if st else {}
    step_idx = int(choices.get("arc3_idx", 0))
    done = bool(choices.get("arc3_done", False))
    unlocked = bool(player.story_ending_key)
    chapter = None
    can_advance = False
    block_reason = None
    if not unlocked:
        block_reason = "Сначала пройдите финал «Дела о Нулевой ветке»"
    elif not done and step_idx < len(ARC3_ORDER):
        raw = ARC3_CHAPTERS[ARC3_ORDER[step_idx]]
        npc = STORY_NPCS.get(raw["npc_key"], {"key": raw["npc_key"], "name": raw["npc_key"], "role": "", "race": "🦉", "mask": None, "sticker": "radio_fm"})
        chapter = {**raw, "npc": npc}
        if player.current_place in raw["required_places"]:
            can_advance = True
        else:
            block_reason = f"Поезжайте на: {raw['required_place_label']}"
    return {
        "unlocked": unlocked,
        "is_finished": done,
        "total_chapters": len(ARC3_ORDER),
        "completed_count": len(ARC3_ORDER) if done else step_idx,
        "can_advance": can_advance,
        "block_reason": block_reason,
        "current_chapter": chapter,
    }


async def advance_arc3(
    db: AsyncSession, player: User, step_key: str, choice_id: str
) -> tuple[User, dict[str, Any], list[str], str]:
    state = await get_arc3_state(db, player)
    ch = state["current_chapter"]
    if not state["unlocked"] or not ch or ch["step_key"] != step_key:
        raise HTTPException(status_code=400, detail="Эта глава сейчас недоступна")
    if not state["can_advance"]:
        raise HTTPException(status_code=400, detail=state["block_reason"] or "Нужна другая остановка")
    picked = next((c for c in ch["choices"] if c["id"] == choice_id), None)
    if picked is None:
        raise HTTPException(status_code=400, detail="Вариант ответа не найден")

    st = await db.get(UserStoryState, player.telegram_id)
    if st is None:
        st = UserStoryState(user_id=player.telegram_id, current_step_key="epilogue", tokens_found=5, choices_json={})
        db.add(st)
    choices = dict(st.choices_json or {})
    idx = int(choices.get("arc3_idx", 0))
    events: list[str] = []

    if idx == len(ARC3_ORDER) - 1:
        choices["arc3_done"] = True
        choices["arc3_idx"] = len(ARC3_ORDER)
        player.balance += 320
        await award_xp(db, player, 25)
        await add_inventory_item(db, player.telegram_id, "lootbox", 1)
        player.title_key = "radio_keeper"
        events.append("📻 Арка 3 пройдена! +$320, +25 XP, Лутбокс и титул «Хранитель Эфира»!")
    else:
        choices["arc3_idx"] = idx + 1
        cash = 85 + idx * 20
        player.balance += cash
        await award_xp(db, player, 9 + idx)
        if choice_id in ("brew_tea_arch",):
            player.health = min(100, player.health + 15)
        if choice_id == "keep_easter":
            await add_inventory_item(db, player.telegram_id, "metrotoken", 1)
        events.append(f"📻 Глава «{ch['title']}» завершена: +${cash}, +{9 + idx} XP")

    st.choices_json = choices
    flag_modified(st, "choices_json")
    await db.commit()
    await db.refresh(player)
    return player, await get_arc3_state(db, player), events, picked["reply"]


# ---------------------------------------------------------------------------
# 9. P2P Bounty Board ("Биржа поручений" with escrowed cash)
# ---------------------------------------------------------------------------


def _item_display(key: str) -> tuple[str, str]:
    idef = ITEMS.get(key)
    rdef = RESOURCES.get(key)
    name = idef.ru_name if idef else (rdef.ru_name if rdef else key)
    emoji = idef.emoji if idef else "⛓"
    return name, emoji


async def list_bounties(db: AsyncSession, player: User) -> dict[str, Any]:
    rows = (
        await db.execute(
            select(PlayerBounty).order_by(desc(PlayerBounty.id)).limit(30)
        )
    ).scalars().all()
    inv = await get_inventory_map(db, player.telegram_id)
    open_list: list[dict[str, Any]] = []
    for r in rows:
        if r.status != "open":
            continue
        iname, iemoji = _item_display(r.item_key)
        open_list.append(
            {
                "id": r.id,
                "creator_id": r.creator_id,
                "creator_name": r.creator_name,
                "item_key": r.item_key,
                "item_name": iname,
                "emoji": iemoji,
                "qty": r.qty,
                "reward_cash": r.reward_cash,
                "have": inv.get(r.item_key, 0),
                "is_mine": r.creator_id == player.telegram_id,
                "can_fulfill": (r.creator_id != player.telegram_id) and (inv.get(r.item_key, 0) >= r.qty),
            }
        )
    catalog = [
        {"key": k, "name": _item_display(k)[0], "emoji": _item_display(k)[1]}
        for k in ("apple", "coffee", "milk", "iron", "gold", "blue_fish", "seashell", "shrimp", "cobble", "metrotoken", "pill")
    ]
    return {"open": open_list, "catalog": catalog}


async def create_bounty(
    db: AsyncSession, player: User, item_key: str, qty: int, reward_cash: int
) -> tuple[User, dict[str, Any], list[str]]:
    if item_key not in ITEMS and item_key not in RESOURCES:
        raise HTTPException(status_code=400, detail="Неизвестный предмет")
    if not (1 <= qty <= 20):
        raise HTTPException(status_code=400, detail="Количество: от 1 до 20")
    if not (20 <= reward_cash <= 50000):
        raise HTTPException(status_code=400, detail="Награда: от $20 до $50 000")
    if player.balance < reward_cash:
        raise HTTPException(status_code=400, detail="Не хватает денег для резерва награды")
    player.balance -= reward_cash
    b = PlayerBounty(
        creator_id=player.telegram_id,
        creator_name=player.nickname,
        item_key=item_key,
        qty=qty,
        reward_cash=reward_cash,
        status="open",
    )
    db.add(b)
    iname, iemoji = _item_display(item_key)
    await db.commit()
    await db.refresh(player)
    broker.publish_global("social_update", {"toast": f"📋 Новое поручение: {iemoji} {iname}×{qty} за ${reward_cash}"})
    return player, await list_bounties(db, player), [f"📋 Заказ размещён: ${reward_cash} в резерве!"]


async def fulfill_bounty(
    db: AsyncSession, player: User, bounty_id: int
) -> tuple[User, dict[str, Any], list[str]]:
    b = await db.get(PlayerBounty, bounty_id)
    if b is None or b.status != "open":
        raise HTTPException(status_code=404, detail="Поручение уже закрыто")
    if b.creator_id == player.telegram_id:
        raise HTTPException(status_code=400, detail="Нельзя выполнить собственный заказ")
    inv = await get_inventory_map(db, player.telegram_id)
    if inv.get(b.item_key, 0) < b.qty:
        raise HTTPException(status_code=400, detail="В рюкзаке не хватает нужного предмета")
    await add_inventory_item(db, player.telegram_id, b.item_key, -b.qty)
    await add_inventory_item(db, b.creator_id, b.item_key, b.qty)
    tax = int(round(b.reward_cash * 0.05))
    payout = max(1, b.reward_cash - tax)
    player.balance += payout
    b.status = "done"
    b.fulfilled_by_id = player.telegram_id
    b.fulfilled_by_name = player.nickname
    await award_xp(db, player, 5)
    await add_express_points(db, player, "bounties_done", 18)
    iname, iemoji = _item_display(b.item_key)
    tax_note = f" (налог 5%: -${tax})" if tax > 0 else ""
    msg = f"✅ Поручение выполнено: {iemoji} {iname}×{b.qty} → +${payout}{tax_note}, +5 XP!"
    record_life_event(db, b.creator_id, "social", f"📦 {player.nickname} выполнил ваш заказ ({iname}×{b.qty})!")
    await db.commit()
    await db.refresh(player)
    broker.publish_user(b.creator_id, "social_update", {"toast": f"📦 {player.nickname} выполнил ваш заказ!"})
    return player, await list_bounties(db, player), [msg]


async def cancel_bounty(
    db: AsyncSession, player: User, bounty_id: int
) -> tuple[User, dict[str, Any], list[str]]:
    b = await db.get(PlayerBounty, bounty_id)
    if b is None or b.status != "open" or b.creator_id != player.telegram_id:
        raise HTTPException(status_code=404, detail="Поручение не найдено")
    b.status = "cancelled"
    player.balance += b.reward_cash
    await db.commit()
    await db.refresh(player)
    return player, await list_bounties(db, player), [f"↩ Поручение снято, возвращено ${b.reward_cash}"]


# ---------------------------------------------------------------------------
# 10. 3-Slot Equipment / Gear Build (Mask + Tool + Charm)
# ---------------------------------------------------------------------------

GEAR_TOOLS: dict[str, dict[str, str]] = {
    "fishing_rod": {"name": "Удочка", "emoji": "🎣", "perk": "+15% к оплате проф. смен"},
    "pickaxe": {"name": "Кирка", "emoji": "⛏", "perk": "+10% урон по рейд-боссу"},
    "phone": {"name": "Смартфон", "emoji": "📱", "perk": "+1 XP на проф. сменах"},
    "radio": {"name": "Радиоприёмник", "emoji": "📻", "perk": "Шанс бонусных слухов и наград"},
}

GEAR_CHARMS: dict[str, dict[str, str]] = {
    "gold_medal": {"name": "Золотая медаль", "emoji": "🥇", "perk": "+12% урон по рейд-боссу"},
    "silver_medal": {"name": "Серебряная медаль", "emoji": "🥈", "perk": "-2 HP потерь в рейде"},
    "fan": {"name": "Легендарный веер", "emoji": "🪭", "perk": "Талисман удачи и стиля"},
    "tulip": {"name": "Тюльпан", "emoji": "🌷", "perk": "Весенний уют города"},
}


async def get_gear_overview(db: AsyncSession, player: User) -> dict[str, Any]:
    inv = await get_inventory_map(db, player.telegram_id)
    return {
        "mask": player.mask_item_key,
        "tool": getattr(player, "gear_tool_key", None),
        "charm": getattr(player, "gear_charm_key", None),
        "tools": [
            {"key": k, **v, "owned": inv.get(k, 0) > 0, "equipped": getattr(player, "gear_tool_key", None) == k}
            for k, v in GEAR_TOOLS.items()
        ],
        "charms": [
            {"key": k, **v, "owned": inv.get(k, 0) > 0, "equipped": getattr(player, "gear_charm_key", None) == k}
            for k, v in GEAR_CHARMS.items()
        ],
    }


async def equip_gear(
    db: AsyncSession, player: User, slot: str, item_key: str | None
) -> tuple[User, dict[str, Any], list[str]]:
    if slot not in ("tool", "charm"):
        raise HTTPException(status_code=400, detail="Слот должен быть tool или charm")
    catalog = GEAR_TOOLS if slot == "tool" else GEAR_CHARMS
    if item_key is not None:
        if item_key not in catalog:
            raise HTTPException(status_code=400, detail="Этот предмет нельзя надеть в этот слот")
        inv = await get_inventory_map(db, player.telegram_id)
        if inv.get(item_key, 0) < 1:
            raise HTTPException(status_code=400, detail="Сначала получите этот предмет в рюкзак")
    if slot == "tool":
        player.gear_tool_key = item_key
    else:
        player.gear_charm_key = item_key
    await db.commit()
    await db.refresh(player)
    msg = "🎒 Снаряжение снято" if item_key is None else f"⚙️ Экипировано: {catalog[item_key]['emoji']} {catalog[item_key]['name']} ({catalog[item_key]['perk']})"
    return player, await get_gear_overview(db, player), [msg]


# ---------------------------------------------------------------------------
# 11. Weekly Tournament: "Гонка Ночного Экспресса"
# ---------------------------------------------------------------------------


def _week_key() -> tuple[str, int]:
    now = _utc_now()
    iso = now.isocalendar()
    next_mon = (now + timedelta(days=7 - now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    return f"{iso.year}-W{iso.week:02d}", max(0, int((next_mon - now).total_seconds()))


async def add_express_points(
    db: AsyncSession, player: User, metric: str, pts: int
) -> None:
    wkey, _ = _week_key()
    row = (
        await db.execute(
            select(ExpressRaceScore).where(
                ExpressRaceScore.week_key == wkey,
                ExpressRaceScore.user_id == player.telegram_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        row = ExpressRaceScore(
            week_key=wkey,
            user_id=player.telegram_id,
            nickname=player.nickname,
            race=player.race,
            points=0,
            caches_found=0,
            raid_hits=0,
            terminals_won=0,
            bounties_done=0,
        )
        db.add(row)
    row.nickname = player.nickname
    row.points = int(row.points or 0) + int(pts)
    if metric in ("caches_found", "raid_hits", "terminals_won", "bounties_done"):
        setattr(row, metric, int(getattr(row, metric, 0) or 0) + 1)


async def get_express_race(db: AsyncSession, player: User) -> dict[str, Any]:
    wkey, secs_left = _week_key()
    rows = (
        await db.execute(
            select(ExpressRaceScore)
            .where(ExpressRaceScore.week_key == wkey)
            .order_by(desc(ExpressRaceScore.points))
            .limit(20)
        )
    ).scalars().all()
    my_pts = 0
    my_rank = None
    standings: list[dict[str, Any]] = []
    for idx, r in enumerate(rows, start=1):
        if r.user_id == player.telegram_id:
            my_pts = r.points
            my_rank = idx
        standings.append(
            {
                "place": idx,
                "user_id": r.user_id,
                "nickname": r.nickname,
                "race": r.race,
                "points": r.points,
                "caches_found": r.caches_found,
                "raid_hits": r.raid_hits,
                "terminals_won": r.terminals_won,
                "bounties_done": r.bounties_done,
            }
        )
    return {
        "week_key": wkey,
        "seconds_left": secs_left,
        "my_points": my_pts,
        "my_rank": my_rank,
        "prizes_note": "Очки начисляются за тайники (+25), взлом кода (+20), поручения (+18), атаки рейда (+12) и проф. смены (+8). Топ-3 недели получают трофеи и банк!",
        "standings": standings[:10],
    }
