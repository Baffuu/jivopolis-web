export const RACE_ART: Record<string, string> = {
  "🐱": "/art/race-cat.webp",
  "🐶": "/art/race-dog.webp",
  "🦝": "/art/race-raccoon.webp",
  "🐸": "/art/race-frog.webp",
  "🦉": "/art/race-owl.webp",
};

export function getRacePortrait(raceEmoji: string): string {
  return RACE_ART[raceEmoji] ?? "/art/race-cat.webp";
}

export function getSceneArt(place: string): string {
  const lower = place.toLowerCase();
  if (
    lower.includes("нулевая") ||
    lower.includes("котай-главный") ||
    lower.includes("историческая") ||
    lower.includes("кольцевая")
  ) {
    return "/art/scene-zero.webp";
  }
  if (
    lower.includes("стадион") ||
    lower.includes("арена") ||
    lower.includes("победа")
  ) {
    return "/art/scene-arena.webp";
  }
  if (
    lower.includes("первоапрельская") ||
    lower.includes("котайский проспект") ||
    lower.includes("радио")
  ) {
    return "/art/scene-radio.webp";
  }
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
    return "/art/scene-station.webp";
  }
  if (
    lower.includes("горный") ||
    lower.includes("уголь") ||
    lower.includes("агзамогорск") ||
    lower.includes("завод") ||
    lower.includes("глинянка")
  ) {
    return "/art/scene-mine.webp";
  }
  if (lower.includes("морской") || lower.includes("ридиполь") || lower.includes("река")) {
    return "/art/scene-sea.webp";
  }
  if (lower.includes("площадь максима")) {
    return "/art/scene-square.webp";
  }
  if (
    lower.includes("тц") ||
    lower.includes("торговый центр") ||
    lower.includes("рынок") ||
    lower.includes("зоопарк") ||
    lower.includes("георгиевская") ||
    lower.includes("макеевка") ||
    lower.includes("шелби") ||
    lower.includes("жодино")
  ) {
    return "/art/scene-mall.webp";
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
    return "/art/scene-uni.webp";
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
    return "/art/scene-farm.webp";
  }
  return "/art/scene-city.webp";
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

export type GameIconKey =
  | "city_tram"
  | "map_compass"
  | "backpack"
  | "phone"
  | "walk_sneaker"
  | "home_key"
  | "move_quick"
  | "move_heavy"
  | "move_guard"
  | "move_trick"
  | "arena_tower"
  | "street_duel"
  | "mailbox_gift"
  | "shop_diner"
  | "bank_vault"
  | "mine_helmet"
  | "sea_fishing"
  | "police_siren"
  | "hud_coin"
  | "hud_heart"
  | "clan_hq"
  | "radio_fm"
  | "quest_board"
  | "crypto_rocket";

export function getGameIcon(key: GameIconKey): string {
  return `/art/icons/${key}.webp`;
}

export function getLocationSticker(locKey: string): string {
  if (locKey === "arena") return getGameIcon("arena_tower");
  if (locKey === "bank") return getGameIcon("bank_vault");
  if (locKey === "mineshaft" || locKey === "resource_factory") return getGameIcon("mine_helmet");
  if (locKey === "fishing") return getGameIcon("sea_fishing");
  if (locKey === "farm") return "/art/masks/cow.webp";
  if (locKey === "exchange_center") return getGameIcon("crypto_rocket");
  if (locKey === "central_market" || locKey === "resource_market") return getGameIcon("hud_coin");
  if (locKey === "oscar_shop" || locKey === "mall_maximdom") return getGameIcon("mailbox_gift");
  if (locKey.startsWith("factory_") || locKey === "uni_jivopolis" || locKey === "history_museum")
    return getGameIcon("quest_board");
  if (locKey === "med_institute" || locKey.startsWith("hospital_")) return getGameIcon("hud_heart");
  if (locKey === "pizzeria_owl") return getGameIcon("shop_diner");
  return getGameIcon("city_tram");
}

export function getShopSticker(shopKey: string): string {
  if (shopKey.includes("kebab") || shopKey.includes("japan") || shopKey.includes("pizza")) {
    return getGameIcon("shop_diner");
  }
  if (shopKey.includes("hospital") || shopKey.includes("clinic")) {
    return getGameIcon("hud_heart");
  }
  if (shopKey.includes("fishing")) return getGameIcon("sea_fishing");
  if (shopKey.includes("crime")) return getGameIcon("street_duel");
  if (shopKey.includes("phone") || shopKey.includes("radio")) return getGameIcon("radio_fm");
  if (shopKey.includes("building")) return getGameIcon("home_key");
  if (shopKey.includes("zoo")) return "/art/masks/cow.webp";
  return getGameIcon("mailbox_gift");
}

