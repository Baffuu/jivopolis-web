import { useEffect, useMemo, useRef, useState } from "react";
import { Pause, Play, RotateCcw, SkipForward, Volume2, VolumeX } from "lucide-react";
import {
  GameIconKey,
  getGameIcon,
  getRaceCutsceneArt,
  getRacePortrait,
} from "../lib/art";
import { playCutsceneBeat } from "../lib/cutsceneAudio";
import { haptic } from "../lib/telegram";
import { Player, RaceDef } from "../types/game";

interface Props {
  player: Player;
  raceDef?: RaceDef;
  inviterBonus: boolean;
  onFinish: () => void;
}

const TOTAL_MS = 15800;
const BEAT_MARKS = [0, 2700, 6000, 10400, 13500] as const;

type BeatIdx = 0 | 1 | 2 | 3 | 4;

function msToBeat(ms: number): BeatIdx {
  if (ms < BEAT_MARKS[1]) return 0;
  if (ms < BEAT_MARKS[2]) return 1;
  if (ms < BEAT_MARKS[3]) return 2;
  if (ms < BEAT_MARKS[4]) return 3;
  return 4;
}

interface RaceCinemaSpec {
  id: "cat" | "dog" | "raccoon" | "frog" | "owl";
  title: string;
  subtitle: string;
  coldLine: string;
  arrivalLine: string;
  arrivalSfx: string;
  actionSfx: string;
  actionLine: string;
  heroQuote: string;
  perkBadge: string;
  combatShort: string;
  sticker: GameIconKey;
  accentHex: string;
  slashClass: string;
  tagClass: string;
  panClass: string;
  flashOnBeat2?: boolean;
}

