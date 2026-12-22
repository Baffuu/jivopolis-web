import { lazy, Suspense, useEffect, useState } from "react";
import {
  ArrowLeft,
  Check,
  Copy,
  Edit3,
  Gift,
  Lock,
  QrCode,
  RotateCcw,
  Search,
  Shield,
  Trash2,
  TrendingDown,
  TrendingUp,
  Wifi,
  X,
} from "lucide-react";
import { api } from "../lib/api";
import { formatFoodEffect, getAvatarFrameClass, getGameIcon } from "../lib/art";
import { generatePlayerPosterBlob } from "../lib/posterCard";
import {
  AchievementEntry,
  ActivitiesStatus,
  CryptoOverviewEntry,
  InventoryEntry,
  LeaderboardCategory,
  LeaderboardEntry,
  MarketListingEntry,
  MultiLeaderRow,
  Player,
  PlayerSearchHit,
  RaceDef,
  ReferralsInfo,
  ShopInfo,
  TowerSeasonHistoryEntry,
  WorldMeta,
  WorldState,
} from "../types/game";
const AdminPanel = lazy(() =>
  import("./AdminPanel").then((m) => ({ default: m.AdminPanel }))
);
const ClanPanel = lazy(() =>
  import("./ClanPanel").then((m) => ({ default: m.ClanPanel }))
);
const RadioPanel = lazy(() =>
  import("./RadioPanel").then((m) => ({ default: m.RadioPanel }))
);
import { PlayerAvatar } from "./PlayerAvatar";
import { isSfxEnabled, playSfx, setSfxEnabled } from "../lib/sounds";
import { haptic, openTelegramInvoice } from "../lib/telegram";

export type PhoneApp =
  | "home"
  | "passport"
  | "achievements"
  | "clans"
  | "leaders"
  | "crypto"
  | "bazaar"
  | "global_shops"
  | "casino"
  | "radio"
  | "weather"
  | "chats"
  | "admin";

interface Props {
  initialApp?: PhoneApp;
  initialClanId?: number;
  player: Player;
  botUsername?: string | null;
  races: RaceDef[];
  worldMeta: WorldMeta;
  achievements: AchievementEntry[];
  inventory?: InventoryEntry[];
  leaderboard: LeaderboardEntry[];
  crypto: CryptoOverviewEntry[];
  market: MarketListingEntry[];
  shops: ShopInfo[];
  worldState: WorldState | null;
  activitiesStatus: ActivitiesStatus | null;
  onClose: () => void;
  onUpdateProfile: (payload: {
    nickname?: string;
    bio?: string;
    profile_type?: "public" | "private";
    is_ready?: boolean;
    notifications_enabled?: boolean;
    nonick_cmds?: boolean;
    photo_file_id?: string;
    reset_nickname?: boolean;
    clear_bio?: boolean;
    clear_photo?: boolean;
  }) => Promise<void>;
  onTradeCrypto: (cryptoKey: string, side: "buy" | "sell", qty: number) => Promise<void>;
  onBuyMarket: (listingId: number) => Promise<void>;
  onBuyShopItem: (shopKey: string, itemKey: string, qty: number) => Promise<void>;
  onSpinCasino: () => Promise<{ roll: number; prize: number; jackpot: boolean }>;
  onSyncClanAction: (res: { player: Player; events: string[] }) => Promise<void>;
  onNotify: (msg: string) => void;
  onDeleteAccount: () => Promise<void>;
  onReplayIntro?: () => void;
  onInspectPlayer: (targetId: number) => void;
  onRefreshAll?: () => Promise<void>;
}

