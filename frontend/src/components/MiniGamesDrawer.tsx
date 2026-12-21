import { useEffect, useState } from "react";
import { Dices, Pickaxe, Store, X } from "lucide-react";
import { api } from "../lib/api";
import { playSfx } from "../lib/sounds";
import { haptic } from "../lib/telegram";
import {
  BusinessInfo,
  DiceGameState,
  MineGridState,
  Player,
} from "../types/game";

interface Props {
  initialTab?: "dice" | "mine" | "kiosk";
  player: Player;
  onSync: (res: { player: Player; events: string[] }) => Promise<void>;
  onNotify: (msg: string) => void;
  onClose: () => void;
}

const CELL_ICONS: Record<string, string> = {
  hidden: "🧱",
  trap: "💥",
  cobble: "🪨",
  iron: "⛓",
  gold: "🪙",
  gem: "💎",
  topaz: "🔶",
};

export function MiniGamesModal({
  initialTab = "dice",
  player,
  onSync,
  onNotify,
  onClose,
}: Props) {
  const [tab, setTab] = useState<"dice" | "mine" | "kiosk">(initialTab);
  const [dice, setDice] = useState<DiceGameState | null>(null);
  const [mine, setMine] = useState<MineGridState | null>(null);
  const [biz, setBiz] = useState<BusinessInfo | null>(null);
  const [stake, setStake] = useState<20 | 50 | 100>(20);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void api.getDice().then(setDice).catch(() => {});
    void api.getMineGrid().then(setMine).catch(() => {});
    void api.getBusiness().then(setBiz).catch(() => {});
  }, []);

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    haptic("medium");
    try {
      await fn();
    } catch (err) {
      playSfx("error");
      onNotify(err instanceof Error ? err.message : "Ошибка");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-40 bg-black/80 backdrop-blur-sm flex items-end sm:items-center justify-center">
      <div className="w-full max-w-lg max-h-[90vh] comic-panel modal-pop rounded-t-3xl sm:rounded-3xl flex flex-col overflow-hidden">
        <div className="px-4 py-3.5 bg-[#120f1c] border-b-[2.5px] border-[#07060b] flex items-center justify-between">
          <div>
            <h2 className="font-display text-lg text-[#ffbe3b] uppercase leading-tight">
              Движ и заработок
            </h2>
            <p className="text-[11px] font-bold text-[#a9a2b8]">
              Баланс:{" "}
              <span className="font-mono-num text-[#54e3a7]">
                ${player.balance.toLocaleString("ru-RU")}
              </span>
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="tactile-btn h-9 w-9 rounded-xl bg-[#241f35] border-2 border-[#07060b] shadow-[2px_2px_0_#07060b] flex items-center justify-center text-[#fff7e6]"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="grid grid-cols-3 gap-1.5 px-3 py-2 bg-[#161224] border-b-[2.5px] border-[#07060b]">
          <button
            type="button"
            onClick={() => setTab("dice")}
            className={`rounded-xl py-2 text-[11px] font-display uppercase flex items-center justify-center gap-1 ${
              tab === "dice" ? "comic-btn-gold" : "comic-btn bg-[#1c182a] text-[#a9a2b8]"
            }`}
          >
            <Dices className="w-3.5 h-3.5" />
            <span>Кости</span>
          </button>
          <button
            type="button"
            onClick={() => setTab("mine")}
            className={`rounded-xl py-2 text-[11px] font-display uppercase flex items-center justify-center gap-1 ${
              tab === "mine" ? "comic-btn-red" : "comic-btn bg-[#1c182a] text-[#a9a2b8]"
            }`}
          >
            <Pickaxe className="w-3.5 h-3.5" />
            <span>Шахта</span>
          </button>
          <button
            type="button"
            onClick={() => setTab("kiosk")}
            className={`rounded-xl py-2 text-[11px] font-display uppercase flex items-center justify-center gap-1 ${
              tab === "kiosk" ? "comic-btn-mint" : "comic-btn bg-[#1c182a] text-[#a9a2b8]"
            }`}
          >
            <Store className="w-3.5 h-3.5" />
            <span>Ларёк</span>
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-3 bg-[#14111e]">
          {tab === "dice" && (
            <div className="space-y-3">
              <div className="comic-paper rounded-2xl p-3 space-y-1">
                <div className="font-display text-xs text-[#07060b] uppercase">
                  Енотьи кости (2d6)
                </div>
                <p className="text-[11px] font-bold text-[#3f374f]">
                  Каждый удачный бросок растит множитель и банк! Но выпадет единица — всё сгорит.
                </p>
              </div>

              {dice?.active ? (
                <div className="comic-inset rounded-2xl p-4 space-y-3 text-center">
                  <div className="flex justify-center gap-3 text-4xl">
                    {(dice.last_dice?.length ? dice.last_dice : ["🎲", "🎲"]).map((d, i) => (
                      <div
                        key={i}
                        className="h-16 w-16 rounded-2xl bg-[#f5ebd4] border-[3px] border-[#07060b] shadow-[3px_3px_0_#07060b] flex items-center justify-center font-display text-[#07060b]"
                      >
                        {d}
                      </div>
                    ))}
                  </div>
                  <div className="space-y-0.5">
                    <div className="text-xs font-bold text-[#a9a2b8]">
                      Бросков: {dice.rolls ?? 0} · Множитель ×{(dice.multiplier ?? 1).toFixed(2)}
                    </div>
                    <div className="font-display text-2xl text-[#ffbe3b]">
                      Банк: ${dice.bank ?? 0}
                    </div>
                  </div>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() =>
                        void run(async () => {
                          const res = await api.rollDice();
                          setDice(res.state);
                          await onSync(res);
                        })
                      }
                      className="comic-btn-gold flex-1 rounded-xl py-2.5 text-xs font-display uppercase"
                    >
                      Бросить ещё!
                    </button>
                    <button
                      type="button"
                      disabled={busy || (dice.rolls ?? 0) < 1}
                      onClick={() =>
                        void run(async () => {
                          const res = await api.cashoutDice();
                          setDice(res.state);
                          await onSync(res);
                        })
                      }
                      className="comic-btn-mint flex-1 rounded-xl py-2.5 text-xs font-display uppercase disabled:opacity-35"
                    >
                      Забрать ${dice.bank ?? 0}
                    </button>
                  </div>
                </div>
              ) : (
                <div className="comic-inset rounded-2xl p-4 space-y-3">
                  {dice?.busted && (
                    <div className="rounded-xl bg-[#ef4459]/20 border border-[#ef4459] px-3 py-2 text-xs font-bold text-[#ffb3be] text-center">
                      Перебор [{dice.last_dice?.join(" · ")}]! Попробуйте снова.
                    </div>
                  )}
                  {!dice?.busted && (dice?.payout ?? 0) > 0 && (
                    <div className="rounded-xl bg-[#36c98e]/20 border border-[#36c98e] px-3 py-2 text-xs font-bold text-[#7be4ba] text-center">
                      Прошлый выигрыш: +${dice?.payout}!
                    </div>
                  )}
                  <div className="flex gap-2">
                    {([20, 50, 100] as const).map((s) => (
                      <button
                        key={s}
                        type="button"
                        onClick={() => setStake(s)}
                        className={`flex-1 rounded-xl py-2 text-xs font-display border-2 border-[#07060b] ${
                          stake === s
                            ? "bg-[#ffbe3b] text-[#07060b]"
                            : "bg-[#1a1626] text-[#d6d0c4]"
                        }`}
                      >
                        ${s}
                      </button>
                    ))}
                  </div>
                  <button
                    type="button"
                    disabled={busy || player.balance < stake}
                    onClick={() =>
                      void run(async () => {
                        const res = await api.startDice(stake);
                        setDice(res.state);
                        await onSync(res);
                      })
                    }
                    className="comic-btn-gold w-full rounded-xl py-2.5 text-xs font-display uppercase disabled:opacity-35"
                  >
                    Начать игру (${stake})
                  </button>
                </div>
              )}
            </div>
          )}

          {tab === "mine" && (
            <div className="space-y-3">
              <div className="comic-paper rounded-2xl p-3 space-y-1">
                <div className="font-display text-xs text-[#07060b] uppercase">
                  Сапёр в Шахте (Посёлок Горный)
                </div>
                <p className="text-[11px] font-bold text-[#3f374f]">
                  Вход $25 · 20 клеток породы, среди них 4 обвала. Забирайте золото и топазы до камнепада!
                </p>
              </div>

              {player.current_place !== "Посёлок Горный" && !mine?.active ? (
                <div className="comic-inset rounded-2xl p-4 text-center text-xs text-[#d6d0c4]">
                  Отправляйтесь на остановку <b className="text-[#ffbe3b]">Посёлок Горный</b>, чтобы спуститься в эту штольню!
                </div>
              ) : (
                <div className="comic-inset rounded-2xl p-3 space-y-3">
                  <div className="flex items-center justify-between text-xs font-bold">
                    <span className="text-[#a9a2b8]">
                      В корзине: <b className="text-[#ffbe3b]">${mine?.cash_bank ?? 0}</b>
                    </span>
                    <span className="text-[#54e3a7]">
                      Клеток: {mine?.revealed_count ?? 0}/16
                    </span>
                  </div>
                  <div className="grid grid-cols-5 gap-1.5">
                    {(mine?.cells ?? Array(20).fill("hidden")).map((cell, idx) => (
                      <button
                        key={idx}
                        type="button"
                        disabled={busy || !mine?.active || cell !== "hidden"}
                        onClick={() =>
                          void run(async () => {
                            const res = await api.digMineTile(idx);
                            setMine(res.state);
                            await onSync(res);
                          })
                        }
                        className={`aspect-square rounded-xl border-2 border-[#07060b] text-lg flex items-center justify-center transition ${
                          cell === "hidden"
                            ? "bg-[#2a243d] hover:bg-[#383052] shadow-[2px_2px_0_#07060b]"
                            : cell === "trap"
                            ? "bg-[#ef4459]/40 border-[#ef4459]"
                            : "bg-[#152d25] border-[#36c98e]/60"
                        }`}
                      >
                        {CELL_ICONS[cell] ?? "🪨"}
                      </button>
                    ))}
                  </div>
                  {mine?.active ? (
                    <button
                      type="button"
                      disabled={busy || (mine.revealed_count ?? 0) < 1}
                      onClick={() =>
                        void run(async () => {
                          const res = await api.cashoutMineGrid();
                          setMine(res.state);
                          await onSync(res);
                        })
                      }
                      className="comic-btn-mint w-full rounded-xl py-2.5 text-xs font-display uppercase disabled:opacity-35"
                    >
                      Поднять улов (${mine.cash_bank})
                    </button>
                  ) : (
                    <button
                      type="button"
                      disabled={busy || player.balance < 25}
                      onClick={() =>
                        void run(async () => {
                          const res = await api.startMineGrid();
                          setMine(res.state);
                          await onSync(res);
                        })
                      }
                      className="comic-btn-gold w-full rounded-xl py-2.5 text-xs font-display uppercase disabled:opacity-35"
                    >
                      Спуститься в шахту ($25)
                    </button>
                  )}
                </div>
              )}
            </div>
          )}

          {tab === "kiosk" && (
            <div className="space-y-3">
              {biz?.owned ? (
                <div className="comic-inset rounded-2xl p-4 space-y-3">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="font-display text-base text-[#ffbe3b]">
                        {biz.emoji} {biz.name}
                      </div>
                      <div className="text-[11px] font-bold text-[#a9a2b8]">
                        {biz.place} · Ур. {biz.level}/3 · +${biz.hourly_income}/ч
                      </div>
                    </div>
                    <span className="comic-tag bg-[#36c98e] px-2 py-0.5 text-[10px] font-display text-[#07120d]">
                      <span>ВСЕГО ${biz.total_earned ?? 0}</span>
                    </span>
                  </div>
                  <div className="rounded-xl bg-black/30 p-3 flex items-center justify-between gap-2">
                    <div>
                      <div className="text-[10px] uppercase text-[#a9a2b8] font-bold">
                        Накопилось ({biz.hours_ready ?? 0}/12 ч)
                      </div>
                      <div className="font-display text-xl text-[#54e3a7]">
                        +${biz.pending_cash ?? 0}
                      </div>
                    </div>
                    <button
                      type="button"
                      disabled={busy || (biz.pending_cash ?? 0) < 5}
                      onClick={() =>
                        void run(async () => {
                          const res = await api.collectBusiness();
                          setBiz(res.business);
                          await onSync(res);
                        })
                      }
                      className="comic-btn-mint rounded-xl px-4 py-2 text-xs font-display uppercase disabled:opacity-35"
                    >
                      Снять
                    </button>
                  </div>
                  {biz.upgrade_cost && (
                    <button
                      type="button"
                      disabled={busy || player.balance < biz.upgrade_cost}
                      onClick={() =>
                        void run(async () => {
                          const res = await api.buyBusiness();
                          setBiz(res.business);
                          await onSync(res);
                        })
                      }
                      className="comic-btn-gold w-full rounded-xl py-2.5 text-xs font-display uppercase disabled:opacity-35"
                    >
                      Улучшить точку (${biz.upgrade_cost})
                    </button>
                  )}
                </div>
              ) : (
                <div className="space-y-2.5">
                  <div className="comic-paper rounded-2xl p-3 space-y-1">
                    <div className="font-display text-xs text-[#07060b] uppercase">
                      Своя точка на «{player.current_place}»
                    </div>
                    <p className="text-[11px] font-bold text-[#3f374f]">
                      Копит пассивную выручку до 12 часов. Можно улучшить до 3 уровня!
                    </p>
                  </div>
                  {(biz?.catalog ?? []).map((item) => (
                    <div
                      key={item.key}
                      className="comic-inset rounded-2xl p-3.5 flex items-center justify-between gap-3"
                    >
                      <div className="min-w-0">
                        <div className="font-display text-xs text-[#f5ebd4]">
                          {item.emoji} {item.name}
                        </div>
                        <div className="text-[10px] font-bold text-[#54e3a7]">
                          +${item.hourly_income}/ч · {item.bonus_desc}
                        </div>
                      </div>
                      <button
                        type="button"
                        disabled={busy || player.balance < item.cost}
                        onClick={() =>
                          void run(async () => {
                            const res = await api.buyBusiness(item.key);
                            setBiz(res.business);
                            await onSync(res);
                          })
                        }
                        className="comic-btn-gold shrink-0 rounded-xl px-3 py-2 text-xs font-mono-num font-display disabled:opacity-35"
                      >
                        ${item.cost}
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
