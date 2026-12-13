from enum import IntEnum
import random

from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import User, WorldState
from ..game_data import ACHIEVEMENTS
from .user_service import unlock_achievement


class Weather(IntEnum):
    SUNNY = 0
    CLOUDY = 1
    RAINING = 2
    SNOWY = 3
    THUNDERSTORM = 4
    HURRICANE = 5


WEATHER_LABELS: dict[Weather, tuple[str, str]] = {
    Weather.SUNNY: ("☀️", "Ясно"),
    Weather.CLOUDY: ("☁️", "Облачно"),
    Weather.RAINING: ("🌧️", "Дождь"),
    Weather.SNOWY: ("❄️", "Снег"),
    Weather.THUNDERSTORM: ("⛈️", "Гроза"),
    Weather.HURRICANE: ("🌀", "Ураган"),
}


def parse_weather(weather_code: str | None, day: int = 0) -> Weather:
    if not weather_code or day >= len(weather_code):
        return Weather.SUNNY
    try:
        return Weather(int(weather_code[day]))
    except (ValueError, KeyError):
        return Weather.SUNNY


async def apply_weather_damage(db: AsyncSession, player: User) -> list[str]:
    """Apply random weather hazard when outdoors."""
    world = await db.get(WorldState, 1)
    if world is None:
        return []

    weather = parse_weather(world.weather_code, 0)
    hazards: dict[Weather, tuple[float, tuple[int, int], str, str | None]] = {
        Weather.RAINING: (1.0, (1, 10), "💧 Вы поскользнулись на мокрой земле и упали", None),
        Weather.SNOWY: (3.0, (5, 20), "❄ Вы поскользнулись на льду и упали", None),
        Weather.THUNDERSTORM: (7.0, (60, 100), "⚡ В вас попала молния!", "lightning_achieve"),
        Weather.HURRICANE: (20.0, (40, 100), "🌀 Вы пострадали из-за урагана!", None),
    }
    if weather not in hazards:
        return []

    chance, dmg_range, msg, ach_key = hazards[weather]
    if random.uniform(0, 100) <= chance:
        dmg = random.randint(*dmg_range)
        # Frog race takes half weather damage ("Дитя непогоды")
        if player.race == "🐸" and weather in {Weather.RAINING, Weather.SNOWY}:
            dmg = max(1, dmg // 2)
        player.health = max(0, player.health - dmg)
        events = [f"{msg} (-{dmg} ❤️)"]
        if ach_key:
            unlocked = await unlock_achievement(db, player, ach_key)
            for k in unlocked:
                ach = ACHIEVEMENTS.get(k)
                if ach:
                    events.append(
                        f"🏆 Новое достижение: {ach.ru_name} (+${ach.money_reward}, +{ach.xp_reward} XP)"
                    )
        return events
    return []
