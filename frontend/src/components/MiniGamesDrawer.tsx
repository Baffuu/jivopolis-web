import { useEffect, useState } from "react";
import { Brain, CheckCircle2, Dices, MapPin, Pickaxe, Spade, Store, Terminal, X } from "lucide-react";
import { api } from "../lib/api";
import { playSfx } from "../lib/sounds";
import { haptic } from "../lib/telegram";
import {
  BlackjackState,
  BusinessInfo,
  DailyCacheItem,
  DiceGameState,
  MemoryState,
  MineGridState,
  Player,
  TerminalState,
} from "../types/game";

export type LeisureTab = "dice" | "mine" | "terminal" | "blackjack" | "memory" | "caches" | "kiosk";

interface Props {
  initialTab?: LeisureTab;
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
  const [tab, setTab] = useState<LeisureTab>(initialTab);
  const [dice, setDice] = useState<DiceGameState | null>(null);
  const [mine, setMine] = useState<MineGridState | null>(null);
  const [biz, setBiz] = useState<BusinessInfo | null>(null);
  const [terminal, setTerminal] = useState<TerminalState | null>(null);
  const [bj, setBj] = useState<BlackjackState | null>(null);
  const [mem, setMem] = useState<MemoryState | null>(null);
  const [codeDraft, setCodeDraft] = useState("");
  const [caches, setCaches] = useState<DailyCacheItem[]>([]);
  const [stake, setStake] = useState<5 | 15 | 30>(5);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void api.getDice().then(setDice).catch(() => {});
    void api.getMineGrid().then(setMine).catch(() => {});
    void api.getBusiness().then(setBiz).catch(() => {});
    void api.getTerminal().then(setTerminal).catch(() => {});
    void api.getBlackjack().then(setBj).catch(() => {});
    void api.getMemory().then(setMem).catch(() => {});
    void api.getCaches().then(setCaches).catch(() => {});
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
    <div className="fixed inset-0 z-40 bg-black/75 backdrop-blur-sm flex items-end sm:items-center justify-center">
      <div className="w-full max-w-lg max-h-[88vh] bg-[#14111e] border border-white/10 shadow-2xl modal-pop rounded-t-3xl sm:rounded-3xl flex flex-col overflow-hidden">
        <div className="px-4 py-3.5 bg-[#100e17] border-b border-white/[0.08] flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-[#f5ebd4] leading-tight">
              Досуг
            </h2>
            <p className="text-[11px] text-[#a9a2b8]">
              Баланс:{" "}
              <span className="font-mono-num text-[#54e3a7]">
                ${player.balance.toLocaleString("ru-RU")}
              </span>
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="h-8 w-8 rounded-xl bg-white/[0.06] hover:bg-white/[0.12] flex items-center justify-center text-[#f5ebd4] transition"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex gap-1 overflow-x-auto no-scrollbar px-2.5 pt-1.5 bg-[#100e17] border-b border-white/[0.08]">
          {(
            [
              { id: "dice", label: "Кости", Icon: Dices },
              { id: "blackjack", label: "21", Icon: Spade },
              { id: "memory", label: "Мемори", Icon: Brain },
              { id: "mine", label: "Шахта", Icon: Pickaxe },
              { id: "terminal", label: "Код", Icon: Terminal },
              { id: "caches", label: "Тайник", Icon: MapPin },
              { id: "kiosk", label: "Ларёк", Icon: Store },
            ] as const
          ).map(({ id, label, Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`shrink-0 px-2.5 pb-2 pt-1.5 text-[10px] font-medium flex flex-col items-center gap-1 border-b-2 transition ${
                tab === id
                  ? "border-[#ffbe3b] text-[#ffcf56]"
                  : "border-transparent text-[#a9a2b8] hover:text-[#f5ebd4]"
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              <span>{label}</span>
            </button>
          ))}
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-3 bg-[#14111e]">
          {tab === "blackjack" && (
            <div className="space-y-3">
              <div className="soft-card rounded-2xl p-3.5 space-y-1">
                <div className="text-xs font-semibold text-[#ffcf56]">21 у Енота (Блэкджек)</div>
                <p className="text-[11px] text-[#a9a2b8]">Наберите ближе к 21, чем дилер. Натуральный блэкджек платит ×2.5!</p>
              </div>
              {bj && (bj.player_cards?.length ?? 0) > 0 && (
                <div className="soft-card rounded-2xl p-4 space-y-3">
                  <div className="space-y-1.5">
                    <div className="text-[11px] text-[#a9a2b8]">
                      Дилер {bj.dealer_total != null ? `(${bj.dealer_total})` : ""}
                    </div>
                    <div className="flex gap-2">
                      {(bj.dealer_cards ?? []).map((c, i) => (
                        <span key={i} className="h-12 w-10 rounded-xl bg-[#f5ebd4] text-[#0c0a12] font-mono-num font-bold text-sm flex items-center justify-center">
                          {c}
                        </span>
                      ))}
                    </div>
                  </div>
                  <div className="space-y-1.5">
                    <div className="text-[11px] text-[#54e3a7]">
                      Вы ({bj.player_total ?? 0}) · Ставка ${bj.stake ?? stake}
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {(bj.player_cards ?? []).map((c, i) => (
                        <span key={i} className="h-12 w-10 rounded-xl bg-[#ffcf56] text-[#0c0a12] font-mono-num font-bold text-sm flex items-center justify-center">
                          {c}
                        </span>
                      ))}
                    </div>
                  </div>
                  {bj.result && (
                    <div className="text-xs font-semibold text-[#ffcf56]">{bj.result}</div>
                  )}
                </div>
              )}
              {bj?.active ? (
                <div className="grid grid-cols-3 gap-2">
                  <button type="button" disabled={busy} onClick={() => void run(async () => { const r = await api.actionBlackjack("hit"); setBj(r.state); await onSync(r); })} className="rounded-xl bg-[#36c98e] text-[#07120d] py-2.5 text-xs font-bold">Ещё</button>
                  <button type="button" disabled={busy} onClick={() => void run(async () => { const r = await api.actionBlackjack("stand"); setBj(r.state); await onSync(r); })} className="rounded-xl bg-[#ffbe3b] text-[#0c0a12] py-2.5 text-xs font-bold">Хватит</button>
                  <button type="button" disabled={busy || (bj.player_cards?.length ?? 0) !== 2 || player.balance < (bj.stake ?? 5)} onClick={() => void run(async () => { const r = await api.actionBlackjack("double"); setBj(r.state); await onSync(r); })} className="rounded-xl bg-white/10 text-[#f5ebd4] py-2.5 text-xs font-bold disabled:opacity-35">×2</button>
                </div>
              ) : (
                <div className="space-y-2">
                  <div className="grid grid-cols-3 gap-2">
                    {([5, 15, 30] as const).map((s) => (
                      <button key={s} type="button" onClick={() => setStake(s)} className={`rounded-xl py-2 text-xs font-mono-num font-bold border ${stake === s ? "bg-[#ffbe3b] text-[#0c0a12] border-[#ffbe3b]" : "bg-white/[0.04] text-[#f5ebd4] border-white/10"}`}>
                        ${s}
                      </button>
                    ))}
                  </div>
                  <button type="button" disabled={busy || player.balance < stake} onClick={() => void run(async () => { const r = await api.startBlackjack(stake); setBj(r.state); await onSync(r); })} className="w-full rounded-xl bg-[#ffbe3b] text-[#0c0a12] py-2.5 text-xs font-bold disabled:opacity-35">
                    Сдать карты (${stake})
                  </button>
                </div>
              )}
            </div>
          )}

          {tab === "memory" && (
            <div className="space-y-3">
              <div className="soft-card rounded-2xl p-3.5 space-y-1">
                <div className="text-xs font-semibold text-[#54e3a7]">Архивное Мемори (6 пар)</div>
                <p className="text-[11px] text-[#a9a2b8]">Откройте все пары. Уложитесь в 18 ходов — получите +$15 (раз в день бесплатно) и жетон метро!</p>
              </div>
              {mem?.tiles?.length ? (
                <>
                  <div className="flex justify-between text-[11px] text-[#a9a2b8] px-1">
                    <span>Ходов: <b className="font-mono-num text-[#f5ebd4]">{mem.flips ?? 0}</b></span>
                    {mem.won && <span className="text-[#54e3a7] font-semibold">Победа!</span>}
                  </div>
                  <div className="grid grid-cols-4 gap-2">
                    {mem.tiles.map((t) => (
                      <button
                        key={t.idx}
                        type="button"
                        disabled={busy || !mem.active || t.matched}
                        onClick={() => void run(async () => { const r = await api.flipMemory(t.idx); setMem(r.state); if (r.state.won) playSfx("win"); await onSync(r); })}
                        className={`h-16 rounded-2xl border text-2xl flex items-center justify-center transition ${
                          t.matched
                            ? "bg-[#36c98e]/20 border-[#36c98e]/50"
                            : t.emoji
                            ? "bg-[#ffbe3b]/20 border-[#ffbe3b]/60"
                            : "bg-white/[0.05] border-white/10 hover:border-white/25"
                        }`}
                      >
                        {t.emoji ?? "✦"}
                      </button>
                    ))}
                  </div>
                </>
              ) : null}
              {!mem?.active && (
                <button type="button" disabled={busy || (!mem?.free_available && player.balance < (mem?.cost ?? 10))} onClick={() => void run(async () => { const r = await api.startMemory(); setMem(r.state); await onSync(r); })} className="w-full rounded-xl bg-[#ffbe3b] text-[#0c0a12] py-2.5 text-xs font-bold disabled:opacity-35">
                  {mem?.free_available ? "Начать бесплатно сегодня" : `Играть ($${mem?.cost ?? 10})`}
                </button>
              )}
            </div>
          )}

          {tab === "terminal" && (
            <div className="space-y-3">
              <div className="soft-card rounded-2xl p-3.5 space-y-1">
                <div className="text-xs font-semibold text-[#54e3a7]">
                  Терминал 19:45 · Подбор кода
                </div>
                <p className="text-[11px] text-[#a9a2b8] leading-relaxed">
                  Подберите 4 <b>разные</b> цифры за 5 попыток. Зелёная — точное место, жёлтая — цифра есть, но не там. Приз до <b>+$28</b> (раз в день бесплатно с шансом лутбокса)!
                </p>
              </div>

              {terminal && !terminal.active && (
                <div className="space-y-2.5">
                  {terminal.secret_revealed && (
                    <div
                      className={`rounded-xl px-3.5 py-2.5 text-xs border ${
                        terminal.won
                          ? "bg-[#36c98e]/15 border-[#36c98e]/40 text-[#54e3a7]"
                          : "bg-rose-500/15 border-rose-400/35 text-rose-200"
                      }`}
                    >
                      {terminal.won
                        ? `Код ${terminal.secret_revealed} взломан!`
                        : `Попытки кончились. Код был: ${terminal.secret_revealed}`}
                    </div>
                  )}
                  <button
                    type="button"
                    disabled={busy || (!terminal.free_available && player.balance < terminal.cost)}
                    onClick={() =>
                      void run(async () => {
                        const res = await api.startTerminal();
                        setTerminal(res.state);
                        setCodeDraft("");
                        await onSync(res);
                      })
                    }
                    className="w-full rounded-xl bg-[#ffbe3b] text-[#0c0a12] py-2.5 text-xs font-bold disabled:opacity-40"
                  >
                    {terminal.free_available
                      ? "Подключиться (бесплатно сегодня)"
                      : `Новая попытка ($${terminal.cost})`}
                  </button>
                </div>
              )}

              {terminal && terminal.history.length > 0 && (
                <div className="space-y-1.5">
                  {terminal.history.map((row, idx) => (
                    <div key={idx} className="grid grid-cols-4 gap-1.5">
                      {row.guess.split("").map((d, ci) => {
                        const mark = row.marks[ci];
                        const cls =
                          mark === "exact"
                            ? "bg-[#36c98e]/25 border-[#36c98e] text-[#6ef0bc]"
                            : mark === "near"
                            ? "bg-[#ffbe3b]/20 border-[#ffbe3b] text-[#ffd773]"
                            : "bg-white/[0.04] border-white/10 text-[#8f879e]";
                        return (
                          <div
                            key={ci}
                            className={`h-11 rounded-xl border font-mono-num text-base font-bold flex items-center justify-center ${cls}`}
                          >
                            {d}
                          </div>
                        );
                      })}
                    </div>
                  ))}
                </div>
              )}

              {terminal?.active && (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (codeDraft.length !== 4) return;
                    void run(async () => {
                      const res = await api.guessTerminal(codeDraft);
                      setTerminal(res.state);
                      setCodeDraft("");
                      if (res.state.won) playSfx("win");
                      await onSync(res);
                    });
                  }}
                  className="flex gap-2"
                >
                  <input
                    value={codeDraft}
                    onChange={(e) => setCodeDraft(e.target.value.replace(/\D/g, "").slice(0, 4))}
                    inputMode="numeric"
                    maxLength={4}
                    placeholder="4 цифры, напр. 1945"
                    className="flex-1 rounded-xl bg-black/40 border border-white/15 px-3.5 py-2.5 text-sm font-mono-num tracking-[0.25em] text-center text-[#f5ebd4] focus:outline-none focus:border-[#ffbe3b]"
                  />
                  <button
                    type="submit"
                    disabled={busy || codeDraft.length !== 4}
                    className="rounded-xl bg-[#36c98e] text-[#07120d] font-bold px-4 text-xs disabled:opacity-35"
                  >
                    Ввод
                  </button>
                </form>
              )}
            </div>
          )}

          {tab === "caches" && (
            <div className="space-y-2.5">
              <div className="soft-card rounded-2xl p-3.5 space-y-1">
                <div className="text-xs font-semibold text-[#ffcf56]">
                  Городские тайники на сегодня
                </div>
                <p className="text-[11px] text-[#a9a2b8]">
                  Разгадайте остановку по подсказке, доедьте туда на метро и заберите клад. Вы сейчас на «{player.current_place}».
                </p>
              </div>
              {caches.length === 0 ? (
                <div className="text-xs text-[#a9a2b8] text-center py-6">
                  Загружаем подсказки…
                </div>
              ) : (
                caches.map((c) => (
                  <div
                    key={c.idx}
                    className={`rounded-2xl p-3.5 border space-y-2 ${
                      c.found
                        ? "bg-[#36c98e]/10 border-[#36c98e]/35"
                        : c.at_cache
                        ? "bg-[#ffbe3b]/12 border-[#ffbe3b]/45"
                        : "soft-card"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="text-xs font-semibold text-[#f5ebd4]">
                          {c.idx + 1}. {c.title}
                        </div>
                        <div className="text-[10px] text-[#ffcf56] font-mono-num mt-0.5">
                          {c.reward_label}
                        </div>
                      </div>
                      {c.found && <CheckCircle2 className="w-4 h-4 text-[#54e3a7] shrink-0" />}
                    </div>
                    <p className="text-[11px] text-[#d6d0c4] leading-relaxed">
                      «{c.clue}»
                    </p>
                    {c.found ? (
                      <div className="text-[10px] font-medium text-[#54e3a7]">
                        Найдено на «{c.place_revealed}»
                      </div>
                    ) : c.at_cache ? (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() =>
                          void run(async () => {
                            const res = await api.claimCache(c.idx);
                            setCaches(res.caches);
                            playSfx("win");
                            await onSync(res);
                          })
                        }
                        className="w-full rounded-xl bg-[#ffbe3b] text-[#0c0a12] py-2 text-xs font-bold"
                      >
                        Обыскать тайник здесь!
                      </button>
                    ) : (
                      <div className="text-[10px] text-[#a9a2b8]">
                        Подсказка ведёт на другую остановку
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          )}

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
                    {([5, 15, 30] as const).map((s) => (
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
                      disabled={busy || player.balance < 10}
                      onClick={() =>
                        void run(async () => {
                          const res = await api.startMineGrid();
                          setMine(res.state);
                          await onSync(res);
                        })
                      }
                      className="comic-btn-gold w-full rounded-xl py-2.5 text-xs font-display uppercase disabled:opacity-35"
                    >
                      Спуститься в шахту ($10)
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
