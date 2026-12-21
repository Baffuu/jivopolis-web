import { useEffect, useState } from "react";
import { Pizza, Skull } from "lucide-react";
import { getAvatarFrameClass, getGameIcon, getTitleLabel, getWeatherRiskNote } from "../lib/art";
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
  const titleLabel = getTitleLabel(player.title_key);

  return (
    <header className="sticky top-0 z-30 bg-[#13101d] comic-halftone border-b-[3px] border-[#07060b] shadow-[0_5px_0_rgba(7,6,11,0.75)]">
      <div className="max-w-lg mx-auto px-3 py-2 space-y-2">
        <div className="flex items-center justify-between gap-2">
          {/* Comic Character Mugshot Badge */}
          <button
            onClick={onOpenPassport}
            className="flex items-center gap-2.5 min-w-0 text-left group"
          >
            <div className="relative shrink-0 -rotate-2 group-hover:rotate-0 transition-transform">
              <PlayerAvatar
                race={player.race}
                maskItemKey={player.mask_item_key}
                displayEmoji={player.display_emoji}
                photoFileId={player.photo_file_id}
                telegramId={player.telegram_id}
                alt={player.nickname}
                sizeClass="h-11 w-11"
                roundedClass="rounded-lg"
                borderClass={getAvatarFrameClass(player.frame_key, player.pass_1945_active)}
                showEffectRing
              />
              {petBadge && (
                <span
                  title={`Питомец: ${petBadge.name}`}
                  className="absolute -bottom-1.5 -left-1.5 h-5 w-5 rounded-full bg-[#1a1626] border-2 border-[#ffbe3b] flex items-center justify-center text-[10px] leading-none shadow-[1px_1px_0_#07060b]"
                >
                  {petBadge.emoji}
                </span>
              )}
              <span className="comic-tag absolute -bottom-1.5 -right-2 bg-[#ffbe3b] px-1.5 py-0.2 text-[9px] font-display text-[#07060b]">
                <span>УР.{player.level}</span>
              </span>
            </div>
            <div className="min-w-0 pl-0.5">
              <div className="flex items-center gap-1 min-w-0">
                <span className="font-display text-sm text-[#f5ebd4] group-hover:text-[#ffbe3b] transition truncate [text-shadow:1.5px_1.5px_0_#07060b]">
                  {player.nickname}
                </span>
                {player.pass_1945_active && (
                  <span className="shrink-0 rounded bg-[#ffcf56] border border-[#07060b] px-1 py-0 text-[8px] font-display font-black text-[#07060b]">
                    ✦19:45
                  </span>
                )}
              </div>
              <div className="flex items-center gap-1.5 mt-0.5">
                <div className="w-16 h-2 bg-[#0b0a10] border-2 border-[#07060b] rounded-sm overflow-hidden shrink-0">
                  <div
                    className="h-full bg-[#ffbe3b] transition-all duration-300"
                    style={{ width: `${xpPercent}%` }}
                  />
                </div>
                <span className="text-[10px] font-mono-num font-extrabold text-[#a9a2b8] shrink-0">
                  {player.xp} XP
                </span>
                {titleLabel && (
                  <span className="hidden sm:inline text-[9px] font-bold text-[#68d3a5] truncate">
                    · {titleLabel}
                  </span>
                )}
              </div>
            </div>
          </button>

          {/* Sticker HUD Stats */}
          <div className="flex items-center gap-1.5 shrink-0">
            {worldState && (
              <button
                onClick={onOpenWeather}
                className={`comic-btn rounded-lg px-2 py-1 text-xs font-extrabold ${
                  weatherRisk.mode === "storm" || weatherRisk.mode === "hurricane"
                    ? "bg-[#ef4459] text-[#fff8f0]"
                    : "bg-[#242034] text-[#f5ebd4]"
                }`}
                title={weatherRisk.hint ?? worldState.weather_today?.label}
              >
                <span className="text-sm leading-none">{worldState.weather_today?.emoji ?? "☀️"}</span>
              </button>
            )}

            <div
              className={`comic-panel rounded-lg px-2 py-1 min-w-[60px] ${
                player.is_dead
                  ? "bg-[#ef4459] text-[#fff8f0] animate-pulse"
                  : hpPct <= 35
                  ? "bg-[#3a1622]"
                  : "bg-[#1c182a]"
              }`}
            >
              <div className="flex items-center justify-between gap-1 text-[11px] font-display leading-none">
                {player.is_dead ? (
                  <Skull className="w-4 h-4 text-[#fff8f0]" />
                ) : (
                  <img
                    src={getGameIcon("hud_heart")}
                    alt="HP"
                    className="w-4 h-4 object-contain comic-sticker"
                  />
                )}
                <span className="font-mono-num font-black">{player.health}</span>
              </div>
              <div className="mt-1 h-1.5 w-full bg-[#07060b] rounded-xs overflow-hidden">
                <div
                  className={`h-full transition-all duration-300 ${
                    hpPct <= 35 ? "bg-[#ef4459]" : "bg-[#36c98e]"
                  }`}
                  style={{ width: `${hpPct}%` }}
                />
              </div>
            </div>

            <div className="comic-btn-gold rounded-lg px-2.5 py-1 flex items-center gap-1.5 text-xs font-display">
              <img
                src={getGameIcon("hud_coin")}
                alt="$"
                className="w-4 h-4 object-contain comic-sticker shrink-0"
              />
              <span className="font-mono-num font-black">
                ${player.balance.toLocaleString("ru-RU")}
              </span>
            </div>
          </div>
        </div>

        {(player.is_dead ||
          player.prison_seconds_left > 0 ||
          (player.travel_destination && travelLeft > 0) ||
          (player.delivery_place && deliveryLeft > 0)) && (
          <div className="flex flex-wrap items-center gap-2 text-[11px]">
            {player.is_dead && (
              <div className="comic-btn-red rounded-lg px-2.5 py-1 font-extrabold flex items-center gap-1.5">
                <Skull className="w-3.5 h-3.5" />
                <span>БЕЗ СОЗНАНИЯ — СРОЧНО В КЛИНИКУ</span>
              </div>
            )}
            {player.prison_seconds_left > 0 && (
              <div className="comic-paper rounded-lg px-2.5 py-1 text-[#07060b] font-extrabold flex items-center gap-1.5">
                <img
                  src={getGameIcon("police_siren")}
                  alt="Тюрьма"
                  className="w-4 h-4 object-contain"
                />
                <span>
                  Камера: {Math.floor(player.prison_seconds_left / 60)}м{" "}
                  {player.prison_seconds_left % 60}с
                </span>
              </div>
            )}
            {player.travel_destination && travelLeft > 0 && (
              <div className="flex-1 min-w-[200px] comic-paper rounded-lg px-3 py-1.5 font-extrabold space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate flex items-center gap-1.5">
                    <img
                      src={getGameIcon("city_tram")}
                      alt="В пути"
                      className="w-4 h-4 object-contain shrink-0"
                    />
                    В пути → {player.travel_destination}
                  </span>
                  <span className="font-mono-num text-[#e02d44]">{travelLeft}с</span>
                </div>
                <div className="relative h-2 bg-[#07060b] rounded-xs overflow-hidden">
                  <div
                    className="h-full bg-[#36c98e] transition-all duration-700"
                    style={{ width: `${travelPct}%` }}
                  />
                </div>
              </div>
            )}
            {player.delivery_place && deliveryLeft > 0 && (
              <div className="comic-paper rounded-lg px-2.5 py-1 font-extrabold flex items-center gap-1.5">
                <Pizza className="w-3.5 h-3.5 text-[#e02d44]" />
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
