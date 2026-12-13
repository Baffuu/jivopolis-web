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

  return (
    <header className="sticky top-0 z-30 bg-[#0e1017]/92 backdrop-blur-md border-b border-white/[0.06]">
      <div className="max-w-lg mx-auto px-4 py-2.5 space-y-2">
        <div className="flex items-center justify-between gap-2">
          <button
            onClick={onOpenPassport}
            className="tactile-btn flex items-center gap-2.5 min-w-0 text-left"
          >
            <PlayerAvatar
              race={player.race}
              maskItemKey={player.mask_item_key}
              displayEmoji={player.display_emoji}
              photoFileId={player.photo_file_id}
              telegramId={player.telegram_id}
              alt={player.nickname}
              sizeClass="h-10 w-10"
              showEffectRing
            />
            <div className="min-w-0">
              <div className="flex items-center gap-1.5">
                <span className="font-bold text-sm text-[#f4efe6] truncate">
                  {player.nickname}
                </span>
                <span className="text-[10px] font-bold text-amber-300/90 bg-amber-300/10 border border-amber-300/20 rounded px-1.5 py-0.5 shrink-0">
                  Ур.{player.level}
                </span>
              </div>
              <div className="w-24 h-1 rounded-full bg-white/10 mt-1 overflow-hidden">
                <div
                  className="h-full bg-[#efb15c] rounded-full transition-all"
                  style={{ width: `${xpPercent}%` }}
                />
              </div>
            </div>
          </button>

          <div className="flex items-center gap-1.5 shrink-0">
            {worldState && (
              <button
                onClick={onOpenWeather}
                className={`tactile-btn inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-[11px] font-semibold ${
                  weatherRisk.mode === "storm" || weatherRisk.mode === "hurricane"
                    ? "bg-amber-500/15 border-amber-400/35 text-amber-200"
                    : "bg-white/5 border-white/10 text-[#d6d0c4]"
                }`}
                title={weatherRisk.hint ?? worldState.weather_today?.label}
              >
                <span>{worldState.weather_today?.emoji ?? "☀️"}</span>
                <span className="hidden sm:inline">{worldState.weather_today?.label}</span>
              </button>
            )}
            <div
              className={`flex items-center gap-1 rounded-lg border px-2 py-1 text-xs font-bold font-mono-num ${
                player.is_dead
                  ? "bg-rose-500/25 border-rose-400/50 text-rose-200"
                  : "bg-rose-500/10 border-rose-400/20 text-rose-200"
              }`}
            >
              {player.is_dead ? (
                <Skull className="w-3 h-3 text-rose-300" />
              ) : (
                <Heart className="w-3 h-3 text-rose-400 fill-rose-400/40" />
              )}
              <span>{player.health}</span>
            </div>
            <div className="rounded-lg bg-amber-400/10 border border-amber-300/25 px-2.5 py-1 text-xs font-bold text-[#efb15c] font-mono-num">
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
              <div className="rounded-lg bg-rose-500/20 border border-rose-400/35 px-2.5 py-1 text-rose-200 font-bold flex items-center gap-1">
                <Skull className="w-3 h-3" />
                <span>Персонаж погиб — требуется помощь или клиника</span>
              </div>
            )}
            {player.prison_seconds_left > 0 && (
              <div className="rounded-lg bg-amber-500/15 border border-amber-400/35 px-2.5 py-1 text-amber-200 font-bold flex items-center gap-1">
                <ShieldAlert className="w-3 h-3" />
                <span>
                  Тюрьма: {Math.floor(player.prison_seconds_left / 60)}м{" "}
                  {player.prison_seconds_left % 60}с
                </span>
              </div>
            )}
            {player.travel_destination && travelLeft > 0 && (
              <div className="flex-1 min-w-[200px] rounded-lg bg-[#7ecba1]/10 border border-[#7ecba1]/25 px-2.5 py-1.5 text-[#7ecba1] font-semibold space-y-1">
                <div className="flex items-center justify-between">
                  <span>В пути → {player.travel_destination}</span>
                  <span className="font-mono-num font-bold">{travelLeft}с</span>
                </div>
                <div className="h-1 rounded-full bg-black/40 overflow-hidden">
                  <div
                    className="h-full bg-[#7ecba1] transition-all duration-700"
                    style={{ width: `${travelPct}%` }}
                  />
                </div>
              </div>
            )}
            {player.delivery_place && deliveryLeft > 0 && (
              <div className="rounded-lg bg-amber-400/10 border border-amber-300/25 px-2.5 py-1 text-amber-200 font-semibold flex items-center gap-1">
                <Pizza className="w-3 h-3" />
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
