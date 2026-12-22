"""Fun replayable content: 'ЖивоПост' rumors & daily poll, 'Терминал 19:45' codebreaker, and daily Hidden Caches."""

from datetime import datetime, timedelta, timezone
import random
from typing import Any

from fastapi import HTTPException
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from ..db.models import CityPollVote, CityRumorPost, DailyQuestState, MinigameSession, User, UserCooldown
from .club_service import has_pass_1945
from .life_service import record_life_event
from .pass_service import advance_weekly_pass
from .realtime_service import broker
from .user_service import add_inventory_item, award_xp

# ---------------------------------------------------------------------------
# 1. 'ЖивоПост' — City Rumor Feed & Rotating Daily Poll
# ---------------------------------------------------------------------------

POLL_POOL: list[dict[str, Any]] = [
    {
        "question": "Что открыть на пустыре у Вокзальной?",
        "options": ["Круглосуточную шаурмечную", "Ночной каток с гирляндами", "Скейт-парк для енотов"],
    },
    {
        "question": "Что на самом деле происходит в 19:45 на Нулевой ветке?",
        "options": ["Тайный рейс за пирожками", "Запись нового хита 71.0 FM", "Переезд архива мэрии"],
    },
    {
        "question": "Кого выдвинуть в почётные мэры Котая?",
        "options": ["Шефа «Енот Кебаба»", "Диктора 71.0 FM", "Бродячего кота с ноутбуком"],
    },
    {
        "question": "Что лучше всего спасает в ураган?",
        "options": ["Горячий раф и плед дома", "Двойной заезд на рыбалку", "Спор в ЖивЧате"],
    },
    {
        "question": "На что потратить излишек городской казны?",
        "options": ["Новые фонари и лавочки", "Фейерверк у Стадиона", "Бесплатные жетоны метро"],
    },
]

# ---------------------------------------------------------------------------
# 2. Daily Hidden Caches ("Городские тайники") — real metro stations only!
# ---------------------------------------------------------------------------

CACHE_CLUES: list[dict[str, str]] = [
    {
        "place": "Вокзальная",
        "title": "Конверт на перроне",
        "clue": "Там, где гудят электрички, бегут студенты и пахнет кебабом прямо у рельсов.",
    },
    {
        "place": "Стадион",
        "title": "Шкафчик №19",
        "clue": "Место, где ревут трибуны, а бойцы спускаются в Башню с самого низа.",
    },
    {
        "place": "Университет",
        "title": "Забытый конспект",
        "clue": "Запах мела, бессонных сессий и самого дешёвого кофе перед зачётом.",
    },
    {
        "place": "Живбанк",
        "title": "Чек без подписи",
        "clue": "Мраморное здание, где считает монеты весь город и сторожит охрана.",
    },
    {
        "place": "Зоопарк",
        "title": "Тайник у вольера",
        "clue": "Там приходят полюбоваться теми, кто ещё не научился пользоваться метро.",
    },
    {
        "place": "ТЦ МиГ",
        "title": "Чек-подсказка в фудкорте",
        "clue": "Стеклянный муравейник с витринами, скидками и вечной очередью за едой.",
    },
    {
        "place": "Полночь",
        "title": "Синяя кассета",
        "clue": "Остановка с самым поздним временем суток на всём табло метрополитена.",
    },
    {
        "place": "Первоапрельская",
        "title": "Шуточный пакет",
        "clue": "Улица, названная в честь дня, когда верить можно только собственным глазам.",
    },
    {
        "place": "Котайский электрозавод",
        "title": "Ящик с деталями",
        "clue": "Гудят конвейеры, летят искры и собираются шестерёнки ночной смены.",
    },
    {
        "place": "Река Олёнка",
        "title": "Бутылка у перил",
        "clue": "Здесь тёмная вода отражает огни моста, а у берега звенят тихие волны.",
    },
    {
        "place": "Площадь Админов",
        "title": "Папка с печатью",
        "clue": "Строгий центр, где решают судьбы района и хранят ключи от города.",
    },
    {
        "place": "Живополисский музей",
        "title": "Скрытый экспонат",
        "clue": "Залы со старыми билетами, историей города и гулким эхом шагов.",
    },
]

