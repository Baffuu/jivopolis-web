import { useEffect, useRef, useState } from "react";
import { Building2, Shield, Swords, Waves, X, Zap, Cog } from "lucide-react";
import { api } from "../lib/api";
import {
  formatFoodEffect,
  GameIconKey,
  getGameIcon,
  getLocationSticker,
  getShopSticker,
  pickTowerBotMask,
} from "../lib/art";
import { getMaskAssetPath } from "../lib/masks";
import {
  ActivitiesStatus,
  ArenaStatus,
  CombatMove,
  InventoryEntry,
  LocationDef,
  OscarOverview,
  Player,
  QuizChallenge,
  ShopInfo,
  TowerOverview,
  WorldState,
} from "../types/game";
import { PlayerAvatar } from "./PlayerAvatar";
import { playSfx } from "../lib/sounds";
import { haptic } from "../lib/telegram";

export type LocalTarget =
  | { kind: "shop"; shopKey: string }
  | { kind: "location"; loc: LocationDef };

interface Props {
  target: LocalTarget;
  player: Player;
  shops: ShopInfo[];
  oscar: OscarOverview | null;
  inventory: InventoryEntry[];
  activitiesStatus: ActivitiesStatus | null;
  worldState: WorldState | null;
  onClose: () => void;
  onSwitchTarget: (target: LocalTarget) => void;
  onBuyShopItem: (shopKey: string, itemKey: string, qty: number) => Promise<void>;
  onBuyOscar: (itemKey: string) => Promise<void>;
  onSellState: (itemKey: string, qty: number) => Promise<void>;
  onMilkCow: () => Promise<void>;
  onMine: () => Promise<void>;
  onProcess: () => Promise<void>;
  onCastFish: () => Promise<{ cast_token: string; bite_delay_ms: number; window_ms: number } | null>;
  onPullFish: (castToken: string, timedOut: boolean) => Promise<void>;
  onStartPizza: () => Promise<void>;
  onStartQuiz: (game: "gears" | "math" | "geo") => Promise<QuizChallenge>;
  onAnswerQuiz: (token: string, answer: string) => Promise<boolean>;
  onDonateBank: (amount: number) => Promise<void>;
  onRobBank: () => Promise<void>;
  onFightArena: (opponentKey: string, stance: "strike" | "guard" | "trick") => Promise<void>;
  onToggleReady: (ready: boolean) => Promise<void>;
  onVisitLocation: (locationKey: string) => Promise<void>;
  onSyncTowerResult?: (res: { player: Player; events: string[] }) => Promise<void>;
  onInspectPlayer?: (targetId: number) => void;
}

function GearsDiagram({ question }: { question: string }) {
  const arrowMatch = question.match(/[↩↪]/);
  const firstDir = arrowMatch?.[0] === "↪" ? "cw" : "ccw";
  const gearsCount = Math.max(2, Math.min(7, (question.match(/⚙/g) ?? []).length || 3));

  return (
    <div className="rounded-xl bg-black/40 border border-[#07060b] p-3 flex items-center justify-center gap-1.5 overflow-x-auto">
      <span className="text-xs font-extrabold text-[#efb15c] mr-1">
        {firstDir === "cw" ? "↪" : "↩"}
      </span>
      {Array.from({ length: gearsCount }).map((_, idx) => {
        const spinCw = firstDir === "cw" ? idx % 2 === 0 : idx % 2 === 1;
        return (
          <Cog
            key={idx}
            className={`w-7 h-7 text-[#d6d0c4] shrink-0 ${
              spinCw ? "gear-spin-cw" : "gear-spin-ccw"
            }`}
          />
        );
      })}
      <div className="h-7 w-7 rounded-full border-2 border-[#7ecba1] bg-white/90 text-[#0e1017] text-[10px] font-black flex items-center justify-center shrink-0">
        ?
      </div>
    </div>
  );
}

