import { useEffect, useRef, useState } from "react";
import { ArrowRight, Volume2, VolumeX } from "lucide-react";
import { getRaceCutsceneArt, getRacePortrait } from "../lib/art";
import { playCutsceneChime } from "../lib/cutsceneAudio";
import { haptic } from "../lib/telegram";
import { Player, RaceDef } from "../types/game";

interface Props {
  player: Player;
  raceDef?: RaceDef;
  inviterBonus: boolean;
  onFinish: () => void;
}

const SCENE_DURATION_MS = 5800;

interface RaceStoryMood {
  kicker: string;
  stationText: string;
  artFocus: string;
  moodTitle: string;
  moodLine: string;
  perkPill: string;
  combatPill: string;
  quote: string;
  atmosphere: "rain" | "lantern" | "ember" | "storm" | "moon";
  accent: string;
}

const RACE_MOODS: Record<string, RaceStoryMood> = {
  "🐱": {
    kicker: "Пролог · Кот",
    stationText:
      "Вечерний дождь пахнет шаурмой и мокрыми рельсами. Борисовский трамвай притормозил у Вокзальной, и ты мягко ступил на перрон.",
    artFocus: "58% 36%",
    moodTitle: "Уличная грация",
    moodLine:
      "Над пробками и узкими переулками тянутся твои крыши. Тихий шаг открывает лишнюю монету и точный удар.",
    perkPill: "+15% с подработок и находок",
    combatPill: "22% шанс крита",
    quote: "Посмотрим, кто сегодня держит ночной город.",
    atmosphere: "rain",
    accent: "#f0be67",
  },
  "🐶": {
    kicker: "Пролог · Собака",
    stationText:
      "Платформа ещё гудит после вечерней электрички. В прохладном воздухе десятки историй — от забытой мелочи до дыма из Горного.",
    artFocus: "38% 48%",
    moodTitle: "Чуткий нюх",
    moodLine:
      "Там, где остальные видят лишь мокрую брусчатку, ты ловишь тёплый след редкой руды и старых тайников.",
    perkPill: "Выше шанс находок и руды",
    combatPill: "+4 к сильному выпаду",
    quote: "Свежий след… сегодня без находок не уйдём.",
    atmosphere: "lantern",
    accent: "#efb560",
  },
  "🦝": {
    kicker: "Пролог · Енот",
    stationText:
      "Под тёплыми гирляндами «Енот Кебаба» шепчутся, будто еноты тайком управляют Живополисом. Ты лишь спокойно поправляешь воротник.",
    artFocus: "50% 40%",
    moodTitle: "Хитрый торгаш",
    moodLine:
      "В вечерней суете рынка каждое слово стоит монеты. Умение считать наперёд выручает и в лавке, и в драке.",
    perkPill: "+10% при продаже на Рынке",
    combatPill: "+3 к хитрому финту",
    quote: "Пора присмотреться к городу — и к своей доле.",
    atmosphere: "ember",
    accent: "#68d3a5",
  },
  "🐸": {
    kicker: "Пролог · Жаба",
    stationText:
      "Над рельсами затянуло небо и пошёл ровный ливень. Город жмётся под козырьки, а тебе наконец дышится спокойно и легко.",
    artFocus: "42% 38%",
    moodTitle: "Дитя непогоды",
    moodLine:
      "В шторм к причалу Морского подходит редкая рыба, а непогода почти не оставляет на тебе следов.",
    perkPill: "-50% урона от погоды",
    combatPill: "115 max HP в боях",
    quote: "Дождь, ветер… идеальный вечер для старта.",
    atmosphere: "storm",
    accent: "#70c4f7",
  },
  "🦉": {
    kicker: "Пролог · Сова",
    stationText:
      "Стрелки башенных часов щёлкнули ровно на 19:45. Сверху виден весь маршрут — от ночных поездов до печей Owlpizza.",
    artFocus: "68% 38%",
    moodTitle: "Ночной эрудит",
    moodLine:
      "Пока город только просыпается к вечеру, точный расчёт приносит тебе опыт в викторинах и двойную аккуратность на смене.",
    perkPill: "+$25 премия в Owlpizza",
    combatPill: "+3 к железному блоку",
    quote: "Всё по расписанию. Время начинать.",
    atmosphere: "moon",
    accent: "#f0be67",
  },
};