const RACE_CINEMA: Record<string, RaceCinemaSpec> = {
  "🐱": {
    id: "cat",
    title: "КОТ",
    subtitle: "НОЧНОЙ ПРЫГУН КОТАЯ",
    coldLine: "19:45. Дождь пахнет шаурмой и мокрыми рельсами…",
    arrivalLine: "Борисовский трамвай притормозил — и ты спрыгнул на перрон первым.",
    arrivalSfx: "ШМЫГ!",
    actionSfx: "ПРЫЖОК!",
    actionLine: "Крыши над пробками зовут. А в переулке когти бьют точнее пули.",
    heroQuote: "Проверим, кто держит эти крыши и где самая жирная подработка!",
    perkBadge: "+15% С УЛИЦЫ",
    combatShort: "22% КРИТ",
    sticker: "walk_sneaker",
    accentHex: "#ffbe3b",
    slashClass: "from-[#ffbe3b] via-[#f59e0b] to-[#ef4459]",
    tagClass: "bg-[#ffbe3b] text-[#07060b]",
    panClass: "cinema-pan-cat",
  },
  "🐶": {
    id: "dog",
    title: "СОБАКА",
    subtitle: "ИЩЕЙКА ВОКЗАЛЬНОЙ",
    coldLine: "19:45. Перрон ещё гудит, а воздух полон старых тайн…",
    arrivalLine: "Вечерний поезд затих. Твой нос уже ловит золото и угольный дым.",
    arrivalSfx: "ТУ-ТУУ!",
    actionSfx: "НЮХ-НЮХ!",
    actionLine: "Ни одна монетка не спрячется под листвой. В Горном ждёт редкая руда!",
    heroQuote: "Чувствую свежий след… сегодня без добычи не уйдём!",
    perkBadge: "ШАНС НАХОДОК+",
    combatShort: "+4 ВЫПАД",
    sticker: "mine_helmet",
    accentHex: "#fbbf24",
    slashClass: "from-[#f59e0b] via-[#d97706] to-[#36c98e]",
    tagClass: "bg-[#fbbf24] text-[#07060b]",
    panClass: "cinema-pan-dog",
  },
  "🦝": {
    id: "raccoon",
    title: "ЕНОТ",
    subtitle: "ТЕНЬ «ЕНОТ КЕБАБА»",
    coldLine: "19:45. Говорят, еноты держат город. Но это не точно…",
    arrivalLine: "У вывески «Енот Кебаба» светятся гирлянды — и крутятся большие деньги.",
    arrivalSfx: "ЩЁЛК!",
    actionSfx: "КЭШ!",
    actionLine: "Ты выторгуешь лишний доллар у любого прилавка на Рынке и Глинянке.",
    heroQuote: "Пора пересчитать кассу и забрать свою долю в Живополисе!",
    perkBadge: "+10% ПРОДАЖА",
    combatShort: "+3 ФИНТ",
    sticker: "hud_coin",
    accentHex: "#36c98e",
    slashClass: "from-[#36c98e] via-[#10b981] to-[#ffbe3b]",
    tagClass: "bg-[#36c98e] text-[#07120d]",
    panClass: "cinema-pan-raccoon",
  },
  "🐸": {
    id: "frog",
    title: "ЖАБА",
    subtitle: "ДИТЯ ЛИВНЯ И ГРОЗЫ",
    coldLine: "19:45. Над рельсами грохочет шторм — все бегут под крыши…",
    arrivalLine: "Половина города дрожит от грома. А тебе наконец дышится свободно!",
    arrivalSfx: "КАП-КАП!",
    actionSfx: "БА-БАХ!",
    actionLine: "В грозу на Морском клюёт элитная рыба, а прочная шкура держит удар.",
    heroQuote: "Говорят, жабам тут не рады? Пусть догонят в такой ливень!",
    perkBadge: "-50% ПОГОДА",
    combatShort: "115 MAX HP",
    sticker: "sea_fishing",
    accentHex: "#4cb5f5",
    slashClass: "from-[#4cb5f5] via-[#36c98e] to-[#ef4459]",
    tagClass: "bg-[#4cb5f5] text-[#07060b]",
    panClass: "cinema-pan-frog",
    flashOnBeat2: true,
  },
  "🦉": {
    id: "owl",
    title: "СОВА",
    subtitle: "ДИСПЕТЧЕР НОЧНОЙ СМЕНЫ",
    coldLine: "19:45. Стрелки башенных часов щёлкнули ровно по графику…",
    arrivalLine: "Сверху виден весь маршрут — от поездов до горячих печей Owlpizza.",
    arrivalSfx: "ТИК-ТАК!",
    actionSfx: "ВЖУХ!",
    actionLine: "Точный расчёт приносит премию за пиццу, опыт в квизах и крепкий блок.",
    heroQuote: "Пока остальные спят, я уже закрою план на смену!",
    perkBadge: "+$25 ПИЦЦА",
    combatShort: "+3 БЛОК",
    sticker: "quest_board",
    accentHex: "#ef4459",
    slashClass: "from-[#ef4459] via-[#a855f7] to-[#ffbe3b]",
    tagClass: "bg-[#ef4459] text-[#fff8f0]",
    panClass: "cinema-pan-owl",
  },
};

