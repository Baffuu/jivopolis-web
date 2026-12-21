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
    <div className="fixed inset-0 z-40 bg-black/80 backdrop-blur-sm flex items-end sm:items-center justify-center">
      <div className="w-full max-w-lg max-h-[88vh] comic-panel modal-pop rounded-t-3xl sm:rounded-3xl flex flex-col overflow-hidden">
        <div className="px-4 py-3.5 bg-[#120f1c] border-b-[2.5px] border-[#07060b] flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5 min-w-0">
            <span className="h-11 w-11 rounded-xl bg-[#241f35] border-2 border-[#ffbe3b] shadow-[2px_2px_0_#07060b] flex items-center justify-center text-2xl shrink-0">
              {encounter.emoji}
            </span>
            <div className="min-w-0">
              <span className="comic-tag bg-[#ef4459] px-2 py-0.5 text-[9px] font-display text-[#fff8f0]">
                <span>{encounter.badge}</span>
              </span>
              <h2 className="font-display text-base text-[#ffbe3b] uppercase truncate leading-tight mt-0.5">
                {encounter.title}
              </h2>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="tactile-btn h-9 w-9 rounded-xl bg-[#241f35] border-2 border-[#07060b] shadow-[2px_2px_0_#07060b] flex items-center justify-center text-[#fff7e6] shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-4 space-y-3 bg-[#14111e] overflow-y-auto">
          <div className="comic-paper rounded-2xl p-3.5 text-xs font-bold text-[#1a1526] leading-relaxed">
            {encounter.text}
          </div>

          {outcome ? (
            <div className="space-y-3">
              <div className="bubble-pop rounded-2xl bg-[#162d26] border-[2.5px] border-[#36c98e] shadow-[3px_3px_0_#07060b] p-4 space-y-1">
                <div className="font-display text-[10px] uppercase text-[#54e3a7]">
                  Итог встречи
                </div>
                <p className="text-xs font-bold text-[#f5ebd4] leading-relaxed">
                  {outcome}
                </p>
              </div>
              <button
                type="button"
                onClick={onClose}
                className="comic-btn-gold w-full rounded-xl py-2.5 text-xs font-display uppercase"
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
