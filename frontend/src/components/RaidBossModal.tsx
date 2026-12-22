import { useState } from "react";
import { Shield, Swords, X, Zap } from "lucide-react";
import { api } from "../lib/api";
import { playSfx } from "../lib/sounds";
import { haptic } from "../lib/telegram";
import { CombatMove, Player, RaidBossInfo } from "../types/game";

interface Props {
  player: Player;
  raid: RaidBossInfo;
  onUpdateRaid: (next: RaidBossInfo) => void;
  onSync: (res: { player: Player; events: string[] }) => void;
  onNotify: (msg: string) => void;
  onClose: () => void;
}

const MOVES: { id: CombatMove; label: string; hint: string; cls: string }[] = [
  { id: "quick", label: "Быстрый", hint: "42–68 · -4 HP", cls: "bg-sky-500/15 border-sky-400/35 text-sky-200" },
  { id: "heavy", label: "Выпад", hint: "75–115 · -9 HP", cls: "bg-rose-500/15 border-rose-400/35 text-rose-200" },
  { id: "trick", label: "Финт", hint: "55–130 · -6 HP", cls: "bg-amber-500/15 border-amber-400/35 text-amber-200" },
  { id: "guard", label: "Блок-удар", hint: "32–52 · 0 HP", cls: "bg-emerald-500/15 border-emerald-400/35 text-emerald-200" },
];

export function RaidBossModal({
  player,
  raid,
  onUpdateRaid,
  onSync,
  onNotify,
  onClose,
}: Props) {
  const [busy, setBusy] = useState(false);
  const hpPct = Math.max(0, Math.min(100, Math.round((raid.hp / Math.max(1, raid.max_hp)) * 100)));

  const hit = async (move: CombatMove) => {
    setBusy(true);
    haptic("heavy");
    try {
      const res = await api.attackRaidBoss(move);
      onUpdateRaid(res.raid);
      playSfx(res.raid.defeated ? "win" : "hit");
      onSync({ player: res.player, events: res.events });
    } catch (err) {
      playSfx("error");
      onNotify(err instanceof Error ? err.message : "Ошибка удара");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-40 bg-black/75 backdrop-blur-sm flex items-end sm:items-center justify-center">
      <div className="w-full max-w-lg max-h-[88vh] bg-[#14111e] border border-white/10 shadow-2xl modal-pop rounded-t-3xl sm:rounded-3xl flex flex-col overflow-hidden">
        <div className="px-4 py-3.5 bg-[#100e17] border-b border-white/[0.08] flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5 min-w-0">
            <span className="h-10 w-10 rounded-xl bg-rose-500/15 border border-rose-400/30 flex items-center justify-center text-2xl shrink-0">
              {raid.emoji}
            </span>
            <div className="min-w-0">
              <h2 className="text-base font-semibold text-[#f5ebd4] truncate">{raid.name}</h2>
              <p className="text-[11px] text-[#a9a2b8] truncate">
                Рейд-босс · {raid.place} · Попыток: {raid.hits_left}/{raid.max_hits}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="h-8 w-8 rounded-xl bg-white/[0.06] hover:bg-white/[0.12] flex items-center justify-center text-[#f5ebd4] shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-3.5">
          <div className="soft-card rounded-2xl p-3.5 space-y-2">
            <div className="flex items-center justify-between text-xs">
              <span className="text-[#f5ebd4] font-semibold">
                {raid.defeated ? "Побеждён!" : "Общее здоровье"}
              </span>
              <span className="font-mono-num text-rose-300 font-bold">
                {raid.hp} / {raid.max_hp} HP
              </span>
            </div>
            <div className="h-2.5 bg-white/10 rounded-full overflow-hidden">
              <div
                className="h-full bg-gradient-to-r from-[#ef4459] to-[#ffbe3b] rounded-full transition-all duration-300"
                style={{ width: `${hpPct}%` }}
              />
            </div>
            <div className="flex items-center justify-between text-[11px] text-[#a9a2b8]">
              <span>Ваш урон: <b className="text-[#ffcf56] font-mono-num">{raid.my_damage}</b></span>
              <span>Ваше HP: <b className="text-[#54e3a7] font-mono-num">{player.health}</b></span>
            </div>
          </div>

          {!raid.defeated && (
            <div className="grid grid-cols-2 gap-2">
              {MOVES.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  disabled={busy || raid.hits_left <= 0 || player.health < 15}
                  onClick={() => void hit(m.id)}
                  className={`rounded-2xl border p-3 text-left transition active:scale-[0.98] disabled:opacity-35 ${m.cls}`}
                >
                  <div className="flex items-center gap-1.5 text-xs font-semibold">
                    {m.id === "guard" ? <Shield className="w-3.5 h-3.5" /> : m.id === "trick" ? <Zap className="w-3.5 h-3.5" /> : <Swords className="w-3.5 h-3.5" />}
                    <span>{m.label}</span>
                  </div>
                  <div className="text-[10px] opacity-80 mt-0.5 font-mono-num">{m.hint}</div>
                </button>
              ))}
            </div>
          )}

          {raid.leaderboard.length > 0 && (
            <div className="soft-card rounded-2xl p-3 space-y-1.5">
              <div className="text-[11px] font-semibold text-[#ffcf56]">Топ урона</div>
              {raid.leaderboard.slice(0, 5).map((row, idx) => (
                <div key={row.user_id} className="flex items-center justify-between text-xs">
                  <span className="text-[#f5ebd4] truncate">
                    {idx + 1}. {row.race} {row.nickname}
                  </span>
                  <span className="font-mono-num text-[#54e3a7] shrink-0">{row.damage}</span>
                </div>
              ))}
            </div>
          )}

          {raid.log.length > 0 && (
            <div className="space-y-1 text-[11px] text-[#a9a2b8]">
              {raid.log.slice(-4).reverse().map((line, i) => (
                <div key={i} className="rounded-xl bg-white/[0.03] px-3 py-1.5">{line}</div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