function SoftAtmosphereCanvas({
  mode,
}: {
  mode: RaceStoryMood["atmosphere"];
}) {
  const ref = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const w = (canvas.width = 420);
    const h = (canvas.height = 560);
    const isRain = mode === "rain" || mode === "storm";

    const items = Array.from({ length: isRain ? 28 : 22 }, (_, i) => ({
      x: (i * 89) % w,
      y: (i * 113) % h,
      r: isRain ? 0 : 1.8 + (i % 4) * 1.6,
      len: 14 + (i % 4) * 6,
      speed: isRain ? 2.8 + (i % 4) * 0.7 : 0.25 + (i % 4) * 0.12,
      alpha: isRain ? 0.16 + (i % 3) * 0.05 : 0.18 + (i % 4) * 0.08,
      drift: ((i % 5) - 2) * 0.14,
      phase: i * 1.3,
    }));

    let rafId = 0;
    let t = 0;
    const colorRgb =
      mode === "ember"
        ? "130, 224, 180"
        : mode === "storm"
        ? "160, 218, 250"
        : mode === "moon"
        ? "242, 220, 178"
        : "245, 204, 130";

    const render = () => {
      t += 0.015;
      ctx.clearRect(0, 0, w, h);

      if (isRain) {
        ctx.strokeStyle =
          mode === "storm" ? "rgba(180, 222, 248, 0.22)" : "rgba(244, 226, 196, 0.18)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        for (const d of items) {
          d.y += d.speed;
          d.x -= 0.55;
          if (d.y > h) d.y = -24;
          if (d.x < -12) d.x = w + 12;
          ctx.moveTo(d.x, d.y);
          ctx.lineTo(d.x - 3, d.y + d.len);
        }
        ctx.stroke();
      } else {
        for (const p of items) {
          p.y -= p.speed;
          p.x += Math.sin(t + p.phase) * 0.2 + p.drift;
          if (p.y < -14) {
            p.y = h + 14;
            p.x = (p.x + 97 + w) % w;
          }
          const pulse = 0.72 + Math.sin(t * 1.4 + p.phase) * 0.28;
          const grad = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, p.r * 3.2);
          grad.addColorStop(0, `rgba(${colorRgb}, ${p.alpha * pulse})`);
          grad.addColorStop(1, `rgba(${colorRgb}, 0)`);
          ctx.fillStyle = grad;
          ctx.beginPath();
          ctx.arc(p.x, p.y, p.r * 3.2, 0, Math.PI * 2);
          ctx.fill();
        }
      }

      rafId = window.requestAnimationFrame(render);
    };

    rafId = window.requestAnimationFrame(render);
    return () => window.cancelAnimationFrame(rafId);
  }, [mode]);

  return (
    <canvas
      ref={ref}
      className="pointer-events-none absolute inset-x-0 top-0 h-[72%] w-full z-10"
    />
  );
}

