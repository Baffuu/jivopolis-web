import { useCallback, useEffect, useState } from "react";
import {
  Ban,
  CheckCircle2,
  CloudSun,
  Coins,
  Gift,
  HeartPulse,
  KeyRound,
  MapPin,
  RefreshCw,
  Search,
  Shield,
  Sparkles,
  Trash2,
  UserPlus,
  Users,
} from "lucide-react";
import { api } from "../lib/api";
import { AdminOverview, AdminPlayerRow } from "../types/game";

interface Props {
  adminId: number;
  onNotify: (msg: string) => void;
  onRefreshWorld: () => Promise<void>;
}

type AdminTab = "world" | "beta" | "players";

const WEATHER_OPTIONS = [
  { code: 0, label: "☀️ Ясно" },
  { code: 1, label: "☁️ Облачно" },
  { code: 2, label: "🌧️ Дождь" },
  { code: 3, label: "❄️ Снег" },
  { code: 4, label: "⛈️ Гроза" },
  { code: 5, label: "🌀 Ураган" },
];

export function AdminPanel({ adminId, onNotify, onRefreshWorld }: Props) {
  const [tab, setTab] = useState<AdminTab>("world");
  const [overview, setOverview] = useState<AdminOverview | null>(null);
  const [players, setPlayers] = useState<AdminPlayerRow[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [query, setQuery] = useState("");
  const [betaIdInput, setBetaIdInput] = useState("");
  const [betaNoteInput, setBetaNoteInput] = useState("");
  const [moneyDelta, setMoneyDelta] = useState("1000");
  const [xpDelta, setXpDelta] = useState("50");
  const [itemKey, setItemKey] = useState("");
  const [itemQty, setItemQty] = useState("1");
  const [targetPlace, setTargetPlace] = useState("");
  const [treasuryDelta, setTreasuryDelta] = useState("5000");
  const [busy, setBusy] = useState(false);

  const loadOverview = useCallback(async () => {
    const ov = await api.adminGetOverview();
    setOverview(ov);
    setItemKey((prev) => prev || ov.items_catalog[0]?.key || "");
    setTargetPlace((prev) => prev || ov.places[0] || "Вокзальная");
  }, []);

  const loadPlayers = useCallback(async (q = "") => {
    const rows = await api.adminListPlayers(q);
    setPlayers(rows);
    setSelectedId((prev) =>
      prev && rows.some((r) => r.telegram_id === prev) ? prev : rows[0]?.telegram_id ?? null
    );
  }, []);

  useEffect(() => {
    void (async () => {
      try {
        await Promise.all([loadOverview(), loadPlayers("")]);
      } catch (err) {
        onNotify(err instanceof Error ? err.message : "Ошибка загрузки админки");
      }
    })();
  }, [loadOverview, loadPlayers, onNotify]);

  const runTask = async (fn: () => Promise<void>) => {
    setBusy(true);
    try {
      await fn();
    } catch (err) {
      onNotify(err instanceof Error ? err.message : "Ошибка команды");
    } finally {
      setBusy(false);
    }
  };

  const selectedPlayer = players.find((p) => p.telegram_id === selectedId) ?? null;

  return (
    <div className="space-y-3">
      {/* Admin Badge Header */}
      <div className="rounded-2xl bg-gradient-to-r from-rose-500/20 via-amber-500/15 to-rose-500/10 border border-rose-400/35 px-3.5 py-2.5 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <Shield className="w-4 h-4 text-rose-300 shrink-0" />
          <div className="min-w-0">
            <div className="text-xs font-extrabold text-[#f4efe6] truncate">
              Мэрия Root · Режим администратора
            </div>
            <div className="text-[10px] font-mono-num text-rose-200/80">
              ADMIN ID: {adminId}
            </div>
          </div>
        </div>
        <button
          disabled={busy}
          onClick={() =>
            void runTask(async () => {
              await Promise.all([loadOverview(), loadPlayers(query)]);
            })
          }
          className="arcade-key h-8 w-8 rounded-xl bg-[#202638] border border-white/15 flex items-center justify-center text-[#f4efe6] shrink-0"
          title="Обновить"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${busy ? "animate-spin" : ""}`} />
        </button>
      </div>

      {/* Sub-navigation */}
      <div className="grid grid-cols-3 gap-1.5">
        {[
          { id: "world", label: "Мир", icon: CloudSun },
          { id: "beta", label: "Бета", icon: KeyRound },
          { id: "players", label: "Игроки", icon: Users },
        ].map(({ id, label, icon: Icon }) => {
          const active = tab === id;
          return (
            <button
              key={id}
              onClick={() => setTab(id as AdminTab)}
              className={`rounded-xl py-2 text-[11px] font-extrabold flex items-center justify-center gap-1.5 ${
                active
                  ? "arcade-key-amber"
                  : "arcade-key bg-[#1b2131] border border-white/10 text-[#d6d0c4]"
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              <span>{label}</span>
            </button>
          );
        })}
      </div>

      {/* TAB 1: OVERVIEW & WORLD */}
      {tab === "world" && overview && (
        <div className="space-y-3">
          <div className="grid grid-cols-3 gap-2 text-center">
            <div className="rounded-xl lantern-inset p-2.5">
              <div className="text-sm font-mono-num font-black text-[#f4efe6]">
                {overview.stats.total_users}
              </div>
              <div className="text-[10px] text-[#9aa0b4]">Игроков</div>
            </div>
            <div className="rounded-xl lantern-inset p-2.5">
              <div className="text-sm font-mono-num font-black text-[#7ecba1]">
                {overview.stats.total_clans}
              </div>
              <div className="text-[10px] text-[#9aa0b4]">Кланов</div>
            </div>
            <div className="rounded-xl lantern-inset p-2.5">
              <div className="text-sm font-mono-num font-black text-[#ffd27d]">
                ${overview.stats.treasury.toLocaleString("ru-RU")}
              </div>
              <div className="text-[10px] text-[#9aa0b4]">Казна</div>
            </div>
          </div>

          <div className="rounded-xl lantern-inset px-3 py-2 flex items-center justify-between text-[11px] text-[#9aa0b4]">
            <span>В пути: {overview.stats.traveling_users}</span>
            <span>Тюрьма: {overview.stats.imprisoned_users}</span>
            <span>Бан: {overview.stats.banned_users}</span>
            <span>0 HP: {overview.stats.dead_users}</span>
          </div>

          {/* Weather Picker */}
          <div className="rounded-2xl lantern-inset p-3 space-y-2">
            <div className="flex items-center justify-between text-xs font-bold text-[#f4efe6]">
              <span>Погода сейчас:</span>
              <span className="text-[#ffd27d]">
                {overview.world.weather_today.emoji} {overview.world.weather_today.label}
              </span>
            </div>
            <div className="grid grid-cols-3 gap-1.5">
              {WEATHER_OPTIONS.map((w) => (
                <button
                  key={w.code}
                  disabled={busy}
                  onClick={() =>
                    void runTask(async () => {
                      const res = await api.adminWorldAction({
                        action: "set_weather",
                        weather_code: w.code,
                      });
                      onNotify(res.event);
                      await Promise.all([loadOverview(), onRefreshWorld()]);
                    })
                  }
                  className={`arcade-key rounded-lg py-1.5 px-2 text-[11px] font-bold border ${
                    overview.world.weather_today.code === w.code
                      ? "bg-[#efb15c]/25 border-[#efb15c] text-[#ffd27d]"
                      : "bg-black/30 border-white/10 text-[#d6d0c4]"
                  }`}
                >
                  {w.label}
                </button>
              ))}
            </div>
          </div>

          {/* Treasury & Global Ticks */}
          <div className="rounded-2xl lantern-inset p-3 space-y-2.5">
            <div className="text-xs font-bold text-[#f4efe6]">Казна и циклы мира</div>
            <div className="flex gap-1.5">
              <input
                type="number"
                value={treasuryDelta}
                onChange={(e) => setTreasuryDelta(e.target.value)}
                className="flex-1 min-w-0 rounded-lg bg-black/40 border border-white/10 px-2.5 py-1.5 text-xs font-mono-num text-[#f4efe6]"
                placeholder="+/- сумма"
              />
              <button
                disabled={busy}
                onClick={() =>
                  void runTask(async () => {
                    const res = await api.adminWorldAction({
                      action: "adjust_treasury",
                      amount: parseInt(treasuryDelta || "0", 10),
                    });
                    onNotify(res.event);
                    await Promise.all([loadOverview(), onRefreshWorld()]);
                  })
                }
                className="arcade-key-amber rounded-lg px-3 py-1.5 text-xs font-extrabold shrink-0"
              >
                В казну
              </button>
            </div>
            <div className="grid grid-cols-2 gap-1.5">
              <button
                disabled={busy}
                onClick={() =>
                  void runTask(async () => {
                    const res = await api.adminWorldAction({ action: "refill_shop24" });
                    onNotify(res.event);
                    await Promise.all([loadOverview(), onRefreshWorld()]);
                  })
                }
                className="arcade-key rounded-xl bg-[#202638] border border-white/12 py-2 text-[11px] font-bold text-[#7ecba1]"
              >
                🚚 Завоз в 24/7
              </button>
              <button
                disabled={busy}
                onClick={() =>
                  void runTask(async () => {
                    const res = await api.adminWorldAction({ action: "tick_world" });
                    onNotify(res.event);
                    await Promise.all([loadOverview(), onRefreshWorld()]);
                  })
                }
                className="arcade-key rounded-xl bg-[#202638] border border-white/12 py-2 text-[11px] font-bold text-[#ffd27d]"
              >
                ⚡ Тик мира
              </button>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: CLOSED BETA ALLOWLIST */}
      {tab === "beta" && overview && (
        <div className="space-y-3">
          <div className="rounded-2xl lantern-inset p-3 space-y-1.5 text-[11px]">
            <div className="flex items-center justify-between">
              <span className="text-[#9aa0b4]">Режим входа:</span>
              <span
                className={`font-extrabold ${
                  overview.beta.env_ids.length === 0 && overview.beta.db_entries.length === 0
                    ? "text-[#7ecba1]"
                    : "text-[#ffd27d]"
                }`}
              >
                {overview.beta.env_ids.length === 0 && overview.beta.db_entries.length === 0
                  ? "ОТКРЫТЫЙ"
                  : "ЗАКРЫТАЯ БЕТА"}
              </span>
            </div>
            <div className="text-[#9aa0b4]">
              ADMIN_IDS:{" "}
              <span className="font-mono-num text-[#f4efe6]">
                {overview.beta.admin_ids.join(", ") || "—"}
              </span>
            </div>
            <div className="text-[#9aa0b4]">
              .env BETA_USER_IDS:{" "}
              <span className="font-mono-num text-[#f4efe6]">
                {overview.beta.env_ids.join(", ") || "—"}
              </span>
            </div>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              const parsed = parseInt(betaIdInput.trim(), 10);
              if (!parsed || parsed <= 0) {
                onNotify("Укажите корректный числовой Telegram ID");
                return;
              }
              void runTask(async () => {
                const res = await api.adminAddBeta(parsed, betaNoteInput.trim() || undefined);
                onNotify(res.event);
                setBetaIdInput("");
                setBetaNoteInput("");
                setOverview((prev) => (prev ? { ...prev, beta: res.beta } : prev));
              });
            }}
            className="rounded-2xl lantern-inset p-3 space-y-2"
          >
            <div className="text-xs font-bold text-[#f4efe6] flex items-center gap-1.5">
              <UserPlus className="w-3.5 h-3.5 text-[#7ecba1]" />
              <span>Выдать доступ в бету</span>
            </div>
            <div className="grid grid-cols-2 gap-1.5">
              <input
                type="number"
                value={betaIdInput}
                onChange={(e) => setBetaIdInput(e.target.value)}
                placeholder="Telegram ID"
                className="rounded-lg bg-black/40 border border-white/10 px-2.5 py-1.5 text-xs font-mono-num text-[#f4efe6]"
              />
              <input
                type="text"
                value={betaNoteInput}
                onChange={(e) => setBetaNoteInput(e.target.value)}
                placeholder="Ник / заметка"
                className="rounded-lg bg-black/40 border border-white/10 px-2.5 py-1.5 text-xs text-[#f4efe6]"
              />
            </div>
            <button
              type="submit"
              disabled={busy}
              className="arcade-key-mint w-full rounded-xl py-2 text-xs font-extrabold"
            >
              Добавить в белый список
            </button>
          </form>

          <div className="space-y-1.5">
            <div className="text-[11px] font-bold text-[#9aa0b4]">
              Список в базе ({overview.beta.db_entries.length})
            </div>
            {overview.beta.db_entries.length === 0 ? (
              <div className="rounded-xl lantern-inset p-3 text-center text-[11px] text-[#9aa0b4]">
                В базе пока никого нет
              </div>
            ) : (
              overview.beta.db_entries.map((b) => (
                <div
                  key={b.telegram_id}
                  className="rounded-xl lantern-inset px-3 py-2 flex items-center justify-between gap-2 text-xs"
                >
                  <div className="min-w-0">
                    <div className="font-mono-num font-bold text-[#f4efe6]">{b.telegram_id}</div>
                    {b.note && (
                      <div className="text-[10px] text-[#9aa0b4] truncate">{b.note}</div>
                    )}
                  </div>
                  <button
                    disabled={busy}
                    onClick={() =>
                      void runTask(async () => {
                        const res = await api.adminRemoveBeta(b.telegram_id);
                        onNotify(res.event);
                        setOverview((prev) => (prev ? { ...prev, beta: res.beta } : prev));
                      })
                    }
                    className="arcade-key rounded-lg bg-rose-500/20 border border-rose-400/30 p-1.5 text-rose-300 shrink-0"
                    title="Убрать из беты"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* TAB 3: PLAYERS & MODERATION */}
      {tab === "players" && (
        <div className="space-y-3">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void runTask(() => loadPlayers(query));
            }}
            className="flex gap-1.5"
          >
            <div className="relative flex-1">
              <Search className="w-3.5 h-3.5 text-[#9aa0b4] absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Ник или Telegram ID..."
                className="w-full lantern-inset rounded-xl pl-8 pr-3 py-2 text-xs text-[#f4efe6]"
              />
            </div>
            <button
              type="submit"
              disabled={busy}
              className="arcade-key-amber rounded-xl px-3 py-2 text-xs font-extrabold shrink-0"
            >
              Поиск
            </button>
          </form>

          {/* Compact Player Selector Strip */}
          <div className="max-h-40 overflow-y-auto space-y-1 pr-0.5">
            {players.map((p) => {
              const active = p.telegram_id === selectedId;
              return (
                <button
                  key={p.telegram_id}
                  onClick={() => setSelectedId(p.telegram_id)}
                  className={`w-full rounded-xl px-3 py-2 text-left flex items-center justify-between gap-2 border transition ${
                    active
                      ? "bg-[#efb15c]/15 border-[#efb15c]/60"
                      : "lantern-inset border-white/5 hover:bg-white/[0.04]"
                  }`}
                >
                  <div className="min-w-0">
                    <div className="text-xs font-bold text-[#f4efe6] truncate">
                      {p.race} {p.nickname} {p.is_banned ? "🚫" : ""}
                    </div>
                    <div className="text-[10px] font-mono-num text-[#9aa0b4]">
                      ID {p.telegram_id} · Ур.{p.level} · {p.current_place}
                    </div>
                  </div>
                  <div className="text-right font-mono-num shrink-0">
                    <div className="text-xs font-bold text-[#ffd27d]">${p.balance}</div>
                    <div className="text-[10px] text-[#7ecba1]">❤️ {p.health}</div>
                  </div>
                </button>
              );
            })}
          </div>

          {selectedPlayer && (
            <div className="rounded-2xl lantern-inset p-3 space-y-2.5 border border-[#efb15c]/30">
              <div className="flex items-center justify-between gap-2">
                <div className="text-xs font-extrabold text-[#ffd27d] truncate">
                  Управление: {selectedPlayer.race} {selectedPlayer.nickname}
                </div>
                <button
                  disabled={busy}
                  onClick={() =>
                    void runTask(async () => {
                      const res = await api.adminPlayerAction(selectedPlayer.telegram_id, {
                        action: "restore",
                      });
                      onNotify(res.event);
                      setPlayers((prev) =>
                        prev.map((row) =>
                          row.telegram_id === res.player.telegram_id ? res.player : row
                        )
                      );
                      await onRefreshWorld();
                    })
                  }
                  className="arcade-key-mint rounded-lg px-2.5 py-1 text-[10px] font-extrabold flex items-center gap-1 shrink-0"
                >
                  <HeartPulse className="w-3 h-3" />
                  100 HP / Воля
                </button>
              </div>

              {/* Money & XP */}
              <div className="grid grid-cols-2 gap-1.5">
                <div className="flex gap-1">
                  <input
                    type="number"
                    value={moneyDelta}
                    onChange={(e) => setMoneyDelta(e.target.value)}
                    className="w-full min-w-0 rounded-lg bg-black/40 border border-white/10 px-2 py-1 text-[11px] font-mono-num text-[#f4efe6]"
                  />
                  <button
                    disabled={busy}
                    onClick={() =>
                      void runTask(async () => {
                        const res = await api.adminPlayerAction(selectedPlayer.telegram_id, {
                          action: "add_money",
                          amount: parseInt(moneyDelta || "0", 10),
                        });
                        onNotify(res.event);
                        setPlayers((prev) =>
                          prev.map((row) =>
                            row.telegram_id === res.player.telegram_id ? res.player : row
                          )
                        );
                        await onRefreshWorld();
                      })
                    }
                    className="arcade-key-amber rounded-lg px-2 py-1 text-[11px] font-extrabold shrink-0 flex items-center gap-0.5"
                    title="Изменить баланс"
                  >
                    <Coins className="w-3 h-3" />$
                  </button>
                </div>

                <div className="flex gap-1">
                  <input
                    type="number"
                    value={xpDelta}
                    onChange={(e) => setXpDelta(e.target.value)}
                    className="w-full min-w-0 rounded-lg bg-black/40 border border-white/10 px-2 py-1 text-[11px] font-mono-num text-[#f4efe6]"
                  />
                  <button
                    disabled={busy}
                    onClick={() =>
                      void runTask(async () => {
                        const res = await api.adminPlayerAction(selectedPlayer.telegram_id, {
                          action: "add_xp",
                          amount: parseInt(xpDelta || "0", 10),
                        });
                        onNotify(res.event);
                        setPlayers((prev) =>
                          prev.map((row) =>
                            row.telegram_id === res.player.telegram_id ? res.player : row
                          )
                        );
                        await onRefreshWorld();
                      })
                    }
                    className="arcade-key rounded-lg bg-[#202638] border border-white/15 px-2 py-1 text-[11px] font-extrabold text-[#7ecba1] shrink-0 flex items-center gap-0.5"
                    title="Выдать опыт"
                  >
                    <Sparkles className="w-3 h-3" />
                    XP
                  </button>
                </div>
              </div>

              {/* Give Item */}
              {overview && (
                <div className="flex gap-1">
                  <select
                    value={itemKey}
                    onChange={(e) => setItemKey(e.target.value)}
                    className="flex-1 min-w-0 rounded-lg bg-[#0d111b] border border-white/15 px-2 py-1.5 text-[11px] text-[#f4efe6]"
                  >
                    {overview.items_catalog.map((it) => (
                      <option key={it.key} value={it.key}>
                        {it.emoji} {it.ru_name}
                      </option>
                    ))}
                  </select>
                  <input
                    type="number"
                    value={itemQty}
                    onChange={(e) => setItemQty(e.target.value)}
                    className="w-14 rounded-lg bg-black/40 border border-white/10 px-2 py-1 text-[11px] font-mono-num text-[#f4efe6]"
                  />
                  <button
                    disabled={busy || !itemKey}
                    onClick={() =>
                      void runTask(async () => {
                        const res = await api.adminPlayerAction(selectedPlayer.telegram_id, {
                          action: "give_item",
                          item_key: itemKey,
                          amount: parseInt(itemQty || "1", 10),
                        });
                        onNotify(res.event);
                        await onRefreshWorld();
                      })
                    }
                    className="arcade-key-mint rounded-lg px-2.5 py-1 text-[11px] font-extrabold flex items-center gap-1 shrink-0"
                  >
                    <Gift className="w-3 h-3" />
                    Выдать
                  </button>
                </div>
              )}

              {/* Teleport + Ban Toggle */}
              {overview && (
                <div className="flex gap-1">
                  <select
                    value={targetPlace}
                    onChange={(e) => setTargetPlace(e.target.value)}
                    className="flex-1 min-w-0 rounded-lg bg-[#0d111b] border border-white/15 px-2 py-1.5 text-[11px] text-[#f4efe6]"
                  >
                    {overview.places.map((pl) => (
                      <option key={pl} value={pl}>
                        {pl}
                      </option>
                    ))}
                  </select>
                  <button
                    disabled={busy || !targetPlace}
                    onClick={() =>
                      void runTask(async () => {
                        const res = await api.adminPlayerAction(selectedPlayer.telegram_id, {
                          action: "move_place",
                          place: targetPlace,
                        });
                        onNotify(res.event);
                        setPlayers((prev) =>
                          prev.map((row) =>
                            row.telegram_id === res.player.telegram_id ? res.player : row
                          )
                        );
                        await onRefreshWorld();
                      })
                    }
                    className="arcade-key rounded-lg bg-[#202638] border border-white/15 px-2 py-1 text-[11px] font-bold text-[#f4efe6] flex items-center gap-1 shrink-0"
                    title="Телепортировать"
                  >
                    <MapPin className="w-3 h-3 text-[#7ecba1]" />
                    ТП
                  </button>
                  <button
                    disabled={busy || selectedPlayer.telegram_id === adminId}
                    onClick={() =>
                      void runTask(async () => {
                        const res = await api.adminPlayerAction(selectedPlayer.telegram_id, {
                          action: "set_ban",
                          banned: !selectedPlayer.is_banned,
                        });
                        onNotify(res.event);
                        setPlayers((prev) =>
                          prev.map((row) =>
                            row.telegram_id === res.player.telegram_id ? res.player : row
                          )
                        );
                      })
                    }
                    className={`arcade-key rounded-lg px-2.5 py-1 text-[11px] font-extrabold flex items-center gap-1 shrink-0 disabled:opacity-35 ${
                      selectedPlayer.is_banned
                        ? "bg-emerald-500/20 border border-emerald-400/40 text-emerald-200"
                        : "bg-rose-500/20 border border-rose-400/40 text-rose-200"
                    }`}
                  >
                    {selectedPlayer.is_banned ? (
                      <>
                        <CheckCircle2 className="w-3 h-3" /> Разбан
                      </>
                    ) : (
                      <>
                        <Ban className="w-3 h-3" /> Бан
                      </>
                    )}
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
