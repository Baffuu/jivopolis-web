import { useEffect, useState } from "react";
import { ArrowRight, ChevronLeft, SkipForward, Sparkles } from "lucide-react";
import {
  GameIconKey,
  getGameIcon,
  getRaceCutsceneArt,
  getRacePortrait,
} from "../lib/art";
import { playSfx } from "../lib/sounds";
import { haptic } from "../lib/telegram";
import { Player, RaceDef } from "../types/game";

interface Props {
  player: Player;
  raceDef?: RaceDef;
  inviterBonus: boolean;
  onFinish: () => void;
}

interface RaceStory {
  issueTag: string;
  arrivalNarration: string;
  arrivalQuote: string;
  talentTag: string;
  talentActionQuote: string;
  combatPerk: string;
  talentSticker: GameIconKey;
  cityHookTitle: string;
  cityHookBody: string;
  citySticker: GameIconKey;
  accentBg: string;
  accentText: string;
  weatherRain?: boolean;
}

const RACE_STORIES: Record<string, RaceStory> = {
  "🐱": {
    issueTag: "КРЫШИ КОТАЯ",
    arrivalNarration:
      "Вечерний дождь пахнет жареной шаурмой и мокрыми рельсами. Борисовский трамвай ещё не остыл, а ты уже мягко спрыгнул на перрон первым.",
    arrivalQuote:
      "Крыши чужого района? Отлично. Сейчас проверим, где тут самые тёплые лампы и жирные подработки!",
    talentTag: "УЛИЧНАЯ ГРАЦИЯ",
    talentActionQuote:
      "Мягкие лапы носят тебя над пробками — а в тесном переулке когти бьют точнее, чем кажется.",
    combatPerk: "Шанс крита в дуэлях и Башне арены увеличен до 22%",
    talentSticker: "walk_sneaker",
    cityHookTitle: "ПЕРВЫЙ ШАГ ДЛЯ КОТА",
    cityHookBody:
      "Прогуляйся по району («Пройтись»), загляни в Енот Кебаб за шаурмой или сразу брось вызов первому этажу Башни арены.",
    citySticker: "shop_diner",
    accentBg: "bg-[#ffbe3b]",
    accentText: "text-[#07060b]",
    weatherRain: true,
  },
  "🐶": {
    issueTag: "СЛЕД ИЩЕЙКИ",
    arrivalNarration:
      "Перрон гудит после тормозов электрички. Пока остальные поправляют сумки, твой нос уже ловит десятки историй — от забытых монет до руды с Горного.",
    arrivalQuote:
      "Ага… свежая мелочь под лавочкой и запах угля с севера. Сегодня без трофеев не уйдём!",
    talentTag: "ЧУТКИЙ НЮХ",
    talentActionQuote:
      "Ни одна заначка не скроется под брусчаткой — а в уличной стычке твой сокрушительный выпад сносит с ног.",
    combatPerk: "+4 к урону при «Сокрушительном выпаде» в боях",
    talentSticker: "mine_helmet",
    cityHookTitle: "ПЕРВЫЙ ШАГ ДЛЯ ПСА",
    cityHookBody:
      "Нажми «Пройтись» ради повышенного шанса находок, а как накопишь на билет — махни в Посёлок Горный за редкой рудой.",
    citySticker: "walk_sneaker",
    accentBg: "bg-[#ffbe3b]",
    accentText: "text-[#07060b]",
  },
  "🦝": {
    issueTag: "ТЕНЬ БАЗАРА",
    arrivalNarration:
      "Тени у станционных фонарей длинные, как налоговые отчёты мэрии. Ты поправляешь жилетку напротив «Енот Кебаба» и хитро прищуриваешься.",
    arrivalQuote:
      "Говорят, еноты тайком управляют Живополисом… Что ж, пора пересчитать кассу и забрать свою долю!",
    talentTag: "ХИТРЫЙ ТОРГАШ",
    talentActionQuote:
      "Ты умеешь выторговать лишнюю монету даже у камня — а в драке читаешь чужой замах на шаг вперёд.",
    combatPerk: "+3 к контратаке «Хитрым финтом» в боях",
    talentSticker: "hud_coin",
    cityHookTitle: "ПЕРВЫЙ ШАГ ДЛЯ ЕНОТА",
    cityHookBody:
      "Собирай находки и неси всё на Центральный рынок или Глинянку — с расовым процентом навар всегда вкуснее.",
    citySticker: "crypto_rocket",
    accentBg: "bg-[#54e3a7]",
    accentText: "text-[#07120d]",
  },
  "🐸": {
    issueTag: "ДИТЯ ЛИВНЯ",
    arrivalNarration:
      "Над рельсами затянуло хмурое небо и полил дождь. Горожане прячутся под козырьки, а ты поправляешь дождевик и чувствуешь кайф.",
    arrivalQuote:
      "Слухи болтают, будто админы гнобят жаб? Пусть догонят сначала под этим ливнем!",
    talentTag: "ДИТЯ НЕПОГОДЫ",
    talentActionQuote:
      "Гроза кормит тебя азартом: в шторм клюёт элитная рыба, а прочная шкура выдерживает лишний удар на ринге.",
    combatPerk: "Базовое здоровье в боях повышено: 115 max HP вместо 100",
    talentSticker: "sea_fishing",
    cityHookTitle: "ПЕРВЫЙ ШАГ ДЛЯ ЖАБЫ",
    cityHookBody:
      "Не бойся дождя и грозы: загляни на Морской причал с удочкой и проверь живучесть в уличной дуэли или Башне.",
    citySticker: "arena_tower",
    accentBg: "bg-[#54e3a7]",
    accentText: "text-[#07120d]",
    weatherRain: true,
  },
  "🦉": {
    issueTag: "СМЕНА 19:45",
    arrivalNarration:
      "Стрелки башенных часов щёлкнули ровно по графику. С высоты виден каждый маршрут города — от электричек до горячих печей Owlpizza.",
    arrivalQuote:
      "Пока весь город раскачивается, я уже успею развезти пиццу и забрать премию за точность!",
    talentTag: "НОЧНОЙ ЭРУДИТ",
    talentActionQuote:
      "Холодный расчёт даёт больше опыта в викторинах — а в стычках железный блок выдерживает любой натиск.",
    combatPerk: "+3 к защите и отхилу при «Железном блоке» в боях",
    talentSticker: "quest_board",
    cityHookTitle: "ПЕРВЫЙ ШАГ ДЛЯ СОВЫ",
    cityHookBody:
      "Открой Карту маршрутов, доберись до Борисовского завода на викторину или подхвати быстрый заказ в Owlpizza.",
    citySticker: "map_compass",
    accentBg: "bg-[#4cb5f5]",
    accentText: "text-[#07060b]",
  },
};

