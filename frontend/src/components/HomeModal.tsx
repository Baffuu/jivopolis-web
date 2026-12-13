import { useState } from "react";
import { BedDouble, ChefHat, Hammer, Home, Sparkles, X } from "lucide-react";
import { HomeInfo, Player } from "../types/game";
import { haptic } from "../lib/telegram";

interface Props {
  player: Player;
  home: HomeInfo;
  onClose: () => void;
  onBuildHome: (mode: "cash" | "materials") => Promise<void>;
  onRestHome: () => Promise<void>;
  onCookHome: (recipeKey: string) => Promise<void>;
}

export function HomeModal({
  player,
  home,
  onClose,
  onBuildHome,
  onRestHome,
  onCookHome,
}: Props) {
  const [busy, setBusy] = useState(false);

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    haptic("medium");
    try {
      await fn();
    } finally {
      setBusy(false);
    }
  };

  const nextTier = home.next_tier;
  const canUseMaterials =
    !!nextTier &&
    Object.entries(nextTier.materials).every(
      ([k, req]) => (home.materials_owned[k] ?? 0) >= req
    );

  return (
    <div className="fixed inset-0 z-40 bg-black/80 backdrop-blur-sm flex items-end sm:items-center justify-center">
      <div className="w-full max-w-lg max-h-[88vh] lantern-panel rounded-t-3xl sm:rounded-3xl flex flex-col overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4 border-b border-white/[0.08]">
          <div>
            <h2 className="font-display text-lg font-bold text-[#f4efe6] flex items-center gap-2">
              <Home className="w-4 h-4 text-[#efb15c]" />
              <span>{home.owned ? home.level_name : "Свой дом в Живополисе"}</span>
            </h2>
            <p className="text-[11px] text-[#9aa0b4]">
              {home.owned
                ? `Адрес: ${home.district}, д. ${home.address} · Ур. ${home.level}/3`
                : `Построить в текущем районе: ${player.current_place}`}
            </p>
          </div>
          <button
            onClick={onClose}
            className="tactile-btn h-9 w-9 rounded-full bg-white/5 hover:bg-white/10 flex items-center justify-center text-[#9aa0b4]"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {home.owned && (
            <>
              {!home.at_home && (
                <div className="rounded-2xl bg-amber-400/10 border border-amber-300/30 p-3 text-xs text-amber-200">
                  Вы сейчас на остановке «{player.current_place}». Чтобы отдохнуть или готовить на плите, вернитесь в «{home.district}».
                </div>
              )}

              {/* Bed Rest */}
              <div className="rounded-2xl lantern-inset p-4 flex items-center justify-between gap-3">
                <div>
                  <div className="text-sm font-bold text-[#f4efe6] flex items-center gap-1.5">
                    <BedDouble className="w-4 h-4 text-[#7ecba1]" />
                    <span>Отдохнуть дома</span>
                  </div>
                  <div className="text-[11px] text-[#9aa0b4]">
                    Восстанавливает +{home.rest_hp} ❤️ бесплатно (перерыв 20 мин.)
                  </div>
                </div>
                <button
                  disabled={busy || !home.at_home || home.rest_cooldown > 0 || player.health >= 100}
                  onClick={() => void run(onRestHome)}
                  className="tactile-btn shrink-0 rounded-xl bg-[#7ecba1] disabled:opacity-35 text-[#0e1017] font-extrabold px-3.5 py-2 text-xs"
                >
                  {home.rest_cooldown > 0
                    ? `${Math.ceil(home.rest_cooldown / 60)}м`
                    : player.health >= 100
                    ? "100 HP"
                    : "Поспать"}
                </button>
              </div>

              {/* Home Kitchen */}
              <div className="space-y-2">
                <div className="text-xs font-bold uppercase tracking-wider text-[#9aa0b4] flex items-center gap-1.5">
                  <ChefHat className="w-3.5 h-3.5 text-[#efb15c]" />
                  <span>Кухня и плита</span>
                </div>
                {home.recipes.map((r) => (
                  <div
                    key={r.key}
                    className="rounded-2xl lantern-inset p-3.5 flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <div className="text-sm font-bold text-[#f4efe6]">
                        {r.output_emoji} {r.title} ×{r.output_qty}
                      </div>
                      <div className="text-[11px] text-[#9aa0b4]">{r.desc}</div>
                      <div className="flex flex-wrap gap-1.5 mt-1.5">
                        {r.ingredients.map((ing) => (
                          <span
                            key={ing.item_key}
                            className={`text-[10px] rounded px-1.5 py-0.5 font-mono-num ${
                              ing.have >= ing.need
                                ? "bg-[#7ecba1]/15 text-[#7ecba1]"
                                : "bg-rose-500/15 text-rose-300"
                            }`}
                          >
                            {ing.emoji} {ing.ru_name}: {ing.have}/{ing.need}
                          </span>
                        ))}
                      </div>
                    </div>
                    <button
                      disabled={busy || !home.at_home || !r.can_cook}
                      onClick={() => void run(() => onCookHome(r.key))}
                      className="tactile-btn shrink-0 rounded-xl bg-[#efb15c] disabled:opacity-35 text-[#0e1017] font-extrabold px-3 py-2 text-xs"
                    >
                      Готовить
                    </button>
                  </div>
                ))}
              </div>
            </>
          )}

          {/* Build / Upgrade Section */}
          {nextTier ? (
            <div className="rounded-2xl lantern-inset p-4 space-y-3 border border-[#efb15c]/25">
              <div className="flex items-center justify-between">
                <div className="text-sm font-bold text-[#efb15c] flex items-center gap-1.5">
                  <Hammer className="w-4 h-4" />
                  <span>
                    {home.owned ? `Улучшить до «${nextTier.name}»` : `Построить «${nextTier.name}»`}
                  </span>
                </div>
                <span className="text-[11px] font-bold text-[#7ecba1]">
                  +{nextTier.rest_hp} ❤️ сон
                </span>
              </div>
              <p className="text-xs text-[#9aa0b4]">
                Стройматериалы продаются на 1-м этаже ТЦ Максимдом (Площадь Максима), либо можно оплатить подряд деньгами.
              </p>
              <div className="flex flex-wrap gap-2 text-[11px]">
                {Object.entries(nextTier.materials).map(([mat, req]) => {
                  const have = home.materials_owned[mat] ?? 0;
                  const label = mat === "brick" ? "🧱 Кирпичи" : mat === "window" ? "🪟 Окна" : "🚪 Двери";
                  return (
                    <span
                      key={mat}
                      className={`rounded-lg px-2 py-1 font-mono-num ${
                        have >= req ? "bg-[#7ecba1]/15 text-[#7ecba1]" : "bg-white/5 text-[#d6d0c4]"
                      }`}
                    >
                      {label}: {have}/{req}
                    </span>
                  );
                })}
              </div>
              <div className="flex gap-2">
                <button
                  disabled={busy || !canUseMaterials}
                  onClick={() => void run(() => onBuildHome("materials"))}
                  className="tactile-btn flex-1 rounded-xl bg-[#7ecba1] disabled:opacity-35 text-[#0e1017] font-extrabold py-2.5 text-xs"
                >
                  Из материалов
                </button>
                <button
                  disabled={busy || player.balance < nextTier.cash_cost}
                  onClick={() => void run(() => onBuildHome("cash"))}
                  className="tactile-btn flex-1 rounded-xl bg-[#efb15c] disabled:opacity-35 text-[#0e1017] font-extrabold py-2.5 text-xs font-mono-num"
                >
                  За ${nextTier.cash_cost}
                </button>
              </div>
            </div>
          ) : (
            <div className="rounded-2xl bg-[#7ecba1]/10 border border-[#7ecba1]/30 p-3.5 text-xs text-[#7ecba1] flex items-center gap-2 font-bold">
              <Sparkles className="w-4 h-4" />
              <span>Ваш особняк построен на максимум (бонус +1 порция при готовке)!</span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