CACHE_REWARDS = [
    {"money": 20, "xp": 4, "items": {}, "label": "+$20, +4 XP"},
    {"money": 30, "xp": 6, "items": {"metrotoken": 2}, "label": "+$30, +6 XP, 2 жетона"},
    {"money": 45, "xp": 10, "items": {"lootbox": 1}, "label": "+$45, +10 XP, Лутбокс"},
]

TERMINAL_COST = 10
TERMINAL_MAX_ATTEMPTS = 5
TERMINAL_PAID_COOLDOWN_SEC = 300


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _today_key() -> str:
    return _utc_now().strftime("%Y-%m-%d")


def _ensure_aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Rumors & Poll
# ---------------------------------------------------------------------------


def _todays_poll(day_key: str) -> dict[str, Any]:
    seed = sum(ord(ch) for ch in day_key)
    return POLL_POOL[seed % len(POLL_POOL)]


async def get_rumors_feed(
    db: AsyncSession, player: User, limit: int = 25
) -> dict[str, Any]:
    day_key = _today_key()
    poll_def = _todays_poll(day_key)
    votes = (
        await db.execute(select(CityPollVote).where(CityPollVote.day_key == day_key))
    ).scalars().all()
    counts = [0] * len(poll_def["options"])
    my_vote: int | None = None
    for v in votes:
        if 0 <= v.option_idx < len(counts):
            counts[v.option_idx] += 1
        if v.user_id == player.telegram_id:
            my_vote = v.option_idx
    total = sum(counts)

    rows = (
        await db.execute(
            select(CityRumorPost).order_by(desc(CityRumorPost.id)).limit(limit)
        )
    ).scalars().all()
    author_ids = list({r.user_id for r in rows if not r.is_anonymous})
    club_ids: set[int] = set()
    if author_ids:
        us = (await db.execute(select(User).where(User.telegram_id.in_(author_ids)))).scalars().all()
        club_ids = {u.telegram_id for u in us if has_pass_1945(u)}

    posts = [
        {
            "id": r.id,
            "author_name": "Аноним с угла" if r.is_anonymous else r.author_name,
            "author_race": "🕶" if r.is_anonymous else r.author_race,
            "is_anonymous": r.is_anonymous,
            "is_club": (not r.is_anonymous) and (r.user_id in club_ids),
            "user_id": None if r.is_anonymous else r.user_id,
            "text": r.text,
            "likes_count": len(r.likes_json or []),
            "liked_by_me": player.telegram_id in (r.likes_json or []),
            "created_at": _ensure_aware(r.created_at).isoformat(),
        }
        for r in rows
    ]

    return {
        "poll": {
            "day_key": day_key,
            "question": poll_def["question"],
            "options": [
                {
                    "idx": i,
                    "label": opt,
                    "votes": counts[i],
                    "pct": round((counts[i] / total) * 100) if total > 0 else 0,
                }
                for i, opt in enumerate(poll_def["options"])
            ],
            "my_vote": my_vote,
            "total_votes": total,
        },
        "posts": posts,
    }


async def post_rumor(
    db: AsyncSession, player: User, text: str, is_anonymous: bool = False
) -> tuple[User, dict[str, Any], list[str]]:
    clean = " ".join(text.strip().split())[:220]
    if len(clean) < 3:
        raise HTTPException(status_code=400, detail="Напишите хотя бы 3 символа")

    last = (
        await db.execute(
            select(CityRumorPost)
            .where(CityRumorPost.user_id == player.telegram_id)
            .order_by(desc(CityRumorPost.id))
            .limit(1)
        )
    ).scalar_one_or_none()
    if last and (_utc_now() - _ensure_aware(last.created_at)).total_seconds() < 3:
        raise HTTPException(status_code=400, detail="Подождите пару секунд перед новым постом")

    post = CityRumorPost(
        user_id=player.telegram_id,
        author_name=player.nickname,
        author_race=player.race,
        is_anonymous=bool(is_anonymous),
        text=clean,
        likes_json=[],
    )
    db.add(post)
    await db.commit()
    broker.publish_global("rumor_posted", {"toast": "📰 Новый слух в ЖивоПосте!"})
    feed = await get_rumors_feed(db, player)
    return player, feed, ["📰 Заметка опубликована в ЖивоПосте!"]


