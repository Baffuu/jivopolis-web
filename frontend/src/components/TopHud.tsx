import { useEffect, useState } from "react";
import { Heart, Pizza, ShieldAlert, Skull } from "lucide-react";
import { getWeatherRiskNote } from "../lib/art";
import { Player, WorldState } from "../types/game";
import { PlayerAvatar } from "./PlayerAvatar";

interface Props {
  player: Player;
  worldState: WorldState | null;
  onCompleteTravel: () => Promise<void>;
  onOpenPassport: () => void;
  onOpenWeather: () => void;
}

export function TopHud({
  player,
  worldState,
  onCompleteTravel,
  onOpenPassport,
  onOpenWeather,
}: Props) {
  const [travelLeft, setTravelLeft] = useState(0);
  const [travelSpan, setTravelSpan] = useState(1);
  const [deliveryLeft, setDeliveryLeft] = useState(0);

  useEffect(() => {
    if (!player.travel_finishes_at) {
      setTravelLeft(0);
      setTravelSpan(1);
      return;
    }
    const target = new Date(player.travel_finishes_at).getTime();
    const initialRem = Math.max(1, Math.ceil((target - Date.now()) / 1000));
    setTravelSpan(initialRem);
    let lastAttempt = 0;
    const tick = () => {
      const rem = Math.max(0, Math.ceil((target - Date.now()) / 1000));
      setTravelLeft(rem);
      if (rem === 0 && Date.now() - lastAttempt > 1500) {
        lastAttempt = Date.now();
        void onCompleteTravel();
      }
    };
    tick();
    const id = window.setInterval(tick, 1000);
    return () => window.clearInterval(id);
  }, [player.travel_finishes_at, onCompleteTravel]);

  useEffect(() => {
    if (!player.delivery_deadline_at) {
      setDeliveryLeft(0);
      return;
    }
    const target = new Date(player.delivery_deadline_at).getTime();
    const tick = () => {
      setDeliveryLeft(Math.max(0, Math.ceil((target - Date.now()) / 1000)));
    };
    tick();
    const id = window.setInterval(tick, 1000);
    return () => window.clearInterval(id);
  }, [player.delivery_deadline_at]);

  const span = player.next_level_xp
    ? Math.max(1, player.next_level_xp - player.current_level_xp)
    : 1;
  const xpPercent = player.next_level_xp
    ? Math.max(
        0,
        Math.min(100, Math.round(((player.xp - player.current_level_xp) / span) * 100))
      )
    : 100;

  const weatherRisk = getWeatherRiskNote(worldState?.weather_today?.code);
  const travelPct =
    player.travel_destination && travelLeft > 0
      ? Math.max(5, Math.min(98, Math.round(((travelSpan - travelLeft) / travelSpan) * 100)))
      : 0;

  const hpPct = Math.max(0, Math.min(100, player.health));

  return (
    <header className="sticky top-0 z-30 bg-[#0d1019]/95 backdrop-blur-md border-b border-white/10 shadow-[0_6px_24px_rgba(0,0,0,0.5)]">
      <div className="max-w-lg mx-auto px-3.5 py-2.5 space-y-2">
        <div className="flex items-center justify-between gap-2">
          {/* Player Identity Badge */}
          <button
            onClick={onOpenPassport}
            className="tactile-btn flex items-center gap-2.5 min-w-0 text-left group"
          >
            <div className="relative shrink-0">
              <PlayerAvatar
                race={player.race}
                maskItemKey={player.mask_item_key}
                displayEmoji={player.display_emoji}
                photoFileId={player.photo_file_id}
                telegramId={player.telegram_id}
                alt={player.nickname}
                sizeClass="h-11 w-11"
                roundedClass="rounded-xl"
                borderClass="border-2 border-[#efb15c]/60"
                showEffectRing
              />
              <span className="absolute -bottom-1 -right-1 rounded-md bg-[#efb15c] border border-[#12100c] px-1 py-0.2 text-[9px] font-black font-mono-num text-[#12100c] shadow">
                {player.level}
              </span>
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-1.5">
                <span className="font-bold text-sm text-[#f4efe6] group-hover:text-[#efb15c] transition truncate">
                  {player.nickname}
                </span>
              </div>
              <div className="flex items-center gap-1.5 mt-1">
                <div className="w-20 h-1.5 rounded-full bg-black/60 border border-white/10 overflow-hidden">
                  <div
                    className="h-full bg-gradient-to-r from-[#d88928] to-[#ffd27d] rounded-full transition-all duration-300"
                    style={{ width: `${xpPercent}%` }}
                  />
                </div>
                <span className="text-[9px] font-mono-num text-[#9aa0b4]">
                  {player.xp} XP
                </span>
              </div>
            </div>
          </button>

          {/* Arcade Stat Capsules */}
          <div className="flex items-center gap-1.5 shrink-0">
            {worldState && (
              <button
                onClick={onOpenWeather}
                className={`arcade-key inline-flex items-center gap-1 rounded-xl border px-2 py-1.5 text-[11px] font-bold ${
                  weatherRisk.mode === "storm" || weatherRisk.mode === "hurricane"
                    ? "bg-amber-500/20 border-amber-400/45 text-amber-200"
                    : "bg-[#1a1f2e] border-white/12 text-[#d6d0c4]"
                }`}
                title={weatherRisk.hint ?? worldState.weather_today?.label}
              >
                <span className="text-sm leading-none">{worldState.weather_today?.emoji ?? "☀️"}</span>
              </button>
            )}

            <div
              className={`rounded-xl border px-2.5 py-1 min-w-[54px] ${
                player.is_dead
                  ? "bg-rose-500/25 border-rose-400/55 text-rose-200 animate-pulse"
                  : hpPct <= 35
                  ? "bg-rose-500/15 border-rose-400/35 text-rose-200"
                  : "bg-[#1a1f2e] border-white/12 text-rose-200"
              }`}
            >
              <div className="flex items-center justify-between gap-1 text-[11px] font-extrabold font-mono-num leading-none">
                {player.is_dead ? (
                  <Skull className="w-3 h-3 text-rose-300" />
                ) : (
                  <Heart className="w-3 h-3 text-rose-400 fill-rose-400/50" />
                )}
                <span>{player.health}</span>
              </div>
              <div className="mt-1 h-1 w-full rounded-full bg-black/60 overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all duration-300 ${
                    hpPct <= 35 ? "bg-rose-400" : "bg-gradient-to-r from-rose-500 to-rose-300"
                  }`}
                  style={{ width: `${hpPct}%` }}
                />
              </div>
            </div>

            <div className="rounded-xl bg-gradient-to-b from-[#2b2416] to-[#1d1911] border border-[#efb15c]/45 px-2.5 py-1.5 text-xs font-extrabold text-[#ffd27d] font-mono-num shadow-[inset_0_1px_0_rgba(255,210,125,0.2)]">
              ${player.balance.toLocaleString("ru-RU")}
            </div>
          </div>
        </div>

        {(player.is_dead ||
          player.prison_seconds_left > 0 ||
          (player.travel_destination && travelLeft > 0) ||
          (player.delivery_place && deliveryLeft > 0)) && (
          <div className="flex flex-wrap items-center gap-2 text-[11px]">
            {player.is_dead && (
              <div className="rounded-xl bg-rose-500/20 border border-rose-400/45 px-2.5 py-1 text-rose-200 font-bold flex items-center gap-1">
                <Skull className="w-3.5 h-3.5" />
                <span>Персонаж без сознания — реанимируйтесь</span>
              </div>
            )}
            {player.prison_seconds_left > 0 && (
              <div className="rounded-xl bg-amber-500/20 border border-amber-400/45 px-2.5 py-1 text-amber-200 font-bold flex items-center gap-1">
                <ShieldAlert className="w-3.5 h-3.5" />
                <span>
                  Камера: {Math.floor(player.prison_seconds_left / 60)}м{" "}
                  {player.prison_seconds_left % 60}с
                </span>
              </div>
            )}
            {player.travel_destination && travelLeft > 0 && (
              <div className="flex-1 min-w-[200px] rounded-xl bg-[#11241c] border border-[#7ecba1]/40 px-3 py-1.5 text-[#9ce6bd] font-bold space-y-1">
                <div className="flex items-center justify-between">
                  <span className="truncate">🧭 В пути → {player.travel_destination}</span>
                  <span className="font-mono-num font-extrabold text-[#efb15c]">{travelLeft}с</span>
                </div>
                <div className="relative h-1.5 rounded-full bg-black/60 overflow-hidden">
                  <div
                    className="h-full bg-gradient-to-r from-[#50b67f] to-[#efb15c] transition-all duration-700"
                    style={{ width: `${travelPct}%` }}
                  />
                </div>
              </div>
            )}
            {player.delivery_place && deliveryLeft > 0 && (
              <div className="rounded-xl bg-[#272011] border border-amber-300/35 px-2.5 py-1 text-amber-200 font-bold flex items-center gap-1">
                <Pizza className="w-3.5 h-3.5 text-[#efb15c]" />
                <span>
                  {player.delivery_place} · {Math.floor(deliveryLeft / 60)}м{" "}
                  {deliveryLeft % 60}с
                </span>
              </div>
            )}
          </div>
        )}
      </div>
    </header>
  );
}
