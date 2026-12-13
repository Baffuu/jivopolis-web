import { useState } from "react";
import {
  ArrowUpRight,
  Briefcase,
  Building2,
  CheckCircle2,
  Compass,
  Footprints,
  HeartPulse,
  Home,
  Lock,
  Mail,
  MapPin,
  Radio,
  Sparkles,
  Target,
  Users,
} from "lucide-react";
import { getSceneArt, getWeatherRiskNote } from "../lib/art";
import {
  ActivitiesStatus,
  ClanSummary,
  LifeFeedResponse,
  LocationDef,
  NearbyPlayer,
  Player,
  ShopInfo,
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
  onOpenLocation: (loc: LocationDef) => void;
  onOpenShop: (shopKey: string) => void;
  onOpenMailbox: () => void;
  onOpenTransit: () => void;
  onOpenHome: () => void;
  onOpenClan: (clanId?: number) => void;
  onOpenRadio: () => void;
  onInspectPlayer: (targetId: number) => void;
  onExploreStreet: () => Promise<void>;
  onClaimQuest: (questKey: string) => Promise<void>;
  onRespawn: () => Promise<void>;
  onDoOddJob: () => Promise<void>;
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
  onOpenLocation,
  onOpenShop,
  onOpenMailbox,
  onOpenTransit,
  onOpenHome,
  onOpenClan,
  onOpenRadio,
  onInspectPlayer,
  onExploreStreet,
  onClaimQuest,
  onRespawn,
  onDoOddJob,
}: Props) {
  const [pulseTab, setPulseTab] = useState<"quests" | "chronicle">("quests");
  const [busyKey, setBusyKey] = useState<string | null>(null);

  const sceneUrl = getSceneArt(player.current_place);
  const weatherRisk = getWeatherRiskNote(worldState?.weather_today?.code);
  const mailboxReady =
    (activitiesStatus?.cooldowns?.box ?? 1) === 0 ||
    (activitiesStatus?.inventory_counts?.lootbox ?? 0) > 0;
  const oddJobCd = activitiesStatus?.cooldowns?.odd_job ?? 0;
  const exploreCd = activitiesStatus?.cooldowns?.explore ?? 0;
  const home = lifeFeed?.home;

  const localOnlyShops = localShops.filter((s) => s.places.length > 0);
  // Keep Maximdom (elevator landmark) & Oscar visible while avoiding duplicate cards for pure shop buildings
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
      {/* Main Illustrated City Stage */}
      <section className="lantern-panel rounded-3xl overflow-hidden">
        <div className="relative h-60 w-full overflow-hidden">
          <img
            src={sceneUrl}
            alt={player.current_place}
            className="h-full w-full object-cover transition-all duration-500"
          />

          {/* Subtle dynamic weather overlay */}
          {(weatherRisk.mode === "rain" ||
            weatherRisk.mode === "storm" ||
            weatherRisk.mode === "hurricane") && (
            <div className="pointer-events-none absolute inset-0 overflow-hidden opacity-45">
              {[12, 28, 46, 67, 83].map((left, i) => (
                <span
                  key={left}
                  style={{ left: `${left}%`, animationDelay: `${i * 0.18}s` }}
                  className="weather-streak absolute top-0 w-px h-8 bg-sky-200/70"
                />
              ))}
            </div>
          )}
          {weatherRisk.mode === "snow" && (
            <div className="pointer-events-none absolute inset-0 overflow-hidden opacity-60">
              {[15, 35, 55, 75, 90].map((left, i) => (
                <span
                  key={left}
                  style={{ left: `${left}%`, animationDelay: `${i * 0.25}s` }}
                  className="weather-streak absolute top-0 h-1.5 w-1.5 rounded-full bg-white/80"
                />
              ))}
            </div>
          )}

          <div
            className={`absolute inset-0 bg-gradient-to-t from-[#171a24] via-[#171a24]/35 ${
              weatherRisk.mode === "storm"
                ? "to-indigo-950/45"
                : weatherRisk.mode === "hurricane"
                ? "to-rose-950/40"
                : "to-black/25"
            }`}
          />

          <div className="absolute top-3 left-3.5 right-3.5 flex items-center justify-between gap-2 flex-wrap">
            <div className="flex items-center gap-1.5">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-black/55 backdrop-blur-md border border-white/10 px-3 py-1 text-[11px] font-semibold text-[#f4efe6]">
                <MapPin className="w-3 h-3 text-[#efb15c]" />
                На месте
              </span>
              {home?.owned && home.at_home && (
                <button
                  onClick={onOpenHome}
                  className="tactile-btn inline-flex items-center gap-1 rounded-full bg-[#7ecba1]/25 backdrop-blur-md border border-[#7ecba1]/45 px-2.5 py-1 text-[11px] font-bold text-[#7ecba1]"
                >
                  <Home className="w-3 h-3" />
                  <span>Д.{home.address}</span>
                </button>
              )}
            </div>

            {nearbyPlayers.length > 0 && (
              <button
                onClick={() => onInspectPlayer(nearbyPlayers[0].telegram_id)}
                className="tactile-btn inline-flex items-center gap-1.5 rounded-full bg-black/55 backdrop-blur-md border border-white/10 px-3 py-1 text-[11px] font-semibold text-[#7ecba1]"
              >
                <Users className="w-3 h-3" />
                Рядом: {nearbyPlayers.length}
              </button>
            )}
          </div>

          <div className="absolute bottom-3.5 left-5 right-5">
            <h1 className="font-display text-2xl sm:text-3xl font-bold text-[#f4efe6] leading-tight drop-shadow">
              {player.current_place}
            </h1>
            <p className="text-xs text-[#d6d0c4] mt-1 line-clamp-2 italic">
              {lifeFeed?.dispatch ? `«${lifeFeed.dispatch}»` : `«${lifeFeed?.greeting ?? "Фонари зажигаются в Живополисе."}»`}
            </p>
          </div>
        </div>

        {/* Living Neighborhood Actions */}
        <div className="p-4 space-y-2.5">
          {player.delivery_place && player.delivery_deadline_at && (() => {
            const leftSec = Math.max(
              0,
              Math.floor((new Date(player.delivery_deadline_at).getTime() - Date.now()) / 1000)
            );
            return leftSec > 0 ? (
              <div className="rounded-xl bg-[#efb15c]/12 border border-[#efb15c]/30 px-3 py-2 text-[11px] text-[#f4efe6] flex items-center justify-between gap-2">
                <span className="truncate">
                  🍕 Заказ пиццы → <b className="text-[#efb15c]">{player.delivery_place}</b>
                </span>
                <span className="shrink-0 font-mono-num font-bold text-[#7ecba1]">
                  {Math.floor(leftSec / 60)}:{String(leftSec % 60).padStart(2, "0")}
                </span>
              </div>
            ) : null;
          })()}

          {weatherRisk.hint && (
            <div className="rounded-xl bg-sky-500/10 border border-sky-400/20 px-3 py-2 text-[11px] text-sky-200 flex items-center justify-between gap-2">
              <span>
                {worldState?.weather_today?.emoji} {weatherRisk.hint}
              </span>
              <button
                onClick={onOpenRadio}
                className="shrink-0 font-bold text-[#efb15c] inline-flex items-center gap-1"
              >
                <Radio className="w-3 h-3" />
                71.0
              </button>
            </div>
          )}

          {player.is_dead && (
            <div className="rounded-2xl bg-rose-500/15 border border-rose-400/35 p-3.5 flex items-center justify-between gap-3">
              <div>
                <div className="text-xs font-extrabold text-rose-200 flex items-center gap-1.5">
                  <HeartPulse className="w-4 h-4" />
                  Вы потеряли сознание (0 HP)
                </div>
                <div className="text-[11px] text-rose-200/80 mt-0.5">
                  Другой игрок может воскресить вас 💊 таблеткой или вызовите скорую ({player.balance >= 25 ? "$25" : "бесплатно"}).
                </div>
              </div>
              <button
                disabled={busyKey === "respawn"}
                onClick={() => void handleAction("respawn", onRespawn)}
                className="tactile-btn shrink-0 rounded-xl bg-rose-400 text-[#0e1017] font-extrabold px-3 py-2 text-xs"
              >
                Очнуться
              </button>
            </div>
          )}

          {/* Always-alive Street Encounter + Home Card */}
          {!player.is_dead && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <button
                disabled={busyKey === "explore" || exploreCd > 0 || player.is_imprisoned || Boolean(player.travel_destination)}
                onClick={() => void handleAction("explore", onExploreStreet)}
                className="tactile-btn rounded-2xl bg-[#efb15c]/12 hover:bg-[#efb15c]/18 disabled:opacity-45 border border-[#efb15c]/30 px-3.5 py-2.5 flex items-center justify-between gap-2 text-left"
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <Footprints className="w-4 h-4 text-[#efb15c] shrink-0" />
                  <div className="min-w-0">
                    <div className="text-xs font-extrabold text-[#f4efe6] truncate">
                      Пройтись по улице
                    </div>
                    <div className="text-[10px] text-[#d6d0c4]/80 truncate">
                      {exploreCd > 0 ? `Отдых ${exploreCd}с` : "События, находки, движ"}
                    </div>
                  </div>
                </div>
                <Sparkles className="w-3.5 h-3.5 text-[#efb15c] shrink-0" />
              </button>

              <button
                onClick={onOpenHome}
                className="tactile-btn rounded-2xl bg-[#7ecba1]/10 hover:bg-[#7ecba1]/18 border border-[#7ecba1]/25 px-3.5 py-2.5 flex items-center justify-between gap-2 text-left"
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <Home className="w-4 h-4 text-[#7ecba1] shrink-0" />
                  <div className="min-w-0">
                    <div className="text-xs font-extrabold text-[#f4efe6] truncate">
                      {home?.owned ? "Мой дом" : "Своё жильё"}
                    </div>
                    <div className="text-[10px] text-[#7ecba1]/85 truncate">
                      {home?.owned
                        ? `${home.district}, д. ${home.address}`
                        : "Построить или снять"}
                    </div>
                  </div>
                </div>
                <ArrowUpRight className="w-3.5 h-3.5 text-[#7ecba1] shrink-0" />
              </button>
            </div>
          )}

          {!player.is_dead && player.balance < 25 && (
            <button
              disabled={busyKey === "odd" || oddJobCd > 0 || player.is_imprisoned}
              onClick={() => void handleAction("odd", onDoOddJob)}
              className="tactile-btn w-full rounded-2xl bg-[#7ecba1]/12 hover:bg-[#7ecba1]/20 disabled:opacity-45 border border-[#7ecba1]/30 px-4 py-3 flex items-center justify-between text-left"
            >
              <div className="flex items-center gap-3 min-w-0">
                <Briefcase className="w-4 h-4 text-[#7ecba1] shrink-0" />
                <div className="min-w-0">
                  <div className="text-xs font-extrabold text-[#f4efe6]">
                    Подработка на месте
                  </div>
                  <div className="text-[11px] text-[#7ecba1]/85">
                    {oddJobCd > 0
                      ? `Следующая смена через ${oddJobCd} сек.`
                      : "Помочь по району и получить деньги на проезд"}
                  </div>
                </div>
              </div>
              <span className="shrink-0 rounded-lg bg-[#7ecba1] text-[#0e1017] px-2.5 py-1 text-[11px] font-extrabold">
                +{player.race === "🐱" ? "$29" : "$25"}
              </span>
            </button>
          )}

          {mailboxReady && !player.is_dead && !player.is_imprisoned && (
            <button
              onClick={onOpenMailbox}
              className="tactile-btn w-full rounded-2xl bg-[#efb15c]/12 hover:bg-[#efb15c]/20 border border-[#efb15c]/35 px-4 py-3 flex items-center justify-between text-left"
            >
              <div className="flex items-center gap-3">
                <Mail className="w-4 h-4 text-[#efb15c]" />
                <div>
                  <div className="text-xs font-extrabold text-[#f4efe6]">
                    Почтовый ящик ждёт
                  </div>
                  <div className="text-[11px] text-[#efb15c]/80">
                    {(activitiesStatus?.cooldowns?.box ?? 1) === 0
                      ? "Доступен бесплатный дневной ящик"
                      : `Есть лутбоксы: ${activitiesStatus?.inventory_counts?.lootbox ?? 0} шт.`}
                  </div>
                </div>
              </div>
              <ArrowUpRight className="w-4 h-4 text-[#efb15c]" />
            </button>
          )}

          {/* Special Buildings & Landmarks */}
          {specialBuildings.map((loc) => (
            <button
              key={loc.key}
              onClick={() => onOpenLocation(loc)}
              className="tactile-btn w-full rounded-2xl lantern-inset hover:bg-white/[0.04] px-4 py-3 flex items-center justify-between gap-3 text-left"
            >
              <div className="min-w-0">
                <div className="text-sm font-bold text-[#f4efe6]">
                  {loc.name.replace(/^[^\p{L}\p{N}]+/u, "")}
                </div>
                <div className="text-[11px] text-[#9aa0b4] line-clamp-2">
                  {loc.description}
                </div>
              </div>
              <span className="shrink-0 rounded-lg bg-white/10 px-2.5 py-1 text-[11px] font-bold text-[#f4efe6]">
                Войти
              </span>
            </button>
          ))}

          {/* Local Shops */}
          {localOnlyShops.map((shop) => (
            <button
              key={shop.key}
              disabled={!shop.accessible}
              onClick={() => onOpenShop(shop.key)}
              className={`tactile-btn w-full rounded-2xl lantern-inset px-4 py-3 flex items-center justify-between gap-3 text-left ${
                shop.accessible
                  ? "hover:bg-white/[0.04]"
                  : "opacity-65 cursor-not-allowed"
              }`}
            >
              <div className="min-w-0">
                <div className="text-sm font-bold text-[#f4efe6] flex items-center gap-1.5">
                  {!shop.accessible && <Lock className="w-3.5 h-3.5 text-amber-300 shrink-0" />}
                  <span>{shop.name}</span>
                </div>
                <div className="text-[11px] text-[#9aa0b4] line-clamp-2">
                  {shop.accessible ? shop.description : shop.locked_reason}
                </div>
              </div>
              <span
                className={`shrink-0 rounded-lg px-2.5 py-1 text-[11px] font-bold ${
                  shop.accessible
                    ? "bg-[#7ecba1]/15 border border-[#7ecba1]/30 text-[#7ecba1]"
                    : "bg-white/5 text-[#9aa0b4]"
                }`}
              >
                {shop.accessible ? "Заглянуть" : "Закрыто"}
              </span>
            </button>
          ))}

          {/* Clan Headquarters in this District */}
          {localClans.map((clan) => (
            <button
              key={clan.clan_id}
              onClick={() => onOpenClan(clan.clan_id)}
              className="tactile-btn w-full rounded-2xl lantern-inset hover:bg-white/[0.04] px-4 py-3 flex items-center justify-between gap-3 text-left border border-amber-300/15"
            >
              <div className="min-w-0 flex items-center gap-2.5">
                <Building2 className="w-4 h-4 text-[#efb15c] shrink-0" />
                <div className="min-w-0">
                  <div className="text-xs font-bold text-[#f4efe6] truncate">
                    Клан «{clan.name}» · д. {clan.address ?? 1}
                  </div>
                  <div className="text-[11px] text-[#9aa0b4] truncate">
                    Участников: {clan.member_count} · Казна ${clan.balance.toLocaleString("ru-RU")}
                  </div>
                </div>
              </div>
              <span className="shrink-0 rounded-lg bg-amber-300/15 px-2.5 py-1 text-[11px] font-bold text-[#efb15c]">
                Штаб
              </span>
            </button>
          ))}

          {specialBuildings.length === 0 && localOnlyShops.length === 0 && (
            <button
              onClick={onOpenTransit}
              className="tactile-btn w-full rounded-2xl lantern-inset p-3.5 flex items-center justify-between gap-3 text-left hover:bg-white/[0.04]"
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <Compass className="w-4 h-4 text-[#9aa0b4] shrink-0" />
                <div className="min-w-0">
                  <div className="text-xs font-bold text-[#f4efe6]">
                    Жилой квартал · {player.current_place}
                  </div>
                  <div className="text-[11px] text-[#9aa0b4]">
                    Открыть GPS-карту, чтобы выбрать следующий район города
                  </div>
                </div>
              </div>
              <ArrowUpRight className="w-4 h-4 text-[#efb15c] shrink-0" />
            </button>
          )}
        </div>
      </section>

      {/* Clickable Nearby Residents Strip */}
      {nearbyPlayers.length > 0 && (
        <div className="lantern-panel rounded-2xl px-4 py-3 space-y-2">
          <div className="flex items-center justify-between text-xs font-semibold text-[#9aa0b4]">
            <span>Жители рядом (нажмите для действий):</span>
            <span className="text-[10px] text-[#7ecba1]">💊 / 💸 / 🎁 / ⚔️</span>
          </div>
          <div className="flex items-center gap-2 overflow-x-auto no-scrollbar pb-0.5">
            {nearbyPlayers.slice(0, 12).map((np) => (
              <button
                key={np.telegram_id}
                onClick={() => onInspectPlayer(np.telegram_id)}
                className="tactile-btn inline-flex items-center gap-1.5 rounded-full bg-black/40 hover:bg-white/10 border border-white/10 pl-1 pr-2.5 py-0.5 shrink-0"
              >
                <PlayerAvatar
                  race={np.race}
                  displayEmoji={np.display_emoji}
                  alt={np.nickname}
                  sizeClass="h-5 w-5"
                  borderClass="border border-white/10"
                />
                <span className="text-[11px] font-semibold text-[#f4efe6]">
                  {np.nickname}
                </span>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Daily Quests + Life Chronicle Card */}
      <section className="lantern-panel rounded-3xl overflow-hidden">
        <div className="flex border-b border-white/[0.06] px-2 pt-2">
          <button
            onClick={() => setPulseTab("quests")}
            className={`flex-1 py-2.5 text-xs font-bold border-b-2 transition flex items-center justify-center gap-1.5 ${
              pulseTab === "quests"
                ? "border-[#efb15c] text-[#efb15c]"
                : "border-transparent text-[#9aa0b4]"
            }`}
          >
            <Target className="w-3.5 h-3.5" />
            <span>Дела на день</span>
            {readyQuests > 0 && (
              <span className="rounded-full bg-[#7ecba1] text-[#0e1017] px-1.5 py-0.2 text-[10px] font-extrabold">
                {readyQuests}
              </span>
            )}
          </button>
          <button
            onClick={() => setPulseTab("chronicle")}
            className={`flex-1 py-2.5 text-xs font-bold border-b-2 transition ${
              pulseTab === "chronicle"
                ? "border-[#efb15c] text-[#efb15c]"
                : "border-transparent text-[#9aa0b4]"
            }`}
          >
            Хроника жизни ({chronicle.length})
          </button>
        </div>

        <div className="p-4 space-y-2.5">
          {pulseTab === "quests" ? (
            quests.length === 0 ? (
              <div className="text-xs text-[#9aa0b4] text-center py-3">
                Загружаем планы на день…
              </div>
            ) : (
              quests.map((q) => {
                const pct = Math.round((q.progress / Math.max(1, q.target)) * 100);
                return (
                  <div
                    key={q.key}
                    className="rounded-2xl lantern-inset p-3 flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-[#f4efe6] truncate">
                          {q.title}
                        </span>
                        <span className="text-[10px] font-mono-num text-[#efb15c] shrink-0">
                          +${q.reward_money} · +{q.reward_xp} XP{q.reward_item ? " · 📦" : ""}
                        </span>
                      </div>
                      <p className="text-[11px] text-[#9aa0b4] leading-snug">
                        {q.description}
                      </p>
                      <div className="flex items-center gap-2">
                        <div className="flex-1 h-1.5 rounded-full bg-white/10 overflow-hidden">
                          <div
                            className={`h-full rounded-full ${
                              q.claimed || q.completed ? "bg-[#7ecba1]" : "bg-[#efb15c]"
                            }`}
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                        <span className="text-[10px] font-mono-num text-[#9aa0b4]">
                          {q.progress}/{q.target}
                        </span>
                      </div>
                    </div>
                    {q.claimed ? (
                      <span className="shrink-0 inline-flex items-center gap-1 rounded-lg bg-[#7ecba1]/15 px-2.5 py-1.5 text-[10px] font-bold text-[#7ecba1]">
                        <CheckCircle2 className="w-3 h-3" />
                        Готово
                      </span>
                    ) : (
                      <button
                        disabled={!q.completed || busyKey === `q_${q.key}`}
                        onClick={() => void handleAction(`q_${q.key}`, () => onClaimQuest(q.key))}
                        className="tactile-btn shrink-0 rounded-xl bg-[#7ecba1] disabled:opacity-30 text-[#0e1017] font-extrabold px-3 py-1.5 text-[11px]"
                      >
                        Забрать
                      </button>
                    )}
                  </div>
                );
              })
            )
          ) : chronicle.length === 0 ? (
            <div className="text-xs text-[#9aa0b4] text-center py-4">
              История только начинается — пройдитесь по улице или загляните в город.
            </div>
          ) : (
            <div className="max-h-56 overflow-y-auto space-y-2 pr-1">
              {chronicle.map((item) => (
                <div
                  key={item.id}
                  className={`rounded-xl px-3 py-2 text-xs border ${
                    item.is_global
                      ? "bg-[#efb15c]/8 border-[#efb15c]/25 text-[#f4efe6]"
                      : "bg-black/30 border-white/5 text-[#d6d0c4]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 text-[10px] text-[#9aa0b4] mb-0.5">
                    <span>{item.is_global ? "🌍 Городская сводка" : "📌 Ваша жизнь"}</span>
                    <span>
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