async def toggle_rumor_like(
    db: AsyncSession, player: User, post_id: int
) -> dict[str, Any]:
    post = await db.get(CityRumorPost, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="Пост не найден")
    likes = list(post.likes_json or [])
    if player.telegram_id in likes:
        likes.remove(player.telegram_id)
    else:
        likes.append(player.telegram_id)
    post.likes_json = likes
    flag_modified(post, "likes_json")
    await db.commit()
    return await get_rumors_feed(db, player)


async def vote_daily_poll(
    db: AsyncSession, player: User, option_idx: int
) -> tuple[User, dict[str, Any], list[str]]:
    day_key = _today_key()
    poll_def = _todays_poll(day_key)
    if not (0 <= option_idx < len(poll_def["options"])):
        raise HTTPException(status_code=400, detail="Неверный вариант ответа")

    existing = (
        await db.execute(
            select(CityPollVote).where(
                CityPollVote.day_key == day_key,
                CityPollVote.user_id == player.telegram_id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=400, detail="Вы уже голосовали сегодня!")

    db.add(CityPollVote(day_key=day_key, user_id=player.telegram_id, option_idx=option_idx))
    mult = 1.10 if has_pass_1945(player) else 1.0
    cash = int(round(8 * mult))
    player.balance += cash
    await award_xp(db, player, 3)
    await advance_weekly_pass(db, player.telegram_id, "social", 1)
    msg = f"🗳 Голос учтён! Награда: +${cash}, +3 XP"
    record_life_event(db, player.telegram_id, "quest", msg)
    await db.commit()
    await db.refresh(player)
    return player, await get_rumors_feed(db, player), [msg]


# ---------------------------------------------------------------------------
# 2. 'Терминал 19:45' — 4-Digit Neon Codebreaker Mini-Game
# ---------------------------------------------------------------------------


def _public_terminal_state(
    sess: MinigameSession | None, free_available: bool
) -> dict[str, Any]:
    if sess is None:
        return {
            "active": False,
            "free_available": free_available,
            "cost": 0 if free_available else TERMINAL_COST,
            "max_attempts": TERMINAL_MAX_ATTEMPTS,
            "history": [],
        }
    data = sess.state_json or {}
    return {
        "active": bool(data.get("active", True)),
        "free_available": free_available,
        "cost": 0 if free_available else TERMINAL_COST,
        "max_attempts": TERMINAL_MAX_ATTEMPTS,
        "history": data.get("history", []),
        "won": data.get("won", False),
        "secret_revealed": data.get("secret_revealed"),
    }


async def _is_terminal_free_today(db: AsyncSession, user_id: int) -> bool:
    day_key = _today_key()
    row = (
        await db.execute(
            select(DailyQuestState).where(
                DailyQuestState.user_id == user_id,
                DailyQuestState.day_key == day_key,
                DailyQuestState.quest_key == "terminal_free",
            )
        )
    ).scalar_one_or_none()
    return row is None


async def get_terminal_state(db: AsyncSession, player: User) -> dict[str, Any]:
    sess = (
        await db.execute(
            select(MinigameSession).where(
                MinigameSession.user_id == player.telegram_id,
                MinigameSession.kind == "terminal",
            )
        )
    ).scalar_one_or_none()
    free_ok = await _is_terminal_free_today(db, player.telegram_id)
    return _public_terminal_state(sess, free_ok)


async def start_terminal(
    db: AsyncSession, player: User
) -> tuple[User, dict[str, Any], list[str]]:
    free_ok = await _is_terminal_free_today(db, player.telegram_id)
    cost = 0 if free_ok else TERMINAL_COST
    if player.balance < cost:
        raise HTTPException(status_code=400, detail=f"Для подключения нужно ${cost}")

    if cost > 0:
        now = _utc_now()
        cd = (
            await db.execute(
                select(UserCooldown).where(
                    UserCooldown.user_id == player.telegram_id,
                    UserCooldown.action_key == "terminal",
                )
            )
        ).scalar_one_or_none()
        if cd and _ensure_aware(cd.ready_at) > now:
            rem = int((_ensure_aware(cd.ready_at) - now).total_seconds())
            raise HTTPException(status_code=400, detail=f"Следующий взлом терминала через {rem} сек.")
        ready = now + timedelta(seconds=TERMINAL_PAID_COOLDOWN_SEC)
        if cd is None:
            db.add(UserCooldown(user_id=player.telegram_id, action_key="terminal", ready_at=ready))
        else:
            cd.ready_at = ready
        player.balance -= cost
    else:
        db.add(
            DailyQuestState(
                user_id=player.telegram_id,
                day_key=_today_key(),
                quest_key="terminal_free",
                progress=1,
                target=1,
                claimed=True,
            )
        )

    secret = "".join(random.sample("0123456789", 4))
    state = {"secret": secret, "active": True, "history": [], "won": False, "was_free": cost == 0}
    sess = (
        await db.execute(
            select(MinigameSession).where(
                MinigameSession.user_id == player.telegram_id,
                MinigameSession.kind == "terminal",
            )
        )
    ).scalar_one_or_none()
    if sess is None:
        sess = MinigameSession(user_id=player.telegram_id, kind="terminal", state_json=state)
        db.add(sess)
    else:
        sess.state_json = state
        flag_modified(sess, "state_json")

    await db.commit()
    await db.refresh(player)
    msg = "🔓 Терминал 19:45 онлайн — подберите 4 разные цифры!" if cost == 0 else f"🔓 Сессия открыта (-${cost})."
    return player, _public_terminal_state(sess, False), [msg]


async def guess_terminal(
    db: AsyncSession, player: User, code: str
) -> tuple[User, dict[str, Any], list[str]]:
    guess = code.strip()
    if len(guess) != 4 or not guess.isdigit() or len(set(guess)) != 4:
        raise HTTPException(status_code=400, detail="Введите 4 разные цифры (например, 1945)")

    sess = (
        await db.execute(
            select(MinigameSession).where(
                MinigameSession.user_id == player.telegram_id,
                MinigameSession.kind == "terminal",
            )
        )
    ).scalar_one_or_none()
    if sess is None or not (sess.state_json or {}).get("active"):
        raise HTTPException(status_code=400, detail="Сначала запустите сессию терминала")

    data = dict(sess.state_json)
    secret: str = data["secret"]
    marks: list[str] = []
    for i, ch in enumerate(guess):
        if ch == secret[i]:
            marks.append("exact")
        elif ch in secret:
            marks.append("near")
        else:
            marks.append("miss")

    history = list(data.get("history", []))
    history.append({"guess": guess, "marks": marks})
    data["history"] = history
    events: list[str] = []

    if guess == secret:
        attempts_used = len(history)
        was_free = bool(data.get("was_free", False))
        mult = 1.10 if has_pass_1945(player) else 1.0
        base_cash = max(16, 28 - (attempts_used - 1) * 3) if was_free else max(10, 22 - (attempts_used - 1) * 3)
        cash = int(round(base_cash * mult))
        player.balance += cash
        xp_gain = 5 if was_free else 2
        await award_xp(db, player, xp_gain)
        await advance_weekly_pass(db, player.telegram_id, "work", 1)
        bonus_txt = ""
        roll = random.random()
        if was_free and roll < 0.20:
            await add_inventory_item(db, player.telegram_id, "lootbox", 1)
            bonus_txt = " + 📦 Лутбокс!"
        elif roll < (0.50 if was_free else 0.30):
            await add_inventory_item(db, player.telegram_id, "metrotoken", 1)
            bonus_txt = " + 🚇 Жетон!"
        from .mega_content_service import add_express_points

        await add_express_points(db, player, "terminals_won", 20)
        data["active"] = False
        data["won"] = True
        data["secret_revealed"] = secret
        msg = f"💻 Код {secret} взломан с {attempts_used} попытки! +${cash}, +{xp_gain} XP{bonus_txt}"
        record_life_event(db, player.telegram_id, "game", msg)
        events.append(msg)
    elif len(history) >= TERMINAL_MAX_ATTEMPTS:
        data["active"] = False
        data["won"] = False
        data["secret_revealed"] = secret
        events.append(f"⛔ Доступ закрыт. Код был {secret} — попробуйте снова!")

    sess.state_json = data
    flag_modified(sess, "state_json")
    await db.commit()
    await db.refresh(player)
    free_ok = await _is_terminal_free_today(db, player.telegram_id)
    return player, _public_terminal_state(sess, free_ok), events


# ---------------------------------------------------------------------------
# 3. Daily Hidden Caches ("Городские тайники")
# ---------------------------------------------------------------------------


def _todays_caches(day_key: str) -> list[dict[str, Any]]:
    seed = sum(ord(ch) * (i + 1) for i, ch in enumerate(day_key))
    rng = random.Random(seed)
    picked = rng.sample(CACHE_CLUES, 3)
    return [
        {
            "idx": i,
            "place": item["place"],
            "title": item["title"],
            "clue": item["clue"],
            **CACHE_REWARDS[i],
        }
        for i, item in enumerate(picked)
    ]


async def get_daily_caches(db: AsyncSession, player: User) -> list[dict[str, Any]]:
    day_key = _today_key()
    caches = _todays_caches(day_key)
    qkeys = [f"cache_{c['idx']}" for c in caches]
    rows = (
        await db.execute(
            select(DailyQuestState).where(
                DailyQuestState.user_id == player.telegram_id,
                DailyQuestState.day_key == day_key,
                DailyQuestState.quest_key.in_(qkeys),
            )
        )
    ).scalars().all()
    done_set = {r.quest_key for r in rows if r.claimed}
    out: list[dict[str, Any]] = []
    for c in caches:
        found = f"cache_{c['idx']}" in done_set
        out.append(
            {
                "idx": c["idx"],
                "title": c["title"],
                "clue": c["clue"],
                "reward_label": c["label"],
                "found": found,
                "at_cache": (not found) and (player.current_place == c["place"]),
                "place_revealed": c["place"] if found else None,
            }
        )
    return out


async def claim_daily_cache(
    db: AsyncSession, player: User, idx: int
) -> tuple[User, list[dict[str, Any]], list[str]]:
    day_key = _today_key()
    caches = _todays_caches(day_key)
    if not (0 <= idx < len(caches)):
        raise HTTPException(status_code=404, detail="Тайник не найден")
    cdef = caches[idx]
    qk = f"cache_{idx}"
    existing = (
        await db.execute(
            select(DailyQuestState).where(
                DailyQuestState.user_id == player.telegram_id,
                DailyQuestState.day_key == day_key,
                DailyQuestState.quest_key == qk,
            )
        )
    ).scalar_one_or_none()
    if existing and existing.claimed:
        raise HTTPException(status_code=400, detail="Этот тайник уже найден сегодня!")

    if player.current_place != cdef["place"]:
        raise HTTPException(
            status_code=400,
            detail="На этой остановке тайника нет — перечитайте подсказку!",
        )

    mult = 1.10 if has_pass_1945(player) else 1.0
    cash = int(round(int(cdef["money"]) * mult))
    player.balance += cash
    await award_xp(db, player, int(cdef["xp"]))
    for ik, q in cdef["items"].items():
        await add_inventory_item(db, player.telegram_id, ik, int(q))
    await advance_weekly_pass(db, player.telegram_id, "explore", 1)
    from .mega_content_service import add_express_points

    await add_express_points(db, player, "caches_found", 25)

    if existing is None:
        db.add(
            DailyQuestState(
                user_id=player.telegram_id,
                day_key=day_key,
                quest_key=qk,
                progress=1,
                target=1,
                claimed=True,
            )
        )
    else:
        existing.claimed = True

    msg = f"🗺 Тайник «{cdef['title']}» найден на «{cdef['place']}»! Награда: +${cash}, +{cdef['xp']} XP ({cdef['label']})"
    record_life_event(db, player.telegram_id, "quest", msg)
    await db.commit()
    await db.refresh(player)
    return player, await get_daily_caches(db, player), [msg]
