import { useCallback, useEffect, useState } from "react";
import {
  Ban,
  Building2,
  CheckCircle2,
  CloudSun,
  Coins,
  Gift,
  HeartPulse,
  KeyRound,
  MapPin,
  Megaphone,
  Package,
  RefreshCw,
  Search,
  Shield,
  ShoppingBag,
  Trash2,
  UserPlus,
  Users,
} from "lucide-react";
import { api } from "../lib/api";
import {
  AdminClanRow,
  AdminMarketRow,
  AdminOverview,
  AdminPlayerDetail,
  AdminPlayerRow,
} from "../types/game";

interface Props {
  adminId: number;
  onNotify: (msg: string) => void;
  onRefreshWorld: () => Promise<void>;
}

type AdminTab = "overview" | "players" | "clans" | "market" | "beta";
type PlayerFilter = "all" | "banned" | "imprisoned" | "dead" | "staff";

const WEATHER_OPTIONS = [
  { code: 0, label: "☀️ Ясно" },
  { code: 1, label: "☁️ Облачно" },
  { code: 2, label: "🌧️ Дождь" },
  { code: 3, label: "❄️ Снег" },
  { code: 4, label: "⛈️ Гроза" },
  { code: 5, label: "🌀 Ураган" },
];

export function AdminPanel({ adminId, onNotify, onRefreshWorld }: Props) {
  const [tab, setTab] = useState<AdminTab>("overview");
  const [overview, setOverview] = useState<AdminOverview | null>(null);
  const [players, setPlayers] = useState<AdminPlayerRow[]>([]);
  const [playerFilter, setPlayerFilter] = useState<PlayerFilter>("all");
  const [selectedDetail, setSelectedDetail] = useState<AdminPlayerDetail | null>(null);
  const [clans, setClans] = useState<AdminClanRow[]>([]);
  const [marketLots, setMarketLots] = useState<AdminMarketRow[]>([]);

  const [query, setQuery] = useState("");
  const [prebanId, setPrebanId] = useState("");
  const [betaIdInput, setBetaIdInput] = useState("");
  const [betaNoteInput, setBetaNoteInput] = useState("");

  // Selected player editor drafts
  const [editNick, setEditNick] = useState("");
  const [editBalance, setEditBalance] = useState("");
  const [editHealth, setEditHealth] = useState("");
  const [editXp, setEditXp] = useState("");
  const [editRank, setEditRank] = useState("0");
  const [prisonMins, setPrisonMins] = useState("10");
  const [itemKey, setItemKey] = useState("");
  const [itemQty, setItemQty] = useState("1");
  const [targetPlace, setTargetPlace] = useState("");

  // World & Economy inputs
  const [treasuryDelta, setTreasuryDelta] = useState("5000");
  const [stockItemKey, setStockItemKey] = useState("");
  const [stockQty, setStockQty] = useState("10");
  const [cryptoKey, setCryptoKey] = useState("");
  const [cryptoPrice, setCryptoPrice] = useState("1000");
  const [broadcastMsg, setBroadcastMsg] = useState("");
  const [clanMoneyMap, setClanMoneyMap] = useState<Record<number, string>>({});

  const [busy, setBusy] = useState(false);

  const loadOverview = useCallback(async () => {
    const ov = await api.adminGetOverview();
    setOverview(ov);
    setItemKey((prev) => prev || ov.items_catalog[0]?.key || "");
    setTargetPlace((prev) => prev || ov.places[0] || "Вокзальная");
    const limKeys = Object.keys(ov.world.limited_stock ?? {});
    if (limKeys.length > 0) setStockItemKey((prev) => prev || limKeys[0]);
    if (ov.world.crypto_rates && ov.world.crypto_rates.length > 0) {
      setCryptoKey((prev) => prev || ov.world.crypto_rates![0].crypto_key);
    }
  }, []);

  const loadPlayers = useCallback(async (q = "", flt: PlayerFilter = "all") => {
    const rows = await api.adminListPlayers(q, flt);
    setPlayers(rows);
  }, []);

  const loadPlayerDetail = useCallback(async (tid: number) => {
    const detail = await api.adminGetPlayerDetail(tid);
    setSelectedDetail(detail);
    setEditNick(detail.player.nickname);
    setEditBalance(String(detail.player.balance));
    setEditHealth(String(detail.player.health));
    setEditXp(String(detail.player.xp));
    setEditRank(String(detail.player.rank));
  }, []);

  const loadClansAndMarket = useCallback(async () => {
    const [cls, lots] = await Promise.all([api.adminListClans(), api.adminListMarket()]);
    setClans(cls);
    setMarketLots(lots);
  }, []);

  useEffect(() => {
    void (async () => {
      try {
        await Promise.all([loadOverview(), loadPlayers("", "all"), loadClansAndMarket()]);
      } catch (err) {
        onNotify(err instanceof Error ? err.message : "Ошибка загрузки админ-панели");
      }
    })();
  }, [loadOverview, loadPlayers, loadClansAndMarket, onNotify]);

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

  return (
    <div className="space-y-3">
      {/* Header Banner */}
      <div className="rounded-2xl bg-gradient-to-r from-rose-500/20 via-amber-500/15 to-rose-500/10 border border-rose-400/35 px-3.5 py-2.5 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <Shield className="w-4 h-4 text-rose-300 shrink-0" />
          <div className="min-w-0">
            <div className="text-xs font-extrabold text-[#f4efe6] truncate">
              Полная Админ-панель Живополиса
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
              await Promise.all([
                loadOverview(),
                loadPlayers(query, playerFilter),
                loadClansAndMarket(),
                selectedDetail ? loadPlayerDetail(selectedDetail.player.telegram_id) : Promise.resolve(),
              ]);
            })
          }
          className="arcade-key h-8 w-8 rounded-xl bg-[#202638] border border-[#07060b] flex items-center justify-center text-[#f4efe6] shrink-0"
          title="Обновить всё"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${busy ? "animate-spin" : ""}`} />
        </button>
      </div>

      {/* 5-Tab Navigation */}
      <div className="flex gap-1.5 overflow-x-auto no-scrollbar pb-0.5">
        {[
          { id: "overview", label: "Обзор", icon: CloudSun },
          { id: "players", label: "Игроки", icon: Users },
          { id: "clans", label: "Кланы", icon: Building2 },
          { id: "market", label: "Рынок", icon: ShoppingBag },
          { id: "beta", label: "Бета", icon: KeyRound },
        ].map(({ id, label, icon: Icon }) => {
          const active = tab === id;
          return (
            <button
              key={id}
              onClick={() => setTab(id as AdminTab)}
              className={`shrink-0 rounded-xl px-2.5 py-1.5 text-[11px] font-extrabold flex items-center gap-1 ${
                active
                  ? "arcade-key-amber"
                  : "arcade-key bg-[#1b2131] border border-[#07060b] text-[#d6d0c4]"
              }`}
            >
              <Icon className="w-3 h-3" />
              <span>{label}</span>
            </button>
          );
        })}
      </div>

      {/* TAB 1: OVERVIEW & WORLD */}
      {tab === "overview" && overview && (
        <div className="space-y-3">
          <div className="grid grid-cols-3 gap-2 text-center">
            <div className="rounded-xl comic-inset p-2">
              <div className="text-sm font-mono-num font-black text-[#f4efe6]">
                {overview.stats.total_users}
              </div>
              <div className="text-[10px] text-[#9aa0b4]">Игроков</div>
            </div>
            <div className="rounded-xl comic-inset p-2">
              <div className="text-sm font-mono-num font-black text-[#7ecba1]">
                {overview.stats.total_clans}
              </div>
              <div className="text-[10px] text-[#9aa0b4]">Кланов</div>
            </div>
            <div className="rounded-xl comic-inset p-2">
              <div className="text-sm font-mono-num font-black text-[#ffd27d]">
                ${overview.stats.treasury.toLocaleString("ru-RU")}
              </div>
              <div className="text-[10px] text-[#9aa0b4]">Казна</div>
            </div>
          </div>

          <div className="rounded-xl comic-inset px-3 py-2 flex flex-wrap justify-between gap-2 text-[10px] text-[#9aa0b4]">
            <span>Путь: {overview.stats.traveling_users}</span>
            <span>Тюрьма: {overview.stats.imprisoned_users}</span>
            <span>Бан: {overview.stats.banned_users}</span>
            <span>0 HP: {overview.stats.dead_users}</span>
            <span>Лоты: {overview.stats.total_market_listings ?? 0}</span>
            <span>Дуэли: {overview.stats.total_duels ?? 0}</span>
          </div>

          {/* City Broadcast */}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!broadcastMsg.trim()) return;
              void runTask(async () => {
                const res = await api.adminWorldAction({
                  action: "broadcast",
                  message: broadcastMsg.trim(),
                });
                onNotify(res.event);
                setBroadcastMsg("");
                await Promise.all([loadOverview(), onRefreshWorld()]);
              });
            }}
            className="rounded-2xl comic-inset p-3 space-y-2"
          >
            <div className="text-xs font-bold text-[#ffd27d] flex items-center gap-1.5">
              <Megaphone className="w-3.5 h-3.5" />
              <span>Объявление в Хронику города</span>
            </div>
            <div className="flex gap-1.5">
              <input
                type="text"
                value={broadcastMsg}
                onChange={(e) => setBroadcastMsg(e.target.value)}
                placeholder="Новость от Мэрии…"
                className="flex-1 min-w-0 rounded-lg bg-black/40 border border-[#07060b] px-2.5 py-1.5 text-xs text-[#f4efe6]"
              />
              <button
                type="submit"
                disabled={busy || !broadcastMsg.trim()}
                className="arcade-key-amber rounded-lg px-3 py-1.5 text-xs font-extrabold shrink-0 disabled:opacity-40"
              >
                В эфир
              </button>
            </div>
          </form>

          {/* Weather Picker */}
          <div className="rounded-2xl comic-inset p-3 space-y-2">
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
                      : "bg-black/30 border-[#07060b] text-[#d6d0c4]"
                  }`}
                >
                  {w.label}
                </button>
              ))}
            </div>
          </div>

          {/* City Event Override */}
          <div className="rounded-2xl comic-inset p-3 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <div className="text-xs font-bold text-[#f4efe6]">⚡ Городской ивент</div>
              {overview.world.active_event && (
                <span className="comic-tag bg-[#ffbe3b] px-2 py-0.5 text-[9px] font-display text-[#07060b]">
                  <span>{overview.world.active_event.bonus_tag}</span>
                </span>
              )}
            </div>
            {overview.world.active_event && (
              <div className="text-[11px] font-semibold text-[#54e3a7]">
                Сейчас: {overview.world.active_event.title}
                {overview.world.active_event.is_override ? " (вручную)" : " (авторотация)"}
              </div>
            )}
            <div className="grid grid-cols-2 gap-1.5">
              {(overview.world.available_events ?? []).map((ev) => {
                const isActive = overview.world.active_event?.key === ev.key;
                return (
                  <button
                    key={ev.key}
                    disabled={busy}
                    onClick={() =>
                      void runTask(async () => {
                        const res = await api.adminWorldAction({
                          action: "set_city_event",
                          event_key: ev.key,
                          amount: 120,
                        });
                        onNotify(res.event);
                        await Promise.all([loadOverview(), onRefreshWorld()]);
                      })
                    }
                    className={`comic-btn rounded-lg py-1.5 px-2 text-left text-[10px] font-bold ${
                      isActive
                        ? "bg-[#ffbe3b] text-[#07060b]"
                        : "bg-[#1c182a] text-[#d6d0c4] hover:bg-[#2a243d]"
                    }`}
                  >
                    <div className="truncate">{ev.title}</div>
                    <div className="text-[9px] opacity-80">{ev.bonus_tag}</div>
                  </button>
                );
              })}
              <button
                disabled={busy}
                onClick={() =>
                  void runTask(async () => {
                    const res = await api.adminWorldAction({
                      action: "set_city_event",
                      event_key: "auto",
                    });
                    onNotify(res.event);
                    await Promise.all([loadOverview(), onRefreshWorld()]);
                  })
                }
                className="comic-btn col-span-2 rounded-lg py-1.5 px-2 text-[10px] font-bold bg-[#241f35] text-[#f5ebd4] hover:bg-[#312b47]"
              >
                🔄 Сбросить на авторотацию (каждые 2 часа)
              </button>
            </div>
          </div>

          {/* Arena Tower Season Management */}
          <div className="rounded-2xl comic-inset p-3 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <div className="text-xs font-bold text-[#f4efe6]">🏆 Сезон Башни арены</div>
              <span className="comic-tag bg-[#36c98e] px-2 py-0.5 text-[9px] font-display text-[#07120d]">
                <span>СЕЗОН {overview.world.arena_season ?? 1}</span>
              </span>
            </div>
            <p className="text-[10px] text-[#a9a2b8]">
              Награждает топ-3 (🥇 $1500, 🥈 $900, 🥉 $500 + медали/лутбоксы), публикует итоги в хронику и сбрасывает этажи для нового сезона.
            </p>
            <button
              disabled={busy}
              onClick={() =>
                void runTask(async () => {
                  const res = await api.adminWorldAction({
                    action: "finish_tower_season",
                  });
                  onNotify(res.event);
                  await Promise.all([loadOverview(), onRefreshWorld()]);
                })
              }
              className="comic-btn-gold w-full rounded-lg py-2 px-3 text-[11px] font-bold"
            >
              🏁 Завершить Сезон {overview.world.arena_season ?? 1} и наградить топ-3
            </button>
            <button
              disabled={busy}
              onClick={() =>
                void runTask(async () => {
                  const res = await api.adminWorldAction({
                    action: "finish_clan_battle",
                  });
                  onNotify(res.event);
                  await Promise.all([loadOverview(), onRefreshWorld()]);
                })
              }
              className="w-full rounded-lg bg-rose-500/20 hover:bg-rose-500/30 border border-rose-400/45 py-2 px-3 text-[11px] font-bold text-rose-100"
            >
              🏴 Завершить неделю Битвы районов (топ-3 кланам)
            </button>
            <button
              disabled={busy}
              onClick={() =>
                void runTask(async () => {
                  const res = await api.adminWorldAction({
                    action: "draw_lottery",
                  });
                  onNotify(res.event);
                  await Promise.all([loadOverview(), onRefreshWorld()]);
                })
              }
              className="w-full rounded-lg bg-amber-400/18 hover:bg-amber-400/28 border border-amber-300/45 py-2 px-3 text-[11px] font-bold text-amber-100"
            >
              🎟 Разыграть Лотерею 19:45 сейчас
            </button>
          </div>

          {/* Treasury, 24/7 Limited Stock & Crypto Control */}
          <div className="rounded-2xl comic-inset p-3 space-y-2.5">
            <div className="text-xs font-bold text-[#f4efe6]">Экономика и склад 24/7</div>
            <div className="flex gap-1.5">
              <input
                type="number"
                value={treasuryDelta}
                onChange={(e) => setTreasuryDelta(e.target.value)}
                className="flex-1 min-w-0 rounded-lg bg-black/40 border border-[#07060b] px-2.5 py-1.5 text-xs font-mono-num text-[#f4efe6]"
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
                +/- Казна
              </button>
            </div>

            {Object.keys(overview.world.limited_stock ?? {}).length > 0 && (
              <div className="flex gap-1.5">
                <select
                  value={stockItemKey}
                  onChange={(e) => setStockItemKey(e.target.value)}
                  className="flex-1 min-w-0 rounded-lg bg-[#0d111b] border border-[#07060b] px-2 py-1.5 text-[11px] text-[#f4efe6]"
                >
                  {Object.entries(overview.world.limited_stock).map(([k, q]) => (
                    <option key={k} value={k}>
                      24/7: {k} ({q} шт.)
                    </option>
                  ))}
                </select>
                <input
                  type="number"
                  value={stockQty}
                  onChange={(e) => setStockQty(e.target.value)}
                  className="w-16 rounded-lg bg-black/40 border border-[#07060b] px-2 py-1 text-xs font-mono-num text-[#f4efe6]"
                />
                <button
                  disabled={busy || !stockItemKey}
                  onClick={() =>
                    void runTask(async () => {
                      const res = await api.adminWorldAction({
                        action: "set_limited_stock",
                        item_key: stockItemKey,
                        amount: parseInt(stockQty || "0", 10),
                      });
                      onNotify(res.event);
                      await Promise.all([loadOverview(), onRefreshWorld()]);
                    })
                  }
                  className="arcade-key rounded-lg bg-[#202638] border border-[#07060b] px-2.5 py-1 text-[11px] font-bold text-[#7ecba1] shrink-0"
                >
                  Склад
                </button>
              </div>
            )}

            {overview.world.crypto_rates && overview.world.crypto_rates.length > 0 && (
              <div className="flex gap-1.5">
                <select
                  value={cryptoKey}
                  onChange={(e) => setCryptoKey(e.target.value)}
                  className="flex-1 min-w-0 rounded-lg bg-[#0d111b] border border-[#07060b] px-2 py-1.5 text-[11px] text-[#f4efe6]"
                >
                  {overview.world.crypto_rates.map((r) => (
                    <option key={r.crypto_key} value={r.crypto_key}>
                      {r.ru_name} (${r.current_value})
                    </option>
                  ))}
                </select>
                <input
                  type="number"
                  value={cryptoPrice}
                  onChange={(e) => setCryptoPrice(e.target.value)}
                  className="w-20 rounded-lg bg-black/40 border border-[#07060b] px-2 py-1 text-xs font-mono-num text-[#f4efe6]"
                />
                <button
                  disabled={busy}
                  onClick={() =>
                    void runTask(async () => {
                      const res = await api.adminWorldAction({
                        action: "set_crypto",
                        crypto_key: cryptoKey,
                        amount: parseInt(cryptoPrice || "5", 10),
                      });
                      onNotify(res.event);
                      await Promise.all([loadOverview(), onRefreshWorld()]);
                    })
                  }
                  className="arcade-key rounded-lg bg-[#202638] border border-[#07060b] px-2.5 py-1 text-[11px] font-bold text-sky-300 shrink-0"
                >
                  Курс
                </button>
              </div>
            )}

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
                className="arcade-key rounded-xl bg-[#202638] border border-[#07060b] py-2 text-[11px] font-bold text-[#7ecba1]"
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
                className="arcade-key rounded-xl bg-[#202638] border border-[#07060b] py-2 text-[11px] font-bold text-[#ffd27d]"
              >
                ⚡ Тик мира
              </button>
            </div>
          </div>

          {overview.recent_events && overview.recent_events.length > 0 && (
            <div className="rounded-2xl comic-inset p-3 space-y-1.5">
              <div className="text-[10px] font-bold uppercase text-[#9aa0b4]">
                Последние события БД
              </div>
              <div className="max-h-36 overflow-y-auto space-y-1 text-[10px] text-[#d6d0c4]">
                {overview.recent_events.map((ev) => (
                  <div key={ev.id} className="rounded bg-black/30 px-2 py-1">
                    <span className="text-[#9aa0b4] font-mono-num">
                      #{ev.id} [{ev.user_id ?? "мир"}]{" "}
                    </span>
                    {ev.text}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 2: PLAYERS FULL EDITOR */}
      {tab === "players" && (
        <div className="space-y-3">
          {/* Quick Filters */}
          <div className="flex gap-1 overflow-x-auto no-scrollbar">
            {[
              { id: "all", label: "Все" },
              { id: "imprisoned", label: "Тюрьма" },
              { id: "banned", label: "Бан" },
              { id: "dead", label: "0 HP" },
              { id: "staff", label: "Ранги" },
            ].map((f) => (
              <button
                key={f.id}
                onClick={() => {
                  const nextF = f.id as PlayerFilter;
                  setPlayerFilter(nextF);
                  void runTask(() => loadPlayers(query, nextF));
                }}
                className={`shrink-0 rounded-lg px-2.5 py-1 text-[10px] font-bold border ${
                  playerFilter === f.id
                    ? "bg-[#efb15c]/20 border-[#efb15c] text-[#ffd27d]"
                    : "bg-[#1c182a] border-[#07060b] text-[#9aa0b4]"
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              void runTask(() => loadPlayers(query, playerFilter));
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
                className="w-full comic-inset rounded-xl pl-8 pr-3 py-2 text-xs text-[#f4efe6]"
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

          {/* Pre-ban unregistered Telegram ID */}
          <div className="flex gap-1.5">
            <input
              type="number"
              value={prebanId}
              onChange={(e) => setPrebanId(e.target.value)}
              placeholder="Превентивный бан по ID..."
              className="flex-1 min-w-0 rounded-xl bg-black/40 border border-[#07060b] px-2.5 py-1.5 text-[11px] font-mono-num text-[#f4efe6]"
            />
            <button
              disabled={busy || !prebanId.trim()}
              onClick={() =>
                void runTask(async () => {
                  const tid = parseInt(prebanId, 10);
                  if (!tid) return;
                  const res = await api.adminPreban(tid, true);
                  onNotify(res.event);
                  setPrebanId("");
                  await loadPlayers(query, playerFilter);
                })
              }
              className="arcade-key rounded-xl bg-rose-500/20 border border-rose-400/35 px-2.5 py-1.5 text-[11px] font-bold text-rose-200 shrink-0"
            >
              Пре-бан
            </button>
          </div>

          {/* Player List */}
          <div className="max-h-36 overflow-y-auto space-y-1 pr-0.5">
            {players.map((p) => {
              const active = selectedDetail?.player.telegram_id === p.telegram_id;
              return (
                <button
                  key={p.telegram_id}
                  onClick={() => void runTask(() => loadPlayerDetail(p.telegram_id))}
                  className={`w-full rounded-xl px-3 py-2 text-left flex items-center justify-between gap-2 border transition ${
                    active
                      ? "bg-[#efb15c]/15 border-[#efb15c]/60"
                      : "comic-inset border-[#07060b] hover:bg-[#2a243d]"
                  }`}
                >
                  <div className="min-w-0">
                    <div className="text-xs font-bold text-[#f4efe6] truncate">
                      {p.race} {p.nickname} {p.is_banned ? "🚫" : ""}
                    </div>
                    <div className="text-[10px] font-mono-num text-[#9aa0b4]">
                      ID {p.telegram_id} · Ур.{p.level} · Башня {p.tower_best_floor ?? 0}эт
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

          {/* Selected Full Player Editor */}
          {selectedDetail && (
            <div className="rounded-2xl comic-inset p-3 space-y-3 border border-[#efb15c]/30">
              <div className="flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="text-xs font-extrabold text-[#ffd27d] truncate">
                    {selectedDetail.player.race} {selectedDetail.player.nickname} (ID{" "}
                    {selectedDetail.player.telegram_id})
                  </div>
                  <div className="text-[10px] text-[#9aa0b4] truncate">
                    {selectedDetail.clan_name ? `Клан: ${selectedDetail.clan_name}` : "Без клана"} ·{" "}
                    {selectedDetail.home ? `Дом: ${selectedDetail.home}` : "Без дома"}
                  </div>
                </div>
                <button
                  disabled={busy}
                  onClick={() =>
                    void runTask(async () => {
                      const res = await api.adminPlayerAction(selectedDetail.player.telegram_id, {
                        action: "restore",
                      });
                      onNotify(res.event);
                      await Promise.all([
                        loadPlayers(query, playerFilter),
                        loadPlayerDetail(selectedDetail.player.telegram_id),
                        onRefreshWorld(),
                      ]);
                    })
                  }
                  className="arcade-key-mint rounded-lg px-2 py-1 text-[10px] font-extrabold flex items-center gap-1 shrink-0"
                >
                  <HeartPulse className="w-3 h-3" />
                  100 HP / Воля
                </button>
              </div>

              {/* Direct Fields Editor */}
              <div className="grid grid-cols-2 gap-1.5 text-[11px]">
                <label className="space-y-0.5">
                  <span className="text-[10px] text-[#9aa0b4]">Никнейм</span>
                  <input
                    value={editNick}
                    onChange={(e) => setEditNick(e.target.value)}
                    className="w-full rounded-lg bg-black/40 border border-[#07060b] px-2 py-1 text-[#f4efe6]"
                  />
                </label>
                <label className="space-y-0.5">
                  <span className="text-[10px] text-[#9aa0b4]">Баланс $</span>
                  <input
                    type="number"
                    value={editBalance}
                    onChange={(e) => setEditBalance(e.target.value)}
                    className="w-full rounded-lg bg-black/40 border border-[#07060b] px-2 py-1 font-mono-num text-[#f4efe6]"
                  />
                </label>
                <label className="space-y-0.5">
                  <span className="text-[10px] text-[#9aa0b4]">Здоровье (0-100)</span>
                  <input
                    type="number"
                    value={editHealth}
                    onChange={(e) => setEditHealth(e.target.value)}
                    className="w-full rounded-lg bg-black/40 border border-[#07060b] px-2 py-1 font-mono-num text-[#f4efe6]"
                  />
                </label>
                <label className="space-y-0.5">
                  <span className="text-[10px] text-[#9aa0b4]">XP (и уровень)</span>
                  <input
                    type="number"
                    value={editXp}
                    onChange={(e) => setEditXp(e.target.value)}
                    className="w-full rounded-lg bg-black/40 border border-[#07060b] px-2 py-1 font-mono-num text-[#f4efe6]"
                  />
                </label>
                <label className="space-y-0.5">
                  <span className="text-[10px] text-[#9aa0b4]">Персонал Rank (0..3)</span>
                  <input
                    type="number"
                    min={0}
                    max={3}
                    value={editRank}
                    onChange={(e) => setEditRank(e.target.value)}
                    className="w-full rounded-lg bg-black/40 border border-[#07060b] px-2 py-1 font-mono-num text-[#f4efe6]"
                  />
                </label>
                <div className="flex items-end">
                  <button
                    disabled={busy}
                    onClick={() =>
                      void runTask(async () => {
                        const res = await api.adminPlayerAction(
                          selectedDetail.player.telegram_id,
                          {
                            action: "set_fields",
                            nickname: editNick,
                            balance: parseInt(editBalance || "0", 10),
                            health: parseInt(editHealth || "100", 10),
                            xp: parseInt(editXp || "0", 10),
                            rank: parseInt(editRank || "0", 10),
                          }
                        );
                        onNotify(res.event);
                        await Promise.all([
                          loadPlayers(query, playerFilter),
                          loadPlayerDetail(selectedDetail.player.telegram_id),
                          onRefreshWorld(),
                        ]);
                      })
                    }
                    className="arcade-key-amber w-full rounded-lg py-1.5 text-[11px] font-extrabold"
                  >
                    Сохранить поля
                  </button>
                </div>
              </div>

              {/* Give/Remove Item + Teleport + Prison + Ban */}
              {overview && (
                <div className="space-y-1.5">
                  <div className="flex gap-1">
                    <select
                      value={itemKey}
                      onChange={(e) => setItemKey(e.target.value)}
                      className="flex-1 min-w-0 rounded-lg bg-[#0d111b] border border-[#07060b] px-2 py-1.5 text-[11px] text-[#f4efe6]"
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
                      className="w-14 rounded-lg bg-black/40 border border-[#07060b] px-2 py-1 text-[11px] font-mono-num text-[#f4efe6]"
                    />
                    <button
                      disabled={busy || !itemKey}
                      onClick={() =>
                        void runTask(async () => {
                          const res = await api.adminPlayerAction(
                            selectedDetail.player.telegram_id,
                            {
                              action: "give_item",
                              item_key: itemKey,
                              amount: parseInt(itemQty || "1", 10),
                            }
                          );
                          onNotify(res.event);
                          await Promise.all([
                            loadPlayerDetail(selectedDetail.player.telegram_id),
                            onRefreshWorld(),
                          ]);
                        })
                      }
                      className="arcade-key-mint rounded-lg px-2.5 py-1 text-[11px] font-extrabold flex items-center gap-1 shrink-0"
                    >
                      <Gift className="w-3 h-3" /> Выдать
                    </button>
                  </div>

                  {/* Inventory Quick Remove Pills */}
                  {selectedDetail.inventory.length > 0 && (
                    <div className="rounded-xl bg-black/30 p-2 space-y-1">
                      <div className="text-[10px] font-bold text-[#9aa0b4] flex items-center gap-1">
                        <Package className="w-3 h-3" /> Рюкзак игрока (нажмите чтобы убрать ×1):
                      </div>
                      <div className="flex flex-wrap gap-1">
                        {selectedDetail.inventory.map((inv) => (
                          <button
                            key={inv.item_key}
                            disabled={busy}
                            onClick={() =>
                              void runTask(async () => {
                                const res = await api.adminPlayerAction(
                                  selectedDetail.player.telegram_id,
                                  {
                                    action: "give_item",
                                    item_key: inv.item_key,
                                    amount: -1,
                                  }
                                );
                                onNotify(res.event);
                                await Promise.all([
                                  loadPlayerDetail(selectedDetail.player.telegram_id),
                                  onRefreshWorld(),
                                ]);
                              })
                            }
                            className="rounded-lg bg-[#1c182a] hover:bg-rose-500/20 border border-[#07060b] px-2 py-0.5 text-[10px] text-[#f4efe6]"
                          >
                            {inv.emoji} {inv.ru_name} ×{inv.quantity} ✕
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Teleport + Prison */}
                  <div className="flex gap-1">
                    <select
                      value={targetPlace}
                      onChange={(e) => setTargetPlace(e.target.value)}
                      className="flex-1 min-w-0 rounded-lg bg-[#0d111b] border border-[#07060b] px-2 py-1.5 text-[11px] text-[#f4efe6]"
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
                          const res = await api.adminPlayerAction(
                            selectedDetail.player.telegram_id,
                            { action: "move_place", place: targetPlace }
                          );
                          onNotify(res.event);
                          await Promise.all([
                            loadPlayers(query, playerFilter),
                            loadPlayerDetail(selectedDetail.player.telegram_id),
                            onRefreshWorld(),
                          ]);
                        })
                      }
                      className="arcade-key rounded-lg bg-[#202638] border border-[#07060b] px-2.5 py-1 text-[11px] font-bold text-[#f4efe6] flex items-center gap-1 shrink-0"
                    >
                      <MapPin className="w-3 h-3 text-[#7ecba1]" /> ТП
                    </button>
                  </div>

                  <div className="flex flex-wrap gap-1.5 pt-1">
                    <div className="flex gap-1 items-center">
                      <input
                        type="number"
                        value={prisonMins}
                        onChange={(e) => setPrisonMins(e.target.value)}
                        className="w-12 rounded-lg bg-black/40 border border-[#07060b] px-1.5 py-1 text-[10px] font-mono-num text-[#f4efe6]"
                      />
                      <button
                        disabled={busy}
                        onClick={() =>
                          void runTask(async () => {
                            const res = await api.adminPlayerAction(
                              selectedDetail.player.telegram_id,
                              { action: "set_prison", amount: parseInt(prisonMins || "0", 10) }
                            );
                            onNotify(res.event);
                            await Promise.all([
                              loadPlayerDetail(selectedDetail.player.telegram_id),
                              onRefreshWorld(),
                            ]);
                          })
                        }
                        className="arcade-key rounded-lg bg-amber-500/15 border border-amber-400/35 px-2 py-1 text-[10px] font-bold text-amber-200"
                      >
                        Тюрьма (мин)
                      </button>
                    </div>

                    <button
                      disabled={busy}
                      onClick={() =>
                        void runTask(async () => {
                          const res = await api.adminPlayerAction(
                            selectedDetail.player.telegram_id,
                            { action: "reset_tower", amount: -1 }
                          );
                          onNotify(res.event);
                          await Promise.all([
                            loadPlayerDetail(selectedDetail.player.telegram_id),
                            onRefreshWorld(),
                          ]);
                        })
                      }
                      className="arcade-key rounded-lg bg-[#202638] border border-[#07060b] px-2 py-1 text-[10px] font-bold text-[#d6d0c4]"
                    >
                      Сброс Башни
                    </button>

                    <button
                      disabled={busy || selectedDetail.player.telegram_id === adminId}
                      onClick={() =>
                        void runTask(async () => {
                          const res = await api.adminPlayerAction(
                            selectedDetail.player.telegram_id,
                            { action: "set_ban", banned: !selectedDetail.player.is_banned }
                          );
                          onNotify(res.event);
                          await Promise.all([
                            loadPlayers(query, playerFilter),
                            loadPlayerDetail(selectedDetail.player.telegram_id),
                          ]);
                        })
                      }
                      className={`arcade-key rounded-lg px-2.5 py-1 text-[10px] font-extrabold flex items-center gap-1 disabled:opacity-35 ${
                        selectedDetail.player.is_banned
                          ? "bg-emerald-500/20 border border-emerald-400/40 text-emerald-200"
                          : "bg-rose-500/20 border border-rose-400/40 text-rose-200"
                      }`}
                    >
                      {selectedDetail.player.is_banned ? (
                        <>
                          <CheckCircle2 className="w-3 h-3" /> Разбан
                        </>
                      ) : (
                        <>
                          <Ban className="w-3 h-3" /> Бан
                        </>
                      )}
                    </button>

                    <button
                      disabled={busy || selectedDetail.player.telegram_id === adminId}
                      onClick={() =>
                        void runTask(async () => {
                          const res = await api.adminPlayerAction(
                            selectedDetail.player.telegram_id,
                            { action: "delete_player" }
                          );
                          onNotify(res.event);
                          setSelectedDetail(null);
                          await loadPlayers(query, playerFilter);
                        })
                      }
                      className="arcade-key rounded-lg bg-rose-600/25 border border-rose-500/40 px-2 py-1 text-[10px] font-extrabold text-rose-200 disabled:opacity-30"
                    >
                      Удалить акк
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* TAB 3: CLANS MANAGEMENT */}
      {tab === "clans" && (
        <div className="space-y-2.5">
          {clans.length === 0 ? (
            <div className="rounded-xl comic-inset p-4 text-center text-xs text-[#9aa0b4]">
              Кланов пока не создано
            </div>
          ) : (
            clans.map((c) => (
              <div key={c.telegram_chat_id} className="rounded-2xl comic-inset p-3 space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-xs font-extrabold text-[#f4efe6] truncate">{c.name}</div>
                    <div className="text-[10px] font-mono-num text-[#9aa0b4]">
                      ID {c.telegram_chat_id} · Участн.: {c.members_count} · {c.clan_type}
                      {c.hq_place ? ` · Штаб: ${c.hq_place}` : ""}
                    </div>
                  </div>
                  <div className="text-right shrink-0">
                    <div className="text-xs font-mono-num font-bold text-[#ffd27d]">
                      ${c.balance.toLocaleString("ru-RU")}
                    </div>
                    <div className="text-[10px] text-[#7ecba1]">📦 {c.lootboxes} · 🐄 {c.cows}</div>
                  </div>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  <input
                    type="number"
                    value={clanMoneyMap[c.telegram_chat_id] ?? "1000"}
                    onChange={(e) =>
                      setClanMoneyMap((prev) => ({ ...prev, [c.telegram_chat_id]: e.target.value }))
                    }
                    className="w-20 rounded-lg bg-black/40 border border-[#07060b] px-2 py-1 text-[11px] font-mono-num text-[#f4efe6]"
                  />
                  <button
                    disabled={busy}
                    onClick={() =>
                      void runTask(async () => {
                        const res = await api.adminClanAction(c.telegram_chat_id, {
                          action: "adjust_balance",
                          amount: parseInt(clanMoneyMap[c.telegram_chat_id] ?? "1000", 10),
                        });
                        onNotify(res.event);
                        await loadClansAndMarket();
                      })
                    }
                    className="arcade-key-amber rounded-lg px-2 py-1 text-[10px] font-extrabold flex items-center gap-0.5"
                  >
                    <Coins className="w-3 h-3" /> Казна
                  </button>
                  <button
                    disabled={busy}
                    onClick={() =>
                      void runTask(async () => {
                        const res = await api.adminClanAction(c.telegram_chat_id, {
                          action: "give_lootbox",
                          amount: 1,
                        });
                        onNotify(res.event);
                        await loadClansAndMarket();
                      })
                    }
                    className="arcade-key rounded-lg bg-[#202638] border border-[#07060b] px-2 py-1 text-[10px] font-bold text-[#7ecba1]"
                  >
                    +1 📦
                  </button>
                  <button
                    disabled={busy}
                    onClick={() =>
                      void runTask(async () => {
                        const res = await api.adminClanAction(c.telegram_chat_id, {
                          action: "set_type",
                        });
                        onNotify(res.event);
                        await loadClansAndMarket();
                      })
                    }
                    className="arcade-key rounded-lg bg-[#202638] border border-[#07060b] px-2 py-1 text-[10px] font-bold text-[#d6d0c4]"
                  >
                    Тип
                  </button>
                  <button
                    disabled={busy}
                    onClick={() =>
                      void runTask(async () => {
                        const res = await api.adminClanAction(c.telegram_chat_id, {
                          action: "disband",
                        });
                        onNotify(res.event);
                        await loadClansAndMarket();
                      })
                    }
                    className="arcade-key rounded-lg bg-rose-500/20 border border-rose-400/35 px-2 py-1 text-[10px] font-bold text-rose-200"
                  >
                    Удалить
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      )}

      {/* TAB 4: MARKET MODERATION */}
      {tab === "market" && (
        <div className="space-y-2">
          {marketLots.length === 0 ? (
            <div className="rounded-xl comic-inset p-4 text-center text-xs text-[#9aa0b4]">
              На «ЗверьАвито» активных лотов сейчас нет
            </div>
          ) : (
            marketLots.map((lot) => (
              <div
                key={lot.id}
                className="rounded-xl comic-inset px-3 py-2 flex items-center justify-between gap-2 text-xs"
              >
                <div className="min-w-0">
                  <div className="font-bold text-[#f4efe6] truncate">
                    #{lot.id} · {lot.emoji} {lot.ru_name} ×{lot.quantity} (${lot.price})
                  </div>
                  <div className="text-[10px] text-[#9aa0b4]">
                    Продавец: {lot.seller_name} ({lot.seller_id})
                  </div>
                </div>
                <button
                  disabled={busy}
                  onClick={() =>
                    void runTask(async () => {
                      const res = await api.adminRemoveMarket(lot.id);
                      onNotify(res.event);
                      await Promise.all([loadClansAndMarket(), onRefreshWorld()]);
                    })
                  }
                  className="arcade-key rounded-lg bg-rose-500/20 border border-rose-400/35 px-2.5 py-1 text-[10px] font-bold text-rose-200 shrink-0"
                >
                  Снять
                </button>
              </div>
            ))
          )}
        </div>
      )}

      {/* TAB 5: CLOSED BETA ALLOWLIST */}
      {tab === "beta" && overview && (
        <div className="space-y-3">
          <div className="rounded-2xl comic-inset p-3 space-y-1.5 text-[11px]">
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
            className="rounded-2xl comic-inset p-3 space-y-2"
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
                className="rounded-lg bg-black/40 border border-[#07060b] px-2.5 py-1.5 text-xs font-mono-num text-[#f4efe6]"
              />
              <input
                type="text"
                value={betaNoteInput}
                onChange={(e) => setBetaNoteInput(e.target.value)}
                placeholder="Ник / заметка"
                className="rounded-lg bg-black/40 border border-[#07060b] px-2.5 py-1.5 text-xs text-[#f4efe6]"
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
              <div className="rounded-xl comic-inset p-3 text-center text-[11px] text-[#9aa0b4]">
                В базе пока никого нет
              </div>
            ) : (
              overview.beta.db_entries.map((b) => (
                <div
                  key={b.telegram_id}
                  className="rounded-xl comic-inset px-3 py-2 flex items-center justify-between gap-2 text-xs"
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
    </div>
  );
}