const _TOWER_BOT_MASKS = [
  "wolf",
  "fox",
  "robot",
  "alien",
  "beaver",
  "clown",
  "moyai",
  "penguin",
  "hedgehog",
  "walrus",
  "parrot",
  "ghost",
];

export const RACE_CUTSCENE_ART: Record<string, string> = {
  "🐱": "/art/intro-cat.webp",
  "🐶": "/art/intro-dog.webp",
  "🦝": "/art/intro-raccoon.webp",
  "🐸": "/art/intro-frog.webp",
  "🦉": "/art/intro-owl.webp",
};

export function getRaceCutsceneArt(raceEmoji: string): string {
  return RACE_CUTSCENE_ART[raceEmoji] ?? "/art/intro-cat.webp";
}

export function pickTowerBotMask(name: string, floor: number, isBoss: boolean): string {
  if (isBoss) return floor % 10 === 0 ? "robot" : "wolf";
  let h = floor * 131;
  for (let i = 0; i < name.length; i++) {
    h = (h * 31 + name.charCodeAt(i)) | 0;
  }
  return _TOWER_BOT_MASKS[Math.abs(h) % _TOWER_BOT_MASKS.length];
}

const NPC_PORTRAIT_SET = new Set([
  "kebab_chef",
  "radio_host",
  "archivist",
  "semen",
  "oscar",
  "warden",
  "agent_fox",
  "dispatcher",
]);

export function getNpcPortrait(npcKey?: string | null): string | null {
  if (!npcKey || !NPC_PORTRAIT_SET.has(npcKey)) return null;
  return `/art/npc/${npcKey}.webp`;
}

const FRAME_CLASS_MAP: Record<string, string> = {
  gold: "border-[2.5px] border-[#ffbe3b] shadow-[0_0_12px_rgba(255,190,59,0.55)]",
  mint: "border-[2.5px] border-[#36c98e] shadow-[0_0_12px_rgba(54,201,142,0.55)]",
  crimson: "border-[2.5px] border-[#ef4459] shadow-[0_0_12px_rgba(239,68,89,0.6)]",
};

export function getAvatarFrameClass(
  frameKey?: string | null,
  isClub?: boolean,
  fallback = "border-[2.5px] border-[#07060b] shadow-[3px_3px_0_#07060b]"
): string {
  if (isClub) {
    return "border-[2.5px] border-[#ffcf56] shadow-[0_0_14px_rgba(255,207,86,0.7),0_0_4px_rgba(255,120,71,0.85)]";
  }
  return (frameKey && FRAME_CLASS_MAP[frameKey]) || fallback;
}

const TITLE_LABELS: Record<string, string> = {
  novice: "Житель Вокзальной",
  tower_5: "Боец Башни",
  duelist: "Мастер Дуэлей",
  fish_master: "Король Морского",
  story_hero: "Герой 19:45",
  port_captain: "Капитан Причала",
  radio_keeper: "Хранитель Эфира",
};

export function getTitleLabel(titleKey?: string | null): string | null {
  if (!titleKey || titleKey === "novice") return null;
  return TITLE_LABELS[titleKey] ?? null;
}

export function getTimeOfDayMood(date = new Date()): {
  label: string;
  overlayClass: string;
  isNight: boolean;
} {
  const h = date.getHours();
  if (h >= 6 && h < 12) {
    return {
      label: "Утро",
      overlayClass: "bg-gradient-to-t from-[#100e17] via-[#2a1f1c]/20 to-amber-200/12",
      isNight: false,
    };
  }
  if (h >= 12 && h < 18) {
    return {
      label: "День",
      overlayClass: "bg-gradient-to-t from-[#100e17] via-[#121622]/25 to-sky-200/8",
      isNight: false,
    };
  }
  if (h >= 18 && h < 23) {
    return {
      label: "Вечер",
      overlayClass: "bg-gradient-to-t from-[#0c0914] via-[#241226]/35 to-rose-400/12",
      isNight: true,
    };
  }
  return {
    label: "Ночь",
    overlayClass: "bg-gradient-to-t from-[#08070f] via-[#0c0a18]/45 to-indigo-950/35",
    isNight: true,
  };
}