function CryptoChart({ history, up }: { history: number[]; up: boolean }) {
  const pts = history.length >= 2 ? history : [history[0] ?? 100, history[0] ?? 100];
  const min = Math.min(...pts);
  const max = Math.max(...pts);
  const span = Math.max(1, max - min);
  const coords = pts
    .map((v, i) => {
      const x = (i / (pts.length - 1)) * 90;
      const y = 28 - ((v - min) / span) * 22 - 3;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");

  return (
    <svg width="90" height="28" className="overflow-visible shrink-0">
      <polyline
        fill="none"
        stroke={up ? "#7ecba1" : "#e06c75"}
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={coords}
      />
    </svg>
  );
}

const APP_META: Record<PhoneApp, { title: string; sub: string }> = {
  home: { title: "Живофон", sub: "Живополис OS 2.0" },
  passport: { title: "ЖивУслуги", sub: "Паспорт жителя, настройки и друзья" },
  achievements: { title: "Зал Славы", sub: "Достижения и особые награды" },
  clans: { title: "ЖивСтая", sub: "Кланы и штабы Живополиса" },
  leaders: { title: "ЗверьФорбс", sub: "Рейтинг жителей и поиск" },
  crypto: { title: "КотоБит", sub: "Криптобиржа и графики" },
  bazaar: { title: "ЗверьАвито", sub: "Барахолка жителей" },
  global_shops: { title: "ЖивМаркет", sub: "Круглосуточный 24/7 и Доставка" },
  casino: { title: "ЛакиКоготь", sub: "Слоты и игровой клуб" },
  radio: { title: "71.0 FM", sub: "Волна «Голос Котая»" },
  weather: { title: "ЗверьБанк", sub: "Казна, дефицит и прогноз погоды" },
  chats: { title: "КотоГрам", sub: "Чаты города, расы и бот-команды" },
  admin: { title: "Админ-панель", sub: "Полное управление Живополисом" },
};

function formatPhoneTime(): string {
  const d = new Date();
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

const SPECIAL_REWARD_LABELS: Record<string, string> = {
  cow: "🐄 Корова для фермы",
  fan: "🪭 Легендарный веер",
  moyai: "🗿 Маска Моаи",
  penguin: "🐧 Маска Пингвина",
  cactus: "🌵 Маска Кактуса",
  tulip: "🌷 Тюльпан",
  phoenix: "🐦‍🔥 Облик Феникса",
  lootbox: "📦 Редкий лутбокс",
  gold_medal: "🥇 Золотая медаль",
  silver_medal: "🥈 Серебряная медаль",
};

const ACH_CATEGORY_LABELS: Record<string, string> = {
  all: "Все",
  general: "Жизнь",
  economy: "Экономика",
  travel: "Транспорт",
  social: "Соцсеть",
  combat: "Бои",
  collect: "Коллекции",
};

const SPIN_SYMBOLS = ["🍒", "🍋", "💎", "🍇", "🔔", "777"];

export function ZhivophoneModal({
  initialApp = "home",
  initialClanId,
  player,
  botUsername,
  races,
  worldMeta,
  achievements,
  inventory = [],
  leaderboard,
  crypto,
  market,
  shops,
  worldState,
  activitiesStatus,
  onClose,
  onUpdateProfile,
  onTradeCrypto,
  onBuyMarket,
  onBuyShopItem,
  onSpinCasino,
  onSyncClanAction,
  onNotify,
  onDeleteAccount,
  onReplayIntro,
  onInspectPlayer,
  onRefreshAll,
}: Props) {
  const [app, setApp] = useState<PhoneApp>(initialApp);
  const [phoneTime, setPhoneTime] = useState<string>(() => formatPhoneTime());
  const [editingBio, setEditingBio] = useState(false);
  const [bioDraft, setBioDraft] = useState(player.bio);
  const [editingNick, setEditingNick] = useState(false);
  const [nickDraft, setNickDraft] = useState(player.nickname);
  const [editingPhoto, setEditingPhoto] = useState(false);
  const [photoDraft, setPhotoDraft] = useState(player.photo_file_id ?? "");
  const [referrals, setReferrals] = useState<ReferralsInfo | null>(null);
  const [seasonHistory, setSeasonHistory] = useState<TowerSeasonHistoryEntry[]>([]);
  const [leaderCat, setLeaderCat] = useState<LeaderboardCategory>("balance");
  const [multiLeaders, setMultiLeaders] = useState<MultiLeaderRow[] | null>(null);
  const [showQr, setShowQr] = useState(false);
  const [qrDataUrl, setQrDataUrl] = useState<string | null>(null);
  const [achCategory, setAchCategory] = useState("all");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [bazaarSearch, setBazaarSearch] = useState("");
  const [playerQuery, setPlayerQuery] = useState("");
  const [searchResults, setSearchResults] = useState<PlayerSearchHit[] | null>(null);
  const [searchingPlayers, setSearchingPlayers] = useState(false);
  const [sfxOn, setSfxOn] = useState<boolean>(() => isSfxEnabled());
  const [busy, setBusy] = useState(false);
  const [spinning, setSpinning] = useState(false);
  const [animReels, setAnimReels] = useState<string[]>(["🍒", "🍋", "💎"]);
  const [lastSpin, setLastSpin] = useState<{
    roll: number;
    prize: number;
    jackpot: boolean;
  } | null>(null);

  useEffect(() => {
    const id = window.setInterval(() => setPhoneTime(formatPhoneTime()), 30000);
    return () => window.clearInterval(id);
  }, []);

  useEffect(() => {
    if (app === "passport") {
      void api.getReferrals().then(setReferrals).catch(() => {});
    } else if (app === "achievements") {
      void api.getArenaTowerSeasons().then(setSeasonHistory).catch(() => {});
    } else if (app === "leaders") {
      void api.getMultiLeaderboard(leaderCat).then(setMultiLeaders).catch(() => {});
    }
  }, [app, leaderCat]);

  const inviteUrl = botUsername
    ? `https://t.me/${botUsername}?startapp=${referrals?.start_param ?? `ref_${player.telegram_id}`}`
    : `${window.location.origin}/?startapp=${referrals?.start_param ?? `ref_${player.telegram_id}`}`;

  useEffect(() => {
    if (!showQr) {
      setQrDataUrl(null);
      return;
    }
    let cancelled = false;
    void import("qrcode")
      .then((mod) => mod.default.toDataURL(inviteUrl, { width: 180, margin: 1 }))
      .then((url) => {
        if (!cancelled) setQrDataUrl(url);
      })
      .catch(() => {
        if (!cancelled) setQrDataUrl(null);
      });
    return () => {
      cancelled = true;
    };
  }, [showQr, inviteUrl]);

  useEffect(() => {
    if (!spinning) return;
    const id = window.setInterval(() => {
      setAnimReels([
        SPIN_SYMBOLS[Math.floor(Math.random() * SPIN_SYMBOLS.length)],
        SPIN_SYMBOLS[Math.floor(Math.random() * SPIN_SYMBOLS.length)],
        SPIN_SYMBOLS[Math.floor(Math.random() * SPIN_SYMBOLS.length)],
      ]);
    }, 90);
    return () => window.clearInterval(id);
  }, [spinning]);

  const globalShops = shops.filter((s) => s.places.length === 0);
  const unlockedCount = achievements.filter((a) => a.unlocked).length;
  const activeRaceObj = races.find((r) => r.emoji === player.race);

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    haptic("light");
    try {
      await fn();
    } finally {
      setBusy(false);
    }
  };

  const reels = spinning
    ? animReels
    : lastSpin === null
    ? ["🍒", "🍋", "💎"]
    : lastSpin.jackpot
    ? ["777", "777", "777"]
    : lastSpin.roll === 22 || lastSpin.roll === 43
    ? ["🍇", "🍇", "🍇"]
    : lastSpin.roll === 1
    ? ["BAR", "BAR", "BAR"]
    : ["🍋", "🍒", "🍇"];

  const saveBio = async () => {
    await run(async () => {
      await onUpdateProfile({ bio: bioDraft });
      setEditingBio(false);
    });
  };

  const saveNick = async () => {
    const clean = nickDraft.trim();
    if (!clean) return;
    await run(async () => {
      await onUpdateProfile({ nickname: clean });
      setEditingNick(false);
    });
  };

  const copyRefLink = async () => {
    const code = referrals?.start_param ?? `ref_${player.telegram_id}`;
    const url = botUsername
      ? `https://t.me/${botUsername}?startapp=${code}`
      : `${window.location.origin}/?startapp=${code}`;
    try {
      await navigator.clipboard.writeText(url);
      onNotify(`🔗 Ссылка скопирована! Друг получит $100, вы — 📦 лутбокс.`);
    } catch {
      onNotify(`Код приглашения: ${code}`);
    }
  };

  const filteredMarket = market.filter((lot) => {
    const q = bazaarSearch.trim().toLowerCase();
    if (!q) return true;
    return (
      lot.ru_name.toLowerCase().includes(q) ||
      lot.seller_name.toLowerCase().includes(q)
    );
  });

  const fmtTimer = (sec: number | undefined) => {
    if (!sec || sec <= 0) return "скоро";
    const h = Math.floor(sec / 3600);
    const m = Math.floor((sec % 3600) / 60);
    return h > 0 ? `${h}ч ${m}м` : `${m}м`;
  };

  const gridApps = [
    {
      id: "weather" as const,
      title: "ЗверьБанк",
      sticker: getGameIcon("hud_coin"),
      grad: "from-[#2ab87c] to-[#115e43]",
      badge: null as string | number | null,
    },
    {
      id: "crypto" as const,
      title: "КотоБит",
      sticker: getGameIcon("crypto_rocket"),
      grad: "from-[#4cb5f5] to-[#1e40af]",
      badge: null,
    },
    {
      id: "bazaar" as const,
      title: "ЗверьАвито",
      sticker: getGameIcon("mailbox_gift"),
      grad: "from-[#ffbe3b] to-[#c2410c]",
      badge: market.length > 0 ? market.length : null,
    },
    {
      id: "global_shops" as const,
      title: "ЖивМаркет",
      sticker: getGameIcon("shop_diner"),
      grad: "from-[#ef4459] to-[#991b1b]",
      badge: null,
    },
    {
      id: "clans" as const,
      title: "ЖивСтая",
      sticker: getGameIcon("clan_hq"),
      grad: "from-[#8b5cf6] to-[#3730a3]",
      badge: player.clan_id ? "★" : null,
    },
    {
      id: "casino" as const,
      title: "ЛакиКоготь",
      sticker: getGameIcon("move_trick"),
      grad: "from-[#ec4899] to-[#831843]",
      badge: null,
    },
    {
      id: "achievements" as const,
      title: "Зал Славы",
      sticker: getGameIcon("quest_board"),
      grad: "from-[#36c98e] to-[#0f766e]",
      badge: unlockedCount > 0 ? unlockedCount : null,
    },
    {
      id: "leaders" as const,
      title: "ЗверьФорбс",
      sticker: getGameIcon("arena_tower"),
      grad: "from-[#ffd15c] to-[#b45309]",
      badge: null,
    },
    ...(player.is_admin
      ? [
          {
            id: "admin" as const,
            title: "Админ-панель",
            sticker: getGameIcon("police_siren"),
            grad: "from-[#ef4459] to-[#18181b]",
            badge: "ROOT",
          },
        ]
      : []),
  ];

  const dockApps = [
    {
      id: "passport" as const,
      title: "ЖивУслуги",
      sticker: getGameIcon("phone"),
      grad: "from-[#4cb5f5] to-[#1e3a8a]",
      badge: null as string | null,
    },
    {
      id: "chats" as const,
      title: "КотоГрам",
      sticker: getGameIcon("street_duel"),
      grad: "from-[#36c98e] to-[#065f46]",
      badge: null,
    },
    {
      id: "radio" as const,
      title: "71.0 FM",
      sticker: getGameIcon("radio_fm"),
      grad: "from-[#ffbe3b] to-[#b45309]",
      badge: null,
    },
  ];

  return (
    <div className="fixed inset-0 z-40 bg-black/88 flex items-center justify-center p-2 sm:p-4">
      {/* Smartphone Hardware Frame */}
      <div className="relative w-full max-w-[392px] h-[min(92vh,752px)] modal-pop flex items-center justify-center">
        {/* Physical Side Buttons (Volume & Power) */}
        <div className="hidden sm:block absolute -left-[3px] top-24 w-[3px] h-10 rounded-l bg-[#444e6a]" />
        <div className="hidden sm:block absolute -left-[3px] top-36 w-[3px] h-10 rounded-l bg-[#444e6a]" />
        <button
          onClick={onClose}
          title="Выключить экран Живофона"
          className="hidden sm:block absolute -right-[3px] top-28 w-[4px] h-14 rounded-r bg-[#efb15c]/70 hover:bg-[#efb15c] transition"
        />

        {/* Titanium Bezel */}
        <div className="phone-chassis w-full h-full rounded-[40px] sm:rounded-[46px] p-[8px] sm:p-[10px] flex flex-col">
          {/* Inner OLED Display */}
          <div
            className={`w-full h-full rounded-[32px] sm:rounded-[36px] overflow-hidden flex flex-col border border-black/80 ${
              app === "home" ? "phone-wallpaper" : "bg-[#0b0f18]"
            }`}
          >
            {/* Realistic Top Smartphone Status Bar & Dynamic Island */}
            <div className="relative px-5 pt-2.5 pb-1.5 flex items-center justify-between text-[11px] font-mono-num text-[#f4efe6] shrink-0 select-none">
              <div className="flex items-center gap-1.5 font-bold">
                <span>{phoneTime}</span>
                <span className="text-[9px] text-[#7ecba1] font-extrabold">Ж-4G</span>
              </div>

              {/* Dynamic Island Camera & Speaker Pill */}
              <div className="h-[22px] w-[104px] rounded-full bg-black border border-[#07060b] shadow-inner flex items-center justify-between px-2.5">
                <span className="h-1 w-7 rounded-full bg-[#262038]" />
                <span className="h-2.5 w-2.5 rounded-full bg-[#13192b] ring-1 ring-sky-400/35 flex items-center justify-center">
                  <span className="h-1 w-1 rounded-full bg-sky-400/70" />
                </span>
              </div>

              <div className="flex items-center gap-1.5">
                <Wifi className="w-3 h-3 text-[#d6d0c4]" />
                {/* Battery level styled by player HP */}
                <div className="flex items-center gap-0.5" title={`Заряд (Здоровье): ${player.health}%`}>
                  <div className="w-5 h-2.5 rounded-[3px] border border-white/40 p-[1px] flex items-center">
                    <div
                      className={`h-full rounded-[1px] ${
                        player.health > 40 ? "bg-[#7ecba1]" : "bg-rose-400"
                      }`}
                      style={{ width: `${Math.max(12, Math.min(100, player.health))}%` }}
                    />
                  </div>
                  <div className="w-[2px] h-1 rounded-r bg-white/40" />
                </div>
                <button
                  onClick={onClose}
                  className="ml-0.5 h-5 w-5 rounded-full bg-[#262038] hover:bg-rose-500/40 flex items-center justify-center text-[#f4efe6] transition"
                  title="Убрать телефон"
                >
                  <X className="w-3 h-3" />
                </button>
              </div>
            </div>

            {/* App Header Navigation (shown when an app is open) */}
            {app !== "home" && (
              <div className="flex items-center justify-between px-3.5 py-2.5 bg-[#100e17] border-b border-white/[0.08] shrink-0">
                <div className="flex items-center gap-2.5 min-w-0">
                  <button
                    onClick={() => {
                      haptic("light");
                      setApp("home");
                    }}
                    className="rounded-xl bg-white/[0.07] hover:bg-white/[0.12] text-[#f5ebd4] px-2.5 py-1 flex items-center gap-1 text-[11px] font-medium shrink-0 transition"
                  >
                    <ArrowLeft className="w-3.5 h-3.5" />
                    <span>Назад</span>
                  </button>
                  <div className="min-w-0">
                    <h2 className="text-sm font-semibold text-[#f5ebd4] truncate leading-tight">
                      {APP_META[app].title}
                    </h2>
                    <div className="text-[10px] text-[#a9a2b8] truncate">
                      {APP_META[app].sub}
                    </div>
                  </div>
                </div>
                <div className="rounded-lg bg-[#ffbe3b]/15 border border-[#ffbe3b]/35 px-2 py-0.5 text-[11px] font-mono-num font-bold text-[#ffcf56] shrink-0">
                  ${player.balance.toLocaleString("ru-RU")}
                </div>
              </div>
            )}

            {/* Phone Screen Content Area */}
            <div className="flex-1 overflow-y-auto px-3.5 py-3 flex flex-col">
              {/* REAL COMIC SMARTPHONE HOME SCREEN LAUNCHER */}
              {app === "home" && (
                <div className="flex-1 flex flex-col justify-between gap-3">
                  <div className="space-y-4">
                    {/* Cream Street Newspaper Weather + Wallet Widget */}
                    <div className="comic-paper rounded-2xl p-3 space-y-2">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="text-[10px] font-display uppercase tracking-wider text-[#554c69] flex items-center gap-1">
                            <span>{worldState?.weather_today?.emoji ?? "☀️"}</span>
                            <span className="truncate">{player.current_place}</span>
                          </div>
                          <div className="font-display text-lg text-[#07060b] leading-tight mt-0.5">
                            {worldState?.weather_today?.label ?? "Ясно"}
                          </div>
                        </div>
                        <div className="text-right shrink-0">
                          <span className="inline-block rounded bg-[#07060b] px-1.5 py-0.5 text-[9px] font-display text-[#ffbe3b]">
                            УР.{player.level} · {player.race}
                          </span>
                          <div className="font-mono-num text-base font-black text-[#07060b] mt-0.5">
                            ${player.balance.toLocaleString("ru-RU")}
                          </div>
                        </div>
                      </div>
                      <div className="flex items-center justify-between text-[10px] font-extrabold text-[#3f3850] pt-1.5 border-t-2 border-[#07060b]/15">
                        <span className="flex items-center gap-1">
                          <img src={getGameIcon("radio_fm")} alt="" className="w-3.5 h-3.5 object-contain" />
                          Волна 71.0 FM
                        </span>
                        <span className="text-[#0c7248]">
                          HP {player.health}/100
                        </span>
                      </div>
                    </div>

                    {/* 4-Column Comic Sticker App Grid */}
                    <div className="grid grid-cols-4 gap-x-2 gap-y-3.5 px-0.5">
                      {gridApps.map(({ id, title, sticker, grad, badge }) => (
                        <button
                          key={id}
                          onClick={() => {
                            haptic("light");
                            setApp(id);
                          }}
                          className="flex flex-col items-center gap-1 group"
                        >
                          <div className="relative">
                            <div
                              className={`phone-app-icon h-[54px] w-[54px] rounded-[15px] bg-gradient-to-br ${grad} flex items-center justify-center p-1.5`}
                            >
                              <img
                                src={sticker}
                                alt={title}
                                className="w-full h-full object-contain comic-sticker"
                              />
                            </div>
                            {badge !== null && (
                              <span className="absolute -top-1.5 -right-1.5 min-w-[18px] h-[18px] rounded-md bg-[#ef4459] border-2 border-[#07060b] px-1 flex items-center justify-center text-[9px] font-mono-num font-black text-[#fff8f0] shadow-[2px_2px_0_#07060b]">
                                {badge}
                              </span>
                            )}
                          </div>
                          <span className="text-[10px] font-bold text-[#f5ebd4] text-center leading-tight truncate max-w-[74px] [text-shadow:1px_1px_0_#07060b]">
                            {title}
                          </span>
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* Inked Smartphone Bottom Dock */}
                  <div className="comic-panel rounded-2xl bg-[#191625]/90 px-3 py-2">
                    <div className="grid grid-cols-3 gap-2">
                      {dockApps.map(({ id, title, sticker, grad }) => (
                        <button
                          key={id}
                          onClick={() => {
                            haptic("light");
                            setApp(id);
                          }}
                          className="flex flex-col items-center gap-1 group"
                        >
                          <div
                            className={`phone-app-icon h-[50px] w-[50px] rounded-[14px] bg-gradient-to-br ${grad} flex items-center justify-center p-1.5`}
                          >
                            <img
                              src={sticker}
                              alt={title}
                              className="w-full h-full object-contain comic-sticker"
                            />
                          </div>
                          <span className="text-[10px] font-bold text-[#f5ebd4] truncate max-w-[74px]">
                            {title}
                          </span>
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              )}

          {/* PASSPORT */}
          {app === "passport" && (
            <div className="space-y-4">
              <div className="flex items-center gap-4">
                <PlayerAvatar
                  race={player.race}
                  maskItemKey={player.mask_item_key}
                  displayEmoji={player.display_emoji}
                  photoFileId={player.photo_file_id}
                  telegramId={player.telegram_id}
                  alt={player.nickname}
                  sizeClass="h-24 w-24"
                  roundedClass="rounded-2xl"
                  borderClass={getAvatarFrameClass(
                    player.frame_key,
                    player.pass_1945_active,
                    "border border-[#efb15c]/40"
                  )}
                  showEffectRing
                />
                <div className="min-w-0 flex-1 space-y-1">
                  {editingNick ? (
                    <form
                      onSubmit={(e) => {
                        e.preventDefault();
                        void saveNick();
                      }}
                      className="flex gap-1.5"
                    >
                      <input
                        value={nickDraft}
                        maxLength={64}
                        onChange={(e) => setNickDraft(e.target.value)}
                        className="flex-1 min-w-0 comic-inset rounded-lg px-2.5 py-1 text-xs text-[#f4efe6]"
                      />
                      <button
                        type="submit"
                        className="rounded-lg bg-[#efb15c] text-[#0e1017] font-bold px-2.5 text-xs shrink-0"
                      >
                        OK
                      </button>
                    </form>
                  ) : (
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <div className="font-display text-xl font-bold text-[#f4efe6] truncate">
                        {player.nickname}
                      </div>
                      {player.pass_1945_active && (
                        <span className="rounded bg-[#ffcf56] border border-[#07060b] px-1.5 py-0.5 text-[9px] font-display font-black text-[#07060b]">
                          ✦ 19:45
                        </span>
                      )}
                      <button
                        onClick={() => {
                          setNickDraft(player.nickname);
                          setEditingNick(true);
                        }}
                        className="text-[#9aa0b4] hover:text-white shrink-0"
                        title="Изменить имя"
                      >
                        <Edit3 className="w-3.5 h-3.5" />
                      </button>
                      <button
                        onClick={() =>
                          void run(() => onUpdateProfile({ reset_nickname: true }))
                        }
                        className="text-[#9aa0b4] hover:text-[#efb15c] shrink-0"
                        title="Сбросить никнейм"
                      >
                        <RotateCcw className="w-3 h-3" />
                      </button>
                    </div>
                  )}

                  <div className="text-xs text-[#9aa0b4]">
                    Ур.{player.level} · Опыт: {player.xp}
                    {player.next_level_xp ? ` / ${player.next_level_xp}` : ""} · Оскар: {player.oscar_purchases}
                  </div>
                  {player.story_title && (
                    <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                      <span className="rounded-md bg-[#36c98e]/18 border border-[#36c98e]/45 px-2 py-0.5 text-[10px] font-bold text-[#68d3a5]">
                        ★ {player.story_title}
                      </span>
                      {player.story_perk_label && (
                        <span className="text-[10px] text-[#a9a2b8]">
                          {player.story_perk_label}
                        </span>
                      )}
                    </div>
                  )}
                  <div>
                    {editingBio ? (
                      <form
                        onSubmit={(e) => {
                          e.preventDefault();
                          void saveBio();
                        }}
                        className="flex gap-1.5"
                      >
                        <input
                          value={bioDraft}
                          maxLength={500}
                          onChange={(e) => setBioDraft(e.target.value)}
                          className="flex-1 min-w-0 comic-inset rounded-lg px-2.5 py-1 text-xs text-[#f4efe6]"
                        />
                        <button
                          type="submit"
                          className="rounded-lg bg-[#efb15c] text-[#0e1017] font-bold px-2.5 text-xs shrink-0"
                        >
                          OK
                        </button>
                      </form>
                    ) : (
                      <div className="flex items-center gap-2 text-xs text-[#d6d0c4]">
                        <span className="truncate">{player.bio}</span>
                        <button
                          onClick={() => {
                            setBioDraft(player.bio);
                            setEditingBio(true);
                          }}
                          className="text-[#9aa0b4] hover:text-white shrink-0"
                        >
                          <Edit3 className="w-3.5 h-3.5" />
                        </button>
                        {player.bio !== "пусто" && (
                          <button
                            onClick={() =>
                              void run(() => onUpdateProfile({ clear_bio: true }))
                            }
                            className="text-[#9aa0b4] hover:text-rose-300 shrink-0"
                            title="Очистить биографию"
                          >
                            <Trash2 className="w-3 h-3" />
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              </div>

              {/* Custom Photo Control */}
              <div className="rounded-2xl comic-inset px-3.5 py-2.5 space-y-2 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[#9aa0b4]">
                    📷 Фото профиля ({player.photo_file_id ? "установлено" : "по умолчанию — раса"})
                  </span>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => {
                        setPhotoDraft(player.photo_file_id ?? "");
                        setEditingPhoto((v) => !v);
                      }}
                      className="text-[#efb15c] font-bold"
                    >
                      {editingPhoto ? "Скрыть" : "Ссылка"}
                    </button>
                    {player.photo_file_id && (
                      <button
                        onClick={() => void run(() => onUpdateProfile({ clear_photo: true }))}
                        className="text-rose-300 font-bold"
                      >
                        Удалить
                      </button>
                    )}
                  </div>
                </div>
                {editingPhoto && (
                  <div className="flex gap-1.5">
                    <input
                      value={photoDraft}
                      onChange={(e) => setPhotoDraft(e.target.value)}
                      placeholder="HTTPS URL фото (или отправьте боту /photo)"
                      className="flex-1 rounded-lg bg-black/40 border border-[#07060b] px-2.5 py-1 text-[11px] text-[#f4efe6]"
                    />
                    <button
                      disabled={busy || !photoDraft.trim()}
                      onClick={() =>
                        void run(async () => {
                          await onUpdateProfile({ photo_file_id: photoDraft.trim() });
                          setEditingPhoto(false);
                        })
                      }
                      className="rounded-lg bg-[#efb15c] disabled:opacity-35 text-[#0e1017] font-bold px-2.5 text-[11px]"
                    >
                      OK
                    </button>
                  </div>
                )}
              </div>

              {/* Locked Permanent Race & Perks */}
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-[#9aa0b4]">
                    Раса и бонус вида
                  </span>
                  <span className="inline-flex items-center gap-1 rounded-full bg-[#1c182a] border border-[#07060b] px-2 py-0.5 text-[10px] font-bold text-[#9aa0b4]">
                    <Lock className="w-2.5 h-2.5 text-[#efb15c]" />
                    Закреплена навсегда
                  </span>
                </div>
                <div className="rounded-2xl comic-inset p-3 flex items-center gap-3">
                  <PlayerAvatar
                    race={player.race}
                    alt={activeRaceObj?.ru_name ?? player.race}
                    sizeClass="h-12 w-12"
                    roundedClass="rounded-xl"
                    borderClass="border border-[#efb15c]/40"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="text-xs font-extrabold text-[#f4efe6] flex items-center gap-1.5 flex-wrap">
                      <span>
                        {player.race} {activeRaceObj?.ru_name ?? "Житель"}
                      </span>
                      {activeRaceObj?.perk_title && (
                        <span className="text-[#efb15c]">· {activeRaceObj.perk_title}</span>
                      )}
                    </div>
                    {activeRaceObj?.perk_desc && (
                      <div className="text-[11px] text-[#7ecba1] mt-0.5 leading-snug">
                        {activeRaceObj.perk_desc}
                      </div>
                    )}
                    <div className="text-[10px] text-[#9aa0b4] mt-1">
                      Выбор вида фиксируется при регистрации и не подлежит смене.
                    </div>
                  </div>
                </div>
              </div>

              {/* Toggles */}
              <div className="space-y-2">
                <div className="flex items-center justify-between rounded-2xl comic-inset px-4 py-3 text-xs">
                  <span className="font-semibold text-[#d6d0c4]">
                    Видимость в списке лидеров
                  </span>
                  <button
                    onClick={() =>
                      void run(() =>
                        onUpdateProfile({
                          profile_type: player.profile_type === "public" ? "private" : "public",
                        })
                      )
                    }
                    className="rounded-lg bg-[#262038] px-3 py-1.5 font-bold text-[#f4efe6]"
                  >
                    {player.profile_type === "public" ? "Публичный" : "Скрытый"}
                  </button>
                </div>

                <div className="flex items-center justify-between rounded-2xl comic-inset px-4 py-3 text-xs">
                  <span className="font-semibold text-[#d6d0c4]">
                    Боевая готовность (PvP вызовы)
                  </span>
                  <button
                    onClick={() =>
                      void run(() => onUpdateProfile({ is_ready: !player.is_ready }))
                    }
                    className="rounded-lg bg-[#262038] px-3 py-1.5 font-bold text-[#f4efe6]"
                  >
                    {player.is_ready ? "Готов" : "Мирный"}
                  </button>
                </div>

                <div className="flex items-center justify-between rounded-2xl comic-inset px-4 py-3 text-xs">
                  <span className="font-semibold text-[#d6d0c4]">
                    Уведомления от бота в ЛС
                  </span>
                  <button
                    onClick={() =>
                      void run(() =>
                        onUpdateProfile({
                          notifications_enabled: !(player.notifications_enabled ?? true),
                        })
                      )
                    }
                    className="rounded-lg bg-[#262038] px-3 py-1.5 font-bold text-[#f4efe6]"
                  >
                    {(player.notifications_enabled ?? true) ? "Вкл" : "Выкл"}
                  </button>
                </div>

                <div className="flex items-center justify-between rounded-2xl comic-inset px-4 py-3 text-xs">
                  <span className="font-semibold text-[#d6d0c4]">
                    Команды в чатах без префикса
                  </span>
                  <button
                    onClick={() =>
                      void run(() =>
                        onUpdateProfile({ nonick_cmds: !player.nonick_cmds })
                      )
                    }
                    className="rounded-lg bg-[#262038] px-3 py-1.5 font-bold text-[#f4efe6]"
                  >
                    {player.nonick_cmds ? "Вкл" : "Выкл"}
                  </button>
                </div>

                <div className="flex items-center justify-between rounded-2xl comic-inset px-4 py-3 text-xs">
                  <span className="font-semibold text-[#d6d0c4]">
                    Звуки интерфейса (SFX)
                  </span>
                  <button
                    onClick={() => {
                      const next = !sfxOn;
                      setSfxEnabled(next);
                      setSfxOn(next);
                      if (next) playSfx("coin");
                    }}
                    className="rounded-lg bg-[#262038] px-3 py-1.5 font-bold text-[#f4efe6]"
                  >
                    {sfxOn ? "Вкл" : "Выкл"}
                  </button>
                </div>
              </div>

              {/* Trophy Showcase Editor */}
              {inventory.length > 0 && (
                <div className="rounded-2xl comic-inset p-3.5 space-y-2">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-bold text-[#ffbe3b]">Витрина трофеев в профиле</span>
                    <span className="text-[10px] font-mono-num text-[#a9a2b8]">
                      {(player.showcase_items ?? []).length}/4
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {inventory
                      .filter(
                        (it) =>
                          it.type === "mask" ||
                          it.item_key.includes("medal") ||
                          it.item_key === "lootbox" ||
                          it.item_key === "fan" ||
                          it.item_key === "phoenix" ||
                          it.item_key === "cow"
                      )
                      .slice(0, 14)
                      .map((it) => {
                        const pinned = (player.showcase_items ?? []).includes(it.item_key);
                        return (
                          <button
                            key={it.item_key}
                            type="button"
                            disabled={busy}
                            onClick={() =>
                              void run(async () => {
                                const curr = [...(player.showcase_items ?? [])];
                                const next = pinned
                                  ? curr.filter((k) => k !== it.item_key)
                                  : curr.length < 4
                                  ? [...curr, it.item_key]
                                  : [...curr.slice(1), it.item_key];
                                const updated = await api.setShowcase(next);
                                onNotify(
                                  pinned
                                    ? `Снято с витрины: ${it.ru_name}`
                                    : `На витрине: ${it.ru_name}`
                                );
                                if (onRefreshAll) await onRefreshAll();
                                void updated;
                              })
                            }
                            className={`rounded-lg px-2 py-1 text-[11px] font-bold border ${
                              pinned
                                ? "bg-[#ffbe3b] text-[#07060b] border-[#07060b]"
                                : "bg-[#1a1626] text-[#d6d0c4] border-[#07060b]"
                            }`}
                          >
                            {it.emoji} {it.ru_name}
                          </button>
                        );
                      })}
                  </div>
                </div>
              )}

              {/* Progression Roadmap */}
              <div className="rounded-2xl comic-inset p-3.5 space-y-2">
                <div className="text-xs font-bold text-[#efb15c]">Открытия по уровням</div>
                <div className="space-y-1.5 text-[11px]">
                  {Object.entries(worldMeta.level_descriptions ?? {}).map(([lvl, desc]) => {
                    const unlocked = player.level >= Number(lvl);
                    return (
                      <div key={lvl} className="flex items-center justify-between">
                        <span className={unlocked ? "text-[#7ecba1] font-bold" : "text-[#9aa0b4]"}>
                          Ур.{lvl}: {desc}
                        </span>
                        <span className="text-[10px]">
                          {unlocked ? "✓" : `ост. ${Math.max(0, Number(lvl) - player.level)} ур.`}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Referrals */}
              <div className="rounded-2xl comic-inset p-3.5 space-y-2.5">
                <div className="flex items-center justify-between">
                  <div className="text-xs font-bold text-[#f4efe6] flex items-center gap-1.5">
                    <Gift className="w-3.5 h-3.5 text-[#7ecba1]" />
                    <span>Позвать друзей (+📦 лутбокс)</span>
                  </div>
                  <span className="text-[11px] font-mono-num text-[#7ecba1]">
                    Приглашено: {referrals?.invited_count ?? 0}
                  </span>
                </div>
                <p className="text-[11px] text-[#9aa0b4]">
                  Друг получает стартовые $100 вместо $50, а вы — редкий лутбокс!
                </p>
                <div className="flex gap-2">
                  <button
                    onClick={() => void copyRefLink()}
                    className="tactile-btn flex-1 rounded-xl bg-[#7ecba1]/20 border border-[#7ecba1]/35 py-2 text-xs font-bold text-[#7ecba1] flex items-center justify-center gap-1.5"
                  >
                    <Copy className="w-3.5 h-3.5" />
                    <span>Скопировать ссылку</span>
                  </button>
                  <button
                    onClick={() => setShowQr((v) => !v)}
                    className="tactile-btn rounded-xl bg-[#262038] border border-[#07060b] px-3 py-2 text-xs font-bold text-[#f4efe6] flex items-center gap-1"
                  >
                    <QrCode className="w-3.5 h-3.5 text-[#efb15c]" />
                    <span>QR</span>
                  </button>
                </div>
                {showQr && qrDataUrl && (
                  <div className="rounded-xl bg-white p-2.5 w-fit mx-auto">
                    <img src={qrDataUrl} alt="QR приглашения" className="h-36 w-36" />
                  </div>
                )}
                {referrals && referrals.invited.length > 0 && (
                  <div className="pt-1 space-y-1">
                    <div className="text-[10px] font-bold uppercase text-[#9aa0b4]">
                      Ваши приглашённые:
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {referrals.invited.map((f) => (
                        <button
                          key={f.telegram_id}
                          onClick={() => onInspectPlayer(f.telegram_id)}
                          className="rounded-lg bg-[#1c182a] hover:bg-[#312b47] px-2 py-1 text-[11px] text-[#f4efe6]"
                        >
                          {f.race} {f.nickname} (Ур.{f.level})
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>

              {onReplayIntro && (
                <div className="rounded-2xl comic-inset border-2 border-[#07060b] p-3 flex items-center justify-between gap-2 text-xs">
                  <span className="text-[#d6d0c4] text-[11px] font-semibold">
                    Вступительный комикс-пролог расы
                  </span>
                  <button
                    type="button"
                    onClick={onReplayIntro}
                    className="comic-btn-gold rounded-lg px-2.5 py-1 text-[11px] font-bold shrink-0"
                  >
                    🎬 Пересмотреть
                  </button>
                </div>
              )}

              <div className="rounded-2xl soft-card p-3 flex items-center justify-between gap-2 text-xs">
                <div className="min-w-0">
                  <div className="font-semibold text-[#f5ebd4] text-[11px]">Открытка жителя (PNG)</div>
                  <div className="text-[10px] text-[#a9a2b8]">Постер с аватаром, маской и статистикой</div>
                </div>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() =>
                    void run(async () => {
                      const blob = await generatePlayerPosterBlob(player);
                      if (!blob) {
                        onNotify("Не удалось создать открытку");
                        return;
                      }
                      const fileName = `jivopolis-${player.nickname.replace(/[^a-zA-Z0-9а-яА-ЯёЁ_-]/g, "") || "card"}.png`;
                      const file = new File([blob], fileName, { type: "image/png" });
                      if (navigator.canShare && navigator.canShare({ files: [file] })) {
                        try {
                          await navigator.share({ files: [file], title: "Живополис — моя карточка" });
                          return;
                        } catch {
                          // fallback to download
                        }
                      }
                      const url = URL.createObjectURL(blob);
                      const a = document.createElement("a");
                      a.href = url;
                      a.download = fileName;
                      a.click();
                      window.setTimeout(() => URL.revokeObjectURL(url), 5000);
                      onNotify("🖼 Открытка PNG сохранена!");
                    })
                  }
                  className="rounded-lg bg-[#ffbe3b] text-[#0c0a12] px-3 py-1.5 text-[11px] font-bold shrink-0"
                >
                  Скачать
                </button>
              </div>

              {/* Danger Zone: Delete Account */}
              <div className="rounded-2xl bg-rose-500/8 border border-rose-400/20 p-3 flex items-center justify-between gap-2 text-xs">
                <span className="text-rose-200/80 text-[11px]">Стереть профиль в Живополисе</span>
                {!confirmDelete ? (
                  <button
                    onClick={() => setConfirmDelete(true)}
                    className="rounded-lg bg-rose-500/20 px-2.5 py-1 font-bold text-rose-200 text-[11px]"
                  >
                    Удалить аккаунт
                  </button>
                ) : (
                  <div className="flex items-center gap-1.5">
                    <button
                      disabled={busy}
                      onClick={() => void run(onDeleteAccount)}
                      className="rounded-lg bg-rose-500 text-white px-2.5 py-1 font-bold text-[11px]"
                    >
                      Подтвердить
                    </button>
                    <button
                      onClick={() => setConfirmDelete(false)}
                      className="text-[11px] text-[#9aa0b4]"
                    >
                      Отмена
                    </button>
                  </div>
                )}
              </div>

              {/* Support / Telegram Stars («Тюленям на чай») */}
              <div className="rounded-2xl comic-inset p-3.5 space-y-2.5 border border-[#efb15c]/20">
                <div className="text-xs font-bold text-[#efb15c]">
                  ☕ Тюленям на чай (поддержка Живополиса)
                </div>
                <p className="text-[11px] text-[#9aa0b4]">
                  Бонус благодарности: игровые доллары и 📦 лутбокс в рюкзак!
                </p>
                <div className="grid grid-cols-2 gap-2">
                  {(
                    [
                      { tier: "tea", label: "☕ 25⭐ Чай", bonus: "+$2 500" },
                      { tier: "mega", label: "🚀 75⭐ Мега-чай", bonus: "+$10 000" },
                    ] as const
                  ).map((opt) => (
                    <button
                      key={opt.tier}
                      disabled={busy}
                      onClick={() =>
                        void run(async () => {
                          try {
                            const { invoice_url } = await api.createDonateLink(opt.tier);
                            const opened = openTelegramInvoice(invoice_url, () => {
                              onNotify("🍩 Спасибо! Бонус начислен, обновите профиль или баланс.");
                            });
                            if (!opened) {
                              window.open(invoice_url, "_blank", "noopener,noreferrer");
                            }
                          } catch (err) {
                            onNotify(
                              err instanceof Error
                                ? err.message
                                : "Для оплаты отправьте команду /donate боту в чате"
                            );
                          }
                        })
                      }
                      className="tactile-btn rounded-xl bg-[#efb15c]/15 hover:bg-[#efb15c]/25 border border-[#efb15c]/35 py-2 px-2.5 text-center"
                    >
                      <div className="text-xs font-bold text-[#f4efe6]">{opt.label}</div>
                      <div className="text-[10px] text-[#7ecba1]">{opt.bonus} + 📦</div>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* CLANS */}
          {app === "clans" && (
            <Suspense fallback={<div className="p-6 text-center text-xs text-[#9aa0b4]">Загрузка…</div>}>
              <ClanPanel
                player={player}
                initialClanId={initialClanId}
                onSyncAction={onSyncClanAction}
                onError={onNotify}
                onInspectPlayer={onInspectPlayer}
              />
            </Suspense>
          )}

          {/* RADIO 71.0 */}
          {app === "radio" && (
            <Suspense fallback={<div className="p-6 text-center text-xs text-[#9aa0b4]">Загрузка…</div>}>
              <RadioPanel />
            </Suspense>
          )}

          {/* ACHIEVEMENTS */}
          {app === "achievements" && (
            <div className="space-y-3">
              {seasonHistory.length > 0 && (
                <div className="rounded-2xl comic-inset p-3.5 space-y-2 border border-[#ffbe3b]/35">
                  <div className="text-xs font-display uppercase text-[#ffbe3b]">
                    Архив сезонов Башни арены
                  </div>
                  <div className="space-y-2">
                    {seasonHistory.map((sh) => (
                      <div key={sh.season} className="rounded-xl bg-black/30 p-2.5 space-y-1">
                        <div className="flex items-center justify-between text-[11px] font-bold">
                          <span className="text-[#f5ebd4]">Сезон {sh.season}</span>
                          <span className="text-[10px] text-[#a9a2b8]">
                            {new Date(sh.finished_at).toLocaleDateString("ru-RU")}
                          </span>
                        </div>
                        {sh.winners.length === 0 ? (
                          <div className="text-[10px] text-[#a9a2b8]">Без призёров</div>
                        ) : (
                          sh.winners.map((w) => (
                            <div
                              key={`${sh.season}-${w.telegram_id}`}
                              className="text-[11px] flex items-center justify-between gap-2 text-[#d6d0c4]"
                            >
                              <span className="truncate">
                                {w.place === 1 ? "🥇" : w.place === 2 ? "🥈" : "🥉"} {w.race} {w.nickname}
                              </span>
                              <span className="font-mono-num text-[#54e3a7] shrink-0">
                                {w.best_floor} эт.
                              </span>
                            </div>
                          ))
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
              <div className="flex gap-1.5 overflow-x-auto pb-1 no-scrollbar">
                {["all", ...Array.from(new Set(achievements.map((a) => a.category)))].map(
                  (cat) => (
                    <button
                      key={cat}
                      onClick={() => setAchCategory(cat)}
                      className={`shrink-0 rounded-xl px-2.5 py-1.5 text-[11px] font-bold border ${
                        achCategory === cat
                          ? "bg-[#efb15c] text-[#0e1017] border-[#efb15c]"
                          : "bg-[#1c182a] text-[#d6d0c4] border-[#07060b]"
                      }`}
                    >
                      {ACH_CATEGORY_LABELS[cat] ?? cat}
                    </button>
                  )
                )}
              </div>
              {achievements
                .filter((ach) => achCategory === "all" || ach.category === achCategory)
                .map((ach) => (
                <div
                  key={ach.key}
                  className={`rounded-2xl comic-inset p-3.5 ${
                    ach.unlocked ? "border-[#7ecba1]/45" : "opacity-80"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-sm font-bold text-[#f4efe6]">
                          {ach.ru_name}
                        </span>
                        {ach.unlocked && (
                          <span className="inline-flex items-center gap-0.5 rounded-full bg-[#7ecba1]/20 border border-[#7ecba1]/40 px-2 py-0.5 text-[10px] font-bold text-[#7ecba1]">
                            <Check className="w-2.5 h-2.5" /> Получено
                          </span>
                        )}
                      </div>
                      <p className="text-xs text-[#9aa0b4] mt-0.5">
                        {ach.description}
                      </p>
                      {ach.special_reward && (
                        <div className="text-[10px] text-[#efb15c] mt-1 font-semibold">
                          Бонус: {SPECIAL_REWARD_LABELS[ach.special_reward] ?? ach.special_reward}
                        </div>
                      )}
                      {ach.completion_progress > 0 && !ach.unlocked && (
                        <div className="mt-1.5 text-[11px] font-mono-num text-[#efb15c]">
                          Прогресс: {ach.progress} / {ach.completion_progress}
                        </div>
                      )}
                    </div>
                    <div className="text-right text-[11px] font-mono-num shrink-0">
                      <div className="text-[#efb15c] font-bold">+${ach.money_reward}</div>
                      <div className="text-[#7ecba1]">+{ach.xp_reward} XP</div>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* LEADERS + PLAYER SEARCH */}
          {app === "leaders" && (
            <div className="space-y-3">
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const q = playerQuery.trim();
                  if (!q) {
                    setSearchResults(null);
                    return;
                  }
                  setSearchingPlayers(true);
                  void api
                    .searchPlayers(q)
                    .then(setSearchResults)
                    .catch(() => setSearchResults([]))
                    .finally(() => setSearchingPlayers(false));
                }}
                className="flex gap-2"
              >
                <div className="relative flex-1">
                  <Search className="w-4 h-4 text-[#9aa0b4] absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={playerQuery}
                    onChange={(e) => {
                      setPlayerQuery(e.target.value);
                      if (!e.target.value.trim()) setSearchResults(null);
                    }}
                    placeholder="Найти жителя по нику или ID…"
                    className="w-full comic-inset rounded-xl pl-9 pr-3 py-2 text-xs text-[#f4efe6]"
                  />
                </div>
                <button
                  type="submit"
                  disabled={searchingPlayers}
                  className="tactile-btn rounded-xl bg-[#efb15c] text-[#0e1017] font-bold px-3 py-2 text-xs"
                >
                  {searchingPlayers ? "…" : "Найти"}
                </button>
              </form>

              {searchResults !== null ? (
                <div className="space-y-2">
                  <div className="flex items-center justify-between text-[11px] text-[#9aa0b4]">
                    <span>Результаты поиска ({searchResults.length})</span>
                    <button
                      onClick={() => {
                        setPlayerQuery("");
                        setSearchResults(null);
                      }}
                      className="text-[#efb15c] font-semibold"
                    >
                      К топу
                    </button>
                  </div>
                  {searchResults.length === 0 ? (
                    <div className="py-6 text-center text-xs text-[#9aa0b4]">
                      Жители не найдены
                    </div>
                  ) : (
                    searchResults.map((hit) => (
                      <button
                        key={hit.telegram_id}
                        onClick={() => onInspectPlayer(hit.telegram_id)}
                        className="tactile-btn w-full rounded-2xl comic-inset hover:bg-[#2a243d] px-3.5 py-2.5 flex items-center justify-between text-left"
                      >
                        <div className="flex items-center gap-3 min-w-0">
                          <PlayerAvatar
                            race={hit.race}
                            displayEmoji={hit.display_emoji}
                            photoFileId={hit.photo_file_id}
                            telegramId={hit.telegram_id}
                            alt={hit.nickname}
                            sizeClass="h-9 w-9"
                            borderClass="border border-[#07060b]"
                          />
                          <div className="min-w-0">
                            <div className="text-sm font-bold text-[#f4efe6] truncate">
                              {hit.nickname}
                            </div>
                            <div className="text-[11px] text-[#9aa0b4]">
                              Ур.{hit.level} · ID {hit.telegram_id}
                              {hit.same_place ? " · рядом" : ""}
                            </div>
                          </div>
                        </div>
                        <span className="text-[11px] font-bold text-[#7ecba1] shrink-0">
                          Паспорт →
                        </span>
                      </button>
                    ))
                  )}
                </div>
              ) : (
                <div className="space-y-2.5">
                  <div className="flex gap-1 overflow-x-auto pb-1 no-scrollbar">
                    {(
                      [
                        { id: "balance", label: "Богатство" },
                        { id: "tower", label: "Башня" },
                        { id: "duels", label: "Дуэли" },
                        { id: "fish", label: "Рыбак" },
                        { id: "taxi", label: "Такси" },
                      ] as const
                    ).map((cat) => (
                      <button
                        key={cat.id}
                        type="button"
                        onClick={() => {
                          setMultiLeaders(null);
                          setLeaderCat(cat.id);
                        }}
                        className={`shrink-0 rounded-xl px-2.5 py-1.5 text-[10px] font-display border ${
                          leaderCat === cat.id
                            ? "bg-[#efb15c] text-[#0e1017] border-[#07060b]"
                            : "bg-[#1c182a] text-[#d6d0c4] border-[#07060b]"
                        }`}
                      >
                        {cat.label}
                      </button>
                    ))}
                  </div>
                  {(multiLeaders ?? (leaderCat === "balance"
                    ? leaderboard.map((e) => ({
                        telegram_id: e.telegram_id,
                        nickname: e.nickname,
                        race: e.race,
                        level: e.level,
                        is_club: false,
                        metric_label: `$${e.balance.toLocaleString("ru-RU")}`,
                        value: e.balance,
                      }))
                    : [])).length === 0 ? (
                    <div className="py-6 text-center text-xs text-[#9aa0b4]">
                      Пока нет участников в этой номинации
                    </div>
                  ) : (
                    (multiLeaders ?? (leaderCat === "balance"
                      ? leaderboard.map((e) => ({
                          telegram_id: e.telegram_id,
                          nickname: e.nickname,
                          race: e.race,
                          level: e.level,
                          is_club: false,
                          metric_label: `$${e.balance.toLocaleString("ru-RU")}`,
                          value: e.balance,
                        }))
                      : [])).map((entry, idx) => (
                      <button
                        key={entry.telegram_id}
                        onClick={() => onInspectPlayer(entry.telegram_id)}
                        className={`tactile-btn w-full rounded-2xl comic-inset hover:bg-[#2a243d] px-3.5 py-2.5 flex items-center justify-between text-left ${
                          entry.is_club ? "border-[#ffcf56]/70" : ""
                        }`}
                      >
                        <div className="flex items-center gap-3 min-w-0">
                          <span className="w-5 text-center text-xs font-mono-num font-bold text-[#9aa0b4] shrink-0">
                            {idx + 1}
                          </span>
                          <PlayerAvatar
                            race={entry.race}
                            telegramId={entry.telegram_id}
                            alt={entry.nickname}
                            sizeClass="h-9 w-9"
                            borderClass={getAvatarFrameClass(null, entry.is_club, "border border-[#07060b]")}
                          />
                          <div className="min-w-0">
                            <div className="text-sm font-bold text-[#f4efe6] truncate flex items-center gap-1">
                              <span className="truncate">{entry.nickname}</span>
                              {entry.is_club && (
                                <span className="shrink-0 rounded bg-[#ffcf56] px-1 py-0 text-[8px] font-display font-black text-[#07060b]">
                                  ✦19:45
                                </span>
                              )}
                            </div>
                            <div className="text-[11px] text-[#9aa0b4]">
                              Уровень {entry.level} · нажми для паспорта
                            </div>
                          </div>
                        </div>
                        <span className="font-mono-num font-bold text-xs text-[#efb15c] shrink-0">
                          {entry.metric_label}
                        </span>
                      </button>
                    ))
                  )}
                </div>
              )}
            </div>
          )}

          {/* CRYPTO */}
          {app === "crypto" && (
            <div className="space-y-2.5">
              {crypto.map((c) => {
                const up = c.change_pct >= 0;
                return (
                  <div key={c.crypto_key} className="rounded-2xl comic-inset p-3.5 space-y-3">
                    <div className="flex items-center justify-between gap-2">
                      <div className="min-w-0">
                        <div className="text-sm font-bold text-[#f4efe6] truncate">
                          {c.ru_name}
                        </div>
                        <div className="text-[11px] text-[#9aa0b4]">
                          В портфеле:{" "}
                          <span className="text-white font-mono-num">{c.owned}</span>
                        </div>
                      </div>
                      <CryptoChart history={c.history} up={up} />
                      <div className="text-right shrink-0">
                        <div className="text-sm font-mono-num font-bold text-[#f4efe6]">
                          ${c.current_value}
                        </div>
                        <div
                          className={`inline-flex items-center gap-0.5 text-[11px] font-mono-num ${
                            up ? "text-[#7ecba1]" : "text-rose-400"
                          }`}
                        >
                          {up ? <TrendingUp className="w-3 h-3" /> : <TrendingDown className="w-3 h-3" />}
                          {c.change_pct}%
                        </div>
                      </div>
                    </div>
                    <div className="grid grid-cols-4 gap-1.5">
                      <button
                        disabled={busy || player.balance < c.current_value}
                        onClick={() => void run(() => onTradeCrypto(c.crypto_key, "buy", 1))}
                        className="tactile-btn rounded-xl bg-[#7ecba1]/20 border border-[#7ecba1]/35 py-2 text-[11px] font-bold text-[#7ecba1] disabled:opacity-35"
                      >
                        +1
                      </button>
                      <button
                        disabled={busy || player.balance < c.current_value * 5}
                        onClick={() => void run(() => onTradeCrypto(c.crypto_key, "buy", 5))}
                        className="tactile-btn rounded-xl bg-[#7ecba1]/20 border border-[#7ecba1]/35 py-2 text-[11px] font-bold text-[#7ecba1] disabled:opacity-35"
                      >
                        +5
                      </button>
                      <button
                        disabled={busy || c.owned < 1}
                        onClick={() => void run(() => onTradeCrypto(c.crypto_key, "sell", 1))}
                        className="tactile-btn rounded-xl bg-rose-500/20 border border-rose-400/35 py-2 text-[11px] font-bold text-rose-200 disabled:opacity-35"
                      >
                        -1
                      </button>
                      <button
                        disabled={busy || c.owned < 5}
                        onClick={() => void run(() => onTradeCrypto(c.crypto_key, "sell", 5))}
                        className="tactile-btn rounded-xl bg-rose-500/20 border border-rose-400/35 py-2 text-[11px] font-bold text-rose-200 disabled:opacity-35"
                      >
                        -5
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {/* BAZAAR */}
          {app === "bazaar" && (
            <div className="space-y-3">
              {market.length > 0 && (
                <div className="relative">
                  <Search className="w-4 h-4 text-[#9aa0b4] absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={bazaarSearch}
                    onChange={(e) => setBazaarSearch(e.target.value)}
                    placeholder="Поиск лотов и продавцов…"
                    className="w-full comic-inset rounded-xl pl-9 pr-3 py-2 text-xs text-[#f4efe6]"
                  />
                </div>
              )}
              {filteredMarket.length === 0 ? (
                <div className="py-10 text-center text-xs text-[#9aa0b4]">
                  Лотов пока нет. Выставить предмет можно из «Рюкзака».
                </div>
              ) : (
                filteredMarket.map((lot) => {
                  const mine = lot.seller_id === player.telegram_id;
                  return (
                    <div
                      key={lot.id}
                      className="rounded-2xl comic-inset p-3.5 flex items-center justify-between gap-2"
                    >
                      <div className="min-w-0">
                        <div className="text-sm font-bold text-[#f4efe6] truncate">
                          {lot.emoji} {lot.ru_name} ×{lot.quantity}
                        </div>
                        <button
                          onClick={() => onInspectPlayer(lot.seller_id)}
                          className="text-[11px] text-[#9aa0b4] hover:text-[#7ecba1] text-left"
                        >
                          Продавец: <span className="underline">{lot.seller_name}</span> ·{" "}
                          <span className="text-[#efb15c] font-mono-num font-bold">
                            ${lot.price}
                          </span>
                        </button>
                      </div>
                      <button
                        disabled={busy || (!mine && player.balance < lot.price)}
                        onClick={() => void run(() => onBuyMarket(lot.id))}
                        className={`tactile-btn shrink-0 rounded-xl px-3 py-2 text-xs font-bold font-mono-num ${
                          mine
                            ? "bg-rose-500/20 text-rose-200 border border-rose-400/35"
                            : "bg-[#efb15c] text-[#0e1017] disabled:opacity-35"
                        }`}
                      >
                        {mine ? `Снять ($${lot.price})` : `Купить $${lot.price}`}
                      </button>
                    </div>
                  );
                })
              )}
            </div>
          )}

          {/* GLOBAL SHOPS */}
          {app === "global_shops" && (
            <div className="space-y-4">
              {globalShops.map((shop) => (
                <div key={shop.key} className="space-y-2">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="text-sm font-bold text-[#f4efe6]">{shop.name}</div>
                      <div className="text-[11px] text-[#9aa0b4]">{shop.description}</div>
                    </div>
                    {!shop.accessible && shop.locked_reason && (
                      <span className="text-[11px] text-amber-300 shrink-0">
                        {shop.locked_reason}
                      </span>
                    )}
                  </div>
                  {shop.accessible &&
                    shop.items.map((item) => {
                      const eff = formatFoodEffect(item.type, item.type_param);
                      return (
                        <div
                          key={item.key}
                          className="rounded-xl comic-inset px-3 py-2.5 flex items-center justify-between gap-2"
                        >
                          <div className="min-w-0">
                            <div className="text-xs font-semibold text-[#f4efe6]">
                              {item.emoji} {item.ru_name}
                              {item.stock !== null && (
                                <span className="ml-2 text-[10px] text-[#9aa0b4]">
                                  ({item.stock === 0 ? "дефицит" : `${item.stock} шт.`})
                                </span>
                              )}
                            </div>
                            {eff && (
                              <div className="text-[10px] text-[#7ecba1]">{eff}</div>
                            )}
                          </div>
                          <div className="flex gap-1.5 shrink-0">
                            <button
                              disabled={
                                busy ||
                                player.balance < item.cost ||
                                (item.stock !== null && item.stock < 1)
                              }
                              onClick={() =>
                                void run(() => onBuyShopItem(shop.key, item.key, 1))
                              }
                              className="tactile-btn rounded-lg bg-[#efb15c] disabled:opacity-35 text-[#0e1017] font-bold px-2.5 py-1 text-xs font-mono-num"
                            >
                              ${item.cost}
                            </button>
                            <button
                              disabled={
                                busy ||
                                player.balance < item.cost * 5 ||
                                (item.stock !== null && item.stock < 5)
                              }
                              onClick={() =>
                                void run(() => onBuyShopItem(shop.key, item.key, 5))
                              }
                              className="tactile-btn rounded-lg bg-[#262038] disabled:opacity-30 text-[#f4efe6] font-bold px-2 py-1 text-xs font-mono-num"
                            >
                              ×5
                            </button>
                          </div>
                        </div>
                      );
                    })}
                </div>
              ))}
            </div>
          )}

          {/* CASINO WITH ANIMATED REEL ROLL */}
          {app === "casino" && (
            <div className="space-y-4">
              <div className="grid grid-cols-3 gap-2.5 rounded-2xl comic-inset p-4 text-center">
                {reels.map((sym, i) => (
                  <div
                    key={i}
                    className={`rounded-xl bg-[#1c182a] border border-[#07060b] py-4 font-mono-num text-2xl font-black text-[#efb15c] ${
                      spinning ? "scale-105 border-[#efb15c]/50" : ""
                    }`}
                  >
                    {sym}
                  </div>
                ))}
              </div>
              {lastSpin && !spinning && (
                <div
                  className={`rounded-xl px-3.5 py-2 text-xs font-bold text-center border ${
                    lastSpin.prize > 0
                      ? "bg-[#7ecba1]/15 border-[#7ecba1]/35 text-[#7ecba1]"
                      : "bg-[#1c182a] border-[#07060b] text-[#9aa0b4]"
                  }`}
                >
                  {lastSpin.jackpot
                    ? `Джекпот! Выигрыш +$${lastSpin.prize}`
                    : lastSpin.prize > 0
                    ? `Выигрыш: +$${lastSpin.prize}!`
                    : "Мимо — повезёт в следующий раз!"}
                </div>
              )}
              <div className="flex items-center justify-between text-xs text-[#9aa0b4]">
                <span>Ставка: $2 · Джекпотов: {player.total_jackpots}</span>
                <span>Призовой фонд: ${worldState?.treasury ?? 0}</span>
              </div>
              <button
                disabled={
                  busy ||
                  player.is_dead ||
                  player.is_imprisoned ||
                  player.balance < 2 ||
                  (activitiesStatus?.cooldowns?.gameclub ?? 0) > 0
                }
                onClick={() =>
                  void run(async () => {
                    setSpinning(true);
                    try {
                      const [spin] = await Promise.all([
                        onSpinCasino(),
                        new Promise((r) => window.setTimeout(r, 650)),
                      ]);
                      setLastSpin(spin);
                    } finally {
                      setSpinning(false);
                    }
                  })
                }
                className="tactile-btn w-full rounded-xl bg-[#efb15c] disabled:opacity-35 text-[#0e1017] font-extrabold py-3 text-sm"
              >
                {(activitiesStatus?.cooldowns?.gameclub ?? 0) > 0
                  ? `Подождите (${activitiesStatus?.cooldowns?.gameclub}с)`
                  : "Крутить автомат ($2)"}
              </button>
            </div>
          )}

          {/* WEATHER, TREASURY & ECONOMY */}
          {app === "weather" && worldState && (
            <div className="space-y-4">
              <div className="rounded-2xl comic-inset p-4 space-y-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-[#9aa0b4]">
                    Государственная казна
                  </span>
                  <span className="font-mono-num text-lg font-bold text-[#efb15c]">
                    ${worldState.treasury.toLocaleString("ru-RU")}
                  </span>
                </div>
                <div className="flex items-center justify-between text-[11px] text-[#9aa0b4]">
                  <span>Завоз в 24/7 через: {fmtTimer(worldState.next_restock_seconds)}</span>
                  <span>Крипта обновится: {fmtTimer(worldState.next_crypto_seconds)}</span>
                </div>
                <div className="flex items-center justify-between text-[11px] pt-1 border-t-2 border-[#07060b]">
                  <span className="text-[#7ecba1]">
                    Скупка на Рынке: ÷{worldState.market_sell_coef ?? 1.5} (~67% цены)
                  </span>
                  <span className="text-sky-200">
                    {worldState.seasonal_mode === "winter" ? "❄️ Зимний сезон" : "☀️ Тёплый сезон"}
                  </span>
                </div>
              </div>

              <div className="rounded-2xl comic-inset p-3.5 space-y-2">
                <div className="text-xs font-bold text-[#f4efe6]">Остатки дефицита в 24/7</div>
                <div className="grid grid-cols-2 gap-1.5 text-[11px]">
                  {Object.entries(worldState.limited_stock ?? {}).map(([k, qty]) => {
                    const s24Item = shops
                      .find((s) => s.key === "shop_24")
                      ?.items.find((it) => it.key === k);
                    return (
                      <div
                        key={k}
                        className="flex items-center justify-between gap-1.5 rounded-lg bg-black/30 px-2.5 py-1.5 min-w-0"
                      >
                        <span className="text-[#d6d0c4] truncate">
                          {s24Item ? `${s24Item.emoji} ${s24Item.ru_name}` : k}
                        </span>
                        <span
                          className={`font-mono-num font-bold shrink-0 ${
                            qty > 0 ? "text-[#7ecba1]" : "text-rose-400"
                          }`}
                        >
                          {qty > 0 ? `${qty} шт.` : "дефицит"}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>

              <div className="space-y-1.5">
                {worldState.weather_forecast.map((d) => (
                  <div
                    key={d.day}
                    className="rounded-xl comic-inset px-3.5 py-2.5 flex items-center justify-between text-xs"
                  >
                    <span className="text-[#9aa0b4] font-semibold">
                      {d.day === 0 ? "Сегодня" : `Через ${d.day} д.`}
                    </span>
                    <span className="font-bold text-[#f4efe6]">
                      {d.emoji} {d.label}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* OFFICIAL CHATS & BOT DIRECTORY */}
          {app === "chats" && (
            <div className="space-y-3">
              <div className="rounded-2xl comic-inset p-4 space-y-2">
                <div className="text-sm font-bold text-[#efb15c]">
                  💬 Живополис в Telegram-группах
                </div>
                <p className="text-xs text-[#9aa0b4] leading-relaxed">
                  Добавьте бота в свой групповой чат и введите <code>/start</code> (от админа группы), чтобы превратить чат в штаб клана с играми 🎰, стикерами-действиями и 11 фильтрами модерации!
                </p>
                {botUsername && (
                  <a
                    href={`https://t.me/${botUsername}?startgroup=clan`}
                    target="_blank"
                    rel="noreferrer"
                    className="tactile-btn inline-flex items-center gap-1.5 rounded-xl bg-[#7ecba1]/20 border border-[#7ecba1]/35 px-3 py-2 text-xs font-bold text-[#7ecba1]"
                  >
                    ➕ Добавить @{botUsername} в группу
                  </a>
                )}
              </div>

              <div className="rounded-2xl comic-inset p-3.5 space-y-2">
                <div className="text-xs font-bold text-[#f4efe6]">🌐 Официальные чаты Живополиса</div>
                <div className="grid grid-cols-1 gap-1.5">
                  {(() => {
                    const raceChats: Record<string, { label: string; url: string }> = {
                      "🐱": { label: "🐱 Расовый чат Котов", url: "https://t.me/joinchat/mWs48dy5cAo1ZmEy" },
                      "🐶": { label: "🐶 Расовый чат Собак", url: "https://t.me/joinchat/yQ8X_uD1MydmNWIy" },
                      "🦝": { label: "🦝 Расовый чат Енотов", url: "https://t.me/joinchat/vuVCKuUIB2gxZTYy" },
                      "🐸": { label: "🐸 Расовый чат Жаб", url: "https://t.me/joinchat/ACneINZ0hl43YTUy" },
                      "🦉": { label: "🦉 Расовый чат Сов", url: "https://t.me/joinchat/nCt9oB_cX8I3NzMy" },
                    };
                    const myRaceChat = raceChats[player.race];
                    const links = [
                      ...(myRaceChat ? [myRaceChat] : []),
                      { label: "💬 Основной чат Живополиса", url: "https://t.me/chatzhivopolisa" },
                      { label: "💰 Рынок и обмены", url: "https://t.me/jivopolis_bazar" },
                      { label: "🎰 Игровой клуб", url: "https://t.me/+2UuPwVyac6lkYjRi" },
                      { label: "📝 Приёмная идей (@zhivolab)", url: "https://t.me/zhivolab" },
                      { label: "💣 Чат для флуда", url: "https://t.me/jivopolis_flood" },
                      { label: "😼 Посольство в Котостане", url: "https://t.me/posolstvo_jivopolis_in_kotostan" },
                    ];
                    return links.map((ch) => (
                      <a
                        key={ch.url}
                        href={ch.url}
                        target="_blank"
                        rel="noreferrer"
                        className="tactile-btn rounded-xl bg-black/30 hover:bg-[#2a243d] border border-[#07060b] px-3 py-2 flex items-center justify-between text-xs text-[#f4efe6]"
                      >
                        <span className="font-semibold">{ch.label}</span>
                        <span className="text-[11px] text-[#7ecba1]">Открыть →</span>
                      </a>
                    ));
                  })()}
                </div>
              </div>

              <div className="rounded-2xl comic-inset p-3.5 space-y-2 text-xs">
                <div className="font-bold text-[#f4efe6]">⚡ Команды и инлайн-фишки:</div>
                <ul className="space-y-1 text-[11px] text-[#9aa0b4]">
                  <li>• <code>@{botUsername || "бот"} $100</code> — отправить денежный чек в любой чат</li>
                  <li>• <code>@{botUsername || "бот"} %50 [-b]</code> — продать (или <code>%0</code> — подарить) предмет</li>
                  <li>• <code>/photo</code> в ЛС боту — фото на визитку, <code>/clan_photo</code> — герб клана</li>
                  <li>• Стикеры в клане: <code>📦</code> <code>🖥</code> <code>💊</code> <code>🔫</code> <code>🧪</code> и <code>🎰</code></li>
                  <li>• Чат-триггеры: <code>живополис А или Б</code>, <code>пинг</code>, <code>баланс</code>, <code>передать 50</code></li>
                </ul>
              </div>

              <div className="rounded-2xl comic-inset p-3.5 space-y-2">
                <div className="text-xs font-bold text-[#f4efe6]">🐾 Расы и характеры Живополиса:</div>
                <div className="grid grid-cols-1 gap-1.5">
                  {races.map((r) => (
                    <div key={r.key} className="rounded-xl bg-black/30 px-3 py-2 text-[11px]">
                      <span className="font-bold text-[#efb15c]">{r.emoji} {r.ru_name}</span>
                      <span className="text-[#9aa0b4]"> — {r.perk_title}: {r.perk_desc}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* ADMIN PANEL (strictly ADMIN_IDS) */}
          {app === "admin" && (
            player.is_admin ? (
              <Suspense fallback={<div className="p-6 text-center text-xs text-[#9aa0b4]">Загрузка…</div>}>
                <AdminPanel
                  adminId={player.telegram_id}
                  onNotify={onNotify}
                  onRefreshWorld={async () => {
                    if (onRefreshAll) await onRefreshAll();
                  }}
                />
              </Suspense>
            ) : (
              <div className="rounded-2xl comic-inset p-5 text-center space-y-2">
                <Shield className="w-8 h-8 text-rose-400 mx-auto" />
                <div className="text-sm font-bold text-[#f4efe6]">Доступ ограничен</div>
                <div className="text-xs text-[#9aa0b4]">
                  Раздел «Мэрия Root» открывается только для Telegram ID из ADMIN_IDS.
                </div>
              </div>
            )
          )}
            </div>

            {/* Bottom Smartphone Home Gesture Bar */}
            <button
              onClick={() => {
                haptic("light");
                if (app !== "home") {
                  setApp("home");
                } else {
                  onClose();
                }
              }}
              className="w-full py-2.5 flex flex-col items-center justify-center gap-0.5 bg-black/25 hover:bg-black/40 transition shrink-0"
              title={app === "home" ? "Свернуть Живофон" : "На главный экран телефона"}
            >
              <span className="w-28 h-1 rounded-full bg-white/45" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
