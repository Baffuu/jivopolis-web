import { useMemo, useState } from "react";
import { ArrowRightLeft, MapPin, Navigation, Search, Ticket, X } from "lucide-react";
import { getGameIcon } from "../lib/art";
import { Player, ShopInfo, TravelOptionsResponse, WorldMeta } from "../types/game";
import { haptic } from "../lib/telegram";
import { MetroMapView } from "./MetroMapView";

interface Props {
  player: Player;
  options: TravelOptionsResponse;
  worldMeta: WorldMeta;
  shops: ShopInfo[];
  onClose: () => void;
  onStartTravel: (mode: string, destination: string) => Promise<boolean>;
  onSwitchMetroLine: (lineIndex: number) => Promise<void>;
  onBuyTicket: (itemKey: string, quantity: number) => Promise<void>;
}

const LINE_HEX = ["#e06c75", "#61afef", "#7ecba1", "#c678dd"];
const GPS_CATEGORIES = [
  "Все",
  "Заработок",
  "Добыча ресурсов",
  "Торговля",
  "Здоровье",
  "Образование",
  "Транспорт",
  "Прочее",
];

export function TransitModal({
  player,
  options,
  worldMeta,
  shops,
  onClose,
  onStartTravel,
  onSwitchMetroLine,
  onBuyTicket,
}: Props) {
  const [tab, setTab] = useState<"depart" | "map" | "gps">("depart");
  const [selectedMode, setSelectedMode] = useState(options.modes[0]?.mode ?? "");
  const [search, setSearch] = useState("");
  const [gpsSearch, setGpsSearch] = useState("");
  const [gpsCategory, setGpsCategory] = useState("Все");
  const [showTickets, setShowTickets] = useState(false);
  const [busy, setBusy] = useState(false);

  // Build index of highlights per place so station lists feel informative!
  const placeHighlights = useMemo(() => {
    const map: Record<string, string[]> = {};
    for (const loc of worldMeta.locations) {
      map[loc.place] ??= [];
      map[loc.place].push(loc.name.replace(/^[^\p{L}\p{N}]+/u, ""));
    }
    for (const s of shops) {
      for (const p of s.places) {
        if (s.key !== "enot_kebab_shop" || p === "ТЦ МиГ" || p === "Площадь Максима") {
          map[p] ??= [];
          if (!map[p].some((v) => v.includes(s.name))) {
            map[p].push(`${s.emoji} ${s.name}`);
          }
        }
      }
    }
    return map;
  }, [worldMeta.locations, shops]);

  // Fast lookup: can player directly reach place X from current_place via any mode?
  const directRouteByPlace = useMemo(() => {
    const map: Record<string, { mode: string; modeTitle: string; cost: number; duration: number; locked: string | null }> = {};
    for (const m of options.modes) {
      const noTicket = Boolean(m.ticket_key) && m.ticket_count < 1;
      for (const d of m.destinations) {
        if (!map[d.place]) {
          map[d.place] = {
            mode: m.mode,
            modeTitle: m.title,
            cost: d.cost,
            duration: d.duration_seconds,
            locked: m.locked_reason ?? (noTicket ? "Нужен билет (откройте Кассу)" : null),
          };
        }
      }
    }
    return map;
  }, [options.modes]);

  const activeMode =
    options.modes.find((m) => m.mode === selectedMode) ?? options.modes[0];

  const filtered = (activeMode?.destinations ?? []).filter((d) =>
    d.label.toLowerCase().includes(search.trim().toLowerCase()) ||
    (placeHighlights[d.place]?.join(" ") ?? "").toLowerCase().includes(search.trim().toLowerCase())
  );

  const filteredGps = worldMeta.locations.filter((loc) => {
    if (gpsCategory !== "Все" && loc.category !== gpsCategory) return false;
    const q = gpsSearch.trim().toLowerCase();
    if (!q) return true;
    return (
      loc.name.toLowerCase().includes(q) ||
      loc.place.toLowerCase().includes(q) ||
      loc.description.toLowerCase().includes(q)
    );
  });

  const metroStations =
    activeMode?.mode === "metro" && activeMode.current_line !== undefined
      ? worldMeta.metro_lines[activeMode.current_line]?.stations ?? []
      : [];
  const lineHex = LINE_HEX[(activeMode?.current_line ?? 0) % LINE_HEX.length];

  const handleGo = async (mode: string, dest: string) => {
    setBusy(true);
    haptic("medium");
    try {
      const ok = await onStartTravel(mode, dest);
      if (ok) {
        onClose();
      }
    } finally {
      setBusy(false);
    }
  };

  const describePlaceAccess = (place: string): string => {
    const metroHits = worldMeta.metro_lines
      .filter((line) => line.stations.includes(place))
      .map((line) => `Метро Л${line.index + 1}`);
    if (metroHits.length > 0) return metroHits.join(" / ");
    if (worldMeta.tram_route.includes(place)) return "Трамвай Борисова (через Жодино / Борисов)";
    if (worldMeta.regtrain_stations.some((s) => s.place === place)) return "Электричка (с Вокзальной / Борисова)";
    if (worldMeta.village_bus_stations.includes(place)) return "Деревенская маршрутка (с автовокзалов)";
    if (worldMeta.autostations.includes(place)) return "Междугородний автобус";
    return "Пешком или с пересадкой через ближайший вокзал";
  };

  const blockedReason = player.is_dead
    ? "Вы погибли — восстановитесь в клинике на главном экране"
    : player.is_imprisoned
    ? `Вы находитесь в тюрьме (${Math.floor(player.prison_seconds_left / 60)}м ${
        player.prison_seconds_left % 60
      }с)`
    : player.travel_destination
    ? `Вы уже в пути к «${player.travel_destination}»`
    : null;

  return (
    <div className="fixed inset-0 z-40 bg-black/75 backdrop-blur-sm flex items-end sm:items-center justify-center">
      <div className="w-full max-w-lg max-h-[88vh] comic-panel modal-pop rounded-t-3xl sm:rounded-3xl flex flex-col overflow-hidden">
        {/* Header */}
        <div className="flex items-center justify-between px-4 py-3.5 bg-[#120f1c] border-b-[2.5px] border-[#07060b]">
          <div className="flex items-center gap-2.5 min-w-0">
            <img
              src={getGameIcon("map_compass")}
              alt=""
              className="h-10 w-10 object-contain comic-sticker shrink-0"
            />
            <div className="min-w-0">
              <h2 className="font-display text-lg text-[#fff7e6] uppercase tracking-wide leading-tight truncate">
                Карта и путь
              </h2>
              <p className="text-[11px] font-bold text-[#a69eb8] truncate">
                Здесь: {player.current_place} ·{" "}
                <span className="font-mono-num font-extrabold text-[#ffbe3b]">
                  ${player.balance.toLocaleString("ru-RU")}
                </span>
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              onClick={() => setShowTickets((v) => !v)}
              className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs ${
                showTickets
                  ? "comic-btn-gold"
                  : "comic-btn text-[#ffbe3b]"
              }`}
            >
              <Ticket className="w-3.5 h-3.5" />
              <span>Касса</span>
            </button>
            <button
              onClick={onClose}
              className="tactile-btn h-9 w-9 rounded-xl bg-[#241f35] border-2 border-[#07060b] shadow-[2px_2px_0_#07060b] hover:bg-[#312b47] flex items-center justify-center text-[#fff7e6]"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Main 3-tab Switcher */}
        <div className="grid grid-cols-3 gap-1.5 px-4 py-2.5 bg-[#161224] border-b-[2.5px] border-[#07060b]">
          <button
            onClick={() => setTab("depart")}
            className={`py-2 rounded-xl text-[11px] transition ${
              tab === "depart"
                ? "comic-btn-gold"
                : "comic-btn text-[#a69eb8]"
            }`}
          >
            Отправление
          </button>
          <button
            onClick={() => setTab("map")}
            className={`py-2 rounded-xl text-[11px] transition ${
              tab === "map"
                ? "comic-btn-red"
                : "comic-btn text-[#a69eb8]"
            }`}
          >
            Схема метро
          </button>
          <button
            onClick={() => setTab("gps")}
            className={`py-2 rounded-xl text-[11px] transition flex items-center justify-center gap-1 ${
              tab === "gps"
                ? "comic-btn-mint"
                : "comic-btn text-[#a69eb8]"
            }`}
          >
            <Navigation className="w-3 h-3" />
            <span>GPS ({worldMeta.locations.length})</span>
          </button>
        </div>

        {/* Ticket Kiosk View */}
        {showTickets && (
          <div className="p-4 border-b-[2.5px] border-[#07060b] bg-[#120f1c] space-y-2 max-h-60 overflow-y-auto">
            <div className="text-xs font-extrabold text-[#ffbe3b] uppercase tracking-wide">
              Билеты и жетоны
            </div>
            {options.tickets.map((t) => (
              <div
                key={t.key}
                className="flex items-center justify-between rounded-xl comic-inset px-3 py-2"
              >
                <div>
                  <div className="text-xs font-bold text-[#fff7e6]">
                    {t.ru_name}
                  </div>
                  <div className="text-[11px] font-semibold text-[#a69eb8]">
                    В наличии: {t.owned} · ${t.cost}
                  </div>
                </div>
                <div className="flex gap-1.5">
                  {[1, 5].map((q) => (
                    <button
                      key={q}
                      disabled={busy || player.balance < t.cost * q || Boolean(blockedReason)}
                      onClick={() => void onBuyTicket(t.key, q)}
                      className="comic-btn-gold rounded-lg px-2.5 py-1 text-xs disabled:opacity-35"
                    >
                      +{q}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}

        {tab === "map" ? (
          <MetroMapView
            player={player}
            options={options}
            worldMeta={worldMeta}
            shops={shops}
            busy={busy}
            blockedReason={blockedReason}
            onGo={handleGo}
            onSwitchLine={onSwitchMetroLine}
          />
        ) : tab === "depart" ? (
          <>
            {/* Available Transport Modes */}
            <div className="flex gap-2 overflow-x-auto px-4 py-2.5 bg-[#120f1c] border-b-[2.5px] border-[#07060b] no-scrollbar">
              {options.modes.map((m) => {
                const active = activeMode?.mode === m.mode;
                return (
                  <button
                    key={m.mode}
                    onClick={() => {
                      haptic("light");
                      setSelectedMode(m.mode);
                      setSearch("");
                    }}
                    className={`shrink-0 rounded-xl px-3.5 py-1.5 text-xs flex items-center gap-2 ${
                      active
                        ? "comic-btn-gold"
                        : "comic-btn text-[#d6d0c4]"
                    }`}
                  >
                    <span>{m.title}</span>
                    {m.ticket_key && (
                      <span
                        className={`rounded px-1.5 py-0.5 text-[10px] font-mono-num ${
                          active
                            ? "bg-[#07060b]/15 text-[#120e1b]"
                            : "bg-[#07060b]/50 text-[#ffbe3b]"
                        }`}
                      >
                        {m.ticket_count}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>

            {/* Destinations Body */}
            {activeMode && (
              <div className="flex-1 overflow-y-auto p-4 space-y-3">
                {blockedReason && (
                  <div className="rounded-2xl bg-rose-500/15 border border-rose-400/35 p-3.5 text-xs font-semibold text-rose-200">
                    {blockedReason}
                  </div>
                )}

                {(activeMode.current_line_name || (activeMode.route_stops?.length ?? 0) > 0) && (
                  <div className="rounded-2xl comic-inset p-3.5 space-y-2.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2 flex-wrap">
                        {activeMode.current_line_name && (
                          <span
                            className="h-2.5 w-2.5 rounded-full"
                            style={{ backgroundColor: lineHex }}
                          />
                        )}
                        <span className="text-xs font-bold text-[#f4efe6]">
                          {activeMode.current_line_name ?? `Маршрут: ${activeMode.title}`}
                        </span>
                        {activeMode.line_is_citylines && (
                          <span className="rounded bg-sky-500/20 border border-sky-400/35 px-1.5 py-0.5 text-[10px] font-bold text-sky-200">
                            Городская электричка
                          </span>
                        )}
                      </div>
                      {activeMode.transfers?.map((tr) => (
                        <button
                          key={tr.line_index}
                          onClick={() => void onSwitchMetroLine(tr.line_index)}
                          className="tactile-btn inline-flex items-center gap-1 rounded-lg bg-[#1c182a] hover:bg-[#312b47] border border-[#07060b] px-2.5 py-1 text-[11px] font-semibold text-[#efb15c]"
                        >
                          <ArrowRightLeft className="w-3 h-3" />
                          <span>Пересадка: Л{tr.line_index + 1}</span>
                        </button>
                      ))}
                    </div>
                    <div className="flex gap-1.5 overflow-x-auto pb-1 no-scrollbar">
                      {(activeMode.route_stops?.length ? activeMode.route_stops : metroStations).map((st, idx) => {
                        const isHere = st === player.current_place;
                        return (
                          <span
                            key={`${st}-${idx}`}
                            className={`shrink-0 rounded-md px-2 py-0.5 text-[10px] font-semibold border ${
                              isHere
                                ? "bg-[#efb15c] text-[#0e1017] border-[#efb15c] font-extrabold"
                                : "bg-black/35 text-[#9aa0b4] border-[#07060b]"
                            }`}
                          >
                            {isHere ? `🚏 ${st}` : st}
                          </span>
                        );
                      })}
                    </div>
                  </div>
                )}

                {activeMode.destinations.length > 8 && (
                  <div className="relative">
                    <Search className="w-4 h-4 text-[#9aa0b4] absolute left-3.5 top-1/2 -translate-y-1/2" />
                    <input
                      type="text"
                      value={search}
                      onChange={(e) => setSearch(e.target.value)}
                      placeholder="Поиск остановки или заведения (шахта, банк)…"
                      className="w-full comic-inset rounded-xl pl-10 pr-4 py-2.5 text-xs text-[#f4efe6] focus:outline-none focus:border-[#efb15c]"
                    />
                  </div>
                )}

                {activeMode.locked_reason ? (
                  <div className="rounded-2xl bg-amber-500/10 border border-amber-400/25 p-4 text-xs text-amber-200">
                    {activeMode.locked_reason}
                  </div>
                ) : filtered.length === 0 ? (
                  <div className="rounded-2xl comic-inset p-6 text-center space-y-1">
                    <div className="text-xs font-bold text-[#f4efe6]">
                      Ничего не найдено
                    </div>
                    <div className="text-[11px] text-[#9aa0b4]">
                      На этой линии нет совпадений для «{search.trim()}»
                    </div>
                  </div>
                ) : (
                  <div className="space-y-2">
                    {filtered.map((d) => {
                      const needsTicket = Boolean(activeMode.ticket_key);
                      const noTicket = needsTicket && activeMode.ticket_count < 1;
                      const cannotAfford = d.cost > 0 && player.balance < d.cost;
                      const isDisabled =
                        busy || Boolean(blockedReason) || noTicket || cannotAfford;
                      const highlights = placeHighlights[d.place];

                      return (
                        <button
                          key={d.place}
                          disabled={isDisabled}
                          onClick={() => void handleGo(activeMode.mode, d.place)}
                          className="tactile-btn w-full rounded-2xl comic-inset hover:bg-[#2a243d] disabled:opacity-45 px-4 py-3 flex items-center justify-between gap-3 text-left"
                        >
                          <div className="min-w-0">
                            <div className="text-sm font-bold text-[#f4efe6] truncate">
                              {d.label}
                            </div>
                            <div className="text-[11px] text-[#9aa0b4] truncate">
                              В пути ~{d.duration_seconds} сек.
                              {d.stops !== undefined ? ` · ${d.stops} ост.` : ""}
                              {highlights?.length ? ` · ${highlights.slice(0, 2).join(", ")}` : ""}
                            </div>
                          </div>
                          <span className="shrink-0 rounded-lg bg-[#efb15c]/15 border border-[#efb15c]/30 px-2.5 py-1 text-xs font-bold font-mono-num text-[#efb15c]">
                            {noTicket
                              ? "Нет билета"
                              : d.cost > 0
                              ? `$${d.cost}`
                              : activeMode.mode === "car"
                              ? "На авто"
                              : "Бесплатно"}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            )}
          </>
        ) : (
          /* GPS NAVIGATOR TAB */
          <div className="flex-1 overflow-y-auto p-4 space-y-3">
            <div className="relative">
              <Search className="w-4 h-4 text-[#9aa0b4] absolute left-3.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={gpsSearch}
                onChange={(e) => setGpsSearch(e.target.value)}
                placeholder="Найти место: Шахта, Оскар, Рынок, Арена…"
                className="w-full comic-inset rounded-xl pl-10 pr-4 py-2.5 text-xs text-[#f4efe6] focus:outline-none focus:border-[#7ecba1]"
              />
            </div>

            <div className="flex gap-1.5 overflow-x-auto no-scrollbar pb-1">
              {GPS_CATEGORIES.map((cat) => (
                <button
                  key={cat}
                  onClick={() => setGpsCategory(cat)}
                  className={`tactile-btn shrink-0 rounded-full px-3 py-1 text-[11px] font-bold ${
                    gpsCategory === cat
                      ? "bg-[#7ecba1] text-[#0e1017]"
                      : "bg-[#1c182a] text-[#9aa0b4]"
                  }`}
                >
                  {cat}
                </button>
              ))}
            </div>

            <div className="space-y-2">
              {filteredGps.map((loc) => {
                const isHere = loc.place === player.current_place;
                const direct = directRouteByPlace[loc.place];
                return (
                  <div
                    key={loc.key}
                    className="rounded-2xl comic-inset p-3.5 flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0 space-y-0.5">
                      <div className="text-xs font-extrabold text-[#f4efe6] truncate">
                        {loc.name}
                      </div>
                      <div className="text-[11px] text-[#7ecba1] flex items-center gap-1">
                        <MapPin className="w-3 h-3 shrink-0" />
                        <span className="truncate">{loc.place}</span>
                      </div>
                      <p className="text-[11px] text-[#9aa0b4] line-clamp-1">
                        {loc.description}
                      </p>
                      <div className="text-[10px] text-[#d6d0c4]/80">
                        {isHere
                          ? "Вы уже здесь!"
                          : direct
                          ? `Прямой рейс (${direct.modeTitle}, ~${direct.duration}с)`
                          : describePlaceAccess(loc.place)}
                      </div>
                    </div>

                    {isHere ? (
                      <span className="shrink-0 rounded-lg bg-[#7ecba1]/15 border border-[#7ecba1]/30 px-2.5 py-1 text-[10px] font-bold text-[#7ecba1]">
                        На месте
                      </span>
                    ) : direct ? (
                      <button
                        disabled={
                          busy ||
                          Boolean(blockedReason) ||
                          Boolean(direct.locked) ||
                          player.balance < direct.cost
                        }
                        onClick={() => void handleGo(direct.mode, loc.place)}
                        className="tactile-btn shrink-0 rounded-xl bg-[#efb15c] disabled:opacity-35 text-[#0e1017] font-extrabold px-3 py-2 text-[11px]"
                      >
                        {direct.locked
                          ? "Билет"
                          : direct.cost > 0
                          ? `$${direct.cost}`
                          : "Поехать"}
                      </button>
                    ) : (
                      <span className="shrink-0 rounded-lg bg-[#1c182a] px-2.5 py-1 text-[10px] text-[#9aa0b4]">
                        С пересадкой
                      </span>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
