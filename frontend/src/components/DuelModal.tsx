import { useEffect, useState } from "react";
import { Check, Clock, Flame, Swords, Trophy, X, Zap } from "lucide-react";
import { api } from "../lib/api";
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
  cost: number;
  hint: string;
  tone: string;
}[] = [
  {
    id: "quick",
    label: "👊 Быстрый",
    cost: 0,
    hint: "+1⚡ · Сбивает Финт",
    tone: "bg-sky-500/20 border-sky-400/40 text-sky-200",
  },
  {
    id: "heavy",
    label: "🔥 Выпад",
    cost: 2,
    hint: "-2⚡ · Пробивает Блок",
    tone: "bg-rose-500/20 border-rose-400/40 text-rose-200",
  },
  {
    id: "guard",
    label: "🛡 Блок",
    cost: 0,
    hint: "+2⚡ +6❤️ · Контрит Быстрый",
    tone: "bg-emerald-500/20 border-emerald-400/40 text-emerald-200",
  },
  {
    id: "trick",
    label: "🦊 Финт",
    cost: 1,
    hint: "-1⚡ · Уворот+крит по Выпаду",
    tone: "bg-amber-500/20 border-amber-400/40 text-amber-200",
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

  // Auto-poll live duel every 2.5s while open
  useEffect(() => {
    const id = window.setInterval(() => {
      void onRefreshDuels();
    }, 2500);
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
    <div className="fixed inset-0 z-40 bg-black/82 backdrop-blur-md flex items-end sm:items-center justify-center">
      <div className="w-full max-w-lg max-h-[90vh] lantern-panel modal-pop rounded-t-3xl sm:rounded-3xl flex flex-col overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-white/[0.08]">
          <div className="min-w-0">
            <h2 className="font-display text-lg font-extrabold text-[#f4efe6] flex items-center gap-2">
              <Swords className="w-4 h-4 text-[#efb15c]" />
              <span>Уличная дуэль · «{duel.place}»</span>
            </h2>
            <div className="text-[11px] font-mono-num text-[#7ecba1]">
              {duel.stake > 0 ? `Банк: $${duel.stake * 2} ($${duel.stake} на бойца)` : "Товарищеский спарринг ($0)"}
              {duel.status === "active" && ` · Раунд ${duel.round_num}`}
            </div>
          </div>
          <button
            onClick={onClose}
            className="arcade-key h-9 w-9 rounded-xl bg-[#202638] border border-white/15 flex items-center justify-center text-[#9aa0b4] shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-3.5">
          {/* Fighters Face-Off */}
          <div className="grid grid-cols-2 gap-2.5">
            {[
              { tag: "ВЫ", fighter: me, pct: mePct, self: true },
              { tag: "СОПЕРНИК", fighter: foe, pct: foePct, self: false },
            ].map(({ tag, fighter, pct, self }) => (
              <div
                key={fighter.telegram_id}
                className={`rounded-2xl lantern-inset p-3 space-y-2 border ${
                  self ? "border-[#7ecba1]/35" : "border-rose-400/30"
                }`}
              >
                <div className="flex items-center justify-between gap-1 text-[9px] font-black uppercase tracking-wider">
                  <span className={self ? "text-[#7ecba1]" : "text-rose-300"}>{tag}</span>
                  {duel.status === "active" && (
                    <span
                      className={`inline-flex items-center gap-0.5 ${
                        fighter.moved ? "text-[#7ecba1]" : "text-[#9aa0b4]"
                      }`}
                    >
                      {fighter.moved ? <Check className="w-3 h-3" /> : <Clock className="w-2.5 h-2.5" />}
                      {fighter.moved ? "Ход готов" : "Думает"}
                    </span>
                  )}
                </div>

                <div className="flex items-center gap-2 min-w-0">
                  <PlayerAvatar
                    race={fighter.race}
                    alt={fighter.nickname}
                    sizeClass="h-10 w-10"
                    roundedClass="rounded-xl"
                    borderClass="border border-white/15"
                  />
                  <div className="min-w-0">
                    <div className="text-xs font-extrabold text-[#f4efe6] truncate">
                      {fighter.nickname}
                    </div>
                    <div className="text-[10px] font-mono-num text-[#ffd27d] flex items-center gap-1">
                      <Zap className="w-3 h-3" />
                      <span>Энергия: {fighter.energy}/5</span>
                    </div>
                  </div>
                </div>

                <div className="space-y-1">
                  <div className="flex items-center justify-between text-[10px] font-mono-num">
                    <span className="text-[#9aa0b4]">HP</span>
                    <span className="font-bold text-[#f4efe6]">
                      {fighter.hp}/{fighter.max_hp}
                    </span>
                  </div>
                  <div className="h-2 rounded-full bg-white/10 overflow-hidden">
                    <div
                      className={`h-full rounded-full transition-all duration-300 ${
                        self ? "bg-[#7ecba1]" : "bg-rose-400"
                      }`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>
              </div>
            ))}
          </div>

          {/* Pending Invite Actions */}
          {duel.status === "pending" && (
            <div className="rounded-2xl bg-amber-500/10 border border-amber-400/35 p-4 space-y-3 text-center">
              {isChallenger ? (
                <>
                  <div className="text-xs font-bold text-[#ffd27d]">
                    ⏳ Ждём ответа от {foe.nickname}…
                  </div>
                  <p className="text-[11px] text-[#9aa0b4]">
                    Боец должен быть рядом на «{duel.place}». Вызов можно отозвать (ставка вернётся).
                  </p>
                  <button
                    disabled={busy}
                    onClick={() =>
                      void run(async () => {
                        const res = await api.respondDuel(duel.id, false);
                        await onSync(res);
                      })
                    }
                    className="arcade-key rounded-xl bg-rose-500/20 border border-rose-400/35 px-4 py-2 text-xs font-bold text-rose-200"
                  >
                    Отозвать вызов
                  </button>
                </>
              ) : (
                <>
                  <div className="text-sm font-extrabold text-[#ffd27d]">
                    ⚔️ {foe.nickname} вызывает вас на дуэль!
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
                      className="arcade-key-mint flex-1 rounded-xl py-2.5 text-xs font-extrabold disabled:opacity-35"
                    >
                      {player.balance < duel.stake
                        ? `Не хватает $${duel.stake}`
                        : `Принять бой (${duel.stake > 0 ? `$${duel.stake}` : "Бесплатно"})`}
                    </button>
                    <button
                      disabled={busy}
                      onClick={() =>
                        void run(async () => {
                          const res = await api.respondDuel(duel.id, false);
                          await onSync(res);
                        })
                      }
                      className="arcade-key rounded-xl bg-rose-500/20 border border-rose-400/35 px-4 py-2.5 text-xs font-bold text-rose-200"
                    >
                      Отказаться
                    </button>
                  </div>
                </>
              )}
            </div>
          )}

          {/* Active Tactical Combat Controls */}
          {duel.status === "active" && (
            <div className="space-y-2.5">
              {me.moved ? (
                <div className="rounded-2xl lantern-inset p-4 text-center space-y-2.5 border border-[#7ecba1]/30">
                  <div className="text-xs font-extrabold text-[#7ecba1]">
                    ✓ Ваш приём выбран — ожидаем ход {foe.nickname}…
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
                      className="arcade-key rounded-xl bg-[#202638] border border-white/15 px-3.5 py-2 text-[11px] font-bold text-[#ffd27d] disabled:opacity-45"
                    >
                      {duel.can_force_timeout
                        ? "⏱ Соперник задумался — завершить раунд авто-ходом"
                        : `Авто-ход откроется через ${waitLeft}с`}
                    </button>
                  )}
                </div>
              ) : (
                <div className="space-y-2">
                  <div className="text-[11px] font-bold uppercase tracking-wider text-[#efb15c] flex items-center gap-1.5">
                    <Flame className="w-3.5 h-3.5" />
                    <span>Выберите приём на {duel.round_num} раунд:</span>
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
                          className={`arcade-key rounded-2xl border p-3 text-left disabled:opacity-35 ${mv.tone}`}
                        >
                          <div className="text-xs font-extrabold">{mv.label}</div>
                          <div className="text-[10px] opacity-85 mt-0.5">{mv.hint}</div>
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Result Banner when Finished */}
          {duel.status === "finished" && (
            <div
              className={`rounded-2xl p-3.5 text-center space-y-1 border ${
                duel.winner_id === player.telegram_id
                  ? "bg-[#7ecba1]/15 border-[#7ecba1]/40 text-[#9ce6bd]"
                  : duel.winner_id === null
                  ? "bg-white/5 border-white/15 text-[#ffd27d]"
                  : "bg-rose-500/15 border-rose-400/35 text-rose-200"
              }`}
            >
              <div className="text-sm font-extrabold flex items-center justify-center gap-1.5">
                <Trophy className="w-4 h-4" />
                <span>
                  {duel.winner_id === player.telegram_id
                    ? `Победа! Вы забрали ${duel.stake > 0 ? `$${duel.stake * 2}` : "уважение района"}`
                    : duel.winner_id === null
                    ? "Боевая ничья!"
                    : `Поражение — победил ${foe.nickname}`}
                </span>
              </div>
            </div>
          )}

          {/* Live Combat Log */}
          <div className="rounded-2xl lantern-inset p-3 space-y-1.5">
            <div className="text-[10px] font-bold uppercase tracking-wider text-[#9aa0b4]">
              Хроника боя
            </div>
            <div className="max-h-40 overflow-y-auto space-y-1 text-[11px] leading-snug">
              {[...(duel.log ?? [])].reverse().map((line, i) => (
                <div
                  key={i}
                  className={`rounded-lg px-2.5 py-1.5 ${
                    i === 0 ? "bg-white/[0.06] text-[#f4efe6] font-semibold" : "text-[#9aa0b4]"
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
