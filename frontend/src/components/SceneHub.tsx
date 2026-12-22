import { useState } from "react";
import {
  BookOpen,
  CheckCircle2,
  ChevronRight,
  Compass,
  Dices,
  Footprints,
  Home,
  Lock,
  Mail,
  Pizza,
  Radio,
  Users,
} from "lucide-react";
import {
  getGameIcon,
  getLocationSticker,
  getSceneArt,
  getShopSticker,
  getTimeOfDayMood,
  getWeatherRiskNote,
} from "../lib/art";
import {
  ActivitiesStatus,
  ClanSummary,
  DailyStreakInfo,
  LifeFeedResponse,
  LocationDef,
  NearbyPlayer,
  OnboardingGuide,
  Player,
  RaidBossInfo,
  ShopInfo,
  StoryState,
  StreetDuel,
  WeeklyPassOverview,
  WorldState,
} from "../types/game";
import { PlayerAvatar } from "./PlayerAvatar";

interface Props {
  player: Player;
  worldState: WorldState | null;
  localLocations: LocationDef[];
  localShops: ShopInfo[];
  localClans: ClanSummary[];
  nearbyPlayers: NearbyPlayer[];
  activitiesStatus: ActivitiesStatus | null;
  lifeFeed: LifeFeedResponse | null;
  story?: StoryState | null;
  activeDuel?: StreetDuel | null;
  raidBoss?: RaidBossInfo | null;
  weeklyPass?: WeeklyPassOverview | null;
  onboarding?: OnboardingGuide | null;
  streak?: DailyStreakInfo | null;
  plusBadgeCount?: number;
  onOpenLocation: (loc: LocationDef) => void;
  onOpenShop: (shopKey: string) => void;
  onOpenMailbox: () => void;
  onOpenTransit: () => void;
  onOpenHome: () => void;
  onOpenClan: (clanId?: number) => void;
  onOpenRadio: () => void;
  onOpenStory?: () => void;
  onOpenDuel?: () => void;
  onOpenRaid?: () => void;
  onOpenEncounter?: () => void;
  onOpenMiniGames?: (tab: "dice" | "mine" | "terminal" | "caches" | "kiosk" | "blackjack" | "memory") => void;
  onOpenPlus?: (tab?: "chat" | "friends" | "pet" | "garage" | "collection" | "club") => void;
  onInspectPlayer: (targetId: number) => void;
  onExploreStreet: () => Promise<void>;
  onClaimQuest: (questKey: string) => Promise<void>;
  onClaimPassTier?: (tier: number) => Promise<void>;
  onClaimOnboarding?: () => Promise<void>;
  onClaimStreak?: () => Promise<void>;
  onRespawn: () => Promise<void>;
  onDoOddJob: () => Promise<void>;
}

function getLocMeta(locKey: string): { label: string; tint: string } {
  if (locKey === "arena") return { label: "Бой", tint: "bg-rose-500/15" };
  if (locKey === "bank") return { label: "Банк", tint: "bg-amber-400/15" };
  if (locKey === "mineshaft" || locKey === "resource_factory")
    return { label: "Добыча", tint: "bg-orange-400/15" };
  if (locKey === "fishing") return { label: "Улов", tint: "bg-sky-400/15" };
  if (locKey === "farm") return { label: "Ферма", tint: "bg-emerald-400/15" };
  if (locKey.includes("market") || locKey === "oscar_shop")
    return { label: "Торг", tint: "bg-amber-400/15" };
  if (locKey.startsWith("factory_") || locKey === "uni_jivopolis")
    return { label: "Смена", tint: "bg-violet-400/15" };
  return { label: "Вход", tint: "bg-white/[0.06]" };
}