export function IntroCutsceneView({
  player,
  raceDef,
  inviterBonus,
  onFinish,
}: Props) {
  const mood = RACE_MOODS[player.race] ?? RACE_MOODS["🐱"];
  const raceName = raceDef?.ru_name ?? "Житель";

  const [scene, setScene] = useState<0 | 1 | 2>(0);
  const [progress, setProgress] = useState(0);
  const [muted, setMuted] = useState(false);

  // Play soft harmonic chord on scene change
  useEffect(() => {
    playCutsceneChime(player.race, scene, muted);
  }, [player.race, scene, muted]);

  // Smooth auto-advance across scenes 0 -> 1 -> 2 (never rushes user off final scene 2)
  useEffect(() => {
    if (scene === 2) {
      setProgress(100);
      return;
    }
    setProgress(0);
    const start = performance.now();
    let rafId = 0;

    const tick = (now: number) => {
      const pct = Math.min(100, ((now - start) / SCENE_DURATION_MS) * 100);
      setProgress(pct);
      if (pct >= 100) {
        setScene((prev) => (prev === 0 ? 1 : 2));
        return;
      }
      rafId = window.requestAnimationFrame(tick);
    };

    rafId = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(rafId);
  }, [scene]);

  const goScene = (idx: 0 | 1 | 2) => {
    haptic("light");
    setScene(idx);
  };

  const handleFinish = () => {
    haptic("medium");
    onFinish();
  };

  const handleNext = () => {
    if (scene < 2) {
      goScene((scene + 1) as 1 | 2);
    } else {
      handleFinish();
    }
  };

  const scenesArt = [
    { src: "/art/scene-station.webp", pos: "50% 42%" },
    { src: getRaceCutsceneArt(player.race), pos: mood.artFocus },
    { src: "/art/scene-city.webp", pos: "50% 45%" },
  ];

  return (
    <div className="fixed inset-0 z-50 bg-[#0b0912] flex items-center justify-center overflow-hidden">
      <div className="relative w-full max-w-md h-full sm:h-[90vh] sm:max-h-[820px] sm:rounded-[28px] sm:border sm:border-white/10 sm:shadow-[0_32px_90px_rgba(0,0,0,0.85)] overflow-hidden bg-[#0b0912] flex flex-col">
        {/* Seamless crossfading full-width art backdrop (top 70% melts smoothly into dark velvet) */}
        <div className="absolute inset-x-0 top-0 h-[72%] overflow-hidden">
          {scenesArt.map((art, i) => (
            <img
              key={art.src}
              src={art.src}
              alt=""
              style={{ objectPosition: art.pos }}
              className={`absolute inset-0 h-full w-full object-cover transition-opacity duration-1000 ease-out ${
                scene === i ? "opacity-100 vn-slow-zoom" : "opacity-0"
              }`}
            />
          ))}
          {/* Gentle top vignette for crisp controls */}
          <div className="pointer-events-none absolute inset-x-0 top-0 h-28 bg-gradient-to-b from-[#0b0912]/80 via-[#0b0912]/30 to-transparent" />
          {/* Silky bottom dissolve into reading area */}
          <div className="pointer-events-none absolute inset-x-0 bottom-0 h-44 bg-gradient-to-t from-[#0b0912] via-[#0b0912]/80 to-transparent" />
        </div>

        {/* Soft subtle ambient motes or delicate rain */}
        <SoftAtmosphereCanvas mode={mood.atmosphere} />

        {/* Whisper-quiet top progress & controls */}
        <div className="relative z-20 px-5 pt-4 space-y-3">
          <div className="grid grid-cols-3 gap-1.5">
            {([0, 1, 2] as const).map((i) => {
              const fill = i < scene ? 100 : i === scene ? progress : 0;
              return (
                <button
                  key={i}
                  type="button"
                  onClick={() => goScene(i)}
                  aria-label={`Сцена ${i + 1}`}
                  className="h-3 -my-1 flex items-center cursor-pointer"
                >
                  <span className="h-[2.5px] w-full rounded-full bg-white/25 overflow-hidden">
                    <span
                      className="block h-full rounded-full"
                      style={{
                        width: `${fill}%`,
                        backgroundColor: mood.accent,
                        transition: i === scene ? "none" : "width 250ms ease",
                      }}
                    />
                  </span>
                </button>
              );
            })}
          </div>

          <div className="flex items-center justify-between">
            <span className="text-[11px] font-medium tracking-wider uppercase text-[#f6efe2]/85 drop-shadow">
              {mood.kicker}
            </span>
            <div className="flex items-center gap-3">
              <button
                type="button"
                onClick={() => setMuted((m) => !m)}
                aria-label={muted ? "Включить звук" : "Выключить звук"}
                className="text-[#f6efe2]/75 hover:text-[#f6efe2] transition p-1"
              >
                {muted ? <VolumeX className="w-4 h-4" /> : <Volume2 className="w-4 h-4" />}
              </button>
              <button
                type="button"
                onClick={handleFinish}
                className="text-[12px] font-medium text-[#f6efe2]/80 hover:text-[#f6efe2] transition"
              >
                Пропустить
              </button>
            </div>
          </div>
        </div>

        {/* Lower serene narrative area */}
        <div className="relative z-20 mt-auto px-6 pb-8 pt-10 bg-gradient-to-t from-[#0b0912] via-[#0b0912] to-transparent">
          {scene === 0 && (
            <div key="s0" className="space-y-4">
              <div className="vn-text-rise space-y-1.5">
                <div
                  className="text-[11px] font-semibold uppercase tracking-[0.18em]"
                  style={{ color: mood.accent }}
                >
                  Вокзальная · 19:45
                </div>
                <h1 className="font-display text-2xl sm:text-3xl text-[#f6efe2] leading-tight">
                  Живополис
                </h1>
              </div>
              <p className="vn-text-rise-delay text-[14px] leading-relaxed text-[#e5dcc9]">
                {mood.stationText}
              </p>
            </div>
          )}

          {scene === 1 && (
            <div key="s1" className="space-y-4">
              <div className="vn-text-rise space-y-1.5">
                <div
                  className="text-[11px] font-semibold uppercase tracking-[0.18em]"
                  style={{ color: mood.accent }}
                >
                  {raceName}
                </div>
                <h2 className="font-display text-2xl sm:text-[28px] text-[#f6efe2] leading-tight">
                  {mood.moodTitle}
                </h2>
              </div>
              <p className="vn-text-rise-delay text-[14px] leading-relaxed text-[#e5dcc9]">
                {mood.moodLine}
              </p>
              <div className="vn-text-rise-delay flex flex-wrap gap-2 pt-0.5">
                <span className="rounded-full bg-[#1a1625] border border-[#f0be67]/30 px-3 py-1 text-[11px] font-medium text-[#f6efe2]">
                  {mood.perkPill}
                </span>
                <span className="rounded-full bg-[#1a1625] border border-[#36c98e]/30 px-3 py-1 text-[11px] font-medium text-[#9ae6c5]">
                  {mood.combatPill}
                </span>
              </div>
            </div>
          )}

          {scene === 2 && (
            <div key="s2" className="space-y-5">
              <div className="vn-hero-in flex items-center gap-3.5">
                <img
                  src={getRacePortrait(player.race)}
                  alt={player.nickname}
                  className="h-16 w-16 rounded-2xl object-cover border border-[#f0be67]/50 shadow-[0_10px_28px_rgba(0,0,0,0.65)] shrink-0"
                />
                <div className="min-w-0">
                  <div className="font-display text-xl text-[#f6efe2] truncate">
                    {player.nickname}
                  </div>
                  <div className="text-[12px] text-[#bfb5a2]">
                    {raceName} · ${player.balance} · {player.health} HP
                    {inviterBonus && (
                      <span className="text-[#68d3a5]"> · бонус друга</span>
                    )}
                  </div>
                </div>
              </div>
              <p className="vn-text-rise-delay text-[14px] italic leading-relaxed text-[#e5dcc9]">
                «{mood.quote}»
              </p>
            </div>
          )}

          {/* Clean understated footer action */}
          <div className="mt-7 flex items-center justify-between gap-3">
            <span className="text-[11px] text-[#9b9384]">
              {scene + 1} / 3
            </span>
            <button
              type="button"
              onClick={handleNext}
              style={{
                backgroundColor: scene === 2 ? mood.accent : "rgba(246, 239, 226, 0.12)",
                color: scene === 2 ? "#0d0b14" : "#f6efe2",
              }}
              className={`inline-flex items-center gap-2 rounded-full px-5 py-2.5 text-sm font-semibold transition hover:brightness-110 active:scale-[0.98] ${
                scene === 2 ? "shadow-[0_10px_30px_rgba(240,190,103,0.28)]" : "border border-white/15"
              }`}
            >
              <span>{scene === 2 ? "Начать путь" : "Дальше"}</span>
              <ArrowRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
