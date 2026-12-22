import { useEffect, useState } from "react";
import { BookOpen, CheckCircle2, Compass, Lock, Sparkles, X } from "lucide-react";
import { api } from "../lib/api";
import { GameIconKey, getGameIcon, getNpcPortrait, getSceneArt } from "../lib/art";
import { playSfx } from "../lib/sounds";
import { haptic } from "../lib/telegram";
import { Arc2State, Player, StoryState } from "../types/game";
import { PlayerAvatar } from "./PlayerAvatar";

interface Props {
  player: Player;
  story: StoryState;
  onClose: () => void;
  onOpenTransit: () => void;
  onAdvance: (stepKey: string, choiceId: string) => Promise<string | null>;
  onCompleteSideCase?: (caseKey: string, choiceId: string) => Promise<string | null>;
  onClaimContract?: (contractKey: string) => Promise<string | null>;
}

function NpcPortrait({
  npc,
  sizeClass = "h-14 w-14",
  borderClass = "border-[2.5px] border-[#ffbe3b] shadow-[3px_3px_0_#07060b]",
}: {
  npc: StoryState["side_cases"] extends (infer T)[] | undefined
    ? T extends { npc: infer N }
      ? N
      : never
    : never;
  sizeClass?: string;
  borderClass?: string;
}) {
  const portrait = getNpcPortrait(npc.key);
  if (portrait) {
    return (
      <img
        src={portrait}
        alt={npc.name}
        className={`${sizeClass} rounded-xl object-cover shrink-0 ${borderClass}`}
      />
    );
  }
  return (
    <PlayerAvatar
      race={npc.race}
      maskItemKey={npc.mask}
      alt={npc.name}
      sizeClass={sizeClass}
      roundedClass="rounded-xl"
      borderClass={borderClass}
    />
  );
}