export function SceneHub({
  player,
  worldState,
  localLocations,
  localShops,
  localClans,
  nearbyPlayers,
  activitiesStatus,
  lifeFeed,
  story,
  activeDuel,
  raidBoss,
  weeklyPass,
  onboarding,
  streak,
  onOpenLocation,
  onOpenShop,
  onOpenMailbox,
  onOpenTransit,
  onOpenHome,
  onOpenClan,
  onOpenRadio,
  onOpenStory,
  onOpenDuel,
  onOpenRaid,
  onOpenMiniGames,
  onInspectPlayer,
  onExploreStreet,
  onClaimQuest,
  onClaimPassTier,
  onClaimOnboarding,
  onClaimStreak,
  onRespawn,
  onDoOddJob,
}: Props) {
  const [pulseTab, setPulseTab] = useState<"quests" | "pass" | "chronicle">("quests");
  const [busyKey, setBusyKey] = useState<string | null>(null);

  const sceneUrl = getSceneArt(player.current_place);
  const weatherRisk = getWeatherRiskNote(worldState?.weather_today?.code);
  const tod = getTimeOfDayMood();
  const mailboxReady =
    (activitiesStatus?.cooldowns?.box ?? 1) === 0 ||
    (activitiesStatus?.inventory_counts?.lootbox ?? 0) > 0;
  const oddJobCd = activitiesStatus?.cooldowns?.odd_job ?? 0;
  const exploreCd = activitiesStatus?.cooldowns?.explore ?? 0;
  const encounterCd = activitiesStatus?.cooldowns?.encounter ?? 0;
  const walkBlocked = player.is_imprisoned || Boolean(player.travel_destination);
  const walkWaitSec = exploreCd > 0 && encounterCd > 0 ? Math.min(exploreCd, encounterCd) : 0;
  const walkReady = !walkBlocked && walkWaitSec === 0;
  const encounterReady = !walkBlocked && encounterCd === 0;

  const home = lifeFeed?.home;

  const localOnlyShops = localShops.filter((s) => s.places.length > 0);
  const specialBuildings = localLocations.filter(
    (loc) =>
      (loc.key === "oscar_shop" ||
        loc.key === "mall_maximdom" ||
        !loc.key.endsWith("_shop")) &&
      loc.key !== "botan_garden" &&
      loc.key !== "mall_mig" &&
      !loc.key.startsWith("hospital_") &&
      !loc.key.startsWith("airport_") &&
      !loc.key.startsWith("station_") &&
      !loc.key.startsWith("bus_")
  );

  const quests = lifeFeed?.quests ?? [];
  const chronicle = lifeFeed?.chronicle ?? [];
  const readyQuests = quests.filter((q) => q.completed && !q.claimed).length;
  const readyPassTiers = (weeklyPass?.tiers ?? []).filter((t) => t.unlocked && !t.claimed).length;
  const hasStreakReady = Boolean(streak && !streak.claimed_today && onClaimStreak);
  const hasOnboardOpen = Boolean(onboarding && !onboarding.claimed && onClaimOnboarding);
  const questsDotCount =
    readyQuests +
    (hasStreakReady ? 1 : 0) +
    (onboarding && !onboarding.claimed && onboarding.all_done ? 1 : 0);

  const rawQuote = lifeFeed?.dispatch || lifeFeed?.greeting || "Ночные огни зажигаются над городом";
  const quoteText = rawQuote.replace(/\.+$/, "");

  const handleAction = async (key: string, fn: () => Promise<void>) => {
    setBusyKey(key);
    try {
      await fn();
    } finally {
      setBusyKey(null);
    }
  };

  const activeEv = worldState?.active_event;
  const evTimeLabel = (() => {
    if (!activeEv) return "";
    const secs = Math.max(0, activeEv.seconds_left ?? 0);
    const hrs = Math.floor(secs / 3600);
    const mins = Math.floor((secs % 3600) / 60);
    return hrs > 0 ? `${hrs}ч ${mins}м` : `${mins}м`;
  })();

  const placesCount = specialBuildings.length + localOnlyShops.length + localClans.length;

  return (
    <div className="space-y-4">
      {/* 1. Full-Bleed Atmospheric District Poster */}
      <section className="relative h-[272px] w-full rounded-[28px] overflow-hidden border border-white/10 shadow-[0_20px_50px_-24px_rgba(0,0,0,0.95)]">
        <img
          src={sceneUrl}
          alt={player.current_place}
          fetchPriority="high"
          decoding="async"
          className="absolute inset-0 h-full w-full object-cover"
        />

        {(weatherRisk.mode === "rain" ||
          weatherRisk.mode === "storm" ||
          weatherRisk.mode === "hurricane") && (
          <div className="pointer-events-none absolute inset-0 overflow-hidden opacity-45">
            {[12, 32, 52, 70, 88].map((left, i) => (
              <span
                key={left}
                style={{ left: `${left}%`, animationDelay: `${i * 0.18}s` }}
                className="weather-streak absolute top-0 w-px h-8 bg-sky-200/80"
              />
            ))}
          </div>
        )}
        {weatherRisk.mode === "snow" && (
          <div className="pointer-events-none absolute inset-0 overflow-hidden opacity-60">
            {[15, 36, 58, 82].map((left, i) => (
              <span
                key={left}
                style={{ left: `${left}%`, animationDelay: `${i * 0.25}s` }}
                className="weather-streak absolute top-0 h-1.5 w-1.5 rounded-full bg-white"
              />
            ))}
          </div>
        )}

        <div className={`absolute inset-0 ${tod.overlayClass}`} />

        {/* Top Floating Pills */}
        <div className="absolute top-3.5 left-3.5 right-3.5 flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 min-w-0">
            <span className="rounded-full bg-black/60 border border-white/15 px-2 py-1 text-[10px] font-medium text-[#f5ebd4]/90 shrink-0">
              {tod.label}
            </span>
            {home?.owned && home.at_home && (
              <button
                type="button"
                onClick={onOpenHome}
                className="rounded-full bg-[#36c98e]/90 text-[#07120d] px-2.5 py-1 text-[10px] font-bold shrink-0"
              >
                Дом №{home.address}
              </button>
            )}
            {(activeEv || weatherRisk.hint) && (
              <button
                type="button"
                onClick={onOpenRadio}
                className="max-w-[215px] rounded-full bg-black/65 border border-white/15 px-2.5 py-1 flex items-center gap-1.5 text-[10px] text-[#f5ebd4] hover:border-[#ffbe3b]/50 transition"
                title={weatherRisk.hint ?? activeEv?.short_desc}
              >
                <span className="h-1.5 w-1.5 rounded-full bg-[#ffbe3b] shrink-0" />
                <span className="truncate font-medium">
                  {activeEv ? activeEv.title : weatherRisk.hint}
                </span>
                {activeEv && (
                  <span className="font-mono-num text-[#ffcf56] shrink-0">{evTimeLabel}</span>
                )}
              </button>
            )}
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            {nearbyPlayers.length > 0 && (
              <button
                type="button"
                onClick={() => onInspectPlayer(nearbyPlayers[0].telegram_id)}
                className="rounded-full bg-black/65 border border-white/15 px-2.5 py-1 flex items-center gap-1 text-[11px] font-medium text-[#f5ebd4]"
              >
                <Users className="w-3 h-3 text-[#ffbe3b]" />
                <span>{nearbyPlayers.length}</span>
              </button>
            )}
            <button
              type="button"
              onClick={onOpenRadio}
              className="h-7 w-7 rounded-full bg-black/65 border border-white/15 flex items-center justify-center text-[#f5ebd4] hover:text-[#ffbe3b] transition"
              title="Радио 71.0 FM"
            >
              <Radio className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        {/* Bottom District Title + 2 Docked Primary Actions */}
        <div className="absolute bottom-3.5 left-4 right-4 space-y-3">
          <div className="space-y-0.5">
            <h1 className="font-display text-[26px] text-[#f5ebd4] leading-tight truncate drop-shadow-[0_2px_10px_rgba(0,0,0,0.85)]">
              {player.current_place}
            </h1>
            <p className="text-xs text-[#e8dfc8]/80 truncate drop-shadow">
              {quoteText}
            </p>
          </div>

          {player.is_dead ? (
            <button
              type="button"
              disabled={busyKey === "respawn"}
              onClick={() => void handleAction("respawn", onRespawn)}
              className="w-full rounded-2xl bg-[#ef4459] hover:bg-[#f4566a] text-white py-3 text-sm font-bold shadow-[0_8px_24px_rgba(239,68,89,0.35)] transition"
            >
              Очнуться ({player.balance >= 25 ? "$25" : "бесплатно"})
            </button>
          ) : (
            <div className="grid grid-cols-[1.4fr_1fr] gap-2.5">
              <button
                type="button"
                disabled={busyKey === "explore" || !walkReady}
                onClick={() => void handleAction("explore", onExploreStreet)}
                className="relative rounded-2xl bg-gradient-to-b from-[#ffd15c] to-[#f5a623] hover:brightness-105 disabled:from-white/15 disabled:to-white/10 disabled:text-[#a9a2b8] text-[#0c0a12] py-3 px-4 flex items-center justify-center gap-2 text-sm font-bold shadow-[0_10px_26px_-8px_rgba(255,190,59,0.65)] disabled:shadow-none active:scale-[0.985] transition"
              >
                <Footprints className="w-4 h-4 shrink-0" />
                <span>
                  {walkWaitSec > 0 ? `Через ${walkWaitSec}с` : "Пройтись"}
                </span>
                {encounterReady && (
                  <span
                    className="h-2 w-2 rounded-full bg-[#ef4459] ring-2 ring-[#ffd15c]"
                    title="Впереди ждёт случайная встреча!"
                  />
                )}
              </button>

              <button
                type="button"
                onClick={onOpenTransit}
                className="rounded-2xl bg-black/65 hover:bg-black/75 border border-white/20 text-[#f5ebd4] py-3 px-4 flex items-center justify-center gap-2 text-sm font-semibold active:scale-[0.985] transition"
              >
                <Compass className="w-4 h-4 text-[#54e3a7] shrink-0" />
                <span>Ехать</span>
              </button>
            </div>
          )}
        </div>
      </section>

      {/* 2. Three Crisp Shortcut Tiles (Home / Story / Leisure+Kiosk) */}
      {!player.is_dead && (
        <div className="grid grid-cols-3 gap-2.5">
          <button
            type="button"
            onClick={onOpenHome}
            className="soft-tile rounded-2xl py-3 px-2 flex flex-col items-center gap-1.5 text-center"
          >
            <span className="h-9 w-9 rounded-xl bg-[#36c98e]/15 text-[#54e3a7] flex items-center justify-center">
              <Home className="w-4 h-4" />
            </span>
            <div>
              <div className="text-xs font-semibold text-[#f5ebd4] leading-tight">
                {home?.owned ? "Мой дом" : "Жильё"}
              </div>
              <div className="text-[10px] text-[#a9a2b8] mt-0.5">
                {home?.owned ? `Д.${home.address}` : "Угол"}
              </div>
            </div>
          </button>

          <button
            type="button"
            onClick={() => onOpenStory?.()}
            className="relative soft-tile rounded-2xl py-3 px-2 flex flex-col items-center gap-1.5 text-center"
          >
            <span className="h-9 w-9 rounded-xl bg-sky-400/15 text-sky-300 flex items-center justify-center">
              <BookOpen className="w-4 h-4" />
            </span>
            <div>
              <div className="text-xs font-semibold text-[#f5ebd4] leading-tight">Сюжет</div>
              <div className="text-[10px] text-[#a9a2b8] mt-0.5 truncate max-w-[90px]">
                {story?.is_finished
                  ? "Досье"
                  : story?.can_advance
                  ? "Говорить"
                  : `${story?.tokens_found ?? 0}/${story?.tokens_total ?? 5}`}
              </div>
            </div>
            {story?.can_advance && !story.is_finished && (
              <span className="absolute top-2.5 right-2.5 h-2 w-2 rounded-full bg-[#ffbe3b] shadow-[0_0_8px_#ffbe3b]" />
            )}
          </button>

          <button
            type="button"
            disabled={player.is_imprisoned}
            onClick={() => onOpenMiniGames?.("dice")}
            className="soft-tile rounded-2xl py-3 px-2 flex flex-col items-center gap-1.5 text-center disabled:opacity-45"
          >
            <span className="h-9 w-9 rounded-xl bg-[#ffbe3b]/15 text-[#ffcf56] flex items-center justify-center">
              <Dices className="w-4 h-4" />
            </span>
            <div>
              <div className="text-xs font-semibold text-[#f5ebd4] leading-tight">Досуг</div>
              <div className="text-[10px] text-[#a9a2b8] mt-0.5">Игры · Ларёк</div>
            </div>
          </button>
        </div>
      )}

      {/* Contextual Alerts (shown only when actually active) */}
      {(activeDuel || (raidBoss && !raidBoss.defeated && onOpenRaid) || (mailboxReady && !player.is_dead && !player.is_imprisoned) || (player.balance < 25 && !player.is_dead)) && (
        <div className="space-y-2">
          {raidBoss && !raidBoss.defeated && onOpenRaid && (
            <button
              type="button"
              onClick={onOpenRaid}
              className="w-full rounded-2xl bg-gradient-to-r from-[#2c1523] to-[#1a1324] border border-rose-400/35 px-4 py-2.5 flex items-center justify-between gap-3 text-left"
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <span className="text-xl leading-none shrink-0">{raidBoss.emoji}</span>
                <div className="min-w-0">
                  <div className="text-xs font-semibold text-[#f5ebd4] truncate">
                    Рейд: {raidBoss.name}
                  </div>
                  <div className="text-[10px] font-mono-num text-rose-200/80">
                    {raidBoss.hp}/{raidBoss.max_hp} HP · Попыток: {raidBoss.hits_left}
                  </div>
                </div>
              </div>
              <span className="rounded-lg bg-rose-500/85 px-2.5 py-1 text-[11px] font-bold text-white shrink-0">
                Атака
              </span>
            </button>
          )}
          {activeDuel && onOpenDuel && (
            <button
              type="button"
              onClick={onOpenDuel}
              className="w-full rounded-2xl bg-[#ef4459]/18 border border-[#ef4459]/45 px-4 py-2.5 flex items-center justify-between gap-3 text-left"
            >
              <div className="min-w-0">
                <div className="text-xs font-semibold text-rose-100 truncate">
                  {activeDuel.status === "pending"
                    ? `Вызов на дуэль · ${activeDuel.place}`
                    : `Дуэль · раунд ${activeDuel.round_num}`}
                </div>
                <div className="text-[11px] text-rose-200/75 truncate">
                  {activeDuel.challenger.nickname} vs {activeDuel.opponent.nickname}
                  {activeDuel.stake > 0 ? ` · $${activeDuel.stake}` : ""}
                </div>
              </div>
              <span className="rounded-lg bg-[#ef4459] px-2.5 py-1 text-[11px] font-bold text-white shrink-0">
                В бой
              </span>
            </button>
          )}

          {!player.is_dead && mailboxReady && !player.is_imprisoned && (
            <button
              type="button"
              onClick={onOpenMailbox}
              className="w-full rounded-2xl bg-[#ffbe3b]/12 border border-[#ffbe3b]/35 px-4 py-2.5 flex items-center justify-between gap-3 text-left"
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <Mail className="w-4 h-4 text-[#ffbe3b] shrink-0" />
                <div className="min-w-0">
                  <div className="text-xs font-semibold text-[#f5ebd4]">Почтовый ящик</div>
                  <div className="text-[11px] text-[#a9a2b8] truncate">
                    {(activitiesStatus?.cooldowns?.box ?? 1) === 0
                      ? "Дневной подарок готов"
                      : `Лутбоксов: ${activitiesStatus?.inventory_counts?.lootbox ?? 0}`}
                  </div>
                </div>
              </div>
              <span className="text-xs font-semibold text-[#ffbe3b] shrink-0">Открыть</span>
            </button>
          )}

          {!player.is_dead && player.balance < 25 && (
            <button
              disabled={busyKey === "odd" || oddJobCd > 0 || player.is_imprisoned}
              onClick={() => void handleAction("odd", onDoOddJob)}
              className="w-full soft-tile rounded-2xl px-4 py-2.5 flex items-center justify-between gap-3 text-left disabled:opacity-45"
            >
              <div>
                <div className="text-xs font-semibold text-[#54e3a7]">Подработка на районе</div>
                <div className="text-[11px] text-[#a9a2b8]">
                  {oddJobCd > 0 ? `Через ${oddJobCd} сек.` : "Заработать на билет"}
                </div>
              </div>
              <span className="font-mono-num text-xs font-bold text-[#ffcf56]">
                +{player.race === "🐱" ? "$29" : "$25"}
              </span>
            </button>
          )}
        </div>
      )}

      {player.delivery_place && player.delivery_deadline_at && (() => {
        const leftSec = Math.max(
          0,
          Math.floor((new Date(player.delivery_deadline_at).getTime() - Date.now()) / 1000)
        );
        return leftSec > 0 ? (
          <div className="soft-pill rounded-xl px-3.5 py-2 text-[11px] flex items-center justify-between gap-2">
            <span className="truncate flex items-center gap-1.5 text-[#f5ebd4]">
              <Pizza className="w-3.5 h-3.5 text-[#ffbe3b] shrink-0" />
              Доставка → <b>{player.delivery_place}</b>
            </span>
            <span className="font-mono-num text-[#54e3a7]">
              {Math.floor(leftSec / 60)}:{String(leftSec % 60).padStart(2, "0")}
            </span>
          </div>
        ) : null;
      })()}

      {/* 3. Clean Street List ("На остановке") */}
      {placesCount > 0 && (
        <section className="space-y-2">
          <div className="px-1 flex items-center justify-between text-[11px] font-medium text-[#a9a2b8]">
            <span>На остановке</span>
            <span>{placesCount}</span>
          </div>
          <div className="soft-card rounded-2xl overflow-hidden divide-y divide-white/[0.06]">
            {specialBuildings.map((loc) => {
              const meta = getLocMeta(loc.key);
              return (
                <button
                  key={loc.key}
                  type="button"
                  onClick={() => onOpenLocation(loc)}
                  className="w-full px-3.5 py-2.5 flex items-center gap-3 text-left hover:bg-white/[0.04] transition"
                >
                  <span className={`h-10 w-10 rounded-xl ${meta.tint} flex items-center justify-center shrink-0`}>
                    <img
                      src={getLocationSticker(loc.key)}
                      alt=""
                      loading="lazy"
                      decoding="async"
                      className="w-7 h-7 object-contain"
                    />
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="text-sm font-medium text-[#f5ebd4] truncate">
                      {loc.name.replace(/^[^\p{L}\p{N}]+/u, "")}
                    </div>
                    <div className="text-[11px] text-[#a9a2b8] truncate">
                      {loc.description}
                    </div>
                  </div>
                  <span className="text-[10px] font-medium text-[#a9a2b8] shrink-0">
                    {meta.label}
                  </span>
                  <ChevronRight className="w-4 h-4 text-white/30 shrink-0" />
                </button>
              );
            })}

            {localOnlyShops.map((shop) => (
              <button
                key={shop.key}
                type="button"
                disabled={!shop.accessible}
                onClick={() => onOpenShop(shop.key)}
                className="w-full px-3.5 py-2.5 flex items-center gap-3 text-left hover:bg-white/[0.04] disabled:opacity-45 transition"
              >
                <span className="h-10 w-10 rounded-xl bg-[#36c98e]/12 flex items-center justify-center shrink-0">
                  <img
                    src={getShopSticker(shop.key)}
                    alt=""
                    loading="lazy"
                    decoding="async"
                    className="w-7 h-7 object-contain"
                  />
                </span>
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-medium text-[#f5ebd4] truncate">{shop.name}</div>
                  <div className="text-[11px] text-[#a9a2b8] truncate">
                    {shop.accessible ? shop.description : shop.locked_reason}
                  </div>
                </div>
                {shop.accessible ? (
                  <span className="text-[10px] font-medium text-[#54e3a7] shrink-0">Лавка</span>
                ) : (
                  <Lock className="w-3.5 h-3.5 text-[#a9a2b8] shrink-0" />
                )}
                <ChevronRight className="w-4 h-4 text-white/30 shrink-0" />
              </button>
            ))}

            {localClans.map((clan) => (
              <button
                key={clan.clan_id}
                type="button"
                onClick={() => onOpenClan(clan.clan_id)}
                className="w-full px-3.5 py-2.5 flex items-center gap-3 text-left hover:bg-white/[0.04] transition"
              >
                <span className="h-10 w-10 rounded-xl bg-sky-400/15 flex items-center justify-center shrink-0">
                  <img
                    src={getGameIcon("clan_hq")}
                    alt=""
                    loading="lazy"
                    decoding="async"
                    className="w-7 h-7 object-contain"
                  />
                </span>
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-medium text-[#f5ebd4] truncate">{clan.name}</div>
                  <div className="text-[11px] text-[#a9a2b8] truncate">
                    Дом {clan.address ?? 1} · {clan.member_count} уч.
                  </div>
                </div>
                <span className="text-[10px] font-medium text-sky-300 shrink-0">Штаб</span>
                <ChevronRight className="w-4 h-4 text-white/30 shrink-0" />
              </button>
            ))}
          </div>
        </section>
      )}

      {/* Nearby Residents Inline Strip */}
      {nearbyPlayers.length > 0 && (
        <div className="flex items-center gap-2 overflow-x-auto no-scrollbar pb-0.5">
          <span className="text-[11px] text-[#a9a2b8] shrink-0 pl-1">Рядом:</span>
          {nearbyPlayers.slice(0, 10).map((np) => (
            <button
              key={np.telegram_id}
              type="button"
              onClick={() => onInspectPlayer(np.telegram_id)}
              className="soft-pill rounded-full pl-1 pr-2.5 py-1 flex items-center gap-1.5 shrink-0 hover:border-[#ffbe3b]/40 transition"
            >
              <PlayerAvatar
                race={np.race}
                displayEmoji={np.display_emoji}
                alt={np.nickname}
                sizeClass="h-5 w-5"
                roundedClass="rounded-full"
                borderClass="border border-white/15"
              />
              <span className="text-xs text-[#f5ebd4]">{np.nickname}</span>
            </button>
          ))}
        </div>
      )}

      {/* 4. Unified "Сегодня" Card with Segmented Control */}
      <section className="soft-card rounded-2xl p-3 space-y-3">
        <div className="grid grid-cols-3 gap-1 rounded-xl bg-black/35 p-1">
          {(
            [
              { id: "quests", label: "Дела", badge: questsDotCount },
              { id: "pass", label: "Пропуск", badge: readyPassTiers },
              { id: "chronicle", label: "Хроника", badge: 0 },
            ] as const
          ).map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setPulseTab(t.id)}
              className={`rounded-lg py-1.5 text-xs font-medium flex items-center justify-center gap-1.5 transition ${
                pulseTab === t.id
                  ? "bg-[#231f33] text-[#f5ebd4] shadow-sm"
                  : "text-[#a9a2b8] hover:text-[#f5ebd4]"
              }`}
            >
              <span>{t.label}</span>
              {t.badge > 0 && (
                <span className="rounded-full bg-[#ef4459] px-1.5 text-[9px] font-mono-num font-bold text-white leading-tight">
                  {t.badge}
                </span>
              )}
            </button>
          ))}
        </div>

        <div className="space-y-2">
          {pulseTab === "quests" ? (
            <>
              {hasStreakReady && streak && onClaimStreak && (
                <div className="rounded-xl bg-[#ffbe3b]/10 border border-[#ffbe3b]/30 px-3 py-2.5 flex items-center justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-[#ffcf56]">
                      День {streak.next_day} подряд
                    </div>
                    <div className="text-[11px] text-[#e6dfd1]/80 truncate">
                      {streak.rewards.find((r) => r.day === streak.next_day)?.label ?? "+$60"}
                    </div>
                  </div>
                  <button
                    type="button"
                    disabled={busyKey === "streak"}
                    onClick={() => void handleAction("streak", onClaimStreak)}
                    className="rounded-lg bg-[#ffbe3b] text-[#0b0a0f] px-3 py-1.5 text-[11px] font-bold shrink-0"
                  >
                    Забрать
                  </button>
                </div>
              )}

              {hasOnboardOpen && onboarding && onClaimOnboarding && (
                <div className="rounded-xl bg-white/[0.04] border border-white/[0.08] p-3 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-[#54e3a7]">
                      Первые шаги · {onboarding.done_count}/{onboarding.total}
                    </span>
                    {onboarding.all_done ? (
                      <button
                        type="button"
                        disabled={busyKey === "onboard"}
                        onClick={() => void handleAction("onboard", onClaimOnboarding)}
                        className="rounded-lg bg-[#36c98e] text-[#07120d] px-2.5 py-1 text-[11px] font-bold"
                      >
                        Забрать
                      </button>
                    ) : (
                      <span className="text-[10px] text-[#ffcf56]">{onboarding.reward_label}</span>
                    )}
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-1 text-[11px]">
                    {onboarding.steps.map((s) => (
                      <div
                        key={s.key}
                        className={s.done ? "text-[#54e3a7]" : "text-[#a9a2b8]"}
                      >
                        {s.done ? "✓ " : "· "}
                        {s.title}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {quests.length === 0 ? (
                <div className="text-xs text-[#a9a2b8] text-center py-3">
                  Загружаем задания…
                </div>
              ) : (
                quests.map((q) => {
                  const pct = Math.round((q.progress / Math.max(1, q.target)) * 100);
                  return (
                    <div
                      key={q.key}
                      className="rounded-xl bg-white/[0.03] border border-white/[0.06] p-3 flex items-center justify-between gap-3"
                    >
                      <div className="min-w-0 flex-1 space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-semibold text-[#f5ebd4] truncate">
                            {q.title}
                          </span>
                          <span className="text-[10px] font-mono-num text-[#ffcf56] shrink-0">
                            +${q.reward_money}
                          </span>
                        </div>
                        <div className="flex items-center gap-2">
                          <div className="flex-1 h-1.5 bg-white/10 rounded-full overflow-hidden">
                            <div
                              className={`h-full rounded-full ${
                                q.claimed || q.completed ? "bg-[#36c98e]" : "bg-[#ffbe3b]"
                              }`}
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                          <span className="text-[10px] font-mono-num text-[#a9a2b8]">
                            {q.progress}/{q.target}
                          </span>
                        </div>
                      </div>
                      {q.claimed ? (
                        <CheckCircle2 className="w-4 h-4 text-[#54e3a7] shrink-0" />
                      ) : (
                        <button
                          disabled={!q.completed || busyKey === `q_${q.key}`}
                          onClick={() => void handleAction(`q_${q.key}`, () => onClaimQuest(q.key))}
                          className="rounded-lg bg-[#36c98e] disabled:bg-white/10 disabled:text-[#a9a2b8] text-[#07120d] px-2.5 py-1.5 text-[11px] font-bold shrink-0"
                        >
                          Забрать
                        </button>
                      )}
                    </div>
                  );
                })
              )}
            </>
          ) : pulseTab === "pass" ? (
            !weeklyPass ? (
              <div className="text-xs text-[#a9a2b8] text-center py-3">
                Загружаем пропуск…
              </div>
            ) : (
              <div className="space-y-2.5">
                <div className="space-y-1.5 px-1">
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-[#f5ebd4] font-medium">Неделя {weeklyPass.week_key}</span>
                    <span className="font-mono-num text-[#ffcf56]">
                      {weeklyPass.xp} / {weeklyPass.max_xp} XP
                    </span>
                  </div>
                  <div className="h-1.5 bg-white/10 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-[#36c98e] rounded-full transition-all duration-300"
                      style={{
                        width: `${Math.min(100, Math.round((weeklyPass.xp / Math.max(1, weeklyPass.max_xp)) * 100))}%`,
                      }}
                    />
                  </div>
                </div>
                <div className="max-h-52 overflow-y-auto space-y-1.5 pr-1">
                  {weeklyPass.tiers.map((t) => (
                    <div
                      key={t.tier}
                      className="rounded-xl bg-white/[0.03] border border-white/[0.06] px-3 py-2 flex items-center justify-between gap-2"
                    >
                      <div className="min-w-0">
                        <div className="text-xs font-medium text-[#f5ebd4] truncate">
                          {t.tier}. {t.title}
                        </div>
                        <div className="text-[10px] text-[#a9a2b8] truncate">
                          {t.reward_label}
                        </div>
                      </div>
                      {t.claimed ? (
                        <CheckCircle2 className="w-4 h-4 text-[#54e3a7] shrink-0" />
                      ) : (
                        <button
                          type="button"
                          disabled={!t.unlocked || busyKey === `wp_${t.tier}` || !onClaimPassTier}
                          onClick={() =>
                            onClaimPassTier &&
                            void handleAction(`wp_${t.tier}`, () => onClaimPassTier(t.tier))
                          }
                          className="rounded-lg bg-[#ffbe3b] disabled:bg-white/10 disabled:text-[#a9a2b8] text-[#0b0a0f] px-2.5 py-1 text-[10px] font-bold shrink-0"
                        >
                          {t.unlocked ? "Забрать" : `${t.xp_req} XP`}
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )
          ) : chronicle.length === 0 ? (
            <div className="text-xs text-[#a9a2b8] text-center py-4">
              Хроника пока пуста
            </div>
          ) : (
            <div className="max-h-56 overflow-y-auto space-y-2 pr-1">
              {chronicle.map((item) => (
                <div
                  key={item.id}
                  className={`rounded-xl px-3 py-2 text-xs border ${
                    item.is_global
                      ? "bg-[#ffbe3b]/8 border-[#ffbe3b]/25 text-[#f5ebd4]"
                      : "bg-white/[0.03] border-white/[0.06] text-[#e6dfd1]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 text-[10px] text-[#a9a2b8] mb-0.5">
                    <span>{item.is_global ? "Город" : "Заметка"}</span>
                    <span className="font-mono-num">
                      {new Date(item.created_at).toLocaleTimeString("ru-RU", {
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </span>
                  </div>
                  <div>{item.text}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
