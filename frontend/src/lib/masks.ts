export interface BoxAnchor {
  cx: number;
  cy: number;
  widthPct: number;
  tiltDeg: number;
}

export interface HeadBoxAnchor extends BoxAnchor {
  veilCx: number;
  veilCy: number;
  veilW: number;
  veilH: number;
  veilOpacity: number;
}

export interface RaceAnchors {
  head: HeadBoxAnchor;
  neck: BoxAnchor;
  lapel: BoxAnchor;
}

export type MaskPlacementKind = "head" | "neck" | "pendant" | "lapel" | "wings" | "festive";

export interface MaskPlacementSpec {
  kind: MaskPlacementKind;
  scale?: number;
  dy?: number;
  tiltOffset?: number;
}

export const MASK_PLACEMENTS: Record<string, MaskPlacementSpec> = {
  // 18 sculpted full-head masks
  fox: { kind: "head", scale: 1.03, dy: -0.5 },
  wolf: { kind: "head", scale: 1.03, dy: 0 },
  cow: { kind: "head", scale: 1.04, dy: -0.5 },
  walrus: { kind: "head", scale: 0.99, dy: 1 },
  hedgehog: { kind: "head", scale: 1.0, dy: 0.5 },
  hamster: { kind: "head", scale: 0.99, dy: 0.5 },
  parrot: { kind: "head", scale: 1.01, dy: 0.5 },
  beaver: { kind: "head", scale: 0.99, dy: 0.5 },
  penguin: { kind: "head", scale: 0.99, dy: 0.5 },
  clown: { kind: "head", scale: 0.96, dy: 1 },
  ghost: { kind: "head", scale: 1.07, dy: 2.5 },
  alien: { kind: "head", scale: 0.94, dy: 1 },
  robot: { kind: "head", scale: 0.93, dy: 2 },
  snowman: { kind: "head", scale: 0.96, dy: 1 },
  moyai: { kind: "head", scale: 0.91, dy: 1.5 },
  santa_claus: { kind: "head", scale: 0.97, dy: 2 },
  mrs_claus: { kind: "head", scale: 1.0, dy: 1 },
  shit: { kind: "head", scale: 0.93, dy: 1.5 },

  // 6 neck/collar draped wearables
  gold_medal: { kind: "neck", scale: 0.98 },
  silver_medal: { kind: "neck", scale: 0.98 },
  bronze_medal: { kind: "neck", scale: 0.98 },
  stethoscope: { kind: "neck", scale: 1.02 },
  seashell: { kind: "neck", scale: 0.96 },
  palm: { kind: "neck", scale: 1.05 },

  // Ice crystal chest pendant
  snowflake: { kind: "pendant", scale: 0.70, dy: 1 },

  // 7 lapel / chest pins & folding fan
  rose: { kind: "lapel", scale: 1.02 },
  tulip: { kind: "lapel", scale: 1.02 },
  clover: { kind: "lapel", scale: 1.0 },
  cactus: { kind: "lapel", scale: 1.0 },
  potted_plant: { kind: "lapel", scale: 1.04 },
  xmas_tree: { kind: "lapel", scale: 1.06 },
  fan: { kind: "lapel", scale: 1.24, dy: -1, tiltOffset: -10 },

  // Translucent shoulder wings
  fairy: { kind: "wings" },

  // Celebration framing props
  confetti: { kind: "festive" },
  fireworks: { kind: "festive" },
  party_popper: { kind: "festive" },
};

export function getMaskAssetPath(maskKey: string | null): string | null {
  if (!maskKey || !(maskKey in MASK_PLACEMENTS)) return null;
  return `/art/masks/${maskKey}.webp`;
}

