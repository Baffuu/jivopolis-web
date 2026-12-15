import { useState } from "react";
import { Gift, Lock } from "lucide-react";
import { getGameIcon, getRacePortrait } from "../lib/art";
import { RaceDef } from "../types/game";
import { getInviterFromStartParam, haptic } from "../lib/telegram";

interface Props {
  defaultName: string;
  races: RaceDef[];
  onRegister: (payload: {
    nickname: string;
    race: string;
    inviter_id?: number;
  }) => Promise<void>;
}

export function OnboardingView({ defaultName, races, onRegister }: Props) {
  const [nickname, setNickname] = useState(defaultName);
  const [selectedRace, setSelectedRace] = useState(races[0]?.emoji ?? "🐱");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inviterId = getInviterFromStartParam();

  const activeRaceObj = races.find((r) => r.emoji === selectedRace) ?? races[0];

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    haptic("medium");
    try {
      await onRegister({
        nickname: nickname.trim() || defaultName,
        race: selectedRace,
        inviter_id: inviterId,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка регистрации");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4">
      <form
        onSubmit={handleSubmit}
        className="w-full max-w-md comic-panel rounded-2xl overflow-hidden modal-pop"
      >
        {/* Dramatic Graphic-Novel Cover */}
        <div className="relative h-56 w-full overflow-hidden border-b-[3px] border-[#07060b]">
          <img
            src={getRacePortrait(selectedRace)}
            alt={activeRaceObj?.ru_name ?? "Житель"}
            className="h-full w-full object-cover object-center transition-all duration-300"
          />
          <div className="absolute inset-0 bg-gradient-to-t from-[#0e0c15] via-[#0e0c15]/30 to-black/20" />
          <div className="absolute top-3.5 left-4 flex items-center gap-2">
            <span className="comic-tag bg-[#f5ebd4] px-3 py-1 text-[10px] font-display text-[#07060b]">
              <span>ЖИВОПОЛИС · КОМИКС МИР</span>
            </span>
          </div>
          <div className="absolute top-3.5 right-4">
            <span className="comic-tag bg-[#ef4459] px-2.5 py-1 text-[10px] font-display text-[#fff8f0]">
              <span className="gap-1">
                <Lock className="w-2.5 h-2.5" /> НАВСЕГДА
              </span>
            </span>
          </div>
          <div className="absolute bottom-3.5 left-4 right-4 flex items-end justify-between gap-2">
            <div>
              <h1 className="font-display text-2xl sm:text-3xl text-[#f5ebd4] [text-shadow:2.5px_2.5px_0_#07060b]">
                ЛИЧНОЕ ДЕЛО
              </h1>
              <div className="text-[11px] font-bold text-[#ffbe3b] [text-shadow:1px_1px_0_#07060b]">
                Выбери героя и шагни в город
              </div>
            </div>
            <span className="comic-paper rounded-lg px-3 py-1 text-xs font-display">
              {activeRaceObj?.ru_name}
            </span>
          </div>
        </div>

        <div className="p-4 sm:p-5 space-y-4">
          {inviterId && (
            <div className="comic-btn-mint rounded-xl px-3.5 py-2.5 flex items-center gap-2 text-xs font-extrabold">
              <Gift className="w-4 h-4 shrink-0" />
              <span>Приглашение принято! На счету $100 вместо $50.</span>
            </div>
          )}

          <div>
            <div className="flex items-center justify-between gap-2 mb-2">
              <label className="font-display text-xs uppercase text-[#f5ebd4]">
                Выбери вид
              </label>
              <span className="text-[10px] font-extrabold text-[#ef4459] flex items-center gap-1">
                <Lock className="w-3 h-3" />
                Сменить после входа нельзя
              </span>
            </div>
            <div className="grid grid-cols-5 gap-2">
              {races.map((r) => {
                const active = selectedRace === r.emoji;
                return (
                  <button
                    key={r.key}
                    type="button"
                    onClick={() => {
                      haptic("light");
                      setSelectedRace(r.emoji);
                    }}
                    className={`rounded-xl overflow-hidden border-[2.5px] transition ${
                      active
                        ? "border-[#ffbe3b] shadow-[3px_3px_0_#07060b] -translate-y-1 scale-[1.04]"
                        : "border-[#07060b] opacity-65 hover:opacity-100"
                    }`}
                  >
                    <img
                      src={getRacePortrait(r.emoji)}
                      alt={r.ru_name}
                      className="aspect-square w-full object-cover"
                    />
                  </button>
                );
              })}
            </div>
          </div>

          {activeRaceObj && (
            <div className="comic-paper rounded-xl p-3.5 space-y-1">
              <div className="flex items-center justify-between gap-2">
                <div className="font-display text-xs text-[#07060b] uppercase">
                  {activeRaceObj.ru_name} · {activeRaceObj.perk_title}
                </div>
                <span className="rounded bg-[#07060b] px-1.5 py-0.5 text-[9px] font-bold text-[#ffbe3b]">
                  ТАЛАНТ
                </span>
              </div>
              {activeRaceObj.perk_desc && (
                <div className="text-xs font-extrabold text-[#0c7248]">
                  {activeRaceObj.perk_desc}
                </div>
              )}
              {activeRaceObj.lore && (
                <p className="text-[11px] font-medium text-[#3b344b] italic leading-snug">
                  «{activeRaceObj.lore}»
                </p>
              )}
            </div>
          )}

          {/* Bold Permanent-Choice Caution Stamp */}
          <div className="rounded-xl bg-[#ef4459]/18 border-[2px] border-[#ef4459] px-3 py-2.5 flex items-center gap-2.5 text-[11px] leading-snug text-[#fff0f2]">
            <img
              src={getGameIcon("police_siren")}
              alt="Внимание"
              className="w-8 h-8 object-contain comic-sticker shrink-0"
            />
            <div>
              <span className="font-display text-[#ffbe3b] uppercase">
                Важно: выбор окончательный!
              </span>{" "}
              Облик и бонус вида закрепляются в паспорте навсегда.
            </div>
          </div>

          <div>
            <label className="block font-display text-xs uppercase text-[#a9a2b8] mb-1.5">
              Прозвище в городе
            </label>
            <input
              type="text"
              maxLength={64}
              value={nickname}
              onChange={(e) => setNickname(e.target.value)}
              placeholder="Как тебя зовут?"
              className="w-full comic-inset rounded-xl px-4 py-3 text-sm text-[#f5ebd4] font-bold focus:outline-none focus:border-[#ffbe3b]"
            />
          </div>

          {error && (
            <div className="comic-btn-red rounded-xl px-3 py-2 text-xs font-bold">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="comic-btn-gold w-full rounded-xl disabled:opacity-60 font-display py-3 text-sm flex items-center justify-center gap-2.5"
          >
            <img
              src={getGameIcon("city_tram")}
              alt=""
              className="w-6 h-6 object-contain comic-sticker"
            />
            <span>
              {submitting
                ? "ОФОРМЛЯЕМ БИЛЕТ..."
                : `ВОЙТИ КАК ${activeRaceObj?.ru_name?.toUpperCase() ?? "ГЕРОЙ"}`}
            </span>
          </button>
        </div>
      </form>
    </div>
  );
}