export function LocalActionModal({
  target,
  player,
  shops,
  oscar,
  inventory,
  activitiesStatus,
  worldState,
  onClose,
  onSwitchTarget,
  onBuyShopItem,
  onBuyOscar,
  onSellState,
  onMilkCow,
  onMine,
  onProcess,
  onCastFish,
  onPullFish,
  onStartPizza,
  onStartQuiz,
  onAnswerQuiz,
  onDonateBank,
  onRobBank,
  onFightArena,
  onToggleReady,
  onVisitLocation,
  onSyncTowerResult,
  onInspectPlayer,
}: Props) {
  const [busy, setBusy] = useState(false);
  const [quiz, setQuiz] = useState<QuizChallenge | null>(null);
  const [quizLeft, setQuizLeft] = useState(0);
  const [quizStreak, setQuizStreak] = useState(0);
  const autoTimeoutFiredRef = useRef(false);
  const onAnswerQuizRef = useRef(onAnswerQuiz);
  onAnswerQuizRef.current = onAnswerQuiz;

  // Interactive Fishing QTE state
  const [fishState, setFishState] = useState<
    | { phase: "idle" }
    | { phase: "waiting"; token: string; windowMs: number }
    | { phase: "bite"; token: string; msLeft: number; totalMs: number }
  >({ phase: "idle" });

  // Interactive Mall Elevator (Maximdom 3 floors)
  const [mallFloor, setMallFloor] = useState<1 | 2 | 3>(1);

  // Arena & Infinite Tower state
  const [arena, setArena] = useState<ArenaStatus | null>(null);
  const [tower, setTower] = useState<TowerOverview | null>(null);
  const [arenaTab, setArenaTab] = useState<"tower" | "leaders" | "sparring">("tower");
  const [stance, setStance] = useState<"strike" | "guard" | "trick">("strike");
  const [donateText, setDonateText] = useState("100");

  const shop =
    target.kind === "shop"
      ? shops.find((s) => s.key === target.shopKey) ?? null
      : null;
  const loc = target.kind === "location" ? target.loc : null;

  useEffect(() => {
    if (loc?.key === "arena") {
      void api.getArena().then(setArena).catch(() => {});
      void api.getArenaTower().then(setTower).catch(() => {});
    }
  }, [loc?.key, player.is_ready, player.xp]);

  // Quiz countdown + guaranteed auto-timeout submission (prevents dodging 4h ban)
  useEffect(() => {
    if (!quiz) {
      setQuizLeft(0);
      autoTimeoutFiredRef.current = false;
      return;
    }
    autoTimeoutFiredRef.current = false;
    const startMs = Date.now();
    const total = quiz.duration_seconds;
    const tick = () => {
      const elapsed = Math.floor((Date.now() - startMs) / 1000);
      const rem = Math.max(0, total - elapsed);
      setQuizLeft(rem);
      if (rem === 0 && !autoTimeoutFiredRef.current) {
        autoTimeoutFiredRef.current = true;
        void (async () => {
          setBusy(true);
          try {
            await onAnswerQuizRef.current(quiz.token, "__timeout__");
            setQuizStreak(0);
          } finally {
            setQuiz(null);
            setBusy(false);
          }
        })();
      }
    };
    tick();
    const id = window.setInterval(tick, 250);
    return () => window.clearInterval(id);
  }, [quiz]);

  // Fishing QTE window countdown
  useEffect(() => {
    if (fishState.phase !== "bite") return;
    const id = window.setInterval(() => {
      setFishState((prev) => {
        if (prev.phase !== "bite") return prev;
        const nextMs = Math.max(0, prev.msLeft - 100);
        if (nextMs === 0) {
          const expiredToken = prev.token;
          void onPullFish(expiredToken, true);
          return { phase: "idle" };
        }
        return { ...prev, msLeft: nextMs };
      });
    }, 100);
    return () => window.clearInterval(id);
  }, [fishState.phase, onPullFish]);

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    haptic("medium");
    try {
      await fn();
    } finally {
      setBusy(false);
    }
  };

  const counts = activitiesStatus?.inventory_counts ?? {};
  const cds = activitiesStatus?.cooldowns ?? {};

  const title = shop
    ? shop.name
    : loc
    ? loc.name.replace(/^[^\p{L}\p{N}]+/u, "")
    : "";

  const sellableItems =
    loc?.key === "central_market" || loc?.key === "resource_market"
      ? inventory.filter((i) =>
          loc.key === "resource_market"
            ? i.type === "resource" && i.cost > 0
            : (i.type === "food" || i.type === "mask") && i.cost > 0
        )
      : [];

  const activeDelivery = Boolean(
    player.delivery_place &&
      player.delivery_deadline_at &&
      new Date(player.delivery_deadline_at).getTime() > Date.now()
  );

  const hasRobWeapon = (counts.bomb ?? 0) > 0 || (counts.gun ?? 0) > 0;
  const robCd = cds.rob_bank ?? 0;

  const quizGame = loc?.key.startsWith("factory_")
    ? "gears"
    : loc?.key === "uni_jivopolis"
    ? "geo"
    : "math";
  const quizCd = quizGame === "gears" ? 0 : cds[quizGame] ?? 0;
  const gearsExhausted = quizGame === "gears" && player.gears_today >= 10;

  const oscarLevelName =
    player.oscar_purchases >= 15
      ? "Топаз (максимум)"
      : player.oscar_purchases >= 5
      ? "Самоцветы"
      : "Золото";

  return (
    <div className="fixed inset-0 z-40 bg-black/75 backdrop-blur-sm flex items-end sm:items-center justify-center">
      <div className="w-full max-w-lg max-h-[88vh] bg-[#14111e] border border-white/10 shadow-2xl modal-pop rounded-t-3xl sm:rounded-3xl flex flex-col overflow-hidden">
        <div className="flex items-center justify-between px-4 py-3.5 bg-[#100e17] border-b border-white/[0.08]">
          <div className="flex items-center gap-3 min-w-0 pr-2">
            <img
              src={shop ? getShopSticker(shop.key) : getLocationSticker(loc?.key ?? "")}
              alt={title}
              className="w-9 h-9 object-contain shrink-0"
            />
            <div className="min-w-0">
              <h2 className="text-base font-semibold text-[#f5ebd4] truncate">
                {title}
              </h2>
              <p className="text-[11px] text-[#a9a2b8] truncate">
                {shop ? shop.description : loc?.description} ·{" "}
                <span className="font-mono-num font-bold text-[#ffcf56]">
                  ${player.balance.toLocaleString("ru-RU")}
                </span>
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

        <div className="flex-1 overflow-y-auto p-4 space-y-3">
          {/* Shop Counter */}
          {shop && (
            <div className="space-y-2">
              {shop.items.map((item) => {
                const eff = formatFoodEffect(item.type, item.type_param);
                const maskThumb = getMaskAssetPath(item.key);
                return (
                  <div
                    key={item.key}
                    className="rounded-2xl comic-inset p-3.5 flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <div className="text-sm font-bold text-[#f4efe6] flex items-center gap-2">
                        {maskThumb ? (
                          <img
                            src={maskThumb}
                            alt={item.ru_name}
                            className="h-7 w-7 object-contain shrink-0 drop-shadow-[0_2px_4px_rgba(0,0,0,0.65)]"
                          />
                        ) : (
                          <span>{item.emoji}</span>
                        )}
                        <span className="truncate">{item.ru_name}</span>
                        {item.owned > 0 && (
                          <span className="text-[10px] font-mono-num text-[#9aa0b4]">
                            (есть {item.owned})
                          </span>
                        )}
                      </div>
                      {item.description && (
                        <p className="text-[11px] text-[#9aa0b4] mt-0.5 line-clamp-1">
                          {item.description}
                        </p>
                      )}
                      {eff && (
                        <div className="text-[10px] text-[#7ecba1] font-semibold mt-0.5">
                          {eff}
                        </div>
                      )}
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0">
                      <button
                        disabled={
                          busy ||
                          player.balance < item.cost ||
                          (item.stock !== null && item.stock < 1)
                        }
                        onClick={() =>
                          void run(() => onBuyShopItem(shop.key, item.key, 1))
                        }
                        className="tactile-btn rounded-xl bg-[#efb15c] disabled:opacity-35 text-[#0e1017] font-extrabold px-3 py-2 text-xs font-mono-num"
                      >
                        ${item.cost}
                      </button>
                      {item.type !== "car" && item.type !== "phone" && item.type !== "radio" && (
                        <button
                          disabled={
                            busy ||
                            player.balance < item.cost * 5 ||
                            (item.stock !== null && item.stock < 5)
                          }
                          onClick={() =>
                            void run(() => onBuyShopItem(shop.key, item.key, 5))
                          }
                          className="tactile-btn rounded-xl bg-[#262038] hover:bg-[#312b47] disabled:opacity-30 text-[#f4efe6] font-extrabold px-2.5 py-2 text-xs font-mono-num"
                        >
                          ×5
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {/* ТЦ Максимдом: Interactive 3-Floor Elevator */}
          {loc?.key === "mall_maximdom" && (
            <div className="space-y-3">
              <div className="rounded-2xl comic-inset p-3.5 space-y-2.5">
                <div className="text-xs font-bold text-[#efb15c] flex items-center gap-1.5">
                  <Building2 className="w-4 h-4" />
                  <span>🛗 Лифт ТЦ Максимдом · Этаж {mallFloor}</span>
                </div>
                <div className="grid grid-cols-3 gap-2">
                  {[
                    { f: 1 as const, label: "1 · Строй/Тех" },
                    { f: 2 as const, label: "2 · Галерея" },
                    { f: 3 as const, label: "3 · Фудкорт" },
                  ].map((x) => (
                    <button
                      key={x.f}
                      onClick={() => {
                        haptic("light");
                        setMallFloor(x.f);
                      }}
                      className={`tactile-btn rounded-xl py-2 text-xs font-bold border ${
                        mallFloor === x.f
                          ? "bg-[#efb15c] text-[#0e1017] border-[#efb15c]"
                          : "bg-[#1c182a] text-[#d6d0c4] border-[#07060b]"
                      }`}
                    >
                      {x.label}
                    </button>
                  ))}
                </div>
              </div>

              {mallFloor === 1 && (
                <div className="space-y-2">
                  {[
                    { key: "building_shop", label: "🧱 Строймаг Максимдом", sub: "Кирпичи, окна и двери для постройки своего дома" },
                    { key: "phone_shop", label: "📱 Техника им. Шелби", sub: "Смартфоны и радиоприёмник «Голос Котая»" },
                  ].map((item) => (
                    <button
                      key={item.key}
                      onClick={() => onSwitchTarget({ kind: "shop", shopKey: item.key })}
                      className="tactile-btn w-full rounded-2xl comic-inset hover:bg-[#2a243d] p-3.5 flex items-center justify-between text-left"
                    >
                      <div>
                        <div className="text-sm font-bold text-[#f4efe6]">{item.label}</div>
                        <div className="text-[11px] text-[#9aa0b4]">{item.sub}</div>
                      </div>
                      <span className="rounded-lg bg-[#7ecba1]/15 px-2.5 py-1 text-xs font-bold text-[#7ecba1]">
                        Войти
                      </span>
                    </button>
                  ))}
                </div>
              )}

              {mallFloor === 2 && (
                <div className="rounded-2xl comic-inset p-4 space-y-2 text-xs text-[#d6d0c4]">
                  <div className="text-sm font-bold text-[#f4efe6]">
                    🏛 Историческая выставка Живополиса
                  </div>
                  <p className="text-[#9aa0b4] leading-relaxed">
                    «Здесь выставлены древние реликвии: первый кирпич Вокзальной, золотая шестерёнка Котайского завода и расписание борисовского трамвая, которое никто никогда не видел».
                  </p>
                  <div className="text-[11px] text-[#efb15c]">
                    Казна города прямо сейчас: ${(worldState?.treasury ?? 0).toLocaleString("ru-RU")}
                  </div>
                </div>
              )}

              {mallFloor === 3 && (
                <div className="space-y-2">
                  {[
                    { key: "enot_kebab_shop", label: "🍔 Енот Кебаб", sub: "Енотов не продаём — нам запретили разработчики!" },
                    { key: "japan_shop", label: "🍱 Япон Енот", sub: "Бенто, рамен, спагетти и саке на фудкорте" },
                  ].map((item) => (
                    <button
                      key={item.key}
                      onClick={() => onSwitchTarget({ kind: "shop", shopKey: item.key })}
                      className="tactile-btn w-full rounded-2xl comic-inset hover:bg-[#2a243d] p-3.5 flex items-center justify-between text-left"
                    >
                      <div>
                        <div className="text-sm font-bold text-[#f4efe6]">{item.label}</div>
                        <div className="text-[11px] text-[#9aa0b4]">{item.sub}</div>
                      </div>
                      <span className="rounded-lg bg-[#efb15c]/15 px-2.5 py-1 text-xs font-bold text-[#efb15c]">
                        Заказать
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Uncle Oscar */}
          {loc?.key === "oscar_shop" && oscar && (
            <div className="space-y-3">
              <div className="rounded-2xl comic-inset p-3.5 space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="text-[#9aa0b4]">Доверие Оскара: <b className="text-[#efb15c]">{oscarLevelName}</b></span>
                  <span className="font-mono-num text-[#f4efe6] font-bold">{oscar.oscar_purchases} / 15</span>
                </div>
                <div className="h-1.5 rounded-full bg-[#262038] overflow-hidden">
                  <div
                    className="h-full bg-[#efb15c]"
                    style={{ width: `${Math.min(100, (oscar.oscar_purchases / 15) * 100)}%` }}
                  />
                </div>
              </div>
              {oscar.tiers.map((tier) => (
                <div key={tier.tier} className="rounded-2xl comic-inset p-3.5 space-y-2">
                  <div className="flex items-center justify-between text-xs font-bold">
                    <span className="text-[#f4efe6]">Отдел «{tier.ru_name}»</span>
                    <span className="text-[#9aa0b4]">
                      {tier.unlocked
                        ? `Ресурсов: ${tier.owned_resource}`
                        : `Откроется с ${tier.required_purchases} покупок`}
                    </span>
                  </div>
                  {tier.items.map((item) => (
                    <div
                      key={item.key}
                      className="flex items-center justify-between gap-2 pt-2 border-t-2 border-[#07060b]"
                    >
                      <span className="text-xs font-semibold text-[#d6d0c4]">
                        {item.emoji} {item.ru_name}
                      </span>
                      <button
                        disabled={
                          busy ||
                          !tier.unlocked ||
                          tier.owned_resource < item.resource_cost
                        }
                        onClick={() => void run(() => onBuyOscar(item.key))}
                        className="tactile-btn rounded-lg bg-[#efb15c] disabled:opacity-35 text-[#0e1017] font-extrabold px-3 py-1.5 text-xs"
                      >
                        {item.resource_name} ×{item.resource_cost}
                      </button>
                    </div>
                  ))}
                </div>
              ))}
            </div>
          )}

          {/* Central Market or Resource Market */}
          {(loc?.key === "central_market" || loc?.key === "resource_market") &&
            (sellableItems.length === 0 ? (
              <div className="rounded-2xl comic-inset p-6 text-center space-y-1">
                <div className="text-sm font-bold text-[#f4efe6]">
                  Нечего продать
                </div>
                <p className="text-xs text-[#9aa0b4]">
                  {loc.key === "resource_market"
                    ? "Здесь скупают полезные ископаемые из шахты."
                    : "На Центральном рынке принимают еду и маски."}
                </p>
              </div>
            ) : (
              <div className="space-y-2">
                {player.race === "🦝" && (
                  <div className="rounded-xl bg-[#7ecba1]/12 border border-[#7ecba1]/30 px-3 py-2 text-[11px] font-bold text-[#7ecba1]">
                    🦝 Навык енота активен: +10% к цене сдачи!
                  </div>
                )}
                {sellableItems.map((item) => {
                  const baseUnit =
                    item.type === "resource" ? item.cost : Math.floor(item.cost / 1.5);
                  const unit = player.race === "🦝" ? Math.round(baseUnit * 1.1) : baseUnit;
                  return (
                    <div
                      key={item.item_key}
                      className="rounded-2xl comic-inset p-3.5 flex items-center justify-between gap-3"
                    >
                      <span className="text-sm font-bold text-[#f4efe6] truncate">
                        {item.emoji} {item.ru_name} ×{item.quantity}
                      </span>
                      <div className="flex gap-1.5 shrink-0">
                        <button
                          disabled={busy}
                          onClick={() => void run(() => onSellState(item.item_key, 1))}
                          className="tactile-btn rounded-xl bg-[#efb15c] text-[#0e1017] font-extrabold px-3 py-2 text-xs font-mono-num"
                        >
                          1 (+${unit})
                        </button>
                        {item.quantity > 1 && (
                          <button
                            disabled={busy}
                            onClick={() =>
                              void run(() => onSellState(item.item_key, item.quantity))
                            }
                            className="tactile-btn rounded-xl bg-[#262038] text-[#f4efe6] font-extrabold px-2.5 py-2 text-xs"
                          >
                            Всё
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            ))}

          {/* Interactive Arena + Infinite Tower */}
          {loc?.key === "arena" && (
            <div className="space-y-3">
              {/* Arena Sub-Tabs */}
              <div className="grid grid-cols-3 gap-2">
                {[
                  { id: "tower" as const, label: "БАШНЯ" },
                  { id: "leaders" as const, label: "ЛИДЕРЫ" },
                  { id: "sparring" as const, label: "СПАРРИНГ" },
                ].map((t) => (
                  <button
                    key={t.id}
                    onClick={() => setArenaTab(t.id)}
                    className={`rounded-xl py-2 font-display text-xs ${
                      arenaTab === t.id
                        ? "comic-btn-gold"
                        : "comic-btn bg-[#221e31] text-[#f5ebd4]"
                    }`}
                  >
                    {t.label}
                  </button>
                ))}
              </div>

              {/* TAB 1: INFINITE TOWER */}
              {arenaTab === "tower" && tower && (
                <div className="space-y-3">
                  {/* Comic Tower Poster Banner */}
                  <div className="comic-paper rounded-xl p-3 space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2.5 min-w-0">
                        <img
                          src={getGameIcon("arena_tower")}
                          alt="Башня"
                          className="w-10 h-10 object-contain comic-sticker shrink-0"
                        />
                        <div>
                          <div className="font-display text-sm text-[#07060b] flex items-center gap-1.5 uppercase">
                            <span>ЭТАЖ {tower.tower_floor}</span>
                            {tower.next_is_boss && (
                              <span className="comic-tag bg-[#ef4459] px-2 py-0.5 text-[9px] text-[#fff8f0]">
                                <span>БОСС</span>
                              </span>
                            )}
                            {tower.event_bonus_active && (
                              <span className="comic-tag bg-[#36c98e] px-2 py-0.5 text-[9px] text-[#07120d]">
                                <span>+35% ИВЕНТ</span>
                              </span>
                            )}
                          </div>
                          <div className="text-[11px] font-extrabold text-[#3f3850]">
                            Рекорд: {tower.tower_best_floor} эт. · Серия: {tower.tower_run_wins}
                          </div>
                        </div>
                      </div>
                      <div className="text-right font-mono-num shrink-0">
                        <div className="text-xs font-black text-[#0c7248]">
                          +${tower.next_reward_money} · +{tower.next_reward_xp} XP
                        </div>
                        <div className="text-[10px] font-bold text-[#3f3850]">
                          HP: {tower.tower_hp}/{tower.tower_max_hp}
                        </div>
                      </div>
                    </div>
                    <div className="rounded-lg bg-[#ef4459] border-2 border-[#07060b] px-2.5 py-1 text-[10px] font-extrabold text-[#fff8f0] flex items-center gap-1.5">
                      <img src={getGameIcon("police_siren")} alt="" className="w-4 h-4 object-contain" />
                      <span>Поражение мгновенно сбрасывает обратно на 1-й этаж!</span>
                    </div>
                    {tower.badges.length > 0 && (
                      <div className="text-[10px] font-bold text-[#0c7248]">
                        Бонусы: {tower.badges.join(" · ")}
                      </div>
                    )}
                  </div>

                  {!tower.active_run ? (
                    <button
                      disabled={busy || player.health < 20}
                      onClick={() =>
                        void run(async () => {
                          const res = await api.startArenaTower();
                          setTower(res.tower);
                          if (onSyncTowerResult) await onSyncTowerResult(res);
                        })
                      }
                      className="comic-btn-gold w-full rounded-xl py-3 text-sm font-display disabled:opacity-35 flex items-center justify-center gap-2"
                    >
                      <Swords className="w-4 h-4" />
                      <span>
                        {player.health < 20
                          ? "НУЖНО ОТ 20 HP"
                          : `НА ${tower.tower_floor}-Й ЭТАЖ!`}
                      </span>
                    </button>
                  ) : (
                    <div className="space-y-3">
                      {/* Illustrated Player vs Masked Bot Portraits */}
                      <div className="grid grid-cols-2 gap-2.5">
                        <div className="comic-inset rounded-xl p-2.5 border-[2px] border-[#36c98e] space-y-2">
                          <div className="flex items-center justify-between text-[10px] font-display">
                            <span className="text-[#54e3a7]">ВЫ</span>
                            <span className="text-[#ffbe3b] font-mono-num flex items-center gap-0.5">
                              <Zap className="w-3 h-3" /> {tower.active_run.player_energy}/5
                            </span>
                          </div>
                          <div className="flex items-center gap-2 min-w-0">
                            <PlayerAvatar
                              race={player.race}
                              maskItemKey={player.mask_item_key}
                              displayEmoji={player.display_emoji}
                              photoFileId={player.photo_file_id}
                              telegramId={player.telegram_id}
                              alt={player.nickname}
                              sizeClass="h-11 w-11"
                              roundedClass="rounded-lg"
                              borderClass="border-2 border-[#07060b]"
                            />
                            <div className="font-display text-xs text-[#f5ebd4] truncate">
                              {player.nickname}
                            </div>
                          </div>
                          <div className="space-y-1">
                            <div className="h-2 bg-[#07060b] rounded-xs overflow-hidden">
                              <div
                                className="h-full bg-[#36c98e] transition-all"
                                style={{
                                  width: `${Math.round(
                                    (tower.active_run.player_hp /
                                      Math.max(1, tower.active_run.player_max_hp)) *
                                      100
                                  )}%`,
                                }}
                              />
                            </div>
                            <div className="text-[10px] font-mono-num font-bold text-[#f5ebd4]">
                              {tower.active_run.player_hp}/{tower.active_run.player_max_hp} HP
                            </div>
                          </div>
                        </div>

                        <div className="comic-inset rounded-xl p-2.5 border-[2px] border-[#ef4459] space-y-2">
                          <div className="flex items-center justify-between text-[10px] font-display">
                            <span className="text-[#ff6b7d]">
                              {tower.active_run.enemy_is_boss ? "БОСС" : "ВРАГ"}
                            </span>
                            <span className="text-[#ffbe3b] font-mono-num flex items-center gap-0.5">
                              <Zap className="w-3 h-3" /> {tower.active_run.enemy_energy}/5
                            </span>
                          </div>
                          <div className="flex items-center gap-2 min-w-0">
                            <PlayerAvatar
                              race={tower.active_run.enemy_race || "🐱"}
                              maskItemKey={pickTowerBotMask(
                                tower.active_run.enemy_name,
                                tower.active_run.floor,
                                tower.active_run.enemy_is_boss
                              )}
                              alt={tower.active_run.enemy_name}
                              sizeClass="h-11 w-11"
                              roundedClass="rounded-lg"
                              borderClass="border-2 border-[#07060b]"
                            />
                            <div className="font-display text-xs text-[#f5ebd4] line-clamp-2 leading-tight">
                              {tower.active_run.enemy_name}
                            </div>
                          </div>
                          <div className="space-y-1">
                            <div className="h-2 bg-[#07060b] rounded-xs overflow-hidden">
                              <div
                                className="h-full bg-[#ef4459] transition-all"
                                style={{
                                  width: `${Math.round(
                                    (tower.active_run.enemy_hp /
                                      Math.max(1, tower.active_run.enemy_max_hp)) *
                                      100
                                  )}%`,
                                }}
                              />
                            </div>
                            <div className="text-[10px] font-mono-num font-bold text-[#f5ebd4]">
                              {tower.active_run.enemy_hp}/{tower.active_run.enemy_max_hp} HP
                            </div>
                          </div>
                        </div>
                      </div>

                      <div className="comic-paper rounded-lg px-3 py-1.5 text-[10px] font-extrabold flex items-center justify-between gap-2">
                        <span className="truncate">{tower.active_run.enemy_style_hint}</span>
                        <span className="font-display text-[#ef4459] shrink-0">
                          Р.{tower.active_run.round_num}/15
                        </span>
                      </div>

                      {/* 4 Comic Sticker Move Cards */}
                      <div className="grid grid-cols-2 gap-2">
                        {(
                          [
                            {
                              id: "quick" as CombatMove,
                              title: "БЫСТРЫЙ",
                              sticker: "move_quick" as GameIconKey,
                              hint: "+1⚡ · Сбивает Финт",
                              cost: 0,
                              cls: "bg-[#1a3452] text-[#e6f3ff]",
                            },
                            {
                              id: "heavy" as CombatMove,
                              title: "ВЫПАД",
                              sticker: "move_heavy" as GameIconKey,
                              hint: "-2⚡ · Пробивает Блок",
                              cost: 2,
                              cls: "bg-[#4d1724] text-[#ffe9ec]",
                            },
                            {
                              id: "guard" as CombatMove,
                              title: "БЛОК",
                              sticker: "move_guard" as GameIconKey,
                              hint: "+2⚡ +6❤️ · Контрит Быстрый",
                              cost: 0,
                              cls: "bg-[#163d30] text-[#e4fff4]",
                            },
                            {
                              id: "trick" as CombatMove,
                              title: "ФИНТ",
                              sticker: "move_trick" as GameIconKey,
                              hint: "-1⚡ · Контр-крит по Выпаду",
                              cost: 1,
                              cls: "bg-[#473312] text-[#fff3d6]",
                            },
                          ]
                        ).map((mv) => (
                          <button
                            key={mv.id}
                            disabled={busy || tower.active_run!.player_energy < mv.cost}
                            onClick={() =>
                              void run(async () => {
                                playSfx(
                                  mv.id === "guard"
                                    ? "shield"
                                    : mv.id === "heavy" || mv.id === "trick"
                                    ? "combo"
                                    : "tap"
                                );
                                const res = await api.playArenaTowerTurn(mv.id);
                                setTower(res.tower);
                                if (onSyncTowerResult && res.events.length > 0) {
                                  await onSyncTowerResult(res);
                                }
                              })
                            }
                            className={`comic-btn rounded-xl p-2.5 text-left flex items-center gap-2.5 disabled:opacity-35 ${mv.cls}`}
                          >
                            <img
                              src={getGameIcon(mv.sticker)}
                              alt={mv.title}
                              className="w-10 h-10 object-contain comic-sticker shrink-0"
                            />
                            <div className="min-w-0">
                              <div className="font-display text-xs leading-tight">{mv.title}</div>
                              <div className="text-[10px] font-bold opacity-90 leading-snug mt-0.5">
                                {mv.hint}
                              </div>
                            </div>
                          </button>
                        ))}
                      </div>

                      <div className="comic-inset rounded-xl p-2.5 max-h-32 overflow-y-auto space-y-1 text-[10px]">
                        {[...tower.active_run.log].reverse().map((line, i) => (
                          <div
                            key={i}
                            className={`rounded-md px-2 py-1 ${
                              i === 0 ? "comic-paper font-extrabold" : "text-[#a9a2b8]"
                            }`}
                          >
                            {line}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Tower Milestone Trophies */}
                  {(tower.milestones ?? []).length > 0 && (
                    <div className="comic-inset rounded-xl p-3 space-y-2 border-[2px] border-[#07060b]">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-display text-[11px] uppercase text-[#ffbe3b]">
                          🏅 Трофеи и вехи Башни
                        </span>
                        <span className="text-[10px] font-mono-num font-bold text-[#a9a2b8]">
                          {(tower.milestones ?? []).filter((m) => m.claimed).length}/
                          {(tower.milestones ?? []).length}
                        </span>
                      </div>
                      <div className="grid grid-cols-2 gap-1.5">
                        {(tower.milestones ?? []).map((ms) => (
                          <div
                            key={ms.floor}
                            className={`rounded-lg border-2 border-[#07060b] px-2.5 py-2 space-y-0.5 ${
                              ms.claimed
                                ? "bg-[#163d30] text-[#e4fff4]"
                                : "bg-[#1c182a] text-[#d6d0c4]"
                            }`}
                          >
                            <div className="flex items-center justify-between gap-1.5 text-[10px] font-display">
                              <span
                                className={`shrink-0 whitespace-nowrap ${
                                  ms.claimed ? "text-[#54e3a7]" : "text-[#ffbe3b]"
                                }`}
                              >
                                {ms.floor} ЭТ.
                              </span>
                              <span className="text-[9px] font-extrabold truncate text-right">
                                {ms.claimed ? "✓ ВЗЯТО" : ms.title}
                              </span>
                            </div>
                            <div className="text-[10px] font-semibold opacity-90 leading-tight">
                              {ms.reward_label}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* TAB 2: TOWER LEADERBOARD */}
              {arenaTab === "leaders" && (
                <div className="space-y-2">
                  <div className="comic-paper rounded-xl px-3 py-2 text-[11px] font-extrabold flex items-center justify-between gap-2">
                    <span className="font-display uppercase truncate">
                      СЕЗОН {tower?.arena_season ?? 1} · ЛИДЕРЫ
                    </span>
                    <span className="font-mono-num text-[#ef4459] shrink-0">
                      РЕКОРД: {tower?.tower_best_floor ?? player.tower_best_floor ?? 0} ЭТ.
                    </span>
                  </div>
                  {(tower?.leaderboard ?? []).length === 0 ? (
                    <div className="comic-inset rounded-xl p-5 text-center text-xs text-[#a9a2b8]">
                      Пока никто не покорил 1-й этаж — выйдите на ринг первым!
                    </div>
                  ) : (
                    (tower?.leaderboard ?? []).map((entry) => (
                      <button
                        key={entry.telegram_id}
                        onClick={() => onInspectPlayer && onInspectPlayer(entry.telegram_id)}
                        className="comic-btn w-full rounded-xl bg-[#201c2e] px-3 py-2 flex items-center justify-between text-left"
                      >
                        <div className="flex items-center gap-2.5 min-w-0">
                          <span
                            className={`comic-tag w-7 py-0.5 justify-center text-[10px] font-display shrink-0 ${
                              entry.place === 1
                                ? "bg-[#ffbe3b] text-[#07060b]"
                                : entry.place === 2
                                ? "bg-[#f5ebd4] text-[#07060b]"
                                : entry.place === 3
                                ? "bg-[#ef4459] text-[#fff8f0]"
                                : "bg-[#2e2940] text-[#f5ebd4]"
                            }`}
                          >
                            <span>#{entry.place}</span>
                          </span>
                          <PlayerAvatar
                            race={entry.race}
                            displayEmoji={entry.display_emoji}
                            photoFileId={entry.photo_file_id}
                            telegramId={entry.telegram_id}
                            alt={entry.nickname}
                            sizeClass="h-8 w-8"
                            roundedClass="rounded-lg"
                            borderClass="border-2 border-[#07060b]"
                          />
                          <div className="min-w-0">
                            <div className="font-display text-xs text-[#f5ebd4] truncate">
                              {entry.nickname}
                            </div>
                            <div className="text-[10px] text-[#a9a2b8]">
                              Ур.{entry.level} · сейчас на {entry.tower_floor} эт.
                            </div>
                          </div>
                        </div>
                        <span className="font-display text-xs text-[#54e3a7] shrink-0">
                          {entry.tower_best_floor} ЭТ.
                        </span>
                      </button>
                    ))
                  )}
                </div>
              )}

              {/* TAB 3: CLASSIC SPARRING */}
              {arenaTab === "sparring" && (
                <div className="space-y-3">
                  <div className="rounded-2xl comic-inset p-3.5 flex items-center justify-between gap-3">
                    <div className="text-xs">
                      <div className="font-bold text-[#f4efe6] flex items-center gap-1.5">
                        <Shield className="w-3.5 h-3.5 text-sky-300" />
                        <span>Боевая готовность в городе</span>
                      </div>
                      <div className="text-[11px] text-[#9aa0b4]">
                        Позволяет другим вызывать вас на перестрелку издалека
                      </div>
                    </div>
                    <button
                      disabled={busy}
                      onClick={() => void run(() => onToggleReady(!player.is_ready))}
                      className={`tactile-btn shrink-0 rounded-xl px-3 py-1.5 text-xs font-bold border ${
                        player.is_ready
                          ? "bg-[#7ecba1]/20 border-[#7ecba1]/40 text-[#7ecba1]"
                          : "bg-[#1c182a] border-[#07060b] text-[#9aa0b4]"
                      }`}
                    >
                      {player.is_ready ? "ВКЛ" : "ВЫКЛ"}
                    </button>
                  </div>

                  <div className="rounded-2xl comic-inset p-3.5 space-y-2">
                    <div className="text-xs font-bold text-[#efb15c]">Тактика спарринга</div>
                    <div className="grid grid-cols-3 gap-2">
                      {[
                        { id: "strike" as const, label: "⚡ Выпад" },
                        { id: "guard" as const, label: "🛡 Блок" },
                        { id: "trick" as const, label: "🦊 Финт" },
                      ].map((s) => (
                        <button
                          key={s.id}
                          onClick={() => setStance(s.id)}
                          className={`tactile-btn rounded-xl py-2 text-xs font-bold border ${
                            stance === s.id
                              ? "bg-[#f4efe6] text-[#0e1017] border-[#f4efe6]"
                              : "bg-[#1c182a] text-[#d6d0c4] border-[#07060b]"
                          }`}
                        >
                          {s.label}
                        </button>
                      ))}
                    </div>
                    {arena && (
                      <div className="text-[11px] text-[#9aa0b4] pt-1">
                        Бонусы снаряжения:{" "}
                        {arena.bonuses.gun || arena.bonuses.vest || arena.bonuses.ninja
                          ? [
                              arena.bonuses.gun && "🔫 Пистолет",
                              arena.bonuses.vest && "🦺 Бронежилет",
                              arena.bonuses.ninja && "🥷 Ниндзя",
                            ]
                              .filter(Boolean)
                              .join(" · ")
                          : "нет (продаётся в Тёмном переулке)"}
                      </div>
                    )}
                  </div>

                  {(arena?.challengers ?? []).map((ch) => (
                    <div
                      key={ch.key}
                      className="rounded-2xl comic-inset p-3.5 flex items-center justify-between gap-3"
                    >
                      <div className="min-w-0">
                        <div className="text-sm font-bold text-[#f4efe6] truncate">
                          {ch.emoji} {ch.name}
                        </div>
                        <div className="text-[11px] text-[#9aa0b4]">{ch.desc}</div>
                        <div className="text-[11px] text-[#7ecba1] font-mono-num mt-0.5">
                          Приз: +${ch.reward} · +{ch.xp} XP · шанс медали
                        </div>
                      </div>
                      <button
                        disabled={busy || (cds.arena ?? 0) > 0 || player.health < 20}
                        onClick={() => void run(() => onFightArena(ch.key, stance))}
                        className="tactile-btn shrink-0 rounded-xl bg-[#efb15c] disabled:opacity-35 text-[#0e1017] font-extrabold px-3 py-2 text-xs flex items-center gap-1"
                      >
                        <Swords className="w-3.5 h-3.5" />
                        <span>{(cds.arena ?? 0) > 0 ? `${cds.arena}с` : "В бой"}</span>
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Mine */}
          {loc?.key === "mineshaft" && (
            <div className="rounded-2xl comic-inset p-4 space-y-3">
              <div className="text-xs text-[#9aa0b4]">
                Кирок в рюкзаке:{" "}
                <span className="text-[#f4efe6] font-bold">{counts.pickaxe ?? 0}</span>
                {player.race === "🐶" && " · 🐶 Собачий нюх: +20% к шансу руды!"}
              </div>
              <button
                disabled={busy || (counts.pickaxe ?? 0) < 1 || (cds.mine ?? 0) > 0}
                onClick={() => void run(onMine)}
                className="tactile-btn w-full rounded-xl bg-[#efb15c] disabled:opacity-35 text-[#0e1017] font-extrabold py-3 text-sm"
              >
                {(cds.mine ?? 0) > 0
                  ? `Передышка (${cds.mine}с)`
                  : (counts.pickaxe ?? 0) < 1
                  ? "Нужна кирка (продаётся в Агзамогорске)"
                  : "Спуститься в шахту (1 кирка)"}
              </button>
            </div>
          )}

          {/* Resource Factory */}
          {loc?.key === "resource_factory" && (
            <div className="rounded-2xl comic-inset p-4 space-y-3">
              <div className="text-xs text-[#9aa0b4]">
                Булыжника: {counts.cobble ?? 0}/100 · Стоимость запуска: $200
              </div>
              <button
                disabled={
                  busy ||
                  (counts.cobble ?? 0) < 100 ||
                  player.balance < 200 ||
                  (cds.proc ?? 0) > 0
                }
                onClick={() => void run(onProcess)}
                className="tactile-btn w-full rounded-xl bg-[#efb15c] disabled:opacity-35 text-[#0e1017] font-extrabold py-3 text-sm"
              >
                {(cds.proc ?? 0) > 0
                  ? `Остывает (${cds.proc}с)`
                  : "Переработать 100 булыжника"}
              </button>
            </div>
          )}

          {/* Interactive 2-Step QTE Fishing */}
          {loc?.key === "fishing" && (
            <div className="rounded-2xl comic-inset p-4 space-y-3">
              <div className="flex items-center justify-between text-xs text-[#9aa0b4]">
                <span>
                  Удочек: <b className="text-[#f4efe6]">{counts.fishing_rod ?? 0}</b>
                </span>
                <span>В грозу и ураган клюёт редкий лут!</span>
              </div>

              {fishState.phase === "idle" && (
                <button
                  disabled={busy || (counts.fishing_rod ?? 0) < 1 || (cds.fish ?? 0) > 0}
                  onClick={() =>
                    void run(async () => {
                      const res = await onCastFish();
                      if (!res) return;
                      setFishState({
                        phase: "waiting",
                        token: res.cast_token,
                        windowMs: res.window_ms,
                      });
                      window.setTimeout(() => {
                        setFishState((curr) =>
                          curr.phase === "waiting" && curr.token === res.cast_token
                            ? {
                                phase: "bite",
                                token: res.cast_token,
                                msLeft: res.window_ms,
                                totalMs: res.window_ms,
                              }
                            : curr
                        );
                      }, res.bite_delay_ms);
                    })
                  }
                  className="tactile-btn w-full rounded-xl bg-[#7ecba1] disabled:opacity-35 text-[#0e1017] font-extrabold py-3 text-sm"
                >
                  {(cds.fish ?? 0) > 0
                    ? `Передых (${cds.fish}с)`
                    : (counts.fishing_rod ?? 0) < 1
                    ? "Нужна удочка (Магазин снастей рядом)"
                    : "🎣 Закинуть удочку (подсечка QTE)"}
                </button>
              )}

              {fishState.phase === "waiting" && (
                <div className="rounded-2xl bg-sky-500/10 border border-sky-400/25 p-5 text-center space-y-2">
                  <Waves className="w-8 h-8 text-sky-300 mx-auto float-bobber" />
                  <div className="text-sm font-bold text-[#f4efe6]">
                    Поплавок на воде… ждите поклёвки!
                  </div>
                  <div className="text-[11px] text-[#9aa0b4]">
                    Приготовьтесь быстро нажать «Подсечь»
                  </div>
                </div>
              )}

              {fishState.phase === "bite" && (
                <div className="space-y-2">
                  <button
                    disabled={busy}
                    onClick={() => {
                      const tok = fishState.token;
                      setFishState({ phase: "idle" });
                      void run(() => onPullFish(tok, false));
                    }}
                    className="tactile-btn w-full rounded-xl bg-[#efb15c] text-[#0e1017] font-black py-4 text-base shadow-lg shadow-amber-500/25 animate-pulse"
                  >
                    🎣 КЛЮЁТ! ПОДСЕЧЬ ({(fishState.msLeft / 1000).toFixed(1)}с)!
                  </button>
                  <div className="h-1.5 rounded-full bg-[#262038] overflow-hidden">
                    <div
                      className="h-full bg-[#efb15c] transition-all duration-100"
                      style={{
                        width: `${Math.round((fishState.msLeft / fishState.totalMs) * 100)}%`,
                      }}
                    />
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Persistent Cow Farm */}
          {loc?.key === "farm" && (
            <div className="rounded-2xl comic-inset p-4 space-y-3">
              <div className="text-xs text-[#9aa0b4] space-y-1">
                <div>
                  Коров в хозяйстве: <b className="text-[#f4efe6]">{counts.cow ?? 0}</b>
                  {(counts.cow ?? 0) >= 3 && " (бонус стада: ×2 молока!)"}
                </div>
                <div className="text-[11px] text-[#7ecba1]">
                  Коровы не тратятся при дойке — приносят молоко раз в 45 сек.
                </div>
              </div>
              <button
                disabled={busy || (counts.cow ?? 0) < 1 || (cds.milk ?? 0) > 0}
                onClick={() => void run(onMilkCow)}
                className="tactile-btn w-full rounded-xl bg-[#7ecba1] disabled:opacity-35 text-[#0e1017] font-extrabold py-3 text-sm"
              >
                {(cds.milk ?? 0) > 0
                  ? `Отдых коровы (${cds.milk}с)`
                  : (counts.cow ?? 0) < 1
                  ? "Нужна корова (Зоопарк)"
                  : "🥛 Подоить корову"}
              </button>
            </div>
          )}

          {/* Owlpizza */}
          {loc?.key === "owlpizza" && (
            <div className="rounded-2xl comic-inset p-4 space-y-3">
              <div className="text-xs text-[#9aa0b4]">
                Доставка по Борисовскому району за 7 минут ($150–$300{player.race === "🦉" ? " +$25 сове" : ""})
              </div>
              <button
                disabled={busy || activeDelivery || (cds.owlpizza ?? 0) > 0}
                onClick={() => void run(onStartPizza)}
                className="tactile-btn w-full rounded-xl bg-[#efb15c] disabled:opacity-35 text-[#0e1017] font-extrabold py-3 text-sm"
              >
                {activeDelivery
                  ? `Активный заказ: ${player.delivery_place}`
                  : (cds.owlpizza ?? 0) > 0
                  ? `Отдых (${Math.ceil((cds.owlpizza ?? 0) / 60)} мин)`
                  : "Взять заказ курьером"}
              </button>
            </div>
          )}

          {/* Quizzes with Animated Gears + Auto-Timeout */}
          {(loc?.key === "factory_electro" ||
            loc?.key === "factory_transit" ||
            loc?.key.startsWith("uni_")) && (
            <div className="rounded-2xl comic-inset p-4 space-y-4">
              {quiz ? (
                <>
                  <div className="flex items-center justify-between text-xs font-bold">
                    <span className="text-[#7ecba1]">
                      Задание {quizStreak > 0 ? `· Серия ${quizStreak}` : ""}
                    </span>
                    <span
                      className={`font-mono-num ${
                        quizLeft <= 3 ? "text-rose-400 animate-pulse" : "text-[#efb15c]"
                      }`}
                    >
                      {quizLeft} сек.
                    </span>
                  </div>
                  {quiz.game === "gears" && <GearsDiagram question={quiz.question} />}
                  <div className="text-base font-bold text-[#f4efe6] whitespace-pre-line">
                    {quiz.question}
                  </div>
                  <div className="text-[11px] text-[#9aa0b4]">{quiz.reward_text}</div>
                  <div className="grid grid-cols-2 gap-2.5">
                    {quiz.options.map((opt) => (
                      <button
                        key={opt.value}
                        disabled={busy}
                        onClick={() =>
                          void run(async () => {
                            const ok = await onAnswerQuiz(quiz.token, opt.value);
                            setQuizStreak((s) => (ok ? s + 1 : 0));
                            setQuiz(null);
                          })
                        }
                        className="tactile-btn rounded-xl bg-[#efb15c] text-[#0e1017] font-extrabold py-3 text-sm"
                      >
                        {opt.label}
                      </button>
                    ))}
                  </div>
                </>
              ) : (
                <>
                  <div className="text-xs text-[#9aa0b4]">
                    {quizGame === "gears"
                      ? `Смен сегодня: ${player.gears_today}/10 · Награда +$15`
                      : `Награда: +${player.race === "🦉" ? 5 : 4} XP (штраф -$10 при ошибке)`}
                  </div>
                  <button
                    disabled={
                      busy || player.balance < 10 || gearsExhausted || quizCd > 0
                    }
                    onClick={() =>
                      void run(async () => {
                        const ch = await onStartQuiz(quizGame);
                        setQuiz(ch);
                      })
                    }
                    className="tactile-btn w-full rounded-xl bg-[#efb15c] disabled:opacity-35 text-[#0e1017] font-extrabold py-3 text-sm"
                  >
                    {gearsExhausted
                      ? "Лимит смен на сегодня исчерпан (10/10)"
                      : quizCd > 0
                      ? `Отстранение (${Math.ceil(quizCd / 60)} мин)`
                      : player.balance < 10
                      ? "Нужно минимум $10 на балансе"
                      : "Начать испытание"}
                  </button>
                </>
              )}
            </div>
          )}

          {/* Живбанк */}
          {loc?.key === "bank" && (
            <div className="space-y-3">
              <div className="rounded-2xl comic-inset p-4 space-y-3">
                <div className="text-sm font-bold text-[#f4efe6]">
                  Казна города:{" "}
                  <span className="text-[#efb15c] font-mono-num">
                    ${worldState?.treasury ?? 0}
                  </span>
                </div>
                <div className="flex flex-wrap gap-2">
                  {[100, 500, 1000, 10000].map((amt) => (
                    <button
                      key={amt}
                      disabled={busy || player.balance < amt}
                      onClick={() => void run(() => onDonateBank(amt))}
                      className="tactile-btn rounded-xl bg-[#7ecba1]/20 border border-[#7ecba1]/35 px-3 py-2 text-xs font-bold text-[#7ecba1] disabled:opacity-35"
                    >
                      +${amt.toLocaleString("ru-RU")}
                    </button>
                  ))}
                </div>
                <div className="flex gap-2">
                  <input
                    type="number"
                    min={1}
                    max={1000000}
                    value={donateText}
                    onChange={(e) => setDonateText(e.target.value)}
                    className="flex-1 rounded-xl bg-black/40 border border-[#07060b] px-3 py-2 text-xs font-mono-num text-[#f4efe6]"
                    placeholder="Своя сумма"
                  />
                  <button
                    disabled={busy || player.balance < (Number(donateText) || 0) || (Number(donateText) || 0) < 1}
                    onClick={() =>
                      void run(() => onDonateBank(Math.floor(Number(donateText) || 1)))
                    }
                    className="tactile-btn rounded-xl bg-[#262038] px-3 py-2 text-xs font-bold text-[#f4efe6] disabled:opacity-35"
                  >
                    Внести
                  </button>
                </div>
              </div>

              <div className="rounded-2xl bg-rose-500/10 border border-rose-400/25 p-4 space-y-2.5">
                <div className="text-xs font-extrabold text-rose-200">
                  Ограбление хранилища
                </div>
                <div className="text-[11px] text-rose-200/80 leading-relaxed">
                  Снаряжение: 🔫 +10% шанс · 💣 +бонус сейфа · 🥷 +12% побег · 🦺 меньше срок при провале.
                </div>
                <button
                  disabled={
                    busy ||
                    !hasRobWeapon ||
                    robCd > 0 ||
                    (worldState?.treasury ?? 0) <= 50
                  }
                  onClick={() => void run(onRobBank)}
                  className="tactile-btn w-full rounded-xl bg-rose-400/25 border border-rose-400/40 py-2.5 text-xs font-extrabold text-rose-100 disabled:opacity-35"
                >
                  {robCd > 0
                    ? `Ограбить (${Math.ceil(robCd / 60)}м)`
                    : !hasRobWeapon
                    ? "Нужен 🔫 Пистолет или 💣 Бомба (Тёмный переулок)"
                    : "Пойти на дело"}
                </button>
              </div>
            </div>
          )}

          {/* Новые локации города (Биржа, Админская улица, Мединститут, Музей) */}
          {loc &&
            ["exchange_center", "admin_street", "med_institute", "history_museum"].includes(
              loc.key
            ) && (
              <div className="rounded-2xl comic-inset p-4 space-y-3">
                <div className="text-sm font-bold text-[#f4efe6]">{loc.name}</div>
                <p className="text-xs text-[#9aa0b4] leading-relaxed">
                  {loc.description}
                </p>
                {(() => {
                  const cdSec = cds[`visit_${loc.key}`] ?? 0;
                  const metaMap: Record<string, { btn: string; sub: string }> = {
                    exchange_center: {
                      btn: "📊 Биржевой бюллетень (+1 XP)",
                      sub: "Свежая сводка курса ЖВК прямо с Площади Админов.",
                    },
                    admin_street: {
                      btn: "☕ Заглянуть к разработчикам (+1 XP)",
                      sub: "Пасхалки, кофе и атмосферные зарисовки квартала.",
                    },
                    med_institute: {
                      btn:
                        player.health < 40
                          ? "🩺 Бесплатный медосмотр (+20 ❤️, +1 XP)"
                          : "🩺 Экспресс-медосмотр ($8 · +20 ❤️, +1 XP)",
                      sub: "Лечебная диагностика и восстановление здоровья для гостей.",
                    },
                    history_museum: {
                      btn: "🏛 Изучить архивы Живополиса (+2 XP)",
                      sub: "Редкие исторические заметки об основании районов и традициях.",
                    },
                  };
                  const cfg = metaMap[loc.key];
                  return (
                    <>
                      <div className="text-[11px] text-[#7ecba1]">{cfg.sub}</div>
                      <button
                        disabled={
                          busy ||
                          cdSec > 0 ||
                          (loc.key === "med_institute" &&
                            player.health >= 40 &&
                            player.balance < 8)
                        }
                        onClick={() => void run(() => onVisitLocation(loc.key))}
                        className="tactile-btn w-full rounded-xl bg-[#efb15c] disabled:opacity-35 text-[#0e1017] font-extrabold py-3 text-xs"
                      >
                        {cdSec > 0
                          ? `Перерыв (${Math.ceil(cdSec / 60)} мин)`
                          : cfg.btn}
                      </button>
                    </>
                  );
                })()}
              </div>
            )}
        </div>
      </div>
    </div>
  );
}
