import { useEffect, useState } from "react";
import { Check, Clock, X, Zap } from "lucide-react";
import { api } from "../lib/api";
import { GameIconKey, getGameIcon } from "../lib/art";
import { CombatMove, DuelsFeed, Player, StreetDuel } from "../types/game";
import { PlayerAvatar } from "./PlayerAvatar";
import { haptic } from "../lib/telegram";

interface Props {
  player: Player;
  duels: DuelsFeed;
  onSync: (res: { player: Player; duel: StreetDuel; events: string[] }) => Promise<void>;
  onRefreshDuels: () => Promise<void>;
  onClose: () => void;
}

const MOVE_CARDS: {
  id: CombatMove;
  label: string;
  sticker: GameIconKey;
  cost: number;
  hint: string;
  cls: string;
}[] = [
  {
    id: "quick",
    label: "БЫСТРЫЙ",
    sticker: "move_quick",
    cost: 0,
    hint: "+1⚡ · Сбивает Финт",
    cls: "bg-[#1a3452] text-[#e6f3ff]",
  },
  {
    id: "heavy",
    label: "ВЫПАД",
    sticker: "move_heavy",
    cost: 2,
    hint: "-2⚡ · Пробивает Блок",
    cls: "bg-[#4d1724] text-[#ffe9ec]",
  },
  {
    id: "guard",
    label: "БЛОК",
    sticker: "move_guard",
    cost: 0,
    hint: "+2⚡ +6❤️ · Контрит Быстрый",
    cls: "bg-[#163d30] text-[#e4fff4]",
  },
  {
    id: "trick",
    label: "ФИНТ",
    sticker: "move_trick",
    cost: 1,
    hint: "-1⚡ · Уворот+крит по Выпаду",
    cls: "bg-[#473312] text-[#fff3d6]",
  },
];