export function IntroCutsceneView({
  player,
  raceDef,
  inviterBonus,
  onFinish,
}: Props) {
  const [step, setStep] = useState<0 | 1 | 2>(0);
  const story = RACE_STORIES[player.race] ?? RACE_STORIES["🐱"];
  const raceName = raceDef?.ru_name ?? "Житель";

  useEffect(() => {
    playSfx("travel");
  }, []);

  const goTo = (next: 0 | 1 | 2) => {
    haptic("light");
    playSfx(next === 2 ? "coin" : "tap");
    setStep(next);
  };

  const finishIntro = () => {
    haptic("medium");
    playSfx("win");
    onFinish();
  };

  const handleNext = () => {
    if (step === 0) goTo(1);
    else if (step === 1) goTo(2);
    else finishIntro();
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-3 sm:p-4">
      <div className="w-full max-w-md comic-panel rounded-2xl overflow-hidden modal-pop">
        {/* Top Comic Issue Strip & Progress */}
        <div className="flex items-center justify-between gap-2 px-3.5 py-2.5 bg-[#110e1b] border-b-[2.5px] border-[#07060b]">
          <div className="flex items-center gap-2 min-w-0">
            <span className="comic-tag bg-[#ef4459] px-2 py-0.5 text-[10px] font-display text-[#fff8f0] shrink-0">
              <span>ПРОЛОГ · {step + 1}/3</span>
            </span>
            <span className="text-[11px] font-extrabold text-[#a9a2b8] truncate uppercase tracking-wide">
              {story.issueTag}
            </span>
          </div>

          <button
            type="button"
            onClick={finishIntro}
            className="comic-btn shrink-0 rounded-lg bg-[#241f35] hover:bg-[#312b47] px-2.5 py-1 text-[11px] font-bold text-[#f5ebd4] flex items-center gap-1"
          >
            <span>Пропустить</span>
            <SkipForward className="w-3 h-3 text-[#ffbe3b]" />
          </button>
        </div>

        {/* 3-Segment Comic Reel Bar */}
        <div className="grid grid-cols-3 gap-1.5 px-3.5 py-2 bg-[#161224] border-b-[2.5px] border-[#07060b]">
          {[
            { idx: 0 as const, label: "1. Прибытие" },
            { idx: 1 as const, label: "2. Талант" },
            { idx: 2 as const, label: "3. В город" },
          ].map((tab) => {
            const active = step === tab.idx;
            const passed = step > tab.idx;
            return (
              <button
                key={tab.idx}
                type="button"
                onClick={() => goTo(tab.idx)}
                className={`rounded-lg py-1 px-1.5 text-[10px] font-display uppercase border-2 border-[#07060b] transition ${
                  active
                    ? "bg-[#ffbe3b] text-[#07060b] shadow-[2px_2px_0_#07060b]"
                    : passed
                    ? "bg-[#36c98e]/25 text-[#54e3a7]"
                    : "bg-[#100e17] text-[#a9a2b8]"
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>

        {/* Dynamic Comic Stage */}
        <div key={step} className="cutscene-slam">
          {step === 0 && (
            <div>
              {/* Panel 1 Artwork: Station Arrival */}
              <div className="relative h-56 sm:h-60 overflow-hidden border-b-[3px] border-[#07060b]">
                <img
                  src="/art/scene-station.jpg"
                  alt="Вокзальная"
                  className="h-full w-full object-cover ken-burns-comic"
                />
                {story.weatherRain && (
                  <div className="pointer-events-none absolute inset-0 overflow-hidden opacity-45">
                    {[10, 26, 44, 62, 79, 91].map((left, i) => (
                      <span
                        key={left}
                        style={{ left: `${left}%`, animationDelay: `${i * 0.16}s` }}
                        className="weather-streak absolute top-0 w-px h-9 bg-sky-200/80"
                      />
                    ))}
                  </div>
                )}
                <div className="comic-speed-rays pointer-events-none absolute inset-0" />
                <div className="absolute inset-0 bg-gradient-to-t from-[#0e0c15] via-[#0e0c15]/30 to-black/25" />

                <div className="absolute top-3 left-3.5 flex items-center gap-2">
                  <span className="comic-tag bg-[#f5ebd4] px-2.5 py-0.5 text-[10px] font-display text-[#07060b]">
                    <span>СТАНЦИЯ · ВОКЗАЛЬНАЯ</span>
                  </span>
                </div>

                <img
                  src={getGameIcon("city_tram")}
                  alt="Трамвай"
                  className="absolute top-2.5 right-3 w-12 h-12 object-contain comic-sticker -rotate-6"
                />

                <div className="absolute bottom-3 left-3.5 right-3.5">
                  <h2 className="font-display text-xl sm:text-2xl text-[#f5ebd4] uppercase [text-shadow:2.5px_3px_0_#07060b]">
                    ГЛАВА I · ПЕРВЫЙ ШАГ
                  </h2>
                </div>
              </div>

              {/* Narrator + Character Bubble */}
              <div className="p-4 space-y-3.5 bg-[#15121f]">
                <div className="caption-slide comic-paper rounded-xl px-3.5 py-3 text-xs font-bold leading-relaxed">
                  {story.arrivalNarration}
                </div>

                <div className="bubble-pop flex items-start gap-3 rounded-2xl comic-inset border-[2.5px] border-[#07060b] p-3">
                  <div className="shrink-0 -rotate-2">
                    <img
                      src={getRacePortrait(player.race)}
                      alt={player.nickname}
                      className="h-14 w-14 rounded-xl object-cover border-[2.5px] border-[#ffbe3b] shadow-[3px_3px_0_#07060b]"
                    />
                  </div>
                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-display text-xs text-[#ffbe3b]">
                        {player.nickname}
                      </span>
                      <span className="rounded bg-[#241f35] border border-[#07060b] px-1.5 py-0.5 text-[9px] font-bold text-[#a9a2b8] uppercase">
                        {raceName}
                      </span>
                    </div>
                    <p className="text-xs font-semibold text-[#f5ebd4] italic leading-snug">
                      «{story.arrivalQuote}»
                    </p>
                  </div>
                </div>
              </div>
            </div>
          )}

          {step === 1 && (
            <div>
              {/* Panel 2 Artwork: Bespoke Race Comic Panel */}
              <div className="relative h-60 sm:h-64 overflow-hidden border-b-[3px] border-[#07060b]">
                <img
                  src={getRaceCutsceneArt(player.race)}
                  alt={`${raceName} — ${story.talentTag}`}
                  className="h-full w-full object-cover ken-burns-comic"
                />
                <div className="comic-speed-rays pointer-events-none absolute inset-0" />
                <div className="absolute inset-0 bg-gradient-to-t from-[#0e0c15] via-[#0e0c15]/20 to-black/20" />

                <div className="absolute top-3 left-3.5">
                  <span
                    className={`comic-tag ${story.accentBg} ${story.accentText} px-2.5 py-0.5 text-[10px] font-display`}
                  >
                    <span>КОЗЫРЬ: {story.talentTag}</span>
                  </span>
                </div>

                <img
                  src={getGameIcon(story.talentSticker)}
                  alt={story.talentTag}
                  className="float-bobber absolute top-2.5 right-3 w-12 h-12 object-contain comic-sticker rotate-6"
                />

                <div className="absolute bottom-3 left-3.5 right-3.5">
                  <h2 className="font-display text-xl sm:text-2xl text-[#f5ebd4] uppercase [text-shadow:2.5px_3px_0_#07060b]">
                    ГЛАВА II · ТВОЯ ФИШКА
                  </h2>
                </div>
              </div>

              {/* Race Perks Showcase */}
              <div className="p-4 space-y-3 bg-[#15121f]">
                <p className="caption-slide text-xs font-bold text-[#d6d0c4] leading-relaxed">
                  {story.talentActionQuote}
                </p>

                <div className="bubble-pop comic-paper rounded-xl p-3.5 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-display text-xs text-[#07060b] uppercase flex items-center gap-1.5">
                      <Sparkles className="w-3.5 h-3.5 text-[#b84c00]" />
                      {raceDef?.perk_title || story.talentTag}
                    </span>
                    <span className="rounded bg-[#07060b] px-2 py-0.5 text-[9px] font-display text-[#ffbe3b]">
                      НАВСЕГДА
                    </span>
                  </div>
                  <div className="text-xs font-extrabold text-[#0c7248]">
                    {raceDef?.perk_desc}
                  </div>
                  <div className="rounded-lg bg-[#fff8ea] border border-[#07060b] px-2.5 py-1.5 text-[11px] font-bold text-[#141020]">
                    ⚔️ В боях: {story.combatPerk}
                  </div>
                </div>
              </div>
            </div>
          )}

          {step === 2 && (
            <div>
              {/* Panel 3 Artwork: City Horizon + Dossier Card */}
              <div className="relative h-48 sm:h-52 overflow-hidden border-b-[3px] border-[#07060b]">
                <img
                  src="/art/scene-city.jpg"
                  alt="Живополис"
                  className="h-full w-full object-cover ken-burns-comic"
                />
                <div className="absolute inset-0 bg-gradient-to-t from-[#0e0c15] via-[#0e0c15]/40 to-black/25" />

                <div className="absolute top-3 left-3.5">
                  <span className="comic-tag bg-[#ffbe3b] px-2.5 py-0.5 text-[10px] font-display text-[#07060b]">
                    <span>ЖИВОПОЛИС ЖДЁТ</span>
                  </span>
                </div>

                <div className="absolute bottom-3 left-3.5 right-3.5 flex items-end gap-3">
                  <img
                    src={getRacePortrait(player.race)}
                    alt={player.nickname}
                    className="h-16 w-16 rounded-xl object-cover border-[2.5px] border-[#ffbe3b] shadow-[3px_3px_0_#07060b] -rotate-2 shrink-0"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="font-display text-lg sm:text-xl text-[#f5ebd4] truncate [text-shadow:2px_2px_0_#07060b]">
                      {player.nickname}
                    </div>
                    <div className="text-[11px] font-bold text-[#54e3a7] [text-shadow:1px_1px_0_#07060b]">
                      {raceName} · Вокзальная
                    </div>
                  </div>
                </div>
              </div>

              {/* Starter Pack & Route Hint */}
              <div className="p-4 space-y-3 bg-[#15121f]">
                <div className="caption-slide grid grid-cols-2 gap-2.5">
                  <div className="comic-panel rounded-xl px-3 py-2.5 flex items-center gap-2.5">
                    <img
                      src={getGameIcon("hud_coin")}
                      alt="$"
                      className="w-8 h-8 object-contain comic-sticker shrink-0"
                    />
                    <div className="min-w-0">
                      <div className="text-[10px] font-bold text-[#a9a2b8] uppercase">
                        Капитал
                      </div>
                      <div className="font-display text-base text-[#ffbe3b] font-mono-num">
                        ${player.balance.toLocaleString("ru-RU")}
                      </div>
                      {inviterBonus && (
                        <div className="text-[9px] font-extrabold text-[#54e3a7]">
                          +Бонус друга!
                        </div>
                      )}
                    </div>
                  </div>

                  <div className="comic-panel rounded-xl px-3 py-2.5 flex items-center gap-2.5">
                    <img
                      src={getGameIcon("hud_heart")}
                      alt="HP"
                      className="w-8 h-8 object-contain comic-sticker shrink-0"
                    />
                    <div className="min-w-0">
                      <div className="text-[10px] font-bold text-[#a9a2b8] uppercase">
                        Здоровье
                      </div>
                      <div className="font-display text-base text-[#54e3a7] font-mono-num">
                        {player.health} HP
                      </div>
                      <div className="text-[9px] font-bold text-[#d6d0c4]">
                        Живофон выдан
                      </div>
                    </div>
                  </div>
                </div>

                <div className="bubble-pop comic-paper rounded-xl p-3 flex items-center gap-3">
                  <img
                    src={getGameIcon(story.citySticker)}
                    alt={story.cityHookTitle}
                    className="w-11 h-11 object-contain comic-sticker shrink-0 -rotate-3"
                  />
                  <div className="min-w-0">
                    <div className="font-display text-[11px] text-[#07060b] uppercase">
                      {story.cityHookTitle}
                    </div>
                    <p className="text-[11px] font-bold text-[#3b344b] leading-snug mt-0.5">
                      {story.cityHookBody}
                    </p>
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Footer Controls */}
        <div className="px-4 py-3.5 bg-[#110e1b] border-t-[2.5px] border-[#07060b] flex items-center gap-2.5">
          {step > 0 && (
            <button
              type="button"
              onClick={() => goTo((step - 1) as 0 | 1)}
              className="comic-btn h-11 w-11 shrink-0 rounded-xl bg-[#241f35] hover:bg-[#312b47] flex items-center justify-center text-[#f5ebd4]"
              aria-label="Назад"
            >
              <ChevronLeft className="w-5 h-5" />
            </button>
          )}

          <button
            type="button"
            onClick={handleNext}
            className={`${
              step === 2 ? "comic-btn-gold" : "comic-btn-mint"
            } flex-1 rounded-xl py-3 px-4 font-display text-sm uppercase flex items-center justify-center gap-2`}
          >
            {step === 2 ? (
              <>
                <img
                  src={getGameIcon("city_tram")}
                  alt=""
                  className="w-5 h-5 object-contain comic-sticker"
                />
                <span>ШАГНУТЬ В ЖИВОПОЛИС</span>
              </>
            ) : (
              <>
                <span>ДАЛЕЕ</span>
                <ArrowRight className="w-4 h-4" />
              </>
            )}
          </button>
        </div>
      </div>
    </div>
  );
}