// Calibrated to the 5 illustrated 1024x1024 portraits in frontend/public/art/race-*.jpg
export const RACE_ANCHORS: Record<string, RaceAnchors> = {
  "🐱": {
    head: {
      cx: 50,
      cy: 36,
      widthPct: 62,
      tiltDeg: 0,
      veilCx: 50,
      veilCy: 33.5,
      veilW: 60,
      veilH: 54,
      veilOpacity: 0.95,
    },
    neck: { cx: 50, cy: 78.5, widthPct: 43, tiltDeg: 0 },
    lapel: { cx: 65, cy: 78, widthPct: 28, tiltDeg: 5 },
  },
  "🐶": {
    head: {
      cx: 49.5,
      cy: 37.5,
      widthPct: 64,
      tiltDeg: -1,
      veilCx: 49.5,
      veilCy: 34.5,
      veilW: 66,
      veilH: 52,
      veilOpacity: 0.96,
    },
    neck: { cx: 49, cy: 80.5, widthPct: 44, tiltDeg: 0 },
    lapel: { cx: 66, cy: 79, widthPct: 27, tiltDeg: 4 },
  },
  "🦝": {
    head: {
      cx: 50,
      cy: 35.5,
      widthPct: 64,
      tiltDeg: 3,
      veilCx: 50,
      veilCy: 33.5,
      veilW: 62,
      veilH: 49,
      veilOpacity: 0.95,
    },
    neck: { cx: 52, cy: 77.5, widthPct: 43, tiltDeg: 3 },
    lapel: { cx: 35, cy: 77, widthPct: 28, tiltDeg: -5 },
  },
  "🐸": {
    head: {
      cx: 49.5,
      cy: 38.5,
      widthPct: 64,
      tiltDeg: 2,
      veilCx: 49,
      veilCy: 34,
      veilW: 58,
      veilH: 53,
      veilOpacity: 0.96,
    },
    neck: { cx: 49, cy: 76.5, widthPct: 45, tiltDeg: 1 },
    lapel: { cx: 65.5, cy: 79, widthPct: 28, tiltDeg: 4 },
  },
  "🦉": {
    head: {
      cx: 51,
      cy: 39,
      widthPct: 54.5,
      tiltDeg: 2,
      veilCx: 51,
      veilCy: 38.5,
      veilW: 44,
      veilH: 42,
      veilOpacity: 0.92,
    },
    neck: { cx: 53, cy: 80, widthPct: 41, tiltDeg: 2 },
    lapel: { cx: 68, cy: 78.5, widthPct: 27, tiltDeg: 5 },
  },
};

export const EMOJI_TO_MASK_KEY: Record<string, string> = {
  "🦭": "walrus",
  "🐄": "cow",
  "🐺": "wolf",
  "🎊": "confetti",
  "🎆": "fireworks",
  "🎉": "party_popper",
  "🦊": "fox",
  "🧚": "fairy",
  "🥇": "gold_medal",
  "🥈": "silver_medal",
  "🥉": "bronze_medal",
  "🤶": "mrs_claus",
  "🎅": "santa_claus",
  "❄️": "snowflake",
  "☃️": "snowman",
  "🦔": "hedgehog",
  "🤡": "clown",
  "👻": "ghost",
  "👽": "alien",
  "🤖": "robot",
  "💩": "shit",
  "🌵": "cactus",
  "🌴": "palm",
  "🪴": "potted_plant",
  "🍀": "clover",
  "🌷": "tulip",
  "🌹": "rose",
  "🎄": "xmas_tree",
  "🗿": "moyai",
  "🩺": "stethoscope",
  "🐹": "hamster",
  "🪭": "fan",
  "🦜": "parrot",
  "🦫": "beaver",
  "🐧": "penguin",
  "🐚": "seashell",
};

export function resolveMaskKey(
  maskItemKey?: string | null,
  displayEmoji?: string | null,
  race?: string | null
): string | null {
  if (maskItemKey) return maskItemKey;
  if (displayEmoji && displayEmoji !== race && EMOJI_TO_MASK_KEY[displayEmoji]) {
    return EMOJI_TO_MASK_KEY[displayEmoji];
  }
  return null;
}

export function getPortraitFilterClass(maskKey: string | null): string {
  switch (maskKey) {
    case "ghost":
      return "brightness-95 saturate-75";
    case "snowflake":
      return "saturate-85 brightness-105 hue-rotate-[-6deg]";
    default:
      return "";
  }
}
