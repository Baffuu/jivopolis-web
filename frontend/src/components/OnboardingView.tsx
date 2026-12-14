import { useState } from "react";
import { AlertTriangle, Gift, Lock, Sparkles } from "lucide-react";
import { getRacePortrait } from "../lib/art";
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
        className="w-full max-w-md lantern-panel rounded-3xl overflow-hidden modal-pop"
      >
        <div className="relative h-56 w-full overflow-hidden">
          <img
            src={getRacePortrait(selectedRace)}
            alt={activeRaceObj?.ru_name ?? "Житель"}
            className="h-full w-full object-cover object-center transition-all duration-300"
          />
          <div className="absolute inset-0 bg-gradient-to-t from-[#141824] via-[#141824]/35 to-black/25" />
          <div className="absolute top-3.5 left-4">
            <span className="rounded-xl bg-[#0e111a]/85 backdrop-blur border border-[#efb15c]/40 px-2.5 py-1 text-[10px] font-black uppercase tracking-widest text-[#ffd27d]">
              ★ Симулятор жизни
            </span>
          </div>
          <div className="absolute bottom-3.5 left-5 right-5 flex items-end justify-between gap-2">
            <div>
              <h1 className="font-display text-2xl font-extrabold text-[#f4efe6] drop-shadow">
                Живополис
              </h1>
              <div className="text-[11px] text-[#d6d0c4]">Выбери облик и войди в город</div>
            </div>
            <span className="rounded-xl bg-[#0e111a]/85 backdrop-blur px-3 py-1.5 text-xs font-extrabold text-[#f4efe6] border border-white/15">
              {activeRaceObj?.emoji} {activeRaceObj?.ru_name}
            </span>
          </div>
        </div>

        <div className="p-5 space-y-4">
          {inviterId && (
            <div className="rounded-xl bg-[#7ecba1]/12 border border-[#7ecba1]/30 px-3.5 py-2.5 flex items-center gap-2 text-xs text-[#7ecba1] font-semibold">
              <Gift className="w-4 h-4 shrink-0" />
              <span>Приглашение принято! Стартовый капитал: $100 вместо $50.</span>
            </div>
          )}

          <div>
            <div className="flex items-center justify-between gap-2 mb-2">
              <label className="block text-[11px] font-bold uppercase tracking-wider text-[#9aa0b4]">
                Выберите зверя
              </label>
              <span className="inline-flex items-center gap-1 rounded-full bg-rose-500/15 border border-rose-400/40 px-2.5 py-0.5 text-[10px] font-extrabold text-rose-200">
                <Lock className="w-2.5 h-2.5" />
                Выбор навсегда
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
                    className={`tactile-btn rounded-2xl overflow-hidden border transition ${
                      active
                        ? "border-[#efb15c] ring-2 ring-[#efb15c]/35 scale-[1.04]"
                        : "border-white/10 opacity-70 hover:opacity-100"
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
            <div className="rounded-2xl lantern-inset p-3.5 space-y-1">
              <div className="text-xs font-extrabold text-[#efb15c] flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5" />
                <span>{activeRaceObj.perk_title || activeRaceObj.ru_name}</span>
              </div>
              {activeRaceObj.perk_desc && (
                <div className="text-xs text-[#7ecba1] font-semibold">
                  {activeRaceObj.perk_desc}
                </div>
              )}
              {activeRaceObj.lore && (
                <p className="text-[11px] text-[#9aa0b4] italic leading-relaxed">
                  {activeRaceObj.lore}
                </p>
              )}
            </div>
          )}

          <div className="rounded-xl bg-amber-500/12 border border-amber-400/45 px-3.5 py-2.5 flex items-start gap-2.5 text-[11px] leading-snug text-amber-100">
            <AlertTriangle className="w-4 h-4 text-[#ffd27d] shrink-0 mt-0.5" />
            <div>
              <span className="font-extrabold text-[#ffd27d]">Важно: расу нельзя изменить!</span>{" "}
              Облик и бонус вида закрепляются в паспорте навсегда — смена расы после входа в город отключена.
            </div>
          </div>

          <div>
            <label className="block text-[11px] font-bold uppercase tracking-wider text-[#9aa0b4] mb-1.5">
              Имя в городе
            </label>
            <input
              type="text"
              maxLength={64}
              value={nickname}
              onChange={(e) => setNickname(e.target.value)}
              placeholder="Как вас называть?"
              className="w-full lantern-inset rounded-xl px-4 py-3 text-sm text-[#f4efe6] font-semibold focus:outline-none focus:border-[#efb15c]"
            />
          </div>

          {error && (
            <div className="rounded-xl bg-rose-500/15 border border-rose-500/30 px-3 py-2 text-xs text-rose-200">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="arcade-key-amber w-full rounded-xl disabled:opacity-60 font-extrabold py-3.5 text-sm flex items-center justify-center gap-2"
          >
            {submitting
              ? "Оформляем паспорт..."
              : `Выбрать ${activeRaceObj?.ru_name ?? "зверя"} и сойти на перрон`}
          </button>
        </div>
      </form>
    </div>
  );
}