function CinemaFxCanvas({
  raceId,
  beat,
  playing,
}: {
  raceId: RaceCinemaSpec["id"];
  beat: BeatIdx;
  playing: boolean;
}) {
  const ref = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const w = (canvas.width = 440);
    const h = (canvas.height = 700);
    const particles = Array.from({ length: 42 }, (_, i) => ({
      x: (i * 73) % w,
      y: (i * 127) % h,
      speed: 2 + (i % 5) * 1.4,
      len: 12 + (i % 4) * 9,
      size: 2 + (i % 4) * 1.4,
      phase: i * 0.7,
    }));

    let rafId = 0;
    let tick = 0;

    const draw = () => {
      if (playing) tick += 1;
      ctx.clearRect(0, 0, w, h);

      if (raceId === "cat" || raceId === "frog") {
        // Driving twilight rain / heavy storm + periodic lightning bolts for Frog!
        const heavy = raceId === "frog";
        ctx.strokeStyle = heavy ? "rgba(180,230,255,0.45)" : "rgba(255,220,160,0.34)";
        ctx.lineWidth = heavy ? 1.9 : 1.3;
        ctx.beginPath();
        for (const p of particles) {
          if (playing) {
            p.x -= p.speed * (heavy ? 1.4 : 0.9);
            p.y += p.speed * (heavy ? 4.4 : 3.2);
            if (p.y > h) p.y = -30;
            if (p.x < -30) p.x = w + 20;
          }
          ctx.moveTo(p.x, p.y);
          ctx.lineTo(p.x - (heavy ? 10 : 6), p.y + p.len * (heavy ? 1.3 : 1));
        }
        ctx.stroke();

        // Real jagged lightning bolt during Frog storm action!
        if (heavy && beat >= 1 && (tick % 95 < 9 || (beat === 2 && tick % 55 < 10))) {
          ctx.save();
          ctx.strokeStyle = "rgba(235, 252, 255, 0.95)";
          ctx.shadowColor = "#4cb5f5";
          ctx.shadowBlur = 18;
          ctx.lineWidth = 4;
          ctx.beginPath();
          let lx = 260 + Math.sin(tick) * 40;
          ctx.moveTo(lx, 0);
          for (let seg = 1; seg <= 7; seg++) {
            lx += (seg % 2 === 0 ? -1 : 1) * (18 + (seg * 7) % 16);
            ctx.lineTo(lx, seg * 72);
          }
          ctx.stroke();
          ctx.restore();
        }
        // Subtle amber sparks on Cat leap
        if (raceId === "cat" && beat === 2) {
          for (let i = 0; i < 12; i++) {
            const p = particles[i];
            ctx.fillStyle = "rgba(255, 190, 59, 0.72)";
            ctx.beginPath();
            ctx.arc(
              (p.x + Math.sin(tick * 0.1 + p.phase) * 20 + w) % w,
              (p.y + h) % h,
              p.size * 0.7,
              0,
              Math.PI * 2
            );
            ctx.fill();
          }
        }
      } else if (raceId === "dog") {
        // Swirling golden scent ribbons + drifting dust motes
        ctx.save();
        for (let r = 0; r < 2; r++) {
          ctx.strokeStyle = r === 0 ? "rgba(255, 190, 59, 0.55)" : "rgba(84, 227, 167, 0.35)";
          ctx.lineWidth = r === 0 ? 3.5 : 2;
          ctx.shadowColor = "#ffbe3b";
          ctx.shadowBlur = 10;
          ctx.beginPath();
          for (let x = 0; x <= w; x += 12) {
            const y =
              h * 0.56 +
              Math.sin(x * 0.02 + tick * 0.08 + r * 2.1) * (24 + beat * 8) -
              (x / w) * 60;
            if (x === 0) ctx.moveTo(x, y);
            else ctx.lineTo(x, y);
          }
          ctx.stroke();
        }
        ctx.restore();
        for (let i = 0; i < 20; i++) {
          const p = particles[i];
          if (playing) {
            p.x = (p.x + p.speed * 0.5) % w;
            p.y = (p.y - p.speed * 0.3 + h) % h;
          }
          ctx.fillStyle = "rgba(255, 220, 120, 0.55)";
          ctx.beginPath();
          ctx.arc(p.x, p.y, p.size * 0.85, 0, Math.PI * 2);
          ctx.fill();
        }
      } else if (raceId === "raccoon") {
        // Spinning floating gold coins + emerald sparkles
        for (let i = 0; i < 18; i++) {
          const p = particles[i];
          if (playing) {
            p.y -= p.speed * 0.8;
            if (p.y < -20) {
              p.y = h + 20;
              p.x = (p.x + 89) % w;
            }
          }
          const rx = Math.max(1.8, Math.abs(Math.cos(tick * 0.09 + p.phase)) * 8);
          ctx.save();
          ctx.translate(p.x, p.y);
          ctx.fillStyle = i % 3 === 0 ? "rgba(54, 201, 142, 0.8)" : "rgba(255, 190, 59, 0.9)";
          ctx.strokeStyle = "#07060b";
          ctx.lineWidth = 1.6;
          ctx.beginPath();
          ctx.ellipse(0, 0, rx, 8, 0.2, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();
          ctx.restore();
        }
      } else if (raceId === "owl") {
        // Rotating brass clockwork arcs + crimson Persona speed lines
        ctx.save();
        ctx.translate(w * 0.5, h * 0.38);
        ctx.rotate(tick * 0.008);
        ctx.strokeStyle = "rgba(255, 190, 59, 0.28)";
        ctx.lineWidth = 2.5;
        ctx.setLineDash([14, 10]);
        ctx.beginPath();
        ctx.arc(0, 0, 155, 0, Math.PI * 2);
        ctx.stroke();
        ctx.setLineDash([6, 12]);
        ctx.strokeStyle = "rgba(239, 68, 89, 0.38)";
        ctx.beginPath();
        ctx.arc(0, 0, 118, 0, Math.PI * 2);
        ctx.stroke();
        ctx.restore();
        // Diagonal crimson wind streaks
        ctx.strokeStyle = "rgba(239, 68, 89, 0.45)";
        ctx.lineWidth = 2;
        ctx.beginPath();
        for (let i = 0; i < 14; i++) {
          const p = particles[i];
          if (playing) {
            p.x -= p.speed * 3.8;
            p.y += p.speed * 1.1;
            if (p.x < -50) {
              p.x = w + 40;
              p.y = (p.y + 130) % h;
            }
          }
          ctx.moveTo(p.x, p.y);
          ctx.lineTo(p.x + p.len * 2.2, p.y - p.len * 0.6);
        }
        ctx.stroke();
      }

      rafId = window.requestAnimationFrame(draw);
    };

    rafId = window.requestAnimationFrame(draw);
    return () => window.cancelAnimationFrame(rafId);
  }, [raceId, beat, playing]);

  return (
    <canvas
      ref={ref}
      className="pointer-events-none absolute inset-0 w-full h-full z-20"
    />
  );
}

