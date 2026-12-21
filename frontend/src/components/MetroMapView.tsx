import { useEffect, useMemo, useState } from "react";
import { ArrowRightLeft, Compass, Flame, Sparkles, Users } from "lucide-react";
import { api } from "../lib/api";
import {
  MapMarkers,
  Player,
  ShopInfo,
  TravelOptionsResponse,
  WorldMeta,
} from "../types/game";
import { haptic } from "../lib/telegram";

interface Props {
  player: Player;
  options: TravelOptionsResponse;
  worldMeta: WorldMeta;
  shops: ShopInfo[];
  busy: boolean;
  blockedReason: string | null;
  onGo: (mode: string, dest: string) => Promise<void>;
  onSwitchLine: (lineIndex: number) => Promise<void>;
}

const LINE_COLORS = ["#ef4459", "#4cb5f5", "#36c98e", "#c084fc"];

interface NodePos {
  x: number;
  y: number;
  lines: number[];
}

/**
 * Deterministic schematic layout of the 4 metro lines so hubs & transfers sit cleanly
 * on a 760×620 SVG board without spaghetti overlaps.
 */
function buildMetroLayout(worldMeta: WorldMeta): {
  nodes: Record<string, NodePos>;
  polylines: { lineIndex: number; points: { x: number; y: number; name: string }[] }[];
} {
  // Hand-tuned anchors for major transfer & terminal stations
  const anchors: Record<string, [number, number]> = {
    "Крайний Север": [380, 56],
    "Площадь Админов": [495, 92],
    "Райбольница": [290, 152],
    "Улица 8 Марта": [205, 195],
    "Александровская": [345, 215],
    "Георгиевская": [430, 232],
    "Ботаническая": [515, 225],
    "Университет": [565, 285],
    "Вокзальная": [395, 315],
    "Старый город": [470, 385],
    "Котай-Главный": [395, 420],
    "Мясокомбинат": [315, 405],
    "Максименка": [240, 355],
    "Генерала Шелби": [300, 295],
    "Историческая": [515, 475],
    "Кольцевая": [425, 515],
    "ТЦ МиГ": [360, 345],
    "Живбанк": [445, 275],
    "Первоапрельская": [475, 305],
    "Котайский электрозавод": [620, 415],
    "Стадион": [645, 335],
    "Победа": [615, 255],
  };

  // Assign each unique station to the lines containing it
  const stationLines: Record<string, number[]> = {};
  worldMeta.metro_lines.forEach((line) => {
    for (const st of line.stations) {
      stationLines[st] ??= [];
      if (!stationLines[st].includes(line.index)) {
        stationLines[st].push(line.index);
      }
    }
  });

  // Fallback parametric positions for each line so every station sits cleanly
  const lineCurves: ((t: number) => [number, number])[] = [
    // Line 0 (East line): North-East curve down to South
    (t) => [495 + Math.sin(t * Math.PI * 1.1) * 185, 85 + t * 435],
    // Line 1 (April 1st line): North-West diagonal through center to South
    (t) => [120 + t * 380, 125 + t * 395],
    // Line 2 (Circle line): Smooth oval loop
    (t) => [380 + Math.sin(t * Math.PI * 2) * 215, 285 - Math.cos(t * Math.PI * 2) * 215],
    // Line 3 (Electrozavodskaya): East-West & South loop
    (t) => [130 + Math.sin(t * Math.PI) * 530, 180 + Math.cos(t * Math.PI * 1.6) * 155 + 115],
  ];

  const nodes: Record<string, NodePos> = {};
  // Seed anchors first
  for (const [name, [x, y]] of Object.entries(anchors)) {
    if (stationLines[name]) {
      nodes[name] = { x, y, lines: stationLines[name] };
    }
  }

  // Fill remaining stations linearly along their line between neighboring anchored stations
  worldMeta.metro_lines.forEach((line) => {
    const sts = line.stations;
    const len = sts.length;
    sts.forEach((name, idx) => {
      if (nodes[name]) return;
      // Search nearest anchored before/after
      let prevIdx = -1;
      for (let i = idx - 1; i >= 0; i--) {
        if (nodes[sts[i]]) {
          prevIdx = i;
          break;
        }
      }
      let nextIdx = -1;
      for (let i = idx + 1; i < len; i++) {
        if (nodes[sts[i]]) {
          nextIdx = i;
          break;
        }
      }
      if (prevIdx !== -1 && nextIdx !== -1) {
        const a = nodes[sts[prevIdx]];
        const b = nodes[sts[nextIdx]];
        const frac = (idx - prevIdx) / (nextIdx - prevIdx);
        const curveOff = ((line.index % 2 === 0 ? 1 : -1) * 8) * Math.sin(frac * Math.PI);
        nodes[name] = {
          x: a.x + (b.x - a.x) * frac + curveOff,
          y: a.y + (b.y - a.y) * frac - curveOff * 0.6,
          lines: stationLines[name],
        };
      } else {
        const t = len <= 1 ? 0.5 : idx / (len - 1);
        const [x, y] = lineCurves[line.index % lineCurves.length](t);
        nodes[name] = { x, y, lines: stationLines[name] };
      }
    });
  });

  const polylines = worldMeta.metro_lines.map((line) => ({
    lineIndex: line.index,
    points: line.stations.map((name) => ({
      name,
      x: nodes[name].x,
      y: nodes[name].y,
    })),
  }));

  return { nodes, polylines };
}

