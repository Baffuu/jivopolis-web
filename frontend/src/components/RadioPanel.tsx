import { useEffect, useRef, useState } from "react";
import { Loader2, Mic2, Radio, SlidersHorizontal, Volume2, VolumeX } from "lucide-react";
import { api } from "../lib/api";
import { RadioBroadcast } from "../types/game";
import { haptic } from "../lib/telegram";

function playFmTuneBurst() {
  try {
    const AudioCtx =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();

    // Soft FM static sweep (0.28s) + cozy station jingle chime
    const bufSize = Math.floor(ctx.sampleRate * 0.28);
    const noiseBuf = ctx.createBuffer(1, bufSize, ctx.sampleRate);
    const out = noiseBuf.getChannelData(0);
    for (let i = 0; i < bufSize; i++) {
      out[i] = (Math.random() * 2 - 1) * 0.08 * (1 - i / bufSize);
    }
    const noise = ctx.createBufferSource();
    noise.buffer = noiseBuf;
    const bp = ctx.createBiquadFilter();
    bp.type = "bandpass";
    bp.frequency.value = 1350;
    noise.connect(bp);
    bp.connect(ctx.destination);
    noise.start();

    [523.25, 659.25, 783.99].forEach((freq, idx) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "triangle";
      osc.frequency.value = freq;
      const start = ctx.currentTime + 0.14 + idx * 0.09;
      gain.gain.setValueAtTime(0.001, start);
      gain.gain.exponentialRampToValueAtTime(0.08, start + 0.025);
      gain.gain.exponentialRampToValueAtTime(0.001, start + 0.2);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(start);
      osc.stop(start + 0.22);
    });
  } catch {
    // WebAudio blocked silently
  }
}

