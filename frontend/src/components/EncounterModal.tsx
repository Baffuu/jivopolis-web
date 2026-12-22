import { useState } from "react";
import { Sparkles, X } from "lucide-react";
import { StreetEncounter } from "../types/game";
import { playSfx } from "../lib/sounds";
import { haptic } from "../lib/telegram";

interface Props {
  encounter: StreetEncounter;
  playerBalance: number;
  playerRace: string;
  onResolve: (choiceId: string) => Promise<string | null>;
  onClose: () => void;
}

export function EncounterModal({
  encounter,
  playerBalance,
  playerRace,
  onResolve,
  onClose,
}: Props) {
  const [busy, setBusy] = useState<string | null>(null);
  const [outcome, setOutcome] = useState<string | null>(null);

  const choose = async (choiceId: string) => {
    setBusy(choiceId);
    haptic("medium");
    try {
      const resText = await onResolve(choiceId);
      if (resText) {
        setOutcome(resText);
        playSfx("event");
      }
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="fixed inset-0 z-40 bg-black/75 backdrop-blur-sm flex items-end sm:items-center justify-center">
      <div className="w-full max-w-lg max-h-[88vh] bg-[#14111e] border border-white/10 shadow-2xl modal-pop rounded-t-3xl sm:rounded-3xl flex flex-col overflow-hidden">
        <div className="px-4 py-3.5 bg-[#100e17] border-b border-white/[0.08] flex items-center justify-between gap-2">
          <div className="flex items-center gap-3 min-w-0">
            <span className="h-10 w-10 rounded-xl bg-white/[0.06] border border-white/10 flex items-center justify-center text-xl shrink-0">
              {encounter.emoji}
            </span>
            <div className="min-w-0">
              <div className="text-[10px] font-medium text-[#ffcf56] uppercase tracking-wide">
                {encounter.badge}
              </div>
              <h2 className="text-base font-semibold text-[#f5ebd4] truncate leading-tight">
                {encounter.title}
              </h2>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="h-8 w-8 rounded-xl bg-white/[0.06] hover:bg-white/[0.12] flex items-center justify-center text-[#f5ebd4] shrink-0 transition"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-4 space-y-3 bg-[#14111e] overflow-y-auto">
          <div className="soft-card rounded-2xl p-3.5 text-sm text-[#e8dfc8] leading-relaxed">
            {encounter.text}
          </div>

          {outcome ? (
            <div className="space-y-3">
              <div className="rounded-2xl bg-[#36c98e]/12 border border-[#36c98e]/35 p-4 space-y-1">
                <div className="text-[11px] font-semibold text-[#54e3a7]">
                  Итог встречи
                </div>
                <p className="text-sm text-[#f5ebd4] leading-relaxed">
                  {outcome}
                </p>
              </div>
              <button
                type="button"
                onClick={onClose}
                className="w-full rounded-xl bg-[#ffbe3b] text-[#0c0a12] py-2.5 text-sm font-bold"
              >
                Вернуться на улицу
              </button>
            </div>
          ) : (
            <div className="space-y-2">
              <div className="text-[10px] font-display uppercase text-[#a9a2b8]">
                Как поступишь?
              </div>
              {encounter.choices.map((ch) => {
                const needCash = ch.cost ?? 0;
                const cantAfford = needCash > 0 && playerBalance < needCash;
                const matchesRace = Boolean(ch.race_bonus && ch.race_bonus === playerRace);
                return (
                  <button
                    key={ch.id}
                    type="button"
                    disabled={Boolean(busy) || cantAfford}
                    onClick={() => void choose(ch.id)}
                    className={`w-full rounded-xl p-3 text-left transition disabled:opacity-40 space-y-1 ${
                      matchesRace
                        ? "comic-btn bg-gradient-to-r from-[#2c233f] to-[#173028] text-[#f5ebd4] !border-[#36c98e]"
                        : "comic-btn bg-[#221d33] hover:bg-[#2d2642] text-[#f5ebd4]"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-display text-xs leading-snug">{ch.label}</span>
                      {ch.race_label && (
                        <span
                          className={`comic-tag px-1.5 py-0.5 text-[9px] font-display shrink-0 ${
                            matchesRace
                              ? "bg-[#36c98e] text-[#07120d]"
                              : "bg-[#1a1626] text-[#a9a2b8]"
                          }`}
                        >
                          <span className="gap-0.5">
                            {matchesRace && <Sparkles className="w-2.5 h-2.5" />}
                            {ch.race_label}
                          </span>
                        </span>
                      )}
                    </div>
                    <div className="text-[10px] font-bold text-[#ffbe3b]">
                      {cantAfford ? `Не хватает $${needCash}` : ch.hint}
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