export function StoryModal({
  player,
  story,
  onClose,
  onOpenTransit,
  onAdvance,
  onCompleteSideCase,
  onClaimContract,
}: Props) {
  const [tab, setTab] = useState<"chapter" | "side" | "arc2" | "arc3" | "archive">("chapter");
  const [arc2, setArc2] = useState<Arc2State | null>(null);
  const [arc3, setArc3] = useState<Arc2State | null>(null);
  const [busyChoice, setBusyChoice] = useState<string | null>(null);
  const [lastReply, setLastReply] = useState<{ text: string; npcName: string } | null>(null);

  useEffect(() => {
    if (tab === "arc2") {
      void api.getArc2().then(setArc2).catch(() => {});
    }
    if (tab === "arc3") {
      void api.getArc3().then(setArc3).catch(() => {});
    }
  }, [tab]);

  const chapter = story.current_chapter;
  const ending = story.ending;
  const sideCases = story.side_cases ?? [];
  const sideDoneCount = sideCases.filter((s) => s.completed).length;

  const handleChoose = async (stepKey: string, choiceId: string, npcName: string, isEnding: boolean) => {
    setBusyChoice(choiceId);
    haptic(isEnding ? "heavy" : "medium");
    try {
      const reply = await onAdvance(stepKey, choiceId);
      if (reply) {
        setLastReply({ text: reply, npcName });
        playSfx(isEnding ? "win" : "event");
      }
    } finally {
      setBusyChoice(null);
    }
  };

  return (
    <div className="fixed inset-0 z-40 bg-black/75 backdrop-blur-sm flex items-end sm:items-center justify-center">
      <div className="w-full max-w-lg max-h-[88vh] bg-[#14111e] border border-white/10 shadow-2xl modal-pop rounded-t-3xl sm:rounded-3xl flex flex-col overflow-hidden">
        {/* Clean Story Header */}
        <div className="px-4 py-3.5 bg-[#100e17] border-b border-white/[0.08] space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2.5 min-w-0">
              <img
                src={getGameIcon("quest_board")}
                alt=""
                className="w-9 h-9 object-contain shrink-0"
              />
              <div className="min-w-0">
                <h2 className="text-base font-semibold text-[#f5ebd4] truncate leading-tight">
                  Дело о Нулевой ветке
                </h2>
                <p className="text-[11px] text-[#a9a2b8] truncate">
                  {story.is_finished
                    ? "Расследование завершено"
                    : `Глава ${story.completed_count + 1} из ${story.total_chapters} · Жетоны ${story.tokens_found}/${story.tokens_total}`}
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={onClose}
              className="h-8 w-8 shrink-0 rounded-xl bg-white/[0.06] hover:bg-white/[0.12] flex items-center justify-center text-[#f5ebd4] transition"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          {/* 5 Archive Tokens Strip */}
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5">
              {Array.from({ length: story.tokens_total }).map((_, idx) => {
                const got = idx < story.tokens_found;
                return (
                  <div
                    key={idx}
                    className={`h-6 px-2 rounded-lg border-2 border-[#07060b] flex items-center gap-1 text-[10px] font-display ${
                      got
                        ? "bg-[#ffbe3b] text-[#07060b] shadow-[2px_2px_0_#07060b]"
                        : "bg-[#1a1626] text-[#6d6680]"
                    }`}
                  >
                    <span>0{idx + 1}</span>
                  </div>
                );
              })}
            </div>
            <span className="comic-tag bg-[#ef4459] px-2 py-0.5 text-[9px] font-display text-[#fff8f0] shrink-0">
              <span>19:45</span>
            </span>
          </div>
        </div>

        {/* Tab Bar */}
        <div className="grid grid-cols-5 gap-1 px-2.5 py-2 bg-[#100e17] border-b border-white/[0.08]">
          <button
            type="button"
            onClick={() => setTab("chapter")}
            className={`rounded-lg py-1.5 text-[10px] font-medium ${
              tab === "chapter" ? "bg-[#ffbe3b] text-[#0c0a12]" : "bg-white/[0.05] text-[#a9a2b8]"
            }`}
          >
            {story.is_finished ? "Финал" : "Глава"}
          </button>
          <button
            type="button"
            onClick={() => setTab("side")}
            className={`rounded-lg py-1.5 text-[10px] font-medium ${
              tab === "side" ? "bg-[#36c98e] text-[#07120d]" : "bg-white/[0.05] text-[#a9a2b8]"
            }`}
          >
            Дела {sideDoneCount}/{sideCases.length}
          </button>
          <button
            type="button"
            onClick={() => setTab("arc2")}
            className={`rounded-lg py-1.5 text-[10px] font-medium ${
              tab === "arc2" ? "bg-[#ffbe3b] text-[#0c0a12]" : "bg-white/[0.05] text-[#a9a2b8]"
            }`}
          >
            Арка 2
          </button>
          <button
            type="button"
            onClick={() => setTab("arc3")}
            className={`rounded-lg py-1.5 text-[10px] font-medium ${
              tab === "arc3" ? "bg-sky-400 text-[#07120d]" : "bg-white/[0.05] text-[#a9a2b8]"
            }`}
          >
            Арка 3
          </button>
          <button
            type="button"
            onClick={() => setTab("archive")}
            className={`rounded-lg py-1.5 text-[10px] font-medium flex items-center justify-center gap-1 ${
              tab === "archive" ? "bg-[#ef4459] text-white" : "bg-white/[0.05] text-[#a9a2b8]"
            }`}
          >
            <BookOpen className="w-3 h-3" />
            <span>{story.completed_count}/{story.total_chapters}</span>
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-4 space-y-3 bg-[#14111e]">
          {lastReply && tab === "chapter" && (
            <div className="bubble-pop comic-paper rounded-xl p-3 border-l-[6px] border-l-[#36c98e] space-y-1">
              <div className="text-[10px] font-display text-[#0c7248] uppercase">
                Ответ · {lastReply.npcName}
              </div>
              <p className="text-xs font-bold text-[#141020] leading-snug">{lastReply.text}</p>
            </div>
          )}

          {tab === "chapter" && !story.is_finished && chapter && (
            <div className="space-y-3">
              {/* Chapter Backdrop & NPC Portrait */}
              <div className="relative h-44 rounded-2xl overflow-hidden border-[2.5px] border-[#07060b] shadow-[4px_4px_0_#07060b]">
                <img
                  src={getSceneArt(chapter.scene_place)}
                  alt={chapter.scene_place}
                  className="h-full w-full object-cover ken-burns-comic"
                />
                <div className="comic-speed-rays pointer-events-none absolute inset-0" />
                <div className="absolute inset-0 bg-gradient-to-t from-[#0e0c15] via-[#0e0c15]/35 to-black/25" />

                <div className="absolute top-2.5 left-2.5 right-2.5 flex items-center justify-between gap-2 flex-wrap">
                  <span className="comic-tag bg-[#ffbe3b] px-2 py-0.5 text-[9px] font-display text-[#07060b]">
                    <span>{chapter.act_label}</span>
                  </span>
                  {chapter.race_special && (
                    <span className="comic-tag bg-[#36c98e] px-2 py-0.5 text-[9px] font-display text-[#07120d]">
                      <span className="gap-1">
                        <Sparkles className="w-2.5 h-2.5" /> ПОД ТВОЙ ВИД
                      </span>
                    </span>
                  )}
                </div>

                <div className="absolute bottom-2.5 left-3 right-3 flex items-end justify-between gap-2.5">
                  <div className="flex items-end gap-2.5 min-w-0">
                    <NpcPortrait npc={chapter.npc} sizeClass="h-16 w-16" />
                    <div className="min-w-0">
                      <div className="font-display text-sm sm:text-base text-[#f5ebd4] leading-tight line-clamp-2 [text-shadow:2px_2px_0_#07060b]">
                        {chapter.title}
                      </div>
                      <div className="text-[11px] font-extrabold text-[#ffbe3b] truncate [text-shadow:1px_1px_0_#07060b]">
                        {chapter.npc.name}
                      </div>
                    </div>
                  </div>
                  <img
                    src={getGameIcon(chapter.npc.sticker as GameIconKey)}
                    alt=""
                    className="w-10 h-10 object-contain comic-sticker shrink-0 float-bobber"
                  />
                </div>
              </div>

              {/* Narrator Paper Card */}
              <div className="comic-paper rounded-xl p-3 text-xs font-bold leading-relaxed">
                {chapter.narration}
              </div>

              {/* NPC Dialogue Bubble */}
              <div className="comic-inset rounded-xl p-3 border-[2px] border-[#ffbe3b]/60 space-y-1">
                <div className="flex items-center justify-between gap-2 text-[10px] font-display text-[#ffbe3b] uppercase">
                  <span>{chapter.npc.name}</span>
                  <span className="text-[#a9a2b8] font-bold normal-case">{chapter.npc.role}</span>
                </div>
                <p className="text-xs font-semibold text-[#f5ebd4] italic leading-relaxed">
                  «{chapter.dialogue}»
                </p>
              </div>

              {/* Requirement Check or Choices */}
              {!story.can_advance && story.block_reason ? (
                <div className="rounded-xl bg-[#ef4459]/18 border-[2.5px] border-[#ef4459] p-3.5 space-y-2.5">
                  <div className="flex items-start gap-2 text-xs font-extrabold text-[#fff0f2]">
                    <Lock className="w-4 h-4 text-[#ffbe3b] shrink-0 mt-0.5" />
                    <span>{story.block_reason}</span>
                  </div>
                  <div className="text-[11px] font-semibold text-[#f5ebd4]/80">
                    Вы сейчас на остановке «{player.current_place}».
                    {chapter.min_tower_best_floor > 0 && (
                      <> · Рекорд Башни: {player.tower_best_floor ?? 0} эт.</>
                    )}
                  </div>
                  {!chapter.required_places.includes(player.current_place) && (
                    <button
                      type="button"
                      onClick={() => {
                        onClose();
                        onOpenTransit();
                      }}
                      className="comic-btn-mint w-full rounded-xl py-2.5 text-xs font-display uppercase flex items-center justify-center gap-1.5"
                    >
                      <Compass className="w-4 h-4" />
                      <span>Открыть Карту и поехать</span>
                    </button>
                  )}
                </div>
              ) : (
                <div className="space-y-2">
                  <div className="text-[10px] font-display uppercase text-[#a9a2b8]">
                    Выбери ответ:
                  </div>
                  {chapter.choices.map((ch) => {
                    const isEnding = Boolean(ch.ending_key);
                    const cls =
                      ch.ending_key === "people"
                        ? "comic-btn-mint"
                        : ch.ending_key === "shadow"
                        ? "comic-btn-gold"
                        : ch.ending_key === "destroy"
                        ? "comic-btn-red"
                        : ch.ending_key === "secret"
                        ? "comic-btn bg-gradient-to-r from-[#5b21b6] via-[#7e22ce] to-[#0f766e] text-[#fff8f0] !border-[#ffbe3b]"
                        : ch.race_tag
                        ? "bg-gradient-to-r from-[#2c233f] to-[#1d2e28] text-[#f5ebd4] comic-btn !border-[#36c98e]"
                        : "bg-[#221d33] hover:bg-[#2d2642] text-[#f5ebd4] comic-btn";
                    return (
                      <button
                        key={ch.id}
                        type="button"
                        disabled={Boolean(busyChoice)}
                        onClick={() =>
                          void handleChoose(chapter.step_key, ch.id, chapter.npc.name, isEnding)
                        }
                        className={`w-full rounded-xl p-3 text-left transition disabled:opacity-50 space-y-1 ${cls}`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-display text-xs leading-snug">{ch.label}</span>
                          {ch.race_tag && (
                            <span className="comic-tag bg-[#36c98e] px-1.5 py-0.5 text-[9px] font-display text-[#07120d] shrink-0">
                              <span>{ch.race_tag}</span>
                            </span>
                          )}
                        </div>
                        <div
                          className={`text-[10px] font-bold ${
                            isEnding ? "opacity-90" : "text-[#ffbe3b]"
                          }`}
                        >
                          {ch.hint}
                        </div>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {tab === "chapter" && story.is_finished && ending && (
            <div className="space-y-3">
              <div className="comic-paper rounded-2xl p-4 space-y-2 text-center">
                <span className="comic-tag inline-block bg-[#ef4459] px-3 py-1 text-[10px] font-display text-[#fff8f0]">
                  <span>{ending.badge}</span>
                </span>
                <h3 className="font-display text-xl text-[#07060b] uppercase">{ending.title}</h3>
                <p className="text-xs font-bold text-[#3b344b] leading-relaxed">{ending.summary}</p>
                <div className="inline-flex items-center gap-1.5 rounded-lg bg-[#07060b] px-3 py-1.5 text-[11px] font-bold text-[#ffbe3b]">
                  <CheckCircle2 className="w-3.5 h-3.5 text-[#36c98e]" />
                  <span>{ending.reward_label}</span>
                </div>
                {ending.perk_label && (
                  <div className="text-[11px] font-extrabold text-[#0c7248] pt-1">
                    Постоянный бонус в мире: {ending.perk_label}
                  </div>
                )}
              </div>
              <button
                type="button"
                onClick={() => setTab("archive")}
                className="comic-btn-gold w-full rounded-xl py-2.5 text-xs font-display uppercase"
              >
                Открыть полное досье ({story.completed_count}/{story.total_chapters})
              </button>

              {(story.contracts?.length ?? 0) > 0 && (
                <div className="space-y-2.5 pt-1">
                  <div className="flex items-center justify-between">
                    <span className="comic-tag bg-[#36c98e] px-2.5 py-0.5 text-[10px] font-display text-[#07120d]">
                      <span>КОНТРАКТЫ ДНЯ</span>
                    </span>
                    <span className="text-[10px] font-bold text-[#a9a2b8]">
                      По финалу «{ending.title}»
                    </span>
                  </div>
                  {(story.contracts ?? []).map((ct) => (
                    <div
                      key={ct.key}
                      className={`rounded-2xl border-[2.5px] border-[#07060b] shadow-[3px_3px_0_#07060b] p-3 space-y-2 ${
                        ct.completed ? "bg-[#152d25]" : "bg-[#1d182d]"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex items-center gap-2.5 min-w-0">
                          <NpcPortrait
                            npc={ct.npc}
                            sizeClass="h-12 w-12"
                            borderClass="border-2 border-[#07060b]"
                          />
                          <div className="min-w-0">
                            <div className="font-display text-xs text-[#ffbe3b] leading-snug">
                              {ct.title}
                            </div>
                            <div className="text-[10px] font-bold text-[#a9a2b8] truncate">
                              {ct.npc.name} · {ct.required_place_label}
                            </div>
                          </div>
                        </div>
                        {ct.completed && (
                          <span className="comic-tag bg-[#36c98e] px-2 py-0.5 text-[9px] font-display text-[#07120d] shrink-0">
                            <span>ГОТОВО</span>
                          </span>
                        )}
                      </div>
                      <p className="text-[11px] text-[#d6d0c4] leading-snug">{ct.narration}</p>
                      {!ct.completed &&
                        (ct.can_complete && onClaimContract ? (
                          <button
                            type="button"
                            disabled={Boolean(busyChoice)}
                            onClick={async () => {
                              setBusyChoice(`ct:${ct.key}`);
                              haptic("medium");
                              try {
                                const reply = await onClaimContract(ct.key);
                                if (reply) {
                                  setLastReply({ text: reply, npcName: ct.npc.name });
                                  playSfx("win");
                                }
                              } finally {
                                setBusyChoice(null);
                              }
                            }}
                            className="comic-btn-mint w-full rounded-xl py-2 text-[11px] font-display uppercase"
                          >
                            Сдать контракт ({ct.hint})
                          </button>
                        ) : (
                          <button
                            type="button"
                            onClick={() => {
                              onClose();
                              onOpenTransit();
                            }}
                            className="comic-btn bg-[#241f35] hover:bg-[#312b47] text-[#f5ebd4] w-full rounded-xl py-2 text-[11px] font-bold flex items-center justify-center gap-1.5"
                          >
                            <Compass className="w-3.5 h-3.5 text-[#54e3a7]" />
                            <span>Нужно: {ct.required_place_label}</span>
                          </button>
                        ))}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {tab === "side" && (
            <div className="space-y-2.5">
              {lastReply && (
                <div className="bubble-pop comic-paper rounded-xl p-3 border-l-[6px] border-l-[#ffbe3b] space-y-1">
                  <div className="text-[10px] font-display text-[#b84c00] uppercase">
                    Ответ · {lastReply.npcName}
                  </div>
                  <p className="text-xs font-bold text-[#141020] leading-snug">{lastReply.text}</p>
                </div>
              )}
              {sideCases.map((sc) => (
                <div
                  key={sc.key}
                  className={`rounded-2xl border-[2.5px] border-[#07060b] shadow-[3px_3px_0_#07060b] p-3 space-y-2 ${
                    sc.completed ? "bg-[#152d25]" : "bg-[#1d182d]"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2.5 min-w-0">
                      <NpcPortrait
                        npc={sc.npc}
                        sizeClass="h-12 w-12"
                        borderClass="border-2 border-[#07060b]"
                      />
                      <div className="min-w-0">
                        <div className="font-display text-xs text-[#ffbe3b] leading-snug">
                          {sc.title}
                        </div>
                        <div className="text-[10px] font-bold text-[#a9a2b8] truncate">
                          {sc.npc.name} · {sc.required_place_label}
                        </div>
                      </div>
                    </div>
                    {sc.completed && (
                      <span className="comic-tag bg-[#36c98e] px-2 py-0.5 text-[9px] font-display text-[#07120d] shrink-0">
                        <span>ЗАКРЫТО</span>
                      </span>
                    )}
                  </div>
                  <p className="text-[11px] font-medium text-[#d6d0c4] leading-snug">
                    {sc.narration}
                  </p>
                  <div className="comic-inset rounded-lg px-2.5 py-2 text-[11px] italic text-[#f5ebd4]">
                    «{sc.dialogue}»
                  </div>
                  {!sc.completed &&
                    (sc.can_complete && onCompleteSideCase ? (
                      sc.choices.map((ch) => (
                        <button
                          key={ch.id}
                          type="button"
                          disabled={Boolean(busyChoice)}
                          onClick={async () => {
                            setBusyChoice(`${sc.key}:${ch.id}`);
                            haptic("medium");
                            try {
                              const reply = await onCompleteSideCase(sc.key, ch.id);
                              if (reply) {
                                setLastReply({ text: reply, npcName: sc.npc.name });
                                playSfx("event");
                              }
                            } finally {
                              setBusyChoice(null);
                            }
                          }}
                          className="comic-btn-gold w-full rounded-xl px-3 py-2 text-left space-y-0.5"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-display text-[11px]">{ch.label}</span>
                            {ch.race_tag && (
                              <span className="rounded bg-[#07060b] px-1.5 py-0.5 text-[8px] font-display text-[#54e3a7] shrink-0">
                                {ch.race_tag}
                              </span>
                            )}
                          </div>
                          <div className="text-[10px] font-extrabold opacity-85">{ch.hint}</div>
                        </button>
                      ))
                    ) : (
                      <button
                        type="button"
                        onClick={() => {
                          onClose();
                          onOpenTransit();
                        }}
                        className="comic-btn bg-[#241f35] hover:bg-[#312b47] text-[#f5ebd4] w-full rounded-xl py-2 text-[11px] font-bold flex items-center justify-center gap-1.5"
                      >
                        <Compass className="w-3.5 h-3.5 text-[#54e3a7]" />
                        <span>Нужно: {sc.required_place_label}</span>
                      </button>
                    ))}
                </div>
              ))}
            </div>
          )}

          {tab === "arc2" && (
            <div className="space-y-3">
              {!arc2 ? (
                <div className="comic-inset rounded-xl p-6 text-center text-xs text-[#a9a2b8]">
                  Загружаем «Тайну Старого Порта»…
                </div>
              ) : arc2.is_finished ? (
                <div className="comic-paper rounded-2xl p-4 text-center space-y-2">
                  <span className="comic-tag inline-block bg-[#36c98e] px-3 py-1 text-[10px] font-display text-[#07120d]">
                    <span>АРКА №2 ПРОЙДЕНА</span>
                  </span>
                  <h3 className="font-display text-lg text-[#07060b] uppercase">Капитан Причала</h3>
                  <p className="text-xs font-bold text-[#3b344b]">
                    Старый Порт открыт для всего Живополиса! Титул разблокирован в разделе «Живополис+ → Архив».
                  </p>
                </div>
              ) : !arc2.unlocked ? (
                <div className="comic-inset rounded-2xl p-4 text-center space-y-2">
                  <Lock className="w-6 h-6 text-[#ffbe3b] mx-auto" />
                  <div className="font-display text-sm text-[#ffbe3b]">Тайна Старого Порта</div>
                  <p className="text-xs text-[#a9a2b8]">
                    {arc2.block_reason ?? "Завершите основную кампанию, чтобы открыть продолжение!"}
                  </p>
                </div>
              ) : arc2.current_chapter && (
                <div className="space-y-3">
                  {lastReply && (
                    <div className="bubble-pop comic-paper rounded-xl p-3 border-l-[6px] border-l-[#36c98e] text-xs font-bold text-[#141020]">
                      {lastReply.text}
                    </div>
                  )}
                  <div className="relative h-40 rounded-2xl overflow-hidden border-[2.5px] border-[#07060b]">
                    <img
                      src={getSceneArt(arc2.current_chapter.scene_place)}
                      alt={arc2.current_chapter.scene_place}
                      className="h-full w-full object-cover"
                    />
                    <div className="absolute inset-0 bg-gradient-to-t from-[#0e0c15] via-[#0e0c15]/35 to-transparent" />
                    <div className="absolute bottom-2.5 left-3 right-3 flex items-end gap-2.5">
                      <NpcPortrait npc={arc2.current_chapter.npc} sizeClass="h-14 w-14" />
                      <div className="min-w-0">
                        <div className="font-display text-sm text-[#f5ebd4] leading-tight">
                          {arc2.current_chapter.title}
                        </div>
                        <div className="text-[11px] font-bold text-[#ffbe3b]">
                          {arc2.current_chapter.npc.name} · Глава {arc2.completed_count + 1}/{arc2.total_chapters}
                        </div>
                      </div>
                    </div>
                  </div>
                  <div className="comic-paper rounded-xl p-3 text-xs font-bold text-[#1a1526]">
                    {arc2.current_chapter.narration}
                  </div>
                  <div className="comic-inset rounded-xl p-3 italic text-xs text-[#f5ebd4]">
                    «{arc2.current_chapter.dialogue}»
                  </div>
                  {!arc2.can_advance ? (
                    <button
                      type="button"
                      onClick={() => {
                        onClose();
                        onOpenTransit();
                      }}
                      className="comic-btn-mint w-full rounded-xl py-2.5 text-xs font-display uppercase"
                    >
                      {arc2.block_reason ?? `Ехать: ${arc2.current_chapter.required_place_label}`}
                    </button>
                  ) : (
                    arc2.current_chapter.choices.map((ch) => (
                      <button
                        key={ch.id}
                        type="button"
                        disabled={Boolean(busyChoice)}
                        onClick={async () => {
                          setBusyChoice(`a2:${ch.id}`);
                          try {
                            const res = await api.advanceArc2(arc2.current_chapter!.step_key, ch.id);
                            setArc2(res.arc2);
                            setLastReply({ text: res.npc_reply, npcName: arc2.current_chapter!.npc.name });
                            playSfx("win");
                          } finally {
                            setBusyChoice(null);
                          }
                        }}
                        className="comic-btn-gold w-full rounded-xl p-3 text-left space-y-0.5"
                      >
                        <div className="font-display text-xs">{ch.label}</div>
                        <div className="text-[10px] font-bold opacity-85">{ch.hint}</div>
                      </button>
                    ))
                  )}
                </div>
              )}
            </div>
          )}

          {tab === "arc3" && (
            <div className="space-y-3">
              {!arc3 ? (
                <div className="text-center text-xs text-[#a9a2b8] py-8">Загружаем эфир 71.0 FM…</div>
              ) : !arc3.unlocked ? (
                <div className="soft-card rounded-2xl p-5 text-center space-y-1.5">
                  <Lock className="w-6 h-6 text-[#ffbe3b] mx-auto" />
                  <div className="text-xs font-semibold text-[#f5ebd4]">Последний Рейс 71.0 FM</div>
                  <div className="text-[11px] text-[#a9a2b8]">{arc3.block_reason}</div>
                </div>
              ) : arc3.is_finished ? (
                <div className="rounded-2xl bg-[#36c98e]/12 border border-[#36c98e]/35 p-4 text-center space-y-1">
                  <div className="text-sm font-semibold text-[#54e3a7]">📻 Арка 3 пройдена!</div>
                  <div className="text-[11px] text-[#f5ebd4]">
                    Титул «Хранитель Эфира» открыт в «Живополис+ → Архив».
                  </div>
                </div>
              ) : arc3.current_chapter && (
                <div className="space-y-3">
                  {lastReply && (
                    <div className="rounded-xl bg-[#36c98e]/12 border border-[#36c98e]/35 p-3 text-xs text-[#f5ebd4]">
                      <b className="text-[#54e3a7]">{lastReply.npcName}:</b> {lastReply.text}
                    </div>
                  )}
                  <div className="relative h-36 rounded-2xl overflow-hidden border border-white/10">
                    <img
                      src={getSceneArt(arc3.current_chapter.scene_place)}
                      alt={arc3.current_chapter.scene_place}
                      className="h-full w-full object-cover"
                    />
                    <div className="absolute inset-0 bg-gradient-to-t from-[#0e0c15] via-[#0e0c15]/35 to-transparent" />
                    <div className="absolute bottom-2.5 left-3 right-3 flex items-end gap-2.5">
                      <NpcPortrait npc={arc3.current_chapter.npc} sizeClass="h-14 w-14" />
                      <div className="min-w-0">
                        <div className="text-sm font-semibold text-[#f5ebd4] leading-tight">
                          {arc3.current_chapter.title}
                        </div>
                        <div className="text-[11px] text-[#ffcf56]">
                          {arc3.current_chapter.npc.name} · Глава {arc3.completed_count + 1}/{arc3.total_chapters}
                        </div>
                      </div>
                    </div>
                  </div>
                  <div className="soft-card rounded-xl p-3 text-xs text-[#e8dfc8]">
                    {arc3.current_chapter.narration}
                  </div>
                  <div className="rounded-xl bg-white/[0.04] border border-white/[0.08] p-3 italic text-xs text-[#f5ebd4]">
                    «{arc3.current_chapter.dialogue}»
                  </div>
                  {!arc3.can_advance ? (
                    <button
                      type="button"
                      onClick={() => {
                        onClose();
                        onOpenTransit();
                      }}
                      className="w-full rounded-xl bg-[#36c98e] text-[#07120d] py-2.5 text-xs font-bold"
                    >
                      {arc3.block_reason ?? `Ехать: ${arc3.current_chapter.required_place_label}`}
                    </button>
                  ) : (
                    arc3.current_chapter.choices.map((ch) => (
                      <button
                        key={ch.id}
                        type="button"
                        disabled={Boolean(busyChoice)}
                        onClick={async () => {
                          setBusyChoice(`a3:${ch.id}`);
                          try {
                            const res = await api.advanceArc3(arc3.current_chapter!.step_key, ch.id);
                            setArc3(res.arc3);
                            setLastReply({ text: res.npc_reply, npcName: arc3.current_chapter!.npc.name });
                            playSfx("win");
                          } finally {
                            setBusyChoice(null);
                          }
                        }}
                        className="w-full rounded-xl bg-[#ffbe3b] text-[#0c0a12] p-3 text-left space-y-0.5"
                      >
                        <div className="text-xs font-bold">{ch.label}</div>
                        <div className="text-[10px] opacity-80">{ch.hint}</div>
                      </button>
                    ))
                  )}
                </div>
              )}
            </div>
          )}

          {tab === "archive" && (
            <div className="space-y-2.5">
              {story.completed_log.length === 0 ? (
                <div className="comic-inset rounded-xl p-6 text-center text-xs font-semibold text-[#a9a2b8]">
                  Пока ни одной закрытой главы — начните расследование на вкладке «Активная глава».
                </div>
              ) : (
                story.completed_log.map((entry) => (
                  <div
                    key={entry.step_key}
                    className="comic-inset rounded-xl p-3 space-y-1.5 border-[2px] border-[#07060b]"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-display text-xs text-[#ffbe3b] truncate">
                        {entry.title}
                      </span>
                      <span className="text-[9px] font-bold text-[#54e3a7] uppercase shrink-0">
                        ✓ {entry.act_label}
                      </span>
                    </div>
                    <div className="text-[11px] font-bold text-[#f5ebd4]">
                      Выбор: <span className="text-[#d6d0c4]">{entry.choice_label}</span>
                    </div>
                    <div className="text-[11px] italic text-[#a9a2b8]">
                      {entry.npc_name}: {entry.reply}
                    </div>
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
