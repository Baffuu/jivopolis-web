export const RACE_ART: Record<string, string> = {
  "🐱": "/art/race-cat.jpg",
  "🐶": "/art/race-dog.jpg",
  "🦝": "/art/race-raccoon.jpg",
  "🐸": "/art/race-frog.jpg",
  "🦉": "/art/race-owl.jpg",
};

export function getRacePortrait(raceEmoji: string): string {
  return RACE_ART[raceEmoji] ?? "/art/race-cat.jpg";
}

export function getSceneArt(place: string): string {
  const lower = place.toLowerCase();
  if (
    lower.includes("вокзал") ||
    lower.includes("аэропорт") ||
    lower.includes("станция") ||
    lower.includes("автостанция") ||
    lower.includes("борисов-центральный") ||
    lower.includes("смиловичи") ||
    lower.includes("максиград") ||
    lower.includes("александровская")
  ) {
    return "/art/scene-station.jpg";
  }
  if (
    lower.includes("горный") ||
    lower.includes("уголь") ||
    lower.includes("агзамогорск") ||
    lower.includes("завод") ||
    lower.includes("глинянка")
  ) {
    return "/art/scene-mine.jpg";
  }
  if (lower.includes("морской") || lower.includes("ридиполь") || lower.includes("река")) {
    return "/art/scene-sea.jpg";
  }
  if (
    lower.includes("тц") ||
    lower.includes("торговый центр") ||
    lower.includes("рынок") ||
    lower.includes("площадь максима") ||
    lower.includes("зоопарк") ||
    lower.includes("георгиевская") ||
    lower.includes("макеевка") ||
    lower.includes("шелби") ||
    lower.includes("жодино")
  ) {
    return "/art/scene-mall.jpg";
  }
  if (
    lower.includes("университет") ||
    lower.includes("гимназия") ||
    lower.includes("школа") ||
    lower.includes("живбанк") ||
    lower.includes("больниц") ||
    lower.includes("мединститут") ||
    lower.includes("фап") ||
    lower.includes("ратуша")
  ) {
    return "/art/scene-uni.jpg";
  }
  if (
    lower.includes("роща") ||
    lower.includes("деревня") ||
    lower.includes("агрогородок") ||
    lower.includes("остинт") ||
    lower.includes("красный") ||
    lower.includes("старокотай") ||
    lower.includes("загорье") ||
    lower.includes("глубинка") ||
    lower.includes("цель") ||
    lower.includes("микитай") ||
    lower.includes("деревцы") ||
    lower.includes("зелёный луг") ||
    lower.includes("ботаническая")
  ) {
    return "/art/scene-farm.jpg";
  }
  return "/art/scene-city.jpg";
}

export const SOULFUL_WHISPERS: string[] = [
  "Фонари зажигаются раньше обычного — в городе снова намечается движ.",
  "Типичное состояние жителя Живополиса — $0, но настроение боевое.",
  "Где-то вдалеке слышен гудок вечерней электрички.",
  "Говорят, дядя Оскар в Остинте особенно уважает тех, кто не забывает о шахте.",
  "Даже в дождливый вечер в Енот-Кебабе тепло и пахнет шаурмой.",
  "Мы все равны: и разумные существа, и жабы.",
  "Среди старых кварталов всегда найдётся короткий путь пешком.",
];

export function getPlaceWhisper(place: string): string {
  let hash = 0;
  for (let i = 0; i < place.length; i++) {
    hash = (hash * 31 + place.charCodeAt(i)) | 0;
  }
  return SOULFUL_WHISPERS[Math.abs(hash) % SOULFUL_WHISPERS.length];
}

export function formatFoodEffect(
  type: string | null | undefined,
  typeParam: number | null | undefined
): string | null {
  if (type !== "food" && type !== "medicine") return null;
  if (typeParam === 1000) return "⚠️ Риск отравления: -100..+10 HP";
  if (typeParam === 900) return "🎲 Уличная еда: -10..+5 HP";
  const hp = typeof typeParam === "number" ? typeParam : 15;
  return `❤️ Восстанавливает +${hp} HP`;
}

export function getWeatherRiskNote(code: number | undefined): {
  mode: "clear" | "rain" | "snow" | "storm" | "hurricane";
  hint: string | null;
} {
  switch (code) {
    case 2:
      return { mode: "rain", hint: "Мокрый асфальт: 1% шанс поскользнуться в пути" };
    case 3:
      return { mode: "snow", hint: "Гололёд: 3% шанс упасть на прогулке/в пути" };
    case 4:
      return { mode: "storm", hint: "Гроза: 7% риск молнии, но редкий улов в Море!" };
    case 5:
      return { mode: "hurricane", hint: "Ураган: 20% риск травмы на улице, штормовой клёв!" };
    default:
      return { mode: "clear", hint: null };
  }
}