export function IntroCutsceneView({
  player,
  raceDef,
  inviterBonus,
  onFinish,
}: Props) {
  const spec = RACE_CINEMA[player.race] ?? RACE_CINEMA["🐱"];
  const raceName = raceDef?.ru_name ?? spec.title;

  const [elapsedMs, setElapsedMs] = useState(0);
  const [playing, setPlaying] = useState(true);
  const [muted, setMuted] = useState(false);

  const lastTickRef = useRef<number | null>(null);
  const lastBeatPlayedRef = useRef<number>(-1);

  const beat: BeatIdx = msToBeat(elapsedMs);
  const pct = Math.min(100, (elapsedMs / TOTAL_MS) * 100);
  const finished = elapsedMs >= TOTAL_MS;

  // Main 60fps auto-playback clock
  useEffect(() => {
    if (!playing || finished) {
      lastTickRef.current = null;
      return;
    }
    let rafId = 0;
    const step = (ts: number) => {
      if (lastTickRef.current === null) lastTickRef.current = ts;
      const dt = Math.min(80, ts - lastTickRef.current);
      lastTickRef.current = ts;
      setElapsedMs((prev) => Math.min(TOTAL_MS, prev + dt));
      rafId = window.requestAnimationFrame(step);
    };
    rafId = window.requestAnimationFrame(step);
    return () => window.cancelAnimationFrame(rafId);
  }, [playing, finished]);

  useEffect(() => {
    if (finished && playing) {
      setPlaying(false);
    }
  }, [finished, playing]);

  // Trigger synchronized per-race sound design on each beat cut
  useEffect(() => {
    if (beat !== lastBeatPlayedRef.current) {
      lastBeatPlayedRef.current = beat;
      playCutsceneBeat(player.race, beat, muted);
    }
  }, [beat, player.race, muted]);

  // Live cinema subtitle typewriter for current beat
  const subtitle = useMemo(() => {
    if (beat === 0) return spec.coldLine;
    if (beat === 1) return spec.arrivalLine;
    if (beat === 2) return spec.actionLine;
    if (beat === 3) return `${player.nickname}: «${spec.heroQuote}»`;
    return inviterBonus
      ? `Бонус приглашения активирован! Стартовый капитал $${player.balance}.`
      : `Добро пожаловать в Живополис, ${player.nickname}!`;
  }, [beat, spec, player.nickname, player.balance, inviterBonus]);

  const beatStart = BEAT_MARKS[beat];
  const beatAge = Math.max(0, elapsedMs - beatStart);
  const typedLen = Math.min(subtitle.length, Math.max(1, Math.floor(beatAge / 28)));
  const visibleSubtitle = beat === 4 ? subtitle : subtitle.slice(0, typedLen);

  const handleScrub = (e: React.MouseEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / Math.max(1, rect.width)));
    const target = ratio * TOTAL_MS;
    lastBeatPlayedRef.current = -1;
    setElapsedMs(target);
    setPlaying(true);
    haptic("light");
  };

  const handleReplay = () => {
    haptic("light");
    lastBeatPlayedRef.current = -1;
    lastTickRef.current = null;
    setElapsedMs(0);
    setPlaying(true);
  };

  const handleFinish = () => {
    haptic("medium");
    onFinish();
  };

  return (
    <div className="fixed inset-0 z-50 bg-[#050409] flex items-center justify-center overflow-hidden">
      {/* Vertical Cinema Stage Frame */}
      <div className="relative w-full max-w-md h-full sm:h-[92vh] sm:max-h-[820px] sm:rounded-3xl sm:border-[3px] sm:border-[#07060b] sm:shadow-[0_0_0_4px_#1a1526,0_30px_80px_rgba(0,0,0,0.95)] overflow-hidden bg-[#0b0912] flex flex-col">
        {/* TOP LETTERBOX BAR + SCRUBBABLE TIMELINE */}
        <div className="relative z-40 bg-[#07060b] px-3 pt-2.5 pb-2 space-y-2 border-b-[2px] border-[#1f1a2d]">
          {/* Progress Bar with beat ticks */}
          <div
            onClick={handleScrub}
            className="relative h-2 w-full rounded-full bg-[#241f35] cursor-pointer overflow-hidden border border-[#07060b]"
            title="Перемотать ролик"
          >
            <div
              className="h-full transition-[width] duration-75"
              style={{
                width: `${pct}%`,
                backgroundColor: spec.accentHex,
              }}
            />
            {BEAT_MARKS.slice(1).map((m) => (
              <span
                key={m}
                className="absolute top-0 bottom-0 w-0.5 bg-[#07060b]/80"
                style={{ left: `${(m / TOTAL_MS) * 100}%` }}
              />
            ))}
          </div>

          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5">
              <span className={`comic-tag px-2 py-0.5 text-[9px] font-display ${spec.tagClass}`}>
                <span>ИНТРО · {spec.title}</span>
              </span>
              <span className="font-mono-num text-[10px] font-bold text-[#a9a2b8]">
                {(elapsedMs / 1000).toFixed(1)}s
              </span>
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => setPlaying((p) => !p)}
                className="h-7 w-7 rounded-lg bg-[#1d182b] border border-[#07060b] flex items-center justify-center text-[#f5ebd4] hover:bg-[#2c2540]"
                aria-label={playing ? "Пауза" : "Пуск"}
              >
                {playing ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
              </button>
              <button
                type="button"
                onClick={() => setMuted((m) => !m)}
                className="h-7 w-7 rounded-lg bg-[#1d182b] border border-[#07060b] flex items-center justify-center text-[#f5ebd4] hover:bg-[#2c2540]"
                aria-label={muted ? "Включить звук" : "Выключить звук"}
              >
                {muted ? <VolumeX className="w-3.5 h-3.5" /> : <Volume2 className="w-3.5 h-3.5" />}
              </button>
              <button
                type="button"
                onClick={handleReplay}
                className="h-7 w-7 rounded-lg bg-[#1d182b] border border-[#07060b] flex items-center justify-center text-[#f5ebd4] hover:bg-[#2c2540]"
                aria-label="Заново"
              >
                <RotateCcw className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={handleFinish}
                className="rounded-lg bg-[#241f35] hover:bg-[#342c4d] border border-[#07060b] px-2 h-7 text-[10px] font-bold text-[#ffbe3b] flex items-center gap-1"
              >
                <span>Пропустить</span>
                <SkipForward className="w-3 h-3" />
              </button>
            </div>
          </div>
        </div>

        {/* CENTER ANIMATED CINEMA VIEWPORT */}
        <div
          className={`relative flex-1 overflow-hidden ${
            beat === 2 || beat === 3 ? "cinema-shake" : ""
          }`}
          key={`stage-${beat}`}
        >
          {/* Live 60fps per-race particle / lightning / scent / coin / clockwork FX */}
          <CinemaFxCanvas raceId={spec.id} beat={beat} playing={playing} />

          {/* Flash overlay for lightning / dramatic cuts */}
          {(beat === 0 || (beat === 2 && spec.flashOnBeat2)) && (
            <div className="cinema-flash pointer-events-none absolute inset-0 z-30 bg-[#e8f7ff]" />
          )}

          {/* BEAT 0: Cold Open Title Card */}
          {beat === 0 && (
            <div className="absolute inset-0 bg-[#0b0912] flex flex-col items-center justify-center p-6 overflow-hidden">
              <div className="comic-speed-rays cinema-spin-slow pointer-events-none absolute -inset-24 opacity-80" />
              <div
                className={`cinema-slash-in absolute -left-8 -right-8 top-1/2 -translate-y-1/2 h-40 bg-gradient-to-r ${spec.slashClass} border-y-[4px] border-[#07060b] shadow-[0_14px_0_rgba(7,6,11,0.8)]`}
              />
              <div className="relative z-10 text-center space-y-2.5">
                <span className="cinema-stamp-slam inline-block comic-tag bg-[#ef4459] px-3 py-1 text-xs font-display text-[#fff8f0]">
                  <span>19:45 · ЖИВОПОЛИС</span>
                </span>
                <h1 className="font-display text-5xl sm:text-6xl text-[#07060b] tracking-wider uppercase drop-shadow-[3px_3px_0_rgba(245,235,212,0.9)]">
                  {spec.title}
                </h1>
                <div className="inline-block comic-paper rounded-lg px-3 py-1 font-display text-xs uppercase">
                  {spec.subtitle}
                </div>
              </div>
            </div>
          )}

          {/* BEAT 1: Animated Station Arrival + Driving Tram */}
          {beat === 1 && (
            <div className="absolute inset-0 overflow-hidden">
              <img
                src="/art/scene-station.jpg"
                alt="Вокзальная"
                className="h-full w-full object-cover ken-burns-comic"
              />
              <div className="absolute inset-0 bg-gradient-to-t from-[#07060b] via-transparent to-[#07060b]/55" />

              <div className="absolute top-6 left-4 z-10">
                <span className="cinema-stamp-slam inline-block comic-paper rounded-xl px-3 py-1.5 font-display text-xl text-[#ef4459]">
                  {spec.arrivalSfx}
                </span>
              </div>

              <div className="absolute bottom-20 left-0 right-0 h-28 pointer-events-none z-10">
                <img
                  src={getGameIcon("city_tram")}
                  alt=""
                  className="cinema-tram-drive h-24 w-24 object-contain comic-sticker"
                />
              </div>

              <div className="absolute top-6 right-4 z-10">
                <span className="comic-tag bg-[#ffbe3b] px-2.5 py-1 text-[10px] font-display text-[#07060b]">
                  <span>СТАНЦИЯ «ВОКЗАЛЬНАЯ»</span>
                </span>
              </div>
            </div>
          )}

          {/* BEAT 2: Signature Full-Width Framed Comic Action Panel (nothing cropped!) */}
          {beat === 2 && (
            <div className="absolute inset-0 bg-[#0b0912] flex items-center justify-center overflow-hidden">
              {/* Atmospheric blurred echo backdrop filling tall mobile frame */}
              <img
                src={getRaceCutsceneArt(player.race)}
                alt=""
                aria-hidden="true"
                className="pointer-events-none absolute inset-0 h-full w-full object-cover blur-xl opacity-45 scale-110"
              />
              <div className="comic-speed-rays cinema-spin-slow pointer-events-none absolute -inset-24 opacity-50" />
              <div className="absolute inset-0 bg-gradient-to-t from-[#07060b]/95 via-transparent to-[#07060b]/60" />

              {/* Uncropped 3:2 widescreen comic action panel with dynamic camera pan */}
              <div className="relative z-10 w-full aspect-[3/2] overflow-hidden border-y-[4px] border-[#07060b] shadow-[0_14px_0_rgba(7,6,11,0.85),0_-10px_0_rgba(7,6,11,0.75)] -rotate-1">
                <img
                  src={getRaceCutsceneArt(player.race)}
                  alt={spec.title}
                  className={`h-full w-full object-cover ${spec.panClass}`}
                />
              </div>

              {/* Big Pop Onomatopoeia Comic Word */}
              <div className="absolute top-6 left-4 z-30">
                <span
                  className="cinema-stamp-slam inline-block font-display text-3xl sm:text-4xl px-3 py-1 rounded-xl border-[3px] border-[#07060b] shadow-[5px_5px_0_#07060b] uppercase"
                  style={{ backgroundColor: spec.accentHex, color: "#07060b" }}
                >
                  {spec.actionSfx}
                </span>
              </div>

              <img
                src={getGameIcon(spec.sticker)}
                alt=""
                className="float-bobber absolute bottom-5 right-4 z-30 w-20 h-20 object-contain comic-sticker rotate-6"
              />

              <div className="absolute bottom-6 left-4 z-30 space-y-1">
                <span className={`comic-tag inline-block px-2.5 py-0.5 text-[10px] font-display ${spec.tagClass}`}>
                  <span>{raceDef?.perk_title ?? spec.subtitle}</span>
                </span>
                <div className="font-display text-xl text-[#f5ebd4] [text-shadow:2.5px_2.5px_0_#07060b]">
                  {spec.perkBadge}
                </div>
              </div>
            </div>
          )}

          {/* BEAT 3: Persona 5 Hero Cut-In Card */}
          {beat === 3 && (
            <div className="absolute inset-0 bg-[#0d0a16] flex flex-col justify-center overflow-hidden">
              <div className="comic-speed-rays cinema-spin-slow pointer-events-none absolute -inset-24 opacity-60" />
              <div
                className={`cinema-slash-in absolute -left-10 -right-10 top-[20%] h-52 bg-gradient-to-r ${spec.slashClass} border-y-[4px] border-[#07060b] shadow-[0_14px_0_rgba(7,6,11,0.85)]`}
              />

              <div className="relative z-30 px-5 flex items-center gap-4">
                <div className="flex-1 min-w-0 space-y-2">
                  <span className="inline-block comic-tag bg-[#07060b] px-2.5 py-0.5 text-[10px] font-display text-[#ffbe3b]">
                    <span>{raceName} · ГОТОВ</span>
                  </span>
                  <h2 className="font-display text-3xl text-[#07060b] leading-none truncate [text-shadow:2px_2px_0_#f5ebd4]">
                    {player.nickname}
                  </h2>
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    <span className="rounded-lg bg-[#f5ebd4] border-2 border-[#07060b] shadow-[2px_2px_0_#07060b] px-2 py-0.5 text-[10px] font-display text-[#07060b]">
                      {spec.perkBadge}
                    </span>
                    <span className="rounded-lg bg-[#ef4459] border-2 border-[#07060b] shadow-[2px_2px_0_#07060b] px-2 py-0.5 text-[10px] font-display text-[#fff8f0]">
                      ⚔ {spec.combatShort}
                    </span>
                  </div>
                </div>

                <div className="cinema-hero-slide shrink-0">
                  <img
                    src={getRacePortrait(player.race)}
                    alt={player.nickname}
                    className="h-36 w-36 sm:h-40 sm:w-40 rounded-2xl object-cover border-[4px] border-[#07060b] shadow-[6px_6px_0_#07060b]"
                  />
                </div>
              </div>
            </div>
          )}

          {/* BEAT 4: Final Title Card & Enter City CTA */}
          {beat === 4 && (
            <div className="absolute inset-0 overflow-hidden flex flex-col items-center justify-center p-5 text-center">
              <img
                src="/art/scene-city.jpg"
                alt="Живополис"
                className="h-full w-full object-cover ken-burns-comic"
              />
              <div className="comic-speed-rays cinema-spin-slow pointer-events-none absolute -inset-24 opacity-90" />
              <div className="absolute inset-0 bg-gradient-to-t from-[#07060b] via-[#07060b]/45 to-[#07060b]/55" />

              <div className="relative z-30 space-y-3.5 max-w-xs w-full">
                <span className="cinema-stamp-slam inline-block comic-tag bg-[#ef4459] px-3 py-1 text-[10px] font-display text-[#fff8f0]">
                  <span>ВЫПУСК №1 · ВОКЗАЛЬНАЯ</span>
                </span>
                <h1 className="font-display text-4xl sm:text-5xl text-[#ffbe3b] uppercase leading-none [text-shadow:4px_4px_0_#07060b]">
                  ЖИВОПОЛИС
                </h1>

                <div className="grid grid-cols-2 gap-2">
                  <div className="comic-panel rounded-xl px-2.5 py-2 flex items-center justify-center gap-2">
                    <img src={getGameIcon("hud_coin")} alt="" className="w-6 h-6 comic-sticker" />
                    <span className="font-display text-base text-[#ffbe3b] font-mono-num">
                      ${player.balance}
                    </span>
                  </div>
                  <div className="comic-panel rounded-xl px-2.5 py-2 flex items-center justify-center gap-2">
                    <img src={getGameIcon("hud_heart")} alt="" className="w-6 h-6 comic-sticker" />
                    <span className="font-display text-base text-[#54e3a7] font-mono-num">
                      {player.health} HP
                    </span>
                  </div>
                </div>

                <button
                  type="button"
                  onClick={handleFinish}
                  className="comic-btn-gold w-full rounded-xl py-3.5 font-display text-base uppercase flex items-center justify-center gap-2 animate-pulse hover:animate-none"
                >
                  <img src={getGameIcon("city_tram")} alt="" className="w-6 h-6 comic-sticker" />
                  <span>ВОЙТИ В ГОРОД</span>
                </button>
              </div>
            </div>
          )}
        </div>

        {/* BOTTOM LETTERBOX SUBTITLE BAR */}
        <div className="relative z-40 bg-[#07060b] border-t-[2px] border-[#1f1a2d] px-4 py-3.5 min-h-[76px] flex items-center justify-between gap-3">
          <p className="text-xs sm:text-[13px] font-bold text-[#f5ebd4] leading-snug flex-1">
            {visibleSubtitle}
            {beat !== 4 && typedLen < subtitle.length && (
              <span className="inline-block w-1.5 h-3.5 bg-[#ffbe3b] ml-1 align-middle animate-pulse" />
            )}
          </p>
          {beat < 4 && (
            <button
              type="button"
              onClick={handleFinish}
              className="comic-btn-gold shrink-0 rounded-lg px-2.5 py-1.5 font-display text-[10px] uppercase"
            >
              В ИГРУ
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
