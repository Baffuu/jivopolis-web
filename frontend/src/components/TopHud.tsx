import { useEffect, useState } from "react";
import { Heart, Pizza, Skull } from "lucide-react";
import { getAvatarFrameClass, getWeatherRiskNote } from "../lib/art";
import { Player, WorldState } from "../types/game";
import { PlayerAvatar } from "./PlayerAvatar";

interface Props {
  player: Player;
  worldState: WorldState | null;
  petBadge?: { emoji: string; name: string } | null;
  onCompleteTravel: () => Promise<void>;
  onOpenPassport: () => void;
  onOpenWeather: () => void;
}

export function TopHud({
  player,
  worldState,
  petBadge,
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
    <header className="sticky top-0 z-30 bg-[#100e17]/92 backdrop-blur-md border-b border-white/[0.08]">
      <div className="max-w-lg mx-auto px-4 py-2.5 space-y-2">
        <div className="flex items-center justify-between gap-3">
          {/* Minimal Player Identity */}
          <button
            onClick={onOpenPassport}
            className="flex items-center gap-2.5 min-w-0 text-left group"
          >
            <div className="relative shrink-0">
              <PlayerAvatar
                race={player.race}
                maskItemKey={player.mask_item_key}
                displayEmoji={player.display_emoji}
                photoFileId={player.photo_file_id}
                telegramId={player.telegram_id}
                alt={player.nickname}
                sizeClass="h-10 w-10"
                roundedClass="rounded-xl"
                borderClass={getAvatarFrameClass(
                  player.frame_key,
                  player.pass_1945_active,
                  "border border-white/15"
                )}
                showEffectRing
              />
              {petBadge && (
                <span
                  title={`Питомец: ${petBadge.name}`}
                  className="absolute -bottom-1 -left-1 h-4 w-4 rounded-full bg-[#171422] border border-[#ffbe3b]/80 flex items-center justify-center text-[9px] leading-none"
                >
                  {petBadge.emoji}
                </span>
              )}
              <span className="absolute -bottom-1 -right-1 rounded-md bg-[#171422] border border-white/20 px-1 text-[9px] font-mono-num font-bold text-[#ffbe3b] leading-tight">
                {player.level}
              </span>
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-1 min-w-0">
                <span className="text-sm font-semibold text-[#f5ebd4] group-hover:text-[#ffbe3b] transition truncate">
                  {player.nickname}
                </span>
                {player.pass_1945_active && (
                  <span title="Золотой билет 19:45" className="text-[#ffcf56] text-[11px] shrink-0">
                    ✦
                  </span>
                )}
              </div>
              <div className="flex items-center gap-1.5 mt-1">
                <div className="w-16 h-1 bg-white/10 rounded-full overflow-hidden shrink-0">
                  <div
                    className="h-full bg-[#ffbe3b] rounded-full transition-all duration-300"
                    style={{ width: `${xpPercent}%` }}
                  />
                </div>
                <span className="text-[10px] font-mono-num text-[#a9a2b8] shrink-0">
                  {player.xp} XP
                </span>
              </div>
            </div>
          </button>

          {/* Compact Right Stats */}
          <div className="flex items-center gap-1.5 shrink-0">
            {worldState && (
              <button
                onClick={onOpenWeather}
                className={`h-8 w-8 rounded-xl border flex items-center justify-center text-sm transition ${
                  weatherRisk.mode === "storm" || weatherRisk.mode === "hurricane"
                    ? "bg-[#ef4459]/20 border-[#ef4459]/45"
                    : "bg-white/[0.05] border-white/10 hover:bg-white/[0.1]"
                }`}
                title={weatherRisk.hint ?? worldState.weather_today?.label}
              >
                <span className="leading-none">{worldState.weather_today?.emoji ?? "☀️"}</span>
              </button>
            )}

            <div
              className={`h-8 rounded-xl border px-2.5 flex items-center gap-1.5 text-xs font-mono-num font-semibold ${
                player.is_dead
                  ? "bg-[#ef4459]/25 border-[#ef4459]/50 text-rose-100 animate-pulse"
                  : hpPct <= 35
                  ? "bg-[#ef4459]/15 border-[#ef4459]/35 text-rose-200"
                  : "bg-white/[0.05] border-white/10 text-[#f5ebd4]"
              }`}
              title={`Здоровье: ${player.health}/100`}
            >
              {player.is_dead ? (
                <Skull className="w-3.5 h-3.5" />
              ) : (
                <Heart className="w-3.5 h-3.5 text-[#36c98e] fill-[#36c98e]/25" />
              )}
              <span>{player.health}</span>
            </div>

            <div className="h-8 rounded-xl bg-[#ffbe3b]/15 border border-[#ffbe3b]/35 px-2.5 flex items-center text-xs font-mono-num font-bold text-[#ffcf56]">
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
              <div className="rounded-xl bg-[#ef4459]/20 border border-[#ef4459]/40 px-2.5 py-1 font-semibold text-rose-100 flex items-center gap-1.5">
                <Skull className="w-3.5 h-3.5" />
                <span>Без сознания — нужен врач</span>
              </div>
            )}
            {player.prison_seconds_left > 0 && (
              <div className="rounded-xl bg-white/[0.06] border border-white/10 px-2.5 py-1 font-medium text-[#f5ebd4]">
                Камера · {Math.floor(player.prison_seconds_left / 60)}м{" "}
                {player.prison_seconds_left % 60}с
              </div>
            )}
            {player.travel_destination && travelLeft > 0 && (
              <div className="flex-1 min-w-[200px] rounded-xl bg-white/[0.05] border border-white/10 px-3 py-1.5 space-y-1">
                <div className="flex items-center justify-between gap-2 text-[#f5ebd4]">
                  <span className="truncate font-medium">
                    В пути → {player.travel_destination}
                  </span>
                  <span className="font-mono-num font-semibold text-[#54e3a7]">{travelLeft}с</span>
                </div>
                <div className="h-1 bg-white/10 rounded-full overflow-hidden">
                  <div
                    className="h-full bg-[#36c98e] rounded-full transition-all duration-700"
                    style={{ width: `${travelPct}%` }}
                  />
                </div>
              </div>
            )}
            {player.delivery_place && deliveryLeft > 0 && (
              <div className="rounded-xl bg-amber-400/10 border border-amber-300/30 px-2.5 py-1 font-medium text-[#f5cf84] flex items-center gap-1.5">
                <Pizza className="w-3.5 h-3.5 text-[#ffbe3b]" />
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
