import { useState } from "react";
import { CheckCircle2, Lock, MapPin, Pizza, Radio } from "lucide-react";
import {
  GameIconKey,
  getGameIcon,
  getLocationSticker,
  getSceneArt,
  getShopSticker,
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
  onOpenEncounter?: () => void;
  onOpenMiniGames?: (tab: "dice" | "mine" | "kiosk") => void;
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

function getLocBadge(locKey: string): string {
  if (locKey === "arena") return "БОЙ";
  if (locKey === "bank") return "БАНК";
  if (locKey === "mineshaft" || locKey === "resource_factory") return "ДОБЫЧА";
  if (locKey === "fishing") return "УЛОВ";
  if (locKey === "farm") return "ФЕРМА";
  if (locKey.includes("market") || locKey === "oscar_shop") return "ТОРГ";
  if (locKey.startsWith("factory_") || locKey === "uni_jivopolis") return "СМЕНА";
  return "ВХОД";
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
  weeklyPass,
  onboarding,
  streak,
  plusBadgeCount = 0,
  onOpenLocation,
  onOpenShop,
  onOpenMailbox,
  onOpenTransit,
  onOpenHome,
  onOpenClan,
  onOpenRadio,
  onOpenStory,
  onOpenDuel,
  onOpenEncounter,
  onOpenMiniGames,
  onOpenPlus,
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
  const readyPassTiers = (weeklyPass?.tiers ?? []).filter((t) => t.unlocked && !t.claimed).length;

  const sceneUrl = getSceneArt(player.current_place);
  const weatherRisk = getWeatherRiskNote(worldState?.weather_today?.code);
  const mailboxReady =
    (activitiesStatus?.cooldowns?.box ?? 1) === 0 ||
    (activitiesStatus?.inventory_counts?.lootbox ?? 0) > 0;
  const oddJobCd = activitiesStatus?.cooldowns?.odd_job ?? 0;
  const exploreCd = activitiesStatus?.cooldowns?.explore ?? 0;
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

  const rawQuote = lifeFeed?.dispatch || lifeFeed?.greeting || "Фонари зажигаются в Живополисе";
  const quoteText = rawQuote.replace(/\.+$/, "");

  const handleAction = async (key: string, fn: () => Promise<void>) => {
    setBusyKey(key);
    try {
      await fn();
    } finally {
      setBusyKey(null);
    }
  };

  return (
    <div className="space-y-4">
      {/* Live PvP Street Duel Alert */}
      {activeDuel && onOpenDuel && (
        <button
          onClick={onOpenDuel}
          className="comic-btn-red w-full rounded-xl px-3.5 py-2.5 flex items-center justify-between gap-3 text-left"
        >
          <div className="flex items-center gap-3 min-w-0">
            <img
              src={getGameIcon("street_duel")}
              alt="Дуэль"
              className="w-10 h-10 object-contain comic-sticker shrink-0"
            />
            <div className="min-w-0">
              <div className="font-display text-xs text-[#ffbe3b] truncate uppercase">
                {activeDuel.status === "pending"
                  ? `ВЫЗОВ НА ДУЭЛЬ · ${activeDuel.place}`
                  : `БОЙ НА УЛИЦЕ · РАУНД ${activeDuel.round_num}`}
              </div>
              <div className="text-xs font-extrabold text-[#fff8f0] truncate">
                {activeDuel.challenger.nickname} vs {activeDuel.opponent.nickname}
                {activeDuel.stake > 0 ? ` · $${activeDuel.stake}` : ""}
              </div>
            </div>
          </div>
          <span className="comic-tag bg-[#ffbe3b] px-3 py-1 text-[11px] font-display text-[#07060b] shrink-0">
            <span>В БОЙ!</span>
          </span>
        </button>
      )}

      {/* Full-Bleed Comic City Panel */}
      <section className="comic-panel rounded-2xl overflow-hidden">
        <div className="relative h-60 w-full overflow-hidden border-b-[3px] border-[#07060b]">
          <img
            src={sceneUrl}
            alt={player.current_place}
            className="h-full w-full object-cover scale-[1.02]"
          />

          {/* Dynamic Weather Streaks */}
          {(weatherRisk.mode === "rain" ||
            weatherRisk.mode === "storm" ||
            weatherRisk.mode === "hurricane") && (
            <div className="pointer-events-none absolute inset-0 overflow-hidden opacity-45">
              {[12, 28, 46, 67, 83].map((left, i) => (
                <span
                  key={left}
                  style={{ left: `${left}%`, animationDelay: `${i * 0.18}s` }}
                  className="weather-streak absolute top-0 w-px h-8 bg-sky-200/80"
                />
              ))}
            </div>
          )}
          {weatherRisk.mode === "snow" && (
            <div className="pointer-events-none absolute inset-0 overflow-hidden opacity-65">
              {[15, 35, 55, 75, 90].map((left, i) => (
                <span
                  key={left}
                  style={{ left: `${left}%`, animationDelay: `${i * 0.25}s` }}
                  className="weather-streak absolute top-0 h-1.5 w-1.5 rounded-full bg-white"
                />
              ))}
            </div>
          )}

          <div
            className={`absolute inset-0 bg-gradient-to-t from-[#0e0c15] via-[#0e0c15]/35 ${
              weatherRisk.mode === "storm"
                ? "to-indigo-950/50"
                : weatherRisk.mode === "hurricane"
                ? "to-rose-950/45"
                : "to-black/20"
            }`}
          />

          {/* Top Comic Tags */}
          <div className="absolute top-3 left-3 right-3 flex items-center justify-between gap-2 flex-wrap">
            <div className="flex items-center gap-2">
              <span className="comic-tag bg-[#ffbe3b] px-2.5 py-0.5 text-[10px] font-display text-[#07060b]">
                <span className="gap-1">
                  <MapPin className="w-3 h-3" /> РАЙОН
                </span>
              </span>
              {home?.owned && home.at_home && (
                <button
                  onClick={onOpenHome}
                  className="comic-tag bg-[#36c98e] px-2.5 py-0.5 text-[10px] font-display text-[#07120d]"
                >
                  <span>ДОМ №{home.address}</span>
                </button>
              )}
            </div>

            {nearbyPlayers.length > 0 && (
              <button
                onClick={() => onInspectPlayer(nearbyPlayers[0].telegram_id)}
                className="comic-btn rounded-lg bg-[#f5ebd4] text-[#07060b] pl-1.5 pr-2.5 py-0.5 flex items-center gap-1.5 text-[11px] font-display"
              >
                <span className="flex -space-x-1.5">
                  {nearbyPlayers.slice(0, 3).map((np) => (
                    <PlayerAvatar
                      key={np.telegram_id}
                      race={np.race}
                      displayEmoji={np.display_emoji}
                      alt={np.nickname}
                      sizeClass="h-5 w-5"
                      roundedClass="rounded-md"
                      borderClass="border-2 border-[#07060b]"
                    />
                  ))}
                </span>
                <span>РЯДОМ: {nearbyPlayers.length}</span>
              </button>
            )}
          </div>

          {/* District Sign & Travel Sticker */}
          <div className="absolute bottom-3 left-3.5 right-3.5 flex items-end justify-between gap-2.5">
            <div className="min-w-0 space-y-1.5">
              <h1 className="font-display text-xl sm:text-2xl text-[#f5ebd4] leading-none [text-shadow:2.5px_3px_0_#07060b] truncate">
                {player.current_place}
              </h1>
              <div className="inline-block comic-paper rounded-lg px-2.5 py-1 text-[10px] font-bold leading-snug max-w-[235px] sm:max-w-[300px] line-clamp-2">
                «{quoteText}»
              </div>
            </div>

            <button
              onClick={onOpenTransit}
              className="comic-btn-mint shrink-0 rounded-xl px-2.5 py-1.5 flex items-center gap-1.5 font-display text-xs"
            >
              <img
                src={getGameIcon("map_compass")}
                alt="Путь"
                className="w-6 h-6 object-contain comic-sticker"
              />
              <span>ПУТЬ</span>
            </button>
          </div>
        </div>

        {/* Comic City Deck */}
        <div className="p-3.5 space-y-3">
          {player.delivery_place && player.delivery_deadline_at && (() => {
            const leftSec = Math.max(
              0,
              Math.floor((new Date(player.delivery_deadline_at).getTime() - Date.now()) / 1000)
            );
            return leftSec > 0 ? (
              <div className="comic-paper rounded-xl px-3 py-2 text-[11px] font-extrabold flex items-center justify-between gap-2">
                <span className="truncate flex items-center gap-1.5">
                  <Pizza className="w-4 h-4 text-[#ef4459] shrink-0" />
                  Заказ пиццы → <b className="text-[#b84c00]">{player.delivery_place}</b>
                </span>
                <span className="shrink-0 font-mono-num text-[#0c7248]">
                  {Math.floor(leftSec / 60)}:{String(leftSec % 60).padStart(2, "0")}
                </span>
              </div>
            ) : null;
          })()}

          {worldState?.active_event && (() => {
            const ev = worldState.active_event;
            const secs = Math.max(0, ev.seconds_left ?? 0);
            const hrs = Math.floor(secs / 3600);
            const mins = Math.floor((secs % 3600) / 60);
            const timeLabel = hrs > 0 ? `${hrs}ч ${mins}м` : `${mins}м`;
            const accentMap = {
              gold: "bg-[#221c2c] border-[#f0be67]/45",
              mint: "bg-[#172624] border-[#54d8a1]/45",
              sky: "bg-[#182436] border-[#6cbef7]/45",
              red: "bg-[#291926] border-[#ef5a6f]/45",
            };
            const tagMap = {
              gold: "bg-[#f0be67]/20 text-[#f5cf84] border-[#f0be67]/50",
              mint: "bg-[#36c98e]/20 text-[#7be4ba] border-[#36c98e]/50",
              sky: "bg-[#4cb5f5]/20 text-[#8cd0fa] border-[#4cb5f5]/50",
              red: "bg-[#ef4459]/20 text-[#ff91a1] border-[#ef4459]/50",
            };
            return (
              <div
                className={`rounded-2xl border px-3.5 py-2.5 flex items-center gap-3 shadow-[0_6px_18px_rgba(0,0,0,0.35)] ${
                  accentMap[ev.accent] ?? accentMap.gold
                }`}
              >
                <img
                  src={getGameIcon(ev.icon_key as GameIconKey)}
                  alt=""
                  className="w-9 h-9 object-contain shrink-0"
                />
                <div className="min-w-0 flex-1 space-y-0.5">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-display text-xs text-[#f6efe2] truncate">
                      {ev.title}
                    </span>
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[9px] font-bold shrink-0 ${
                        tagMap[ev.accent] ?? tagMap.gold
                      }`}
                    >
                      {ev.bonus_tag}
                    </span>
                  </div>
                  <div className="text-[11px] text-[#c7beae] leading-snug line-clamp-2">
                    {ev.short_desc}
                  </div>
                </div>
                <span className="shrink-0 font-mono-num text-[10px] font-bold text-[#f0be67] bg-[#0b0912]/70 rounded-lg px-2 py-1 border border-white/10">
                  {timeLabel}
                </span>
              </div>
            );
          })()}

          {/* Main Comic Story Tracker Card */}
          {story && onOpenStory && (
            <button
              type="button"
              onClick={onOpenStory}
              className={`w-full rounded-2xl px-3.5 py-2.5 flex items-center justify-between gap-2.5 text-left border-[2.5px] border-[#07060b] shadow-[3px_3px_0_#07060b] transition ${
                story.is_finished
                  ? "bg-gradient-to-r from-[#231d36] to-[#172824]"
                  : story.can_advance
                  ? "comic-paper"
                  : "bg-gradient-to-r from-[#2a1c36] to-[#191426]"
              }`}
            >
              <div className="flex items-center gap-2.5 min-w-0 flex-1">
                <img
                  src={getGameIcon(story.current_chapter ? "quest_board" : "arena_tower")}
                  alt=""
                  className="w-10 h-10 object-contain comic-sticker shrink-0 -rotate-3"
                />
                <div className="min-w-0 flex-1 space-y-0.5">
                  <div
                    className={`font-display text-xs uppercase truncate ${
                      story.can_advance && !story.is_finished ? "text-[#07060b]" : "text-[#ffbe3b]"
                    }`}
                  >
                    {story.is_finished
                      ? story.ending?.title ?? "Финал пройден"
                      : story.current_chapter?.title ?? "Дело 19:45"}
                  </div>
                  <div
                    className={`text-[10px] font-bold leading-snug truncate ${
                      story.can_advance && !story.is_finished ? "text-[#3b344b]" : "text-[#d6d0c4]"
                    }`}
                  >
                    {story.is_finished
                      ? "Открыть досье глав и решений"
                      : story.can_advance
                      ? story.current_chapter?.act_label ?? "Сюжетная глава"
                      : story.block_reason ?? "Открой дело о Нулевой ветке"}
                  </div>
                </div>
              </div>
              <span
                className={`comic-tag px-2.5 py-1 text-[10px] font-display shrink-0 ${
                  story.is_finished
                    ? "bg-[#36c98e] text-[#07120d]"
                    : story.can_advance
                    ? "bg-[#ef4459] text-[#fff8f0]"
                    : "bg-[#ffbe3b] text-[#07060b]"
                }`}
              >
                <span>
                  {story.is_finished
                    ? "ДОСЬЕ"
                    : story.can_advance
                    ? "ГОВОРИТЬ"
                    : `${story.tokens_found}/${story.tokens_total}`}
                </span>
              </span>
            </button>
          )}

          {weatherRisk.hint && (
            <div className="rounded-xl bg-[#4cb5f5]/15 border-2 border-[#07060b] shadow-[3px_3px_0_#07060b] px-3 py-2 text-[11px] font-bold text-[#d8f1ff] flex items-center justify-between gap-2">
              <span>
                {worldState?.weather_today?.emoji} {weatherRisk.hint}
              </span>
              <button
                onClick={onOpenRadio}
                className="comic-tag shrink-0 bg-[#ffbe3b] px-2 py-0.5 text-[10px] font-display text-[#07060b]"
              >
                <span className="gap-1">
                  <Radio className="w-3 h-3" /> 71.0
                </span>
              </button>
            </div>
          )}

          {player.is_dead && (
            <div className="comic-btn-red rounded-xl p-3 flex items-center justify-between gap-3">
              <div>
                <div className="font-display text-xs text-[#ffbe3b]">
                  ПЕРСОНАЖ БЕЗ СОЗНАНИЯ (0 HP)
                </div>
                <div className="text-[11px] font-medium text-[#fff8f0]/90 mt-0.5">
                  Друг может спасти таблеткой или скорая ({player.balance >= 25 ? "$25" : "бесплатно"}).
                </div>
              </div>
              <button
                disabled={busyKey === "respawn"}
                onClick={() => void handleAction("respawn", onRespawn)}
                className="comic-btn-gold shrink-0 rounded-xl px-3 py-2 text-xs font-display"
              >
                ОЧНУТЬСЯ
              </button>
            </div>
          )}

          {/* Asymmetric Sticker Actions (No tiny grey SaaS boxes!) */}
          {!player.is_dead && (
            <div className="grid grid-cols-2 gap-2.5">
              <button
                disabled={
                  busyKey === "explore" ||
                  exploreCd > 0 ||
                  player.is_imprisoned ||
                  Boolean(player.travel_destination)
                }
                onClick={() => void handleAction("explore", onExploreStreet)}
                className="comic-btn rounded-xl bg-gradient-to-br from-[#2a2335] to-[#1a1626] disabled:opacity-45 p-3 flex items-center gap-2.5 text-left"
              >
                <img
                  src={getGameIcon("walk_sneaker")}
                  alt="Пройтись"
                  className="w-11 h-11 object-contain comic-sticker shrink-0 -rotate-6"
                />
                <div className="min-w-0">
                  <div className="font-display text-xs text-[#ffbe3b] truncate">
                    ПРОЙТИСЬ
                  </div>
                  <div className="text-[10px] font-bold text-[#f5ebd4]/80 truncate">
                    {exploreCd > 0 ? `Отдых ${exploreCd}с` : "Улица и лут"}
                  </div>
                </div>
              </button>

              <button
                onClick={onOpenHome}
                className="comic-btn rounded-xl bg-gradient-to-br from-[#162d26] to-[#111c19] p-3 flex items-center gap-2.5 text-left"
              >
                <img
                  src={getGameIcon("home_key")}
                  alt="Жильё"
                  className="w-11 h-11 object-contain comic-sticker shrink-0 rotate-6"
                />
                <div className="min-w-0">
                  <div className="font-display text-xs text-[#54e3a7] truncate">
                    {home?.owned ? "МОЙ ДОМ" : "ЖИЛЬЁ"}
                  </div>
                  <div className="text-[10px] font-bold text-[#f5ebd4]/80 truncate">
                    {home?.owned ? `Д.${home.address}` : "Свой угол"}
                  </div>
                </div>
              </button>
            </div>
          )}

          {!player.is_dead && (onOpenEncounter || onOpenMiniGames) && (
            <div className="grid grid-cols-3 gap-2">
              {onOpenEncounter && (
                <button
                  type="button"
                  disabled={player.is_imprisoned || Boolean(player.travel_destination)}
                  onClick={onOpenEncounter}
                  className="comic-btn rounded-xl bg-gradient-to-br from-[#34213d] to-[#1e172c] disabled:opacity-45 px-2 py-2.5 text-center"
                >
                  <div className="text-base leading-none">🎭</div>
                  <div className="font-display text-[10px] text-[#ffbe3b] mt-1">ВСТРЕЧА</div>
                </button>
              )}
              {onOpenMiniGames && (
                <>
                  <button
                    type="button"
                    disabled={player.is_imprisoned}
                    onClick={() => onOpenMiniGames("dice")}
                    className="comic-btn rounded-xl bg-gradient-to-br from-[#352617] to-[#1e1918] disabled:opacity-45 px-2 py-2.5 text-center"
                  >
                    <div className="text-base leading-none">🎲</div>
                    <div className="font-display text-[10px] text-[#f5cf84] mt-1">КОСТИ/ШАХТА</div>
                  </button>
                  <button
                    type="button"
                    disabled={player.is_imprisoned}
                    onClick={() => onOpenMiniGames("kiosk")}
                    className="comic-btn rounded-xl bg-gradient-to-br from-[#172f29] to-[#121e1b] disabled:opacity-45 px-2 py-2.5 text-center"
                  >
                    <div className="text-base leading-none">🏪</div>
                    <div className="font-display text-[10px] text-[#54e3a7] mt-1">МОЙ ЛАРЁК</div>
                  </button>
                </>
              )}
            </div>
          )}

          {!player.is_dead && onOpenPlus && (
            <button
              type="button"
              onClick={() => onOpenPlus("chat")}
              className="comic-btn w-full rounded-xl bg-gradient-to-r from-[#231a3a] via-[#1c2838] to-[#163029] px-3 py-2 flex items-center justify-between gap-2 text-left"
            >
              <div className="min-w-0">
                <div className="font-display text-xs text-[#ffbe3b] uppercase">
                  Живополис+ · Чат и клуб 19:45
                </div>
                <div className="text-[10px] font-bold text-[#a9a2b8] truncate">
                  ЖивЧат · Друзья · Питомец · Гараж · Заказы · 19:45
                </div>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                {plusBadgeCount > 0 && (
                  <span className="min-w-[20px] h-5 rounded-md bg-[#ef4459] border-2 border-[#07060b] px-1 flex items-center justify-center text-[10px] font-mono-num font-black text-[#fff8f0]">
                    {plusBadgeCount > 99 ? "99+" : plusBadgeCount}
                  </span>
                )}
                <span className="comic-tag bg-[#36c98e] px-2 py-0.5 text-[9px] font-display text-[#07120d]">
                  <span>ОТКРЫТЬ</span>
                </span>
              </div>
            </button>
          )}

          {!player.is_dead && streak && !streak.claimed_today && onClaimStreak && (() => {
            const reward = streak.rewards.find((r) => r.day === streak.next_day);
            return (
              <div className="rounded-xl bg-gradient-to-r from-[#2e2311] to-[#1c1626] border-2 border-[#ffcf56]/70 px-3 py-2 flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="font-display text-[11px] text-[#ffcf56] uppercase truncate">
                    📅 День {streak.next_day} подряд
                  </div>
                  <div className="text-[10px] font-bold text-[#f5ebd4]/85 truncate">
                    {reward?.label ?? "+$60"}
                    {player.pass_1945_active ? " · ✦ +10% 19:45" : ""}
                  </div>
                </div>
                <button
                  type="button"
                  disabled={busyKey === "streak"}
                  onClick={() => void handleAction("streak", onClaimStreak)}
                  className="comic-btn-gold shrink-0 rounded-lg px-2.5 py-1 text-[10px] font-display disabled:opacity-40"
                >
                  ЗАБРАТЬ
                </button>
              </div>
            );
          })()}

          {!player.is_dead && onboarding && !onboarding.claimed && onClaimOnboarding && (
            <div className="rounded-xl comic-inset border-2 border-[#36c98e]/45 p-3 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="font-display text-[11px] text-[#54e3a7] uppercase">
                  Первые шаги ({onboarding.done_count}/{onboarding.total})
                </span>
                {onboarding.all_done ? (
                  <button
                    type="button"
                    disabled={busyKey === "onboard"}
                    onClick={() => void handleAction("onboard", onClaimOnboarding)}
                    className="comic-btn-mint rounded-lg px-2.5 py-1 text-[10px] font-display"
                  >
                    ЗАБРАТЬ
                  </button>
                ) : (
                  <span className="text-[10px] font-bold text-[#ffbe3b]">
                    {onboarding.reward_label}
                  </span>
                )}
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-1 text-[10px]">
                {onboarding.steps.map((s) => (
                  <div
                    key={s.key}
                    className={`flex items-center gap-1.5 ${
                      s.done ? "text-[#54e3a7] font-bold" : "text-[#a9a2b8]"
                    }`}
                  >
                    <span>{s.done ? "✓" : "○"}</span>
                    <span className="truncate">{s.title}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {!player.is_dead && player.balance < 25 && (
            <button
              disabled={busyKey === "odd" || oddJobCd > 0 || player.is_imprisoned}
              onClick={() => void handleAction("odd", onDoOddJob)}
              className="comic-btn-mint w-full rounded-xl disabled:opacity-45 px-3.5 py-2.5 flex items-center justify-between text-left"
            >
              <div className="min-w-0">
                <div className="font-display text-xs uppercase">ПОДРАБОТКА НА МЕСТЕ</div>
                <div className="text-[11px] font-bold opacity-85">
                  {oddJobCd > 0
                    ? `Следующая смена через ${oddJobCd} сек.`
                    : "Помочь по району на проезд"}
                </div>
              </div>
              <span className="comic-tag bg-[#07060b] px-2.5 py-1 text-xs font-mono-num font-black text-[#ffbe3b] shrink-0">
                <span>+{player.race === "🐱" ? "$29" : "$25"}</span>
              </span>
            </button>
          )}

          {/* Cream Poster Mailbox Coupon */}
          {mailboxReady && !player.is_dead && !player.is_imprisoned && (
            <button
              onClick={onOpenMailbox}
              className="comic-btn comic-paper w-full rounded-xl px-3.5 py-2.5 flex items-center justify-between gap-2.5 text-left"
            >
              <div className="flex items-center gap-3 min-w-0">
                <img
                  src={getGameIcon("mailbox_gift")}
                  alt="Почта"
                  className="w-11 h-11 object-contain comic-sticker shrink-0 -rotate-3"
                />
                <div className="min-w-0">
                  <div className="font-display text-xs text-[#07060b] uppercase truncate">
                    ПОЧТОВЫЙ ЯЩИК
                  </div>
                  <div className="text-[11px] font-bold text-[#3f3850] truncate">
                    {(activitiesStatus?.cooldowns?.box ?? 1) === 0
                      ? "Дневной подарок"
                      : `Лутбоксов: ${activitiesStatus?.inventory_counts?.lootbox ?? 0} шт.`}
                  </div>
                </div>
              </div>
              <span className="comic-tag bg-[#ef4459] px-3 py-1 text-[11px] font-display text-[#fff8f0] shrink-0">
                <span>ОТКРЫТЬ</span>
              </span>
            </button>
          )}

          {/* Street Signboard Grid for Places, Shops & Clans */}
          {(specialBuildings.length > 0 || localOnlyShops.length > 0 || localClans.length > 0) && (
            <div className="space-y-2 pt-0.5">
              <div className="flex items-center justify-between">
                <span className="comic-tag bg-[#231f33] px-2.5 py-0.5 text-[10px] font-display text-[#f5ebd4]">
                  <span>АФИША УЛИЦЫ</span>
                </span>
                <span className="text-[10px] font-bold text-[#a9a2b8]">
                  Нажми, чтобы зайти
                </span>
              </div>

              <div className="grid grid-cols-2 gap-2.5">
                {specialBuildings.map((loc) => (
                  <button
                    key={loc.key}
                    onClick={() => onOpenLocation(loc)}
                    className="comic-btn rounded-xl bg-[#221e31] p-3 flex flex-col justify-between gap-2 text-left"
                  >
                    <div className="flex items-start justify-between gap-1.5">
                      <img
                        src={getLocationSticker(loc.key)}
                        alt={loc.name}
                        className="w-10 h-10 object-contain comic-sticker shrink-0"
                      />
                      <span className="comic-tag bg-[#ffbe3b] px-2 py-0.5 text-[9px] font-display text-[#07060b]">
                        <span>{getLocBadge(loc.key)}</span>
                      </span>
                    </div>
                    <div className="min-w-0">
                      <div className="font-display text-xs text-[#f5ebd4] leading-tight line-clamp-1">
                        {loc.name.replace(/^[^\p{L}\p{N}]+/u, "")}
                      </div>
                      <div className="text-[10px] text-[#a9a2b8] line-clamp-2 mt-0.5 leading-snug">
                        {loc.description}
                      </div>
                    </div>
                  </button>
                ))}

                {localOnlyShops.map((shop) => (
                  <button
                    key={shop.key}
                    disabled={!shop.accessible}
                    onClick={() => onOpenShop(shop.key)}
                    className={`comic-btn rounded-xl p-3 flex flex-col justify-between gap-2 text-left ${
                      shop.accessible
                        ? "bg-[#1a2824]"
                        : "bg-[#1a1822] opacity-60 cursor-not-allowed"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-1.5">
                      <img
                        src={getShopSticker(shop.key)}
                        alt={shop.name}
                        className="w-10 h-10 object-contain comic-sticker shrink-0"
                      />
                      <span
                        className={`comic-tag px-2 py-0.5 text-[9px] font-display ${
                          shop.accessible
                            ? "bg-[#36c98e] text-[#07120d]"
                            : "bg-[#2f2b3d] text-[#a9a2b8]"
                        }`}
                      >
                        <span className="gap-0.5">
                          {!shop.accessible && <Lock className="w-2.5 h-2.5" />}
                          {shop.accessible ? "ЛАВКА" : "ЗАКРЫТО"}
                        </span>
                      </span>
                    </div>
                    <div className="min-w-0">
                      <div className="font-display text-xs text-[#f5ebd4] leading-tight line-clamp-1">
                        {shop.name}
                      </div>
                      <div className="text-[10px] text-[#a9a2b8] line-clamp-2 mt-0.5 leading-snug">
                        {shop.accessible ? shop.description : shop.locked_reason}
                      </div>
                    </div>
                  </button>
                ))}

                {localClans.map((clan) => (
                  <button
                    key={clan.clan_id}
                    onClick={() => onOpenClan(clan.clan_id)}
                    className="comic-btn rounded-xl bg-[#251f33] p-3 flex flex-col justify-between gap-2 text-left"
                  >
                    <div className="flex items-start justify-between gap-1.5">
                      <img
                        src={getGameIcon("clan_hq")}
                        alt={clan.name}
                        className="w-10 h-10 object-contain comic-sticker shrink-0"
                      />
                      <span className="comic-tag bg-[#4cb5f5] px-2 py-0.5 text-[9px] font-display text-[#07060b]">
                        <span>ШТАБ</span>
                      </span>
                    </div>
                    <div className="min-w-0">
                      <div className="font-display text-xs text-[#f5ebd4] leading-tight truncate">
                        {clan.name}
                      </div>
                      <div className="text-[10px] text-[#a9a2b8] truncate mt-0.5">
                        Д.{clan.address ?? 1} · Бойцов: {clan.member_count} · ${clan.balance}
                      </div>
                    </div>
                  </button>
                ))}
              </div>
            </div>
          )}

          {specialBuildings.length === 0 && localOnlyShops.length === 0 && (
            <button
              onClick={onOpenTransit}
              className="comic-btn comic-inset w-full rounded-xl p-3 flex items-center justify-between gap-3 text-left"
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <img
                  src={getGameIcon("map_compass")}
                  alt="Карта"
                  className="w-8 h-8 object-contain comic-sticker shrink-0"
                />
                <div className="min-w-0">
                  <div className="font-display text-xs text-[#f5ebd4]">
                    Жилой квартал · {player.current_place}
                  </div>
                  <div className="text-[11px] text-[#a9a2b8]">
                    Открой карту маршрутов, чтобы перебраться в центр
                  </div>
                </div>
              </div>
              <span className="comic-tag bg-[#ffbe3b] px-2.5 py-0.5 text-[10px] font-display text-[#07060b] shrink-0">
                <span>КАРТА</span>
              </span>
            </button>
          )}
        </div>
      </section>

      {/* Nearby Residents Comic Lineup */}
      {nearbyPlayers.length > 0 && (
        <div className="comic-panel rounded-2xl px-3.5 py-3 space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <img
                src={getGameIcon("street_duel")}
                alt="Встречи"
                className="w-6 h-6 object-contain comic-sticker"
              />
              <span className="font-display text-xs text-[#f5ebd4] uppercase">
                Жители рядом
              </span>
            </div>
            <span className="text-[10px] font-bold text-[#ffbe3b]">
              Нажми для дуэли / помощи
            </span>
          </div>
          <div className="flex items-center gap-2 overflow-x-auto no-scrollbar pb-0.5">
            {nearbyPlayers.slice(0, 12).map((np) => (
              <button
                key={np.telegram_id}
                onClick={() => onInspectPlayer(np.telegram_id)}
                className="comic-btn rounded-xl bg-[#f5ebd4] text-[#07060b] pl-1 pr-2.5 py-1 flex items-center gap-1.5 shrink-0"
              >
                <PlayerAvatar
                  race={np.race}
                  displayEmoji={np.display_emoji}
                  alt={np.nickname}
                  sizeClass="h-6 w-6"
                  roundedClass="rounded-lg"
                  borderClass="border-2 border-[#07060b]"
                />
                <span className="text-xs font-extrabold">{np.nickname}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Daily Objectives + Newsprint Life Chronicle */}
      <section className="comic-panel rounded-2xl overflow-hidden">
        <div className="grid grid-cols-3 border-b-[2.5px] border-[#07060b] bg-[#120f1c] p-1.5 gap-1">
          <button
            onClick={() => setPulseTab("quests")}
            className={`rounded-lg py-2 font-display text-[11px] flex items-center justify-center gap-1 transition ${
              pulseTab === "quests"
                ? "comic-btn-gold"
                : "text-[#a9a2b8] hover:text-[#f5ebd4]"
            }`}
          >
            <img
              src={getGameIcon("quest_board")}
              alt=""
              className="w-3.5 h-3.5 object-contain shrink-0"
            />
            <span>ДЕЛА</span>
            {readyQuests > 0 && (
              <span className="rounded bg-[#ef4459] border border-[#07060b] px-1 text-[9px] font-mono-num font-black text-[#fff8f0]">
                {readyQuests}
              </span>
            )}
          </button>
          <button
            onClick={() => setPulseTab("pass")}
            className={`rounded-lg py-2 font-display text-[11px] flex items-center justify-center gap-1 transition ${
              pulseTab === "pass"
                ? "comic-btn-mint"
                : "text-[#a9a2b8] hover:text-[#f5ebd4]"
            }`}
          >
            <span>ПРОПУСК</span>
            {readyPassTiers > 0 && (
              <span className="rounded bg-[#ef4459] border border-[#07060b] px-1 text-[9px] font-mono-num font-black text-[#fff8f0]">
                {readyPassTiers}
              </span>
            )}
          </button>
          <button
            onClick={() => setPulseTab("chronicle")}
            className={`rounded-lg py-2 font-display text-[11px] transition ${
              pulseTab === "chronicle"
                ? "comic-btn-gold"
                : "text-[#a9a2b8] hover:text-[#f5ebd4]"
            }`}
          >
            ХРОНИКА
          </button>
        </div>

        <div className="p-3.5 space-y-2.5">
          {pulseTab === "quests" ? (
            quests.length === 0 ? (
              <div className="text-xs text-[#a9a2b8] text-center py-3">
                Загружаем сводку дел…
              </div>
            ) : (
              quests.map((q) => {
                const pct = Math.round((q.progress / Math.max(1, q.target)) * 100);
                return (
                  <div
                    key={q.key}
                    className="comic-inset rounded-xl p-3 flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-display text-xs text-[#f5ebd4] truncate">
                          {q.title}
                        </span>
                        <span className="text-[10px] font-mono-num font-bold text-[#ffbe3b] shrink-0">
                          +${q.reward_money} · +{q.reward_xp} XP{q.reward_item ? " + Ящик" : ""}
                        </span>
                      </div>
                      <p className="text-[11px] text-[#a9a2b8] leading-snug">
                        {q.description}
                      </p>
                      <div className="flex items-center gap-2">
                        <div className="flex-1 h-2 bg-[#07060b] border border-[#07060b] rounded-xs overflow-hidden">
                          <div
                            className={`h-full ${
                              q.claimed || q.completed ? "bg-[#36c98e]" : "bg-[#ffbe3b]"
                            }`}
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                        <span className="text-[10px] font-mono-num font-bold text-[#f5ebd4]">
                          {q.progress}/{q.target}
                        </span>
                      </div>
                    </div>
                    {q.claimed ? (
                      <span className="shrink-0 inline-flex items-center gap-1 rounded-lg bg-[#36c98e]/20 border border-[#36c98e]/50 px-2.5 py-1.5 text-[10px] font-display text-[#54e3a7]">
                        <CheckCircle2 className="w-3 h-3" />
                        ГОТОВО
                      </span>
                    ) : (
                      <button
                        disabled={!q.completed || busyKey === `q_${q.key}`}
                        onClick={() => void handleAction(`q_${q.key}`, () => onClaimQuest(q.key))}
                        className="comic-btn-mint shrink-0 rounded-xl disabled:opacity-30 px-3 py-1.5 text-[11px] font-display"
                      >
                        ЗАБРАТЬ
                      </button>
                    )}
                  </div>
                );
              })
            )
          ) : pulseTab === "pass" ? (
            !weeklyPass ? (
              <div className="text-xs text-[#a9a2b8] text-center py-3">
                Загружаем недельный пропуск…
              </div>
            ) : (
              <div className="space-y-2.5">
                <div className="rounded-xl comic-inset p-3 space-y-1.5">
                  <div className="flex items-center justify-between gap-2 text-[11px]">
                    <span className="font-display text-[#54e3a7] uppercase">
                      Неделя {weeklyPass.week_key}
                    </span>
                    <span className="font-mono-num font-bold text-[#ffbe3b]">
                      {weeklyPass.xp} / {weeklyPass.max_xp} XP
                    </span>
                  </div>
                  <div className="h-2.5 bg-[#07060b] border border-[#07060b] rounded-xs overflow-hidden">
                    <div
                      className="h-full bg-gradient-to-r from-[#36c98e] to-[#ffbe3b] transition-all duration-300"
                      style={{
                        width: `${Math.min(100, Math.round((weeklyPass.xp / Math.max(1, weeklyPass.max_xp)) * 100))}%`,
                      }}
                    />
                  </div>
                  <div className="text-[10px] text-[#a9a2b8]">
                    Копится автоматически: прогулки (+15), смены/рыбалка (+22), бои (+30), покупки и клан (+20).
                  </div>
                </div>
                <div className="max-h-52 overflow-y-auto space-y-1.5 pr-1">
                  {weeklyPass.tiers.map((t) => (
                    <div
                      key={t.tier}
                      className={`rounded-xl px-3 py-2 flex items-center justify-between gap-2 border-[2px] border-[#07060b] ${
                        t.claimed
                          ? "bg-[#152d25]"
                          : t.unlocked
                          ? "comic-paper"
                          : "comic-inset opacity-85"
                      }`}
                    >
                      <div className="min-w-0">
                        <div
                          className={`font-display text-[11px] truncate ${
                            t.unlocked && !t.claimed ? "text-[#07060b]" : "text-[#f5ebd4]"
                          }`}
                        >
                          {t.tier}. {t.title} · {t.xp_req} XP
                        </div>
                        <div
                          className={`text-[10px] font-bold truncate ${
                            t.unlocked && !t.claimed ? "text-[#3b344b]" : "text-[#a9a2b8]"
                          }`}
                        >
                          {t.reward_label}
                        </div>
                      </div>
                      {t.claimed ? (
                        <span className="shrink-0 text-[10px] font-display text-[#54e3a7]">✓</span>
                      ) : (
                        <button
                          type="button"
                          disabled={!t.unlocked || busyKey === `wp_${t.tier}` || !onClaimPassTier}
                          onClick={() =>
                            onClaimPassTier &&
                            void handleAction(`wp_${t.tier}`, () => onClaimPassTier(t.tier))
                          }
                          className="comic-btn-gold shrink-0 rounded-lg px-2.5 py-1 text-[10px] font-display disabled:opacity-30"
                        >
                          {t.unlocked ? "ЗАБРАТЬ" : `${t.xp_req}`}
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )
          ) : chronicle.length === 0 ? (
            <div className="text-xs text-[#a9a2b8] text-center py-4">
              Хроника пуста — пройдитесь по кварталу!
            </div>
          ) : (
            <div className="max-h-56 overflow-y-auto space-y-2 pr-1">
              {chronicle.map((item) => (
                <div
                  key={item.id}
                  className={`rounded-xl px-3 py-2 text-xs ${
                    item.is_global
                      ? "comic-paper"
                      : "comic-inset text-[#f5ebd4]"
                  }`}
                >
                  <div
                    className={`flex items-center justify-between gap-2 text-[10px] font-display mb-0.5 ${
                      item.is_global ? "text-[#ef4459]" : "text-[#a9a2b8]"
                    }`}
                  >
                    <span>{item.is_global ? "ГАЗЕТА ЖИВОПОЛИСА" : "ЛИЧНАЯ ЗАМЕТКА"}</span>
                    <span className="font-mono-num">
                      {new Date(item.created_at).toLocaleTimeString("ru-RU", {
                        hour: "2-digit",
                        minute: "2-digit",
                      })}
                    </span>
                  </div>
                  <div className="font-semibold">{item.text}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
