"""Service managing per-player 5-act comic campaign state, secret ending, and side cases."""

from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from ..db.models import DailyQuestState, LifeEvent, User, UserStoryState
from ..game_data.story import (
    STORY_ENDINGS,
    STORY_NPCS,
    STORY_ORDER,
    build_ending_contracts,
    build_side_cases,
    build_step_spec,
)
from .pass_service import advance_weekly_pass
from .user_service import add_inventory_item, award_xp


def _npc_payload(npc_key: str) -> dict[str, str | None]:
    meta = STORY_NPCS.get(npc_key, STORY_NPCS["kebab_chef"])
    return {"key": npc_key, **meta}


async def _ensure_story_row(db: AsyncSession, user_id: int) -> UserStoryState:
    row = await db.get(UserStoryState, user_id)
    if row is None:
        row = UserStoryState(
            user_id=user_id,
            current_step_key="act1_start",
            tokens_found=0,
            choices_json={},
            completed_steps_json=[],
            ending_key=None,
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
    return row


def _check_requirements(
    player: User, state: UserStoryState, spec: dict[str, Any]
) -> tuple[bool, str | None]:
    req_places: list[str] = spec.get("required_places", [])
    if req_places and player.current_place not in req_places:
        return False, f"Отправьтесь на остановку «{spec['required_place_label']}»"
    min_tower = int(spec.get("min_tower_best_floor", 0))
    if min_tower > 0 and player.tower_best_floor < min_tower:
        return False, f"Пройдите хотя бы {min_tower}-й этаж Башни арены"
    min_tokens = int(spec.get("min_tokens", 0))
    if min_tokens > 0 and state.tokens_found < min_tokens:
        return False, f"Нужно собрать жетоны Нулевой ветки ({state.tokens_found}/{min_tokens})"
    return True, None


def _serialize_side_cases(player: User, state: UserStoryState) -> list[dict[str, Any]]:
    choices_map = dict(state.choices_json or {})
    out: list[dict[str, Any]] = []
    for sc in build_side_cases(player.race):
        npc = _npc_payload(sc["npc_key"])
        done = sc["key"] in choices_map
        at_place = player.current_place in sc["required_places"]
        out.append(
            {
                "key": sc["key"],
                "title": sc["title"],
                "scene_place": sc["scene_place"],
                "required_places": sc["required_places"],
                "required_place_label": sc["required_place_label"],
                "narration": sc["narration"],
                "dialogue": sc["dialogue"],
                "npc": npc,
                "completed": done,
                "can_complete": not done and at_place,
                "choices": [
                    {
                        "id": c["id"],
                        "label": c["label"],
                        "hint": c["hint"],
                        "race_tag": c.get("race_tag"),
                    }
                    for c in sc["choices"]
                ],
            }
        )
    return out


async def _serialize_contracts(
    db: AsyncSession, player: User, state: UserStoryState
) -> list[dict[str, Any]]:
    if not state.ending_key:
        return []
    day_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    defs = build_ending_contracts(state.ending_key, player.race)
    if not defs:
        return []
    q_keys = [f"contract_{d['key']}" for d in defs]
    rows = (
        await db.execute(
            select(DailyQuestState).where(
                DailyQuestState.user_id == player.telegram_id,
                DailyQuestState.day_key == day_key,
                DailyQuestState.quest_key.in_(q_keys),
            )
        )
    ).scalars().all()
    done_keys = {r.quest_key for r in rows if r.claimed}
    out: list[dict[str, Any]] = []
    for d in defs:
        qk = f"contract_{d['key']}"
        completed = qk in done_keys
        at_place = player.current_place in d["required_places"]
        out.append(
            {
                "key": d["key"],
                "title": d["title"],
                "scene_place": d["scene_place"],
                "required_places": d["required_places"],
                "required_place_label": d["required_place_label"],
                "narration": d["narration"],
                "dialogue": d["dialogue"],
                "hint": d["hint"],
                "npc": _npc_payload(d["npc_key"]),
                "completed": completed,
                "can_complete": not completed and at_place,
            }
        )
    return out


async def _serialize_story(
    db: AsyncSession, player: User, state: UserStoryState
) -> dict[str, Any]:
    completed = list(state.completed_steps_json or [])
    choices_made = dict(state.choices_json or {})
    is_finished = state.current_step_key == "epilogue" or state.ending_key is not None
    ending_info = (
        {"key": state.ending_key, **STORY_ENDINGS[state.ending_key]}
        if state.ending_key and state.ending_key in STORY_ENDINGS
        else None
    )

    current_chapter = None
    can_advance = False
    block_reason = None
    if not is_finished:
        spec = build_step_spec(state.current_step_key, player.race, choices_made)
        npc = _npc_payload(spec["npc_key"])
        can_advance, block_reason = _check_requirements(player, state, spec)
        current_chapter = {
            "step_key": state.current_step_key,
            "act": spec["act"],
            "act_label": spec["act_label"],
            "title": spec["title"],
            "scene_place": spec["scene_place"],
            "required_places": spec["required_places"],
            "required_place_label": spec["required_place_label"],
            "min_tower_best_floor": spec["min_tower_best_floor"],
            "tokens_awarded": spec["tokens_awarded"],
            "narration": spec["narration"],
            "dialogue": spec["dialogue"],
            "race_special": bool(spec.get("race_special")),
            "npc": npc,
            "choices": [
                {
                    "id": c["id"],
                    "label": c["label"],
                    "hint": c["hint"],
                    "race_tag": c.get("race_tag"),
                    "ending_key": c.get("ending_key"),
                }
                for c in spec["choices"]
            ],
        }

    return {
        "total_chapters": len(STORY_ORDER),
        "completed_count": len(completed),
        "tokens_found": min(5, state.tokens_found),
        "tokens_total": 5,
        "is_finished": is_finished,
        "can_advance": can_advance,
        "block_reason": block_reason,
        "current_chapter": current_chapter,
        "ending": ending_info,
        "completed_log": completed,
        "side_cases": _serialize_side_cases(player, state),
        "contracts": await _serialize_contracts(db, player, state),
    }


async def get_story_state(db: AsyncSession, player: User) -> dict[str, Any]:
    state = await _ensure_story_row(db, player.telegram_id)
    return await _serialize_story(db, player, state)


async def advance_story(
    db: AsyncSession, player: User, step_key: str, choice_id: str
) -> tuple[User, dict[str, Any], list[str], str]:
    state = await _ensure_story_row(db, player.telegram_id)
    if state.current_step_key == "epilogue" or state.ending_key is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Сюжетная линия уже пройдена!",
        )
    if step_key != state.current_step_key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Эта глава уже завершена или ещё не открыта",
        )

    choices_made = dict(state.choices_json or {})
    spec = build_step_spec(state.current_step_key, player.race, choices_made)
    ok, reason = _check_requirements(player, state, spec)
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=reason or "Условие не выполнено",
        )

    choice = next((c for c in spec["choices"] if c["id"] == choice_id), None)
    if choice is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Неизвестный вариант ответа",
        )

    money = int(choice.get("money", 0))
    xp = int(choice.get("xp", 0))
    items: dict[str, int] = dict(choice.get("items") or {})
    if money > 0:
        player.balance += money
    if xp > 0:
        await award_xp(db, player, xp)
    for item_k, qty in items.items():
        await add_inventory_item(db, player.telegram_id, item_k, int(qty))

    tokens_add = int(spec.get("tokens_awarded", 0))
    state.tokens_found = min(5, state.tokens_found + tokens_add)

    choices_made[step_key] = choice_id
    state.choices_json = choices_made
    flag_modified(state, "choices_json")

    npc = STORY_NPCS.get(spec["npc_key"], STORY_NPCS["kebab_chef"])
    completed = list(state.completed_steps_json or [])
    completed.append(
        {
            "step_key": step_key,
            "act_label": spec["act_label"],
            "title": spec["title"],
            "npc_name": npc["name"],
            "choice_label": choice["label"],
            "reply": choice["reply"],
        }
    )
    state.completed_steps_json = completed
    flag_modified(state, "completed_steps_json")

    events: list[str] = []
    reward_parts: list[str] = []
    if money > 0:
        reward_parts.append(f"+${money}")
    if xp > 0:
        reward_parts.append(f"+{xp} XP")
    if tokens_add > 0:
        reward_parts.append(f"Жетон {state.tokens_found}/5")
    if items:
        reward_parts.append(f"Трофеи: +{sum(items.values())} шт.")

    ending_key = choice.get("ending_key")
    if ending_key and ending_key in STORY_ENDINGS:
        state.ending_key = ending_key
        state.current_step_key = "epilogue"
        player.story_ending_key = ending_key
        end_meta = STORY_ENDINGS[ending_key]
        chronicle_txt = end_meta["chronicle"].format(nick=player.nickname)
        db.add(LifeEvent(user_id=None, category="city", text=chronicle_txt))
        events.append(f"🎬 Финал «{end_meta['title']}»! {end_meta['reward_label']}")
    else:
        state.current_step_key = str(spec["next_step"])
        events.append(f"📖 Глава «{spec['title']}» завершена ({', '.join(reward_parts)})")
        db.add(
            LifeEvent(
                user_id=player.telegram_id,
                category="life",
                text=events[0],
            )
        )

    await db.commit()
    await db.refresh(player)
    await db.refresh(state)
    return player, await _serialize_story(db, player, state), events, str(choice["reply"])