export function DuelModal({
  player,
  duels,
  onSync,
  onRefreshDuels,
  onClose,
}: Props) {
  const [busy, setBusy] = useState(false);
  const duel = duels.active ?? duels.recent[0] ?? null;

  useEffect(() => {
    const id = window.setInterval(() => {
      void onRefreshDuels();
    }, 8000);
    return () => window.clearInterval(id);
  }, [onRefreshDuels]);

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    haptic("medium");
    try {
      await fn();
    } finally {
      setBusy(false);
    }
  };

  if (!duel) {
    return null;
  }

  const isChallenger = duel.challenger.telegram_id === player.telegram_id;
  const me = isChallenger ? duel.challenger : duel.opponent;
  const foe = isChallenger ? duel.opponent : duel.challenger;
  const mePct = Math.max(0, Math.round((me.hp / Math.max(1, me.max_hp)) * 100));
  const foePct = Math.max(0, Math.round((foe.hp / Math.max(1, foe.max_hp)) * 100));
  const waitLeft = Math.max(0, 25 - duel.seconds_since_turn);

  return (
    <div className="fixed inset-0 z-40 bg-black/75 backdrop-blur-sm flex items-end sm:items-center justify-center p-0 sm:p-4">
      <div className="w-full max-w-lg max-h-[88vh] bg-[#14111e] border border-white/10 shadow-2xl modal-pop rounded-t-3xl sm:rounded-3xl flex flex-col overflow-hidden">
        {/* Clean VS Header */}
        <div className="flex items-center justify-between px-4 py-3.5 bg-[#100e17] border-b border-white/[0.08]">
          <div className="flex items-center gap-3 min-w-0">
            <img
              src={getGameIcon("street_duel")}
              alt="Дуэль"
              className="w-9 h-9 object-contain shrink-0"
            />
            <div className="min-w-0">
              <h2 className="text-base font-semibold text-[#f5ebd4] truncate">
                Дуэль · {duel.place}
              </h2>
              <div className="text-[11px] font-mono-num text-[#54e3a7]">
                {duel.stake > 0 ? `Банк: $${duel.stake * 2}` : "Товарищеский бой"}
                {duel.status === "active" && ` · Раунд ${duel.round_num}`}
              </div>
            </div>
          </div>
          <button
            onClick={onClose}
            className="h-8 w-8 rounded-xl bg-white/[0.06] hover:bg-white/[0.12] flex items-center justify-center text-[#f5ebd4] shrink-0 transition"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-3.5">
          {/* Fighters Comic Face-Off */}
          <div className="grid grid-cols-2 gap-2.5">
            {[
              { tag: "ВЫ", fighter: me, pct: mePct, self: true },
              { tag: "СОПЕРНИК", fighter: foe, pct: foePct, self: false },
            ].map(({ tag, fighter, pct, self }) => (
              <div
                key={fighter.telegram_id}
                className={`comic-inset rounded-xl p-3 space-y-2 border-[2.5px] ${
                  self ? "border-[#36c98e]" : "border-[#ef4459]"
                }`}
              >
                <div className="flex items-center justify-between gap-1 text-[9px] font-display uppercase">
                  <span className={self ? "text-[#54e3a7]" : "text-[#ff6b7d]"}>{tag}</span>
                  {duel.status === "active" && (
                    <span
                      className={`inline-flex items-center gap-0.5 ${
                        fighter.moved ? "text-[#54e3a7]" : "text-[#a9a2b8]"
                      }`}
                    >
                      {fighter.moved ? <Check className="w-3 h-3" /> : <Clock className="w-2.5 h-2.5" />}
                      {fighter.moved ? "ГОТОВ" : "ХОД..."}
                    </span>
                  )}
                </div>

                <div className="flex items-center gap-2 min-w-0">
                  <PlayerAvatar
                    race={fighter.race}
                    alt={fighter.nickname}
                    sizeClass="h-11 w-11"
                    roundedClass="rounded-lg"
                    borderClass="border-2 border-[#07060b]"
                  />
                  <div className="min-w-0">
                    <div className="font-display text-xs text-[#f5ebd4] truncate">
                      {fighter.nickname}
                    </div>
                    <div className="text-[10px] font-mono-num font-bold text-[#ffbe3b] flex items-center gap-0.5">
                      <Zap className="w-3 h-3" />
                      <span>{fighter.energy}/5 ⚡</span>
                    </div>
                  </div>
                </div>

                <div className="space-y-1">
                  <div className="flex items-center justify-between text-[10px] font-mono-num font-bold">
                    <span className="text-[#a9a2b8]">HP</span>
                    <span className="text-[#f5ebd4]">
                      {fighter.hp}/{fighter.max_hp}
                    </span>
                  </div>
                  <div className="h-2.5 bg-[#07060b] border border-[#07060b] rounded-xs overflow-hidden">
                    <div
                      className={`h-full transition-all duration-300 ${
                        self ? "bg-[#36c98e]" : "bg-[#ef4459]"
                      }`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              </div>
            ))}
          </div>

          {/* Pending Invite Controls */}
          {duel.status === "pending" && (
            <div className="comic-paper rounded-xl p-3.5 space-y-3 text-center">
              {isChallenger ? (
                <>
                  <div className="font-display text-xs text-[#07060b] uppercase">
                    ЖДЁМ ОТВЕТА ОТ {foe.nickname}...
                  </div>
                  <p className="text-[11px] font-bold text-[#3f3850]">
                    Боец должен быть на «{duel.place}». При отзыве ставка вернётся.
                  </p>
                  <button
                    disabled={busy}
                    onClick={() =>
                      void run(async () => {
                        const res = await api.respondDuel(duel.id, false);
                        await onSync(res);
                      })
                    }
                    className="comic-btn-red rounded-xl px-4 py-2 text-xs font-display"
                  >
                    ОТОЗВАТЬ ВЫЗОВ
                  </button>
                </>
              ) : (
                <>
                  <div className="font-display text-sm text-[#07060b] uppercase">
                    {foe.nickname} ВЫЗЫВАЕТ НА ДУЭЛЬ!
                  </div>
                  <div className="flex gap-2">
                    <button
                      disabled={busy || player.balance < duel.stake}
                      onClick={() =>
                        void run(async () => {
                          const res = await api.respondDuel(duel.id, true);
                          await onSync(res);
                        })
                      }
                      className="comic-btn-mint flex-1 rounded-xl py-2.5 text-xs font-display disabled:opacity-35"
                    >
                      {player.balance < duel.stake
                        ? `НУЖНО $${duel.stake}`
                        : `ПРИНЯТЬ (${duel.stake > 0 ? `$${duel.stake}` : "$0"})`}
                    </button>
                    <button
                      disabled={busy}
                      onClick={() =>
                        void run(async () => {
                          const res = await api.respondDuel(duel.id, false);
                          await onSync(res);
                        })
                      }
                      className="comic-btn-red rounded-xl px-4 py-2.5 text-xs font-display"
                    >
                      ОТКАЗ
                    </button>
                  </div>
                </>
              )}
            </div>
          )}

          {/* Active Combat Sticker Moves */}
          {duel.status === "active" && (
            <div className="space-y-2">
              {me.moved ? (
                <div className="comic-paper rounded-xl p-3.5 text-center space-y-2.5">
                  <div className="font-display text-xs text-[#0c7248]">
                    ПРИЁМ ЗАФИКСИРОВАН — ЖДЁМ {foe.nickname.toUpperCase()}...
                  </div>
                  {!foe.moved && (
                    <button
                      disabled={busy || !duel.can_force_timeout}
                      onClick={() =>
                        void run(async () => {
                          const res = await api.submitDuelMove(duel.id, "quick", true);
                          await onSync(res);
                        })
                      }
                      className="comic-btn-gold rounded-xl px-3.5 py-2 text-[11px] font-display disabled:opacity-45"
                    >
                      {duel.can_force_timeout
                        ? "АВТО-ХОД СОПЕРНИКА"
                        : `АВТО-ХОД ЧЕРЕЗ ${waitLeft}С`}
                    </button>
                  )}
                </div>
              ) : (
                <>
                  <div className="font-display text-[11px] uppercase text-[#ffbe3b]">
                    Выбери приём на {duel.round_num} раунд:
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    {MOVE_CARDS.map((mv) => {
                      const lowEnergy = me.energy < mv.cost;
                      return (
                        <button
                          key={mv.id}
                          disabled={busy || lowEnergy}
                          onClick={() =>
                            void run(async () => {
                              const res = await api.submitDuelMove(duel.id, mv.id, false);
                              await onSync(res);
                            })
                          }
                          className={`comic-btn rounded-xl p-2.5 text-left flex items-center gap-2.5 disabled:opacity-35 ${mv.cls}`}
                        >
                          <img
                            src={getGameIcon(mv.sticker)}
                            alt={mv.label}
                            className="w-10 h-10 object-contain comic-sticker shrink-0"
                          />
                          <div className="min-w-0">
                            <div className="font-display text-xs leading-tight">{mv.label}</div>
                            <div className="text-[10px] font-bold opacity-90 leading-snug mt-0.5">
                              {mv.hint}
                            </div>
                          </div>
                        </button>
                      );
                    })}
                  </div>
                </>
              )}
            </div>
          )}

          {/* Result Callout */}
          {duel.status === "finished" && (
            <div
              className={`rounded-xl p-3.5 text-center font-display text-sm ${
                duel.winner_id === player.telegram_id
                  ? "comic-btn-mint"
                  : duel.winner_id === null
                  ? "comic-paper"
                  : "comic-btn-red"
              }`}
            >
              {duel.winner_id === player.telegram_id
                ? `ПОБЕДА! ПРИЗ ${duel.stake > 0 ? `$${duel.stake * 2}` : "УВАЖЕНИЕ УЛИЦЫ"}`
                : duel.winner_id === null
                ? "БОЕВАЯ НИЧЬЯ!"
                : `ПОРАЖЕНИЕ — ПОБЕДИЛ ${foe.nickname.toUpperCase()}`}
            </div>
          )}

          {/* Live Combat Log */}
          <div className="comic-inset rounded-xl p-3 space-y-1.5">
            <div className="font-display text-[10px] uppercase text-[#a9a2b8]">
              Хроника схватки
            </div>
            <div className="max-h-36 overflow-y-auto space-y-1 text-[11px] leading-snug">
              {[...(duel.log ?? [])].reverse().map((line, i) => (
                <div
                  key={i}
                  className={`rounded-lg px-2.5 py-1.5 ${
                    i === 0
                      ? "comic-paper font-extrabold"
                      : "text-[#a9a2b8]"
                  }`}
                >
                  {line}
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