export function RadioPanel() {
  const [data, setData] = useState<RadioBroadcast | null>(null);
  const [voice, setVoice] = useState<"dmitry" | "svetlana">("dmitry");
  const [fmFilter, setFmFilter] = useState(true);
  const [loadingAudio, setLoadingAudio] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [audioNote, setAudioNote] = useState<string | null>(null);

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const blobUrlRef = useRef<string | null>(null);
  const fmCtxRef = useRef<AudioContext | null>(null);

  const stopPlayback = () => {
    window.speechSynthesis?.cancel();
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
      audioRef.current = null;
    }
    if (fmCtxRef.current) {
      void fmCtxRef.current.close().catch(() => {});
      fmCtxRef.current = null;
    }
    if (blobUrlRef.current) {
      URL.revokeObjectURL(blobUrlRef.current);
      blobUrlRef.current = null;
    }
    setSpeaking(false);
  };

  useEffect(() => {
    void api.getRadio().then(setData).catch(() => {});
    return () => {
      stopPlayback();
    };
  }, []);

  const toggleVoice = async () => {
    if (!data) return;
    haptic("light");
    if (speaking || loadingAudio) {
      stopPlayback();
      return;
    }

    setLoadingAudio(true);
    setAudioNote(null);
    playFmTuneBurst();

    try {
      const url = await api.fetchRadioAudioBlobUrl(voice);
      blobUrlRef.current = url;
      const audio = new Audio(url);
      audioRef.current = audio;

      // Apply subtle warm FM-radio bandpass equalization if enabled
      if (fmFilter) {
        try {
          const AudioCtx =
            window.AudioContext ||
            (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
          if (AudioCtx) {
            const ctx = new AudioCtx();
            fmCtxRef.current = ctx;
            const src = ctx.createMediaElementSource(audio);
            const hp = ctx.createBiquadFilter();
            hp.type = "highpass";
            hp.frequency.value = 260;
            const lp = ctx.createBiquadFilter();
            lp.type = "lowpass";
            lp.frequency.value = 3800;
            src.connect(hp);
            hp.connect(lp);
            lp.connect(ctx.destination);
          }
        } catch {
          // Fall back to direct audio playback if WebAudio filter attaches fail
        }
      }

      audio.onended = () => {
        stopPlayback();
      };
      audio.onerror = () => {
        stopPlayback();
      };

      setSpeaking(true);
      try {
        await audio.play();
      } catch {
        // Headless/strict autoplay fallback — keep stream ready or switch gracefully
        setAudioNote("Аудиопоток загружен (нажмите разрешить звук в браузере).");
      }
    } catch {
      // Fallback to browser Web Speech API if backend neural TTS is offline
      const voices = "speechSynthesis" in window ? window.speechSynthesis.getVoices() : [];
      if ("speechSynthesis" in window && voices.length > 0) {
        window.speechSynthesis.cancel();
        const utt = new SpeechSynthesisUtterance(data.tts_script || data.script);
        utt.lang = "ru-RU";
        utt.rate = 1.02;
        utt.onend = () => setSpeaking(false);
        utt.onerror = () => setSpeaking(false);
        setSpeaking(true);
        window.speechSynthesis.speak(utt);
      } else {
        setSpeaking(false);
        setAudioNote("Нейро-озвучка временно недоступна — читайте сводку ниже.");
      }
    } finally {
      setLoadingAudio(false);
    }
  };

  if (!data) {
    return (
      <div className="py-10 text-center text-xs text-[#9aa0b4]">
        Настраиваем волну 71.0 FM…
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="rounded-2xl comic-inset p-4 space-y-3.5 border border-[#efb15c]/25">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="h-10 w-10 rounded-xl bg-[#efb15c]/15 border border-[#efb15c]/35 flex items-center justify-center text-[#efb15c]">
              <Radio className={`w-5 h-5 ${speaking ? "animate-pulse" : ""}`} />
            </div>
            <div>
              <div className="text-sm font-extrabold text-[#f4efe6] flex items-center gap-2">
                <span>{data.frequency} · {data.station_name}</span>
                {speaking && (
                  <span className="inline-flex items-end gap-0.5 h-3">
                    <span className="w-0.5 h-2 bg-[#7ecba1] animate-bounce" />
                    <span className="w-0.5 h-3 bg-[#efb15c] animate-pulse" />
                    <span className="w-0.5 h-1.5 bg-[#7ecba1] animate-bounce" />
                  </span>
                )}
              </div>
              <div className="text-[11px] text-[#7ecba1]">
                {data.has_radio
                  ? "Живой нейроэфир · сигнал отличный"
                  : "Демо-волна (приёмник за $250 продаётся на ул. Шелби)"}
              </div>
            </div>
          </div>

          <button
            disabled={loadingAudio}
            onClick={() => void toggleVoice()}
            className={`tactile-btn rounded-xl px-3.5 py-2 text-xs font-extrabold flex items-center gap-1.5 shrink-0 ${
              speaking
                ? "bg-rose-400 text-[#0e1017]"
                : "bg-[#efb15c] text-[#0e1017]"
            }`}
          >
            {loadingAudio ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : speaking ? (
              <VolumeX className="w-4 h-4" />
            ) : (
              <Volume2 className="w-4 h-4" />
            )}
            <span>{loadingAudio ? "Эфир…" : speaking ? "Стоп" : "Слушать"}</span>
          </button>
        </div>

        {/* Announcer Voice & FM Effect Controls */}
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-black/30 px-3 py-2 border border-[#07060b]">
          <div className="flex items-center gap-1.5 text-[11px]">
            <Mic2 className="w-3.5 h-3.5 text-[#efb15c]" />
            <span className="text-[#9aa0b4] mr-1">Диктор:</span>
            {(
              [
                { key: "dmitry", label: "Дмитрий" },
                { key: "svetlana", label: "Светлана" },
              ] as const
            ).map((v) => (
              <button
                key={v.key}
                onClick={() => {
                  stopPlayback();
                  setVoice(v.key);
                }}
                className={`rounded-lg px-2 py-1 font-bold transition ${
                  voice === v.key
                    ? "bg-[#efb15c] text-[#0e1017]"
                    : "bg-[#1c182a] text-[#d6d0c4]"
                }`}
              >
                {v.label}
              </button>
            ))}
          </div>

          <button
            onClick={() => setFmFilter((f) => !f)}
            className={`rounded-lg px-2 py-1 text-[10px] font-bold flex items-center gap-1 border ${
              fmFilter
                ? "bg-[#7ecba1]/15 border-[#7ecba1]/35 text-[#7ecba1]"
                : "bg-[#1c182a] border-[#07060b] text-[#9aa0b4]"
            }`}
            title="Тёплый тембр лампового радиоприёмника"
          >
            <SlidersHorizontal className="w-3 h-3" />
            <span>FM-звук</span>
          </button>
        </div>

        {audioNote && (
          <div className="rounded-xl bg-amber-500/10 border border-amber-400/25 px-3 py-2 text-[11px] text-amber-200">
            {audioNote}
          </div>
        )}

        <div className="space-y-2 pt-0.5">
          {data.lines.map((line, i) => (
            <div
              key={i}
              className="rounded-xl bg-black/35 border border-[#07060b] px-3 py-2 text-xs text-[#d6d0c4] leading-relaxed"
            >
              {line}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
