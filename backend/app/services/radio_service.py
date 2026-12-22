from collections import OrderedDict
from datetime import datetime, timezone
import hashlib
import re
from typing import Any, Literal

import edge_tts
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import ClanBattleHistory, LifeEvent, User, UserPet, WorldState
from ..game_data import RANDOM_TEXTS
from ..game_data.story import STORY_ENDINGS
from .city_events_service import get_active_city_event
from .user_service import ensure_world_initialized, get_inventory_map
from .weather_service import WEATHER_LABELS, parse_weather

VOICE_MAP: dict[str, tuple[str, str]] = {
    "dmitry": ("ru-RU-DmitryNeural", "Дмитрий (ночной эфир)"),
    "svetlana": ("ru-RU-SvetlanaNeural", "Светлана (утренняя сводка)"),
}

_AUDIO_CACHE: OrderedDict[str, bytes] = OrderedDict()
_MAX_CACHE_ITEMS = 24

_SAFE_SPEECH_RE = re.compile(r"[^0-9A-Za-zА-Яа-яЁё\s.,!?:;-]+")


def _clean_for_speech(text: str) -> str:
    """Turn UI text into clean Russian announcer speech compatible with Edge-TTS."""
    cleaned = (
        text.replace("$", " долларов ")
        .replace("XP", " опыта")
        .replace("FM", " эф эм ")
        .replace("—", ", ")
        .replace("–", ", ")
        .replace("…", ".")
        .replace("«", "")
        .replace("»", "")
    )
    cleaned = _SAFE_SPEECH_RE.sub(" ", cleaned)
    cleaned = re.sub(r"\s+([.,!?:;])", r"\1", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


async def build_radio_broadcast(db: AsyncSession, player: User) -> dict[str, Any]:
    """Compile live script, display lines, and speech-tuned narration for 71.0 FM."""
    world: WorldState = await ensure_world_initialized(db)
    inv = await get_inventory_map(db, player.telegram_id)
    has_radio = inv.get("radio", 0) > 0 or inv.get("phone", 0) > 0
    now = datetime.now(timezone.utc)
    w_today = parse_weather(world.weather_code, 0)
    w_tomorrow = parse_weather(world.weather_code, 1)
    _, label_today = WEATHER_LABELS[w_today]
    _, label_tomorrow = WEATHER_LABELS[w_tomorrow]

    news_rows = (
        await db.execute(
            select(LifeEvent)
            .where(LifeEvent.user_id.is_(None))
            .order_by(desc(LifeEvent.id))
            .limit(4)
        )
    ).scalars().all()
    satire = RANDOM_TEXTS[now.minute % len(RANDOM_TEXTS)]
    active_ev = get_active_city_event(world, now)
    ending_line = (
        STORY_ENDINGS[player.story_ending_key]["radio_line"]
        if getattr(player, "story_ending_key", None) in STORY_ENDINGS
        else None
    )
    extra_lines: list[str] = []
    if getattr(player, "title_key", None) == "port_captain":
        extra_lines.append("Отдельный привет Капитану Причала — зелёный маяк Старого Порта виден даже с крыши студии!")
    pet = await db.get(UserPet, player.telegram_id)
    if pet is not None:
        extra_lines.append(f"Передаём привет вашему верному спутнику по кличке {pet.name}!")
    from .club_service import has_pass_1945

    if has_pass_1945(player):
        extra_lines.append("Обладателям Золотого билета 19:45 — зелёный свет на всех линиях метро этой ночью!")
    last_battle = (
        await db.execute(select(ClanBattleHistory).order_by(desc(ClanBattleHistory.id)).limit(1))
    ).scalar_one_or_none()
    if last_battle and (last_battle.winners_json or []):
        champ = last_battle.winners_json[0]
        extra_lines.append(f"Напоминаем: в Битве районов лидировал клан «{champ.get('name', '')}»!")

    from ..db.models import CityRaidBoss, LotteryHistory
    from .mega_content_service import _bm_items, _bm_window_key

    today_boss = await db.get(CityRaidBoss, now.strftime("%Y-%m-%d"))
    if today_boss is not None:
        if today_boss.defeated:
            extra_lines.append(f"Сводка дня: рейд-босс «{today_boss.name}» уже повержен дружной толпой!")
        else:
            extra_lines.append(
                f"Осторожно у остановки «{today_boss.place}»: бродит {today_boss.name}, осталось {today_boss.hp} HP!"
            )

    wkey, _ = _bm_window_key()
    _, hot = _bm_items(wkey)
    from ..game_data import ITEMS, RESOURCES

    hdef = ITEMS.get(hot["item_key"]) or RESOURCES.get(hot["item_key"])
    hname = getattr(hdef, "ru_name", hot["item_key"])
    extra_lines.append(f"Слух с переулков: прямо сейчас на Чёрном рынке +55% за «{hname}»!")

    last_lot = (
        await db.execute(select(LotteryHistory).order_by(desc(LotteryHistory.id)).limit(1))
    ).scalar_one_or_none()
    if last_lot is not None:
        extra_lines.append(
            f"Поздравляем победителя Лотереи 19:45: {last_lot.winner_name} забрал ${last_lot.pot}!"
        )

    lines = [
        f"Слушайте Голос Котая, частота 71.0! В Живополисе {now.hour:02d}:{now.minute:02d} UTC.",
        f"Погода за окном: {label_today}. На завтра синоптики обещают: {label_tomorrow}.",
        f"Событие в городе: {active_ev['title']} ({active_ev['bonus_tag']}).",
        *([ending_line] if ending_line else []),
        *extra_lines,
        f"В городской казне сейчас ${world.treasury:,}.",
        *(n.text for n in news_rows),
        f"Цитата часа: {satire}",
    ]

    spoken_parts = [
        "Вы слушаете радио Голос Котая, частота семьдесят один и ноль эф эм.",
        f"В Живополисе сейчас {now.hour} часов и {now.minute} минут.",
        f"Погода в округе, {label_today.lower()}. Завтра ожидается {label_tomorrow.lower()}.",
        f"Сейчас в городе идёт событие: {_clean_for_speech(active_ev['title'])}.",
        *([_clean_for_speech(ending_line)] if ending_line else []),
        *(_clean_for_speech(x) for x in extra_lines),
        f"В казне города находится {world.treasury} долларов.",
        *(_clean_for_speech(n.text) for n in news_rows),
        f"А теперь рубрика мысли вслух: {_clean_for_speech(satire)}",
        "Удачной смены, жители Живополиса. Оставайтесь на нашей волне!",
    ]

    return {
        "has_radio": has_radio,
        "frequency": "71.0 FM",
        "station_name": "Голос Котая",
        "script": " ".join(lines),
        "tts_script": " ".join(spoken_parts),
        "lines": lines,
        "voices": [
            {"key": k, "label": label} for k, (_, label) in VOICE_MAP.items()
        ],
    }


_PIPER_VOICES = {
    "dmitry": "ru_RU-dmitri-medium",
    "svetlana": "ru_RU-irina-medium",
}
_PIPER_MODELS: dict[str, object] = {}
_INFLIGHT_SYNTH: dict[str, object] = {}
_PIPER_LOCK = None


def _get_piper_lock():
    global _PIPER_LOCK
    if _PIPER_LOCK is None:
        import threading

        _PIPER_LOCK = threading.Lock()
    return _PIPER_LOCK


def _synthesize_piper_mp3_sync(safe_text: str, voice_key: str) -> bytes:
    """Synthesize natural offline Russian neural speech via Piper VITS + LAME MP3."""
    from pathlib import Path
    import lameenc
    from piper_tts import PiperVoice, download_voices

    model_name = _PIPER_VOICES.get(voice_key, _PIPER_VOICES["dmitry"])
    voices_dir = Path(__file__).resolve().parents[3] / ".tts_voices"
    voices_dir.mkdir(parents=True, exist_ok=True)
    onnx_path = voices_dir / f"{model_name}.onnx"

    with _get_piper_lock():
        voice = _PIPER_MODELS.get(model_name)
        if voice is None:
            if not onnx_path.exists():
                download_voices.download_voice(model_name, voices_dir)
            voice = PiperVoice.load(onnx_path)
            _PIPER_MODELS[model_name] = voice

    chunks = list(voice.synthesize(safe_text))  # type: ignore[attr-defined]
    if not chunks:
        raise RuntimeError(f"Piper returned empty chunks for {model_name}")

    sample_rate = chunks[0].sample_rate
    pcm = b"".join(ch.audio_int16_bytes for ch in chunks)
    encoder = lameenc.Encoder()
    encoder.set_bit_rate(96)
    encoder.set_in_sample_rate(sample_rate)
    encoder.set_channels(1)
    encoder.set_quality(4)
    mp3_bytes = bytes(encoder.encode(pcm) + encoder.flush())
    if not mp3_bytes:
        raise RuntimeError("LAME MP3 encoder produced empty output")
    return mp3_bytes


async def _synthesize_edge_once(
    safe_text: str,
    voice_id: str,
    rate: str = "+2%",
) -> bytes:
    """Run a single fast Edge-TTS synthesis request over an IPv4 connector."""
    import socket
    import aiohttp

    async with aiohttp.TCPConnector(family=socket.AF_INET) as connector:
        comm = edge_tts.Communicate(
            safe_text,
            voice=voice_id,
            rate=rate,
            connector=connector,
            connect_timeout=4,
            receive_timeout=7,
            max_retries=0,
        )
        chunks: list[bytes] = []
        async for chunk in comm.stream():
            if chunk.get("type") == "audio" and chunk.get("data"):
                chunks.append(chunk["data"])
        audio = b"".join(chunks)
        if not audio:
            raise RuntimeError(f"Empty audio stream for {voice_id}")
        return audio


async def _run_hybrid_tts(
    digest: str,
    safe_text: str,
    voice_id: str,
    voice_key: str,
) -> bytes:
    """Try studio Edge Neural TTS first (7s cap), then instant offline Piper VITS."""
    import asyncio

    edge_exc: Exception | None = None
    try:
        try:
            audio = await asyncio.wait_for(
                _synthesize_edge_once(safe_text, voice_id), timeout=7.2
            )
            if audio:
                return audio
        except Exception as exc:
            edge_exc = exc

        try:
            return await asyncio.to_thread(
                _synthesize_piper_mp3_sync, safe_text, voice_key
            )
        except Exception as piper_exc:
            raise RuntimeError(
                f"TTS synthesis failed (edge={edge_exc}; piper={piper_exc})"
            ) from piper_exc
    finally:
        _INFLIGHT_SYNTH.pop(digest, None)


async def synthesize_radio_mp3(
    text: str, voice_key: Literal["dmitry", "svetlana"] = "dmitry"
) -> bytes:
    """Synthesize or fetch cached MP3 audio (Edge Neural TTS with local Piper fallback)."""
    import asyncio

    voice_id = VOICE_MAP.get(voice_key, VOICE_MAP["dmitry"])[0]
    safe_text = _clean_for_speech(text)
    digest = hashlib.sha256(f"{voice_id}:{safe_text}".encode("utf-8")).hexdigest()
    cached = _AUDIO_CACHE.get(digest)
    if cached is not None:
        _AUDIO_CACHE.move_to_end(digest)
        return cached

    task = _INFLIGHT_SYNTH.get(digest)
    if task is None:
        task = asyncio.create_task(
            _run_hybrid_tts(digest, safe_text, voice_id, voice_key)
        )
        _INFLIGHT_SYNTH[digest] = task

    try:
        audio = await asyncio.shield(task)  # type: ignore[arg-type]
    finally:
        if getattr(task, "done", lambda: False)():
            _INFLIGHT_SYNTH.pop(digest, None)

    if not audio:
        raise RuntimeError("Empty or failed TTS stream")

    _AUDIO_CACHE[digest] = audio
    if len(_AUDIO_CACHE) > _MAX_CACHE_ITEMS:
        _AUDIO_CACHE.popitem(last=False)
    return audio