export function MetroMapView({
  player,
  options,
  worldMeta,
  shops,
  busy,
  blockedReason,
  onGo,
  onSwitchLine,
}: Props) {
  const [markers, setMarkers] = useState<MapMarkers | null>(null);
  const [selected, setSelected] = useState<string>(player.current_place);
  const [lineFilter, setLineFilter] = useState<number | "all">("all");

  useEffect(() => {
    void api.getMapMarkers().then(setMarkers).catch(() => {});
  }, [player.current_place]);

  const { nodes, polylines } = useMemo(() => buildMetroLayout(worldMeta), [worldMeta]);

  const metroMode = options.modes.find((m) => m.mode === "metro");
  const activeLine = metroMode?.current_line ?? player.metro_line;
  const directMetroDest = metroMode?.destinations.find((d) => d.place === selected);
  const noTicket = Boolean(metroMode?.ticket_key) && (metroMode?.ticket_count ?? 0) < 1;

  const selectedInfo = nodes[selected];
  const selectedOnline = markers?.online_by_place[selected] ?? 0;
  const selectedIsStory = markers?.story_places.includes(selected) ?? false;
  const selectedIsSide = markers?.side_places.includes(selected) ?? false;
  const selectedIsEvent = markers?.event_places.includes(selected) ?? false;

  const selectedHighlights = useMemo(() => {
    const out: string[] = [];
    for (const loc of worldMeta.locations) {
      if (loc.place === selected) {
        out.push(loc.name.replace(/^[^\p{L}\p{N}]+/u, ""));
      }
    }
    for (const s of shops) {
      if (s.places.includes(selected)) {
        out.push(s.name);
      }
    }
    return Array.from(new Set(out)).slice(0, 4);
  }, [worldMeta.locations, shops, selected]);

  // Direct route via ANY transport mode if selected isn't on current metro line
  const anyDirect = useMemo(() => {
    if (directMetroDest && metroMode) {
      return {
        mode: "metro",
        title: "Метро",
        cost: directMetroDest.cost,
        duration: directMetroDest.duration_seconds,
        needTicket: noTicket,
      };
    }
    for (const m of options.modes) {
      const d = m.destinations.find((x) => x.place === selected);
      if (d) {
        return {
          mode: m.mode,
          title: m.title,
          cost: d.cost,
          duration: d.duration_seconds,
          needTicket: Boolean(m.ticket_key) && m.ticket_count < 1,
        };
      }
    }
    return null;
  }, [directMetroDest, metroMode, noTicket, options.modes, selected]);

  const canTransferHere =
    selected === player.current_place &&
    metroMode?.transfers &&
    metroMode.transfers.length > 0;

  return (
    <div className="flex-1 flex flex-col overflow-hidden p-3 space-y-2.5 bg-[#120f1c]">
      {/* Line Filter Legend */}
      <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar pb-0.5">
        <button
          type="button"
          onClick={() => setLineFilter("all")}
          className={`shrink-0 rounded-lg px-2.5 py-1 text-[10px] font-display uppercase border-2 border-[#07060b] ${
            lineFilter === "all"
              ? "bg-[#f5ebd4] text-[#07060b]"
              : "bg-[#1c182a] text-[#a9a2b8]"
          }`}
        >
          Все линии
        </button>
        {worldMeta.metro_lines.map((line) => {
          const color = LINE_COLORS[line.index % LINE_COLORS.length];
          const isActive = lineFilter === line.index;
          return (
            <button
              key={line.index}
              type="button"
              onClick={() => setLineFilter(isActive ? "all" : line.index)}
              className={`shrink-0 rounded-lg px-2.5 py-1 text-[10px] font-bold border-2 border-[#07060b] flex items-center gap-1.5 ${
                isActive ? "bg-[#2a243d] text-[#fff8f0]" : "bg-[#1a1626] text-[#a9a2b8]"
              }`}
            >
              <span className="h-2.5 w-2.5 rounded-full shrink-0" style={{ backgroundColor: color }} />
              <span>Л{line.index + 1}</span>
            </button>
          );
        })}
      </div>

      {/* Scrollable Interactive SVG Schematic */}
      <div className="flex-1 min-h-[270px] rounded-2xl border-[2.5px] border-[#07060b] shadow-[4px_4px_0_#07060b] bg-[#0e0c18] overflow-auto relative">
        <svg viewBox="0 0 760 560" className="w-[700px] sm:w-full h-auto block select-none">
          {/* Subtle comic blueprint grid */}
          <defs>
            <pattern id="metroGrid" width="40" height="40" patternUnits="userSpaceOnUse">
              <path
                d="M 40 0 L 0 0 0 40"
                fill="none"
                stroke="#ffffff"
                strokeOpacity="0.04"
                strokeWidth="1"
              />
            </pattern>
          </defs>
          <rect width="760" height="560" fill="url(#metroGrid)" />

          {/* Metro Lines */}
          {polylines.map((pl) => {
            const color = LINE_COLORS[pl.lineIndex % LINE_COLORS.length];
            const dimmed = lineFilter !== "all" && lineFilter !== pl.lineIndex;
            const dAttr = pl.points
              .map((p, i) => `${i === 0 ? "M" : "L"} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`)
              .join(" ");
            return (
              <g key={pl.lineIndex} opacity={dimmed ? 0.18 : 0.92}>
                <path
                  d={dAttr}
                  fill="none"
                  stroke="#07060b"
                  strokeWidth="11"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
                <path
                  d={dAttr}
                  fill="none"
                  stroke={color}
                  strokeWidth="6"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </g>
            );
          })}

          {/* Stations */}
          {Object.entries(nodes).map(([name, pos]) => {
            const isHere = name === player.current_place;
            const isSel = name === selected;
            const isHub = pos.lines.length > 1;
            const dimmed = lineFilter !== "all" && !pos.lines.includes(lineFilter);
            const hasStory = markers?.story_places.includes(name) ?? false;
            const hasSide = markers?.side_places.includes(name) ?? false;
            const hasEvent = markers?.event_places.includes(name) ?? false;
            const online = markers?.online_by_place[name] ?? 0;
            const dotColor = isHere
              ? "#ffbe3b"
              : isHub
              ? "#f5ebd4"
              : LINE_COLORS[pos.lines[0] % LINE_COLORS.length];

            return (
              <g
                key={name}
                opacity={dimmed ? 0.25 : 1}
                className="cursor-pointer"
                onClick={() => {
                  haptic("light");
                  setSelected(name);
                }}
              >
                {isHere && (
                  <circle
                    cx={pos.x}
                    cy={pos.y}
                    r="16"
                    fill="#ffbe3b"
                    fillOpacity="0.28"
                    stroke="#ffbe3b"
                    strokeWidth="2"
                  />
                )}
                {isSel && !isHere && (
                  <circle
                    cx={pos.x}
                    cy={pos.y}
                    r="13"
                    fill="#36c98e"
                    fillOpacity="0.25"
                    stroke="#36c98e"
                    strokeWidth="2"
                  />
                )}
                <circle
                  cx={pos.x}
                  cy={pos.y}
                  r={isHere ? 9 : isHub ? 7.5 : 5.5}
                  fill={dotColor}
                  stroke="#07060b"
                  strokeWidth={isHub || isHere ? 2.8 : 2}
                />
                {/* Tiny story/event markers */}
                {(hasStory || hasSide || hasEvent) && (
                  <g transform={`translate(${pos.x + 8}, ${pos.y - 10})`}>
                    <circle
                      r="6"
                      fill={hasStory ? "#ef4459" : hasEvent ? "#ffbe3b" : "#36c98e"}
                      stroke="#07060b"
                      strokeWidth="1.5"
                    />
                    <text
                      y="3"
                      textAnchor="middle"
                      fontSize="8"
                      fontWeight="900"
                      fill={hasEvent && !hasStory ? "#07060b" : "#ffffff"}
                    >
                      {hasStory ? "!" : hasEvent ? "★" : "?"}
                    </text>
                  </g>
                )}
                {/* Online dot */}
                {online > 0 && !isHere && (
                  <g transform={`translate(${pos.x - 10}, ${pos.y - 9})`}>
                    <rect
                      x="-6"
                      y="-6"
                      width="13"
                      height="11"
                      rx="4"
                      fill="#162d26"
                      stroke="#36c98e"
                      strokeWidth="1"
                    />
                    <text y="2.5" textAnchor="middle" fontSize="7" fontWeight="800" fill="#7be4ba">
                      {online}
                    </text>
                  </g>
                )}
                {/* Label key hubs, selected, current, or story stops */}
                {(isHere || isSel || isHub || hasStory || hasEvent) && (
                  <text
                    x={pos.x}
                    y={pos.y + (isHere || isHub ? 20 : 16)}
                    textAnchor="middle"
                    fontSize={isHere || isSel ? "11" : "9"}
                    fontWeight="800"
                    fill={isHere ? "#ffbe3b" : isSel ? "#54e3a7" : "#f5ebd4"}
                    stroke="#07060b"
                    strokeWidth="3"
                    paintOrder="stroke"
                  >
                    {name.length > 18 ? `${name.slice(0, 17)}…` : name}
                  </text>
                )}
              </g>
            );
          })}
        </svg>

        {/* Legend Overlay */}
        <div className="sticky bottom-1.5 left-2 inline-flex items-center gap-2 rounded-lg bg-[#0b0912]/85 border border-white/10 px-2 py-1 text-[9px] font-bold text-[#d6d0c4] m-1.5">
          <span className="text-[#ffbe3b]">● Вы</span>
          <span className="text-[#ef4459]">! Сюжет</span>
          <span className="text-[#36c98e]">? Дело</span>
          <span className="text-[#ffbe3b]">★ Ивент</span>
        </div>
      </div>

      {/* Selected Station Card */}
      <div className="comic-inset rounded-2xl p-3 space-y-2 border-[2.5px] border-[#07060b]">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="flex items-center gap-1.5 flex-wrap">
              <span className="font-display text-sm text-[#f5ebd4] truncate">{selected}</span>
              {selectedInfo?.lines.map((li) => (
                <span
                  key={li}
                  className="rounded px-1.5 py-0.5 text-[9px] font-display text-[#07060b]"
                  style={{ backgroundColor: LINE_COLORS[li % LINE_COLORS.length] }}
                >
                  Л{li + 1}
                </span>
              ))}
            </div>
            <div className="flex flex-wrap items-center gap-2 text-[10px] font-bold mt-0.5">
              {selectedOnline > 0 && (
                <span className="inline-flex items-center gap-1 text-[#7be4ba]">
                  <Users className="w-3 h-3" /> {selectedOnline}
                </span>
              )}
              {selectedIsStory && (
                <span className="inline-flex items-center gap-0.5 text-[#ff8a99]">
                  <Sparkles className="w-3 h-3" /> Сюжет
                </span>
              )}
              {selectedIsSide && (
                <span className="text-[#54e3a7]">? Побочное дело</span>
              )}
              {selectedIsEvent && (
                <span className="inline-flex items-center gap-0.5 text-[#ffbe3b]">
                  <Flame className="w-3 h-3" /> Ивент
                </span>
              )}
              {selectedHighlights.length > 0 && (
                <span className="text-[#a9a2b8] truncate">
                  {selectedHighlights.join(" · ")}
                </span>
              )}
            </div>
          </div>

          {selected === player.current_place ? (
            <span className="shrink-0 comic-tag bg-[#ffbe3b] px-2.5 py-1 text-[10px] font-display text-[#07060b]">
              <span>ВЫ ЗДЕСЬ</span>
            </span>
          ) : anyDirect ? (
            <button
              type="button"
              disabled={
                busy ||
                Boolean(blockedReason) ||
                anyDirect.needTicket ||
                player.balance < anyDirect.cost
              }
              onClick={() => void onGo(anyDirect.mode, selected)}
              className="comic-btn-mint shrink-0 rounded-xl px-3 py-1.5 text-[11px] font-display disabled:opacity-35 flex items-center gap-1"
            >
              <Compass className="w-3.5 h-3.5" />
              <span>
                {anyDirect.needTicket
                  ? "Жетон"
                  : anyDirect.cost > 0
                  ? `$${anyDirect.cost}`
                  : `~${anyDirect.duration}с`}
              </span>
            </button>
          ) : (
            <span className="shrink-0 rounded-lg bg-[#241f35] px-2 py-1 text-[10px] font-bold text-[#a9a2b8]">
              С пересадкой
            </span>
          )}
        </div>

        {canTransferHere && metroMode?.transfers && (
          <div className="flex flex-wrap gap-1.5">
            {metroMode.transfers.map((tr) => (
              <button
                key={tr.line_index}
                type="button"
                onClick={() => void onSwitchLine(tr.line_index)}
                className="comic-btn-gold rounded-lg px-2.5 py-1 text-[10px] font-display flex items-center gap-1"
              >
                <ArrowRightLeft className="w-3 h-3" />
                <span>На Л{tr.line_index + 1}</span>
              </button>
            ))}
          </div>
        )}
        {selected !== player.current_place && !anyDirect && (
          <div className="text-[10px] text-[#a9a2b8]">
            Активна ветка Л{activeLine + 1}. Доедьте до узла пересадки (напр. Вокзальная, Ботаническая, Александровская).
          </div>
        )}
      </div>
    </div>
  );
}