async def complete_side_case(
    db: AsyncSession, player: User, case_key: str, choice_id: str
) -> tuple[User, dict[str, Any], list[str], str]:
    state = await _ensure_story_row(db, player.telegram_id)
    choices_made = dict(state.choices_json or {})
    if case_key in choices_made:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Это побочное дело уже закрыто!",
        )

    sc = next((c for c in build_side_cases(player.race) if c["key"] == case_key), None)
    if sc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Побочное дело не найдено",
        )
    if player.current_place not in sc["required_places"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Отправьтесь на остановку «{sc['required_place_label']}»",
        )

    choice = next((c for c in sc["choices"] if c["id"] == choice_id), None)
    if choice is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Неизвестное действие",
        )

    money = int(choice.get("money", 0))
    xp = int(choice.get("xp", 0))
    items: dict[str, int] = dict(choice.get("items") or {})
    if money > 0:
        player.balance += money
    if xp > 0:
        await award_xp(db, player, xp)
    for item_k, qty in items.items():
        await add_inventory_item(db, player.telegram_id, item_k, int(qty))

    choices_made[case_key] = choice_id
    state.choices_json = choices_made
    flag_modified(state, "choices_json")

    ev = f"🕵️ Побочное дело «{sc['title']}» закрыто ({choice['hint']})"
    db.add(LifeEvent(user_id=player.telegram_id, category="life", text=ev))
    await db.commit()
    await db.refresh(player)
    await db.refresh(state)
    return player, await _serialize_story(db, player, state), [ev], str(choice["reply"])


