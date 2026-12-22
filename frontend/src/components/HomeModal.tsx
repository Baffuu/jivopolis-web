import { useEffect, useState } from "react";
import { BedDouble, ChefHat, Hammer, Sparkles, Sprout, X } from "lucide-react";
import { api } from "../lib/api";
import { getGameIcon } from "../lib/art";
import { GardenInfo, HomeInfo, Player } from "../types/game";
import { playSfx } from "../lib/sounds";
import { haptic } from "../lib/telegram";

interface Props {
  player: Player;
  home: HomeInfo;
  onClose: () => void;
  onBuildHome: (mode: "cash" | "materials") => Promise<void>;
  onRestHome: () => Promise<void>;
  onCookHome: (recipeKey: string) => Promise<void>;
  onBuyDecor?: (decorKey: string, mode: "cash" | "materials") => Promise<void>;
  onLightPlayerSync?: (player: Player, events?: string[]) => void;
  onNotify?: (msg: string) => void;
}

export function HomeModal({
  player,
  home,
  onClose,
  onBuildHome,
  onRestHome,
  onCookHome,
  onBuyDecor,
  onLightPlayerSync,
  onNotify,
}: Props) {
  const [busy, setBusy] = useState(false);
  const [garden, setGarden] = useState<GardenInfo | null>(null);

  useEffect(() => {
    void api.getGarden().then(setGarden).catch(() => {});
  }, []);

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
    <div className="fixed inset-0 z-40 bg-black/75 backdrop-blur-sm flex items-end sm:items-center justify-center">
      <div className="w-full max-w-lg max-h-[88vh] bg-[#14111e] border border-white/10 shadow-2xl modal-pop rounded-t-3xl sm:rounded-3xl flex flex-col overflow-hidden">
        <div className="flex items-center justify-between px-4 py-3.5 bg-[#100e17] border-b border-white/[0.08]">
          <div className="flex items-center gap-2.5 min-w-0">
            <img
              src={getGameIcon("home_key")}
              alt=""
              className="h-9 w-9 object-contain shrink-0"
            />
            <div className="min-w-0">
              <h2 className="text-base font-semibold text-[#f5ebd4] truncate leading-tight">
                {home.owned ? home.level_name : "Свой дом"}
              </h2>
              <p className="text-[11px] text-[#a9a2b8] truncate">
                {home.owned
                  ? `${home.district}, д. ${home.address} · Ур. ${home.level}/3`
                  : `Построить в «${player.current_place}»`}
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="h-8 w-8 rounded-xl bg-white/[0.06] hover:bg-white/[0.12] flex items-center justify-center text-[#f5ebd4] shrink-0 transition"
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
              <div className="rounded-2xl comic-inset p-4 flex items-center justify-between gap-3">
                <div>
                  <div className="text-sm font-bold text-[#f4efe6] flex items-center gap-1.5">
                    <BedDouble className="w-4 h-4 text-[#7ecba1]" />
                    <span>Отдохнуть дома</span>
                  </div>
                  <div className="text-[11px] text-[#9aa0b4]">
                    Восстанавливает +{home.rest_hp} ❤️ бесплатно (перерыв {home.rest_interval_minutes ?? 20} мин.)
                  </div>
                </div>
                <button
                  disabled={busy || !home.at_home || home.rest_cooldown > 0 || player.health >= 100}
                  onClick={() => void run(onRestHome)}
                  className="arcade-key-mint shrink-0 rounded-xl disabled:opacity-35 px-3.5 py-2 text-xs"
                >
                  {home.rest_cooldown > 0
                    ? `${Math.ceil(home.rest_cooldown / 60)}м`
                    : player.health >= 100
                    ? "100 HP"
                    : "Поспать"}
                </button>
              </div>

              {/* Home Decor Upgrades */}
              {(home.decor?.length ?? 0) > 0 && onBuyDecor && (
                <div className="space-y-2">
                  <div className="text-xs font-bold uppercase tracking-wider text-[#9aa0b4] flex items-center gap-1.5">
                    <Sparkles className="w-3.5 h-3.5 text-[#54e3a7]" />
                    <span>Декор и уют дома</span>
                  </div>
                  <div className="grid grid-cols-1 gap-2">
                    {(home.decor ?? []).map((d) => {
                      const hasMats = Object.entries(d.materials).every(
                        ([k, req]) => (home.materials_owned[k] ?? 0) >= req
                      );
                      const matLabels: Record<string, string> = {
                        brick: "🧱 Кирпич",
                        window: "🪟 Окно",
                        door: "🚪 Дверь",
                        iron: "⛓ Железо",
                        cobble: "🪨 Камень",
                      };
                      return (
                        <div
                          key={d.key}
                          className={`rounded-2xl p-3 border-[2px] border-[#07060b] space-y-2 ${
                            d.owned ? "bg-[#152d25]" : "comic-inset"
                          }`}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div className="min-w-0">
                              <div className="text-xs font-extrabold text-[#f4efe6]">{d.name}</div>
                              <div className="text-[11px] font-semibold text-[#54e3a7]">{d.perk}</div>
                            </div>
                            {d.owned && (
                              <span className="comic-tag bg-[#36c98e] px-2 py-0.5 text-[9px] font-display text-[#07120d] shrink-0">
                                <span>УСТАНОВЛЕНО</span>
                              </span>
                            )}
                          </div>
                          {!d.owned && (
                            <>
                              <div className="flex flex-wrap gap-1.5 text-[10px]">
                                {Object.entries(d.materials).map(([k, req]) => {
                                  const have = home.materials_owned[k] ?? 0;
                                  return (
                                    <span
                                      key={k}
                                      className={`rounded px-1.5 py-0.5 font-mono-num ${
                                        have >= req
                                          ? "bg-[#36c98e]/20 text-[#7be4ba]"
                                          : "bg-black/35 text-[#a9a2b8]"
                                      }`}
                                    >
                                      {matLabels[k] ?? k}: {have}/{req}
                                    </span>
                                  );
                                })}
                              </div>
                              <div className="flex gap-2">
                                <button
                                  type="button"
                                  disabled={busy || !hasMats}
                                  onClick={() => void run(() => onBuyDecor(d.key, "materials"))}
                                  className="comic-btn-mint flex-1 rounded-xl py-1.5 text-[11px] disabled:opacity-35"
                                >
                                  Крафт
                                </button>
                                <button
                                  type="button"
                                  disabled={busy || player.balance < d.cash_cost}
                                  onClick={() => void run(() => onBuyDecor(d.key, "cash"))}
                                  className="comic-btn-gold flex-1 rounded-xl py-1.5 text-[11px] font-mono-num disabled:opacity-35"
                                >
                                  ${d.cash_cost}
                                </button>
                              </div>
                            </>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}

              {/* Home Kitchen */}
              <div className="space-y-2">
                <div className="text-xs font-bold uppercase tracking-wider text-[#9aa0b4] flex items-center gap-1.5">
                  <ChefHat className="w-3.5 h-3.5 text-[#efb15c]" />
                  <span>Кухня и плита</span>
                </div>
                {home.recipes.map((r) => (
                  <div
                    key={r.key}
                    className="rounded-2xl comic-inset p-3.5 flex items-center justify-between gap-3"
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
            <div className="rounded-2xl comic-paper p-4 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div className="text-sm font-black text-[#120e1b] flex items-center gap-1.5 uppercase tracking-wide">
                  <Hammer className="w-4 h-4 text-[#b45309]" />
                  <span>
                    {home.owned ? `Улучшить до «${nextTier.name}»` : `Построить «${nextTier.name}»`}
                  </span>
                </div>
                <span className="comic-tag bg-[#1a8a52] text-white px-2 py-0.5 text-[10px]">
                  +{nextTier.rest_hp} ❤️ сон
                </span>
              </div>
              <p className="text-xs font-semibold text-[#3f374f]">
                Стройматериалы продаются на 1-м этаже ТЦ Максимдом (Площадь Максима), либо можно оплатить подряд деньгами.
              </p>
              <div className="flex flex-wrap gap-2 text-[11px]">
                {Object.entries(nextTier.materials).map(([mat, req]) => {
                  const have = home.materials_owned[mat] ?? 0;
                  const label = mat === "brick" ? "🧱 Кирпичи" : mat === "window" ? "🪟 Окна" : "🚪 Двери";
                  return (
                    <span
                      key={mat}
                      className={`rounded-lg px-2 py-1 font-mono-num font-bold border-2 border-[#07060b] ${
                        have >= req ? "bg-[#4be39b] text-[#091c12]" : "bg-[#fff8ea] text-[#1a1625]"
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
                  className="comic-btn-mint flex-1 rounded-xl disabled:opacity-35 py-2.5 text-xs"
                >
                  Из материалов
                </button>
                <button
                  disabled={busy || player.balance < nextTier.cash_cost}
                  onClick={() => void run(() => onBuildHome("cash"))}
                  className="comic-btn-gold flex-1 rounded-xl disabled:opacity-35 py-2.5 text-xs font-mono-num"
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

          {/* Home Garden & Buff Meals */}
          {garden && (
            <div className="soft-card rounded-2xl p-3.5 space-y-3">
              <div className="flex items-center justify-between">
                <div className="text-xs font-semibold text-[#54e3a7] flex items-center gap-1.5">
                  <Sprout className="w-4 h-4" />
                  <span>Огород и бафф-кухня</span>
                </div>
                {player.active_buff_label && (
                  <span className="rounded-full bg-[#ffbe3b]/15 border border-[#ffbe3b]/40 px-2 py-0.5 text-[9px] font-semibold text-[#ffcf56]">
                    {player.active_buff_label}
                  </span>
                )}
              </div>
              <div className="grid grid-cols-3 gap-2">
                {garden.beds.map((bed) => (
                  <div key={bed.idx} className="rounded-xl bg-white/[0.03] border border-white/[0.08] p-2.5 text-center space-y-1.5">
                    {bed.empty ? (
                      <>
                        <div className="text-[10px] text-[#a9a2b8]">Грядка {bed.idx + 1}</div>
                        <div className="space-y-1">
                          {garden.seed_catalog.map((s) => (
                            <button
                              key={s.key}
                              type="button"
                              disabled={busy || player.balance < s.cost}
                              onClick={() =>
                                void run(async () => {
                                  try {
                                    const res = await api.plantBed(bed.idx, s.key);
                                    setGarden(res.garden);
                                    onLightPlayerSync?.(res.player, res.events);
                                  } catch (err) {
                                    playSfx("error");
                                    onNotify?.(err instanceof Error ? err.message : "Ошибка");
                                  }
                                })
                              }
                              className="w-full rounded-lg bg-white/[0.06] hover:bg-white/[0.12] py-1 text-[10px] text-[#f5ebd4] disabled:opacity-35"
                            >
                              {s.emoji} ${s.cost}
                            </button>
                          ))}
                        </div>
                      </>
                    ) : bed.ready ? (
                      <>
                        <div className="text-2xl leading-none">{bed.emoji}</div>
                        <div className="text-[10px] text-[#54e3a7] font-semibold">{bed.name}</div>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() =>
                            void run(async () => {
                              try {
                                const res = await api.harvestBed(bed.idx);
                                setGarden(res.garden);
                                playSfx("win");
                                onLightPlayerSync?.(res.player, res.events);
                              } catch (err) {
                                playSfx("error");
                                onNotify?.(err instanceof Error ? err.message : "Ошибка");
                              }
                            })
                          }
                          className="w-full rounded-lg bg-[#36c98e] text-[#07120d] py-1 text-[10px] font-bold"
                        >
                          Собрать
                        </button>
                      </>
                    ) : (
                      <>
                        <div className="text-2xl opacity-70">{bed.emoji}</div>
                        <div className="text-[10px] text-[#f5ebd4]">{bed.name}</div>
                        <div className="text-[10px] font-mono-num text-[#ffcf56]">
                          {Math.ceil((bed.seconds_left ?? 0) / 60)} мин.
                        </div>
                      </>
                    )}
                  </div>
                ))}
              </div>
              <div className="space-y-1.5">
                {garden.meals.map((m) => {
                  const have = garden.crops[m.crop] ?? 0;
                  return (
                    <div key={m.key} className="rounded-xl bg-white/[0.03] border border-white/[0.06] px-3 py-2 flex items-center justify-between gap-2">
                      <div className="min-w-0">
                        <div className="text-xs font-medium text-[#f5ebd4] truncate">{m.emoji} {m.name}</div>
                        <div className="text-[10px] text-[#a9a2b8] truncate">{m.perk} · есть: {have}/{m.need}</div>
                      </div>
                      <button
                        type="button"
                        disabled={busy || have < m.need}
                        onClick={() =>
                          void run(async () => {
                            try {
                              const res = await api.brewBuffMeal(m.key);
                              setGarden(res.garden);
                              playSfx("coin");
                              onLightPlayerSync?.(res.player, res.events);
                            } catch (err) {
                              playSfx("error");
                              onNotify?.(err instanceof Error ? err.message : "Ошибка");
                            }
                          })
                        }
                        className="rounded-lg bg-[#ffbe3b] text-[#0c0a12] px-2.5 py-1 text-[10px] font-bold shrink-0 disabled:opacity-30"
                      >
                        Сварить
                      </button>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