async def claim_story_contract(
    db: AsyncSession, player: User, contract_key: str
) -> tuple[User, dict[str, Any], list[str], str]:
    state = await _ensure_story_row(db, player.telegram_id)
    if not state.ending_key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Фракционные контракты открываются после финала основной кампании",
        )
    defs = build_ending_contracts(state.ending_key, player.race)
    cdef = next((c for c in defs if c["key"] == contract_key), None)
    if cdef is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Контракт не найден"
        )
    if player.current_place not in cdef["required_places"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Отправьтесь на остановку «{cdef['required_place_label']}»",
        )

    day_key = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    qk = f"contract_{contract_key}"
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
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Этот контракт на сегодня уже выполнен!",
        )

    if existing is None:
        existing = DailyQuestState(
            user_id=player.telegram_id,
            day_key=day_key,
            quest_key=qk,
            progress=1,
            target=1,
            claimed=True,
        )
        db.add(existing)
    else:
        existing.progress = 1
        existing.claimed = True

    player.balance += int(cdef["money"])
    await award_xp(db, player, int(cdef["xp"]))
    for item_k, qty in (cdef.get("items") or {}).items():
        await add_inventory_item(db, player.telegram_id, item_k, int(qty))
    await advance_weekly_pass(db, player.telegram_id, "work", 1)

    ev = f"📋 Контракт финала «{cdef['title']}» выполнен ({cdef['hint']})!"
    db.add(LifeEvent(user_id=player.telegram_id, category="quest", text=ev))
    await db.commit()
    await db.refresh(player)
    await db.refresh(state)
    return player, await _serialize_story(db, player, state), [ev], str(cdef["dialogue"])
