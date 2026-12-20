import { isSfxEnabled } from "./sounds";

let cutsceneCtx: AudioContext | null = null;

function getCutsceneCtx(): AudioContext | null {
  try {
    if (!cutsceneCtx) {
      const Ctor =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
      if (!Ctor) return null;
      cutsceneCtx = new Ctor();
    }
    if (cutsceneCtx.state === "suspended") {
      void cutsceneCtx.resume().catch(() => {});
    }
    return cutsceneCtx;
  } catch {
    return null;
  }
}

/** Synthesize crisp race-flavored cinematic stingers per cutscene beat without external audio files. */
export function playCutsceneBeat(race: string, beat: 0 | 1 | 2 | 3 | 4, muted: boolean): void {
  if (muted || !isSfxEnabled()) return;
  const ctx = getCutsceneCtx();
  if (!ctx) return;

  try {
    const now = ctx.currentTime;
    const tone = (
      freq: number,
      startOffset: number,
      dur: number,
      type: OscillatorType,
      vol: number,
      endFreq?: number
    ) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = type;
      osc.frequency.setValueAtTime(freq, now + startOffset);
      if (endFreq !== undefined) {
        osc.frequency.exponentialRampToValueAtTime(Math.max(20, endFreq), now + startOffset + dur);
      }
      gain.gain.setValueAtTime(0.001, now + startOffset);
      gain.gain.exponentialRampToValueAtTime(vol, now + startOffset + 0.018);
      gain.gain.exponentialRampToValueAtTime(0.001, now + startOffset + dur);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now + startOffset);
      osc.stop(now + startOffset + dur + 0.02);
    };

    const noiseBurst = (startOffset: number, dur: number, freq: number, vol: number) => {
      const sampleCount = Math.max(1, Math.floor(ctx.sampleRate * dur));
      const buf = ctx.createBuffer(1, sampleCount, ctx.sampleRate);
      const data = buf.getChannelData(0);
      for (let i = 0; i < sampleCount; i++) {
        data[i] = Math.random() * 2 - 1;
      }
      const src = ctx.createBufferSource();
      src.buffer = buf;
      const filter = ctx.createBiquadFilter();
      filter.type = "bandpass";
      filter.frequency.value = freq;
      filter.Q.value = 0.8;
      const gain = ctx.createGain();
      gain.gain.setValueAtTime(vol, now + startOffset);
      gain.gain.exponentialRampToValueAtTime(0.001, now + startOffset + dur);
      src.connect(filter);
      filter.connect(gain);
      gain.connect(ctx.destination);
      src.start(now + startOffset);
      src.stop(now + startOffset + dur + 0.01);
    };

    // Race-distinct root pitch palettes (noir jazz / bass / chimes)
    const palette: Record<string, [number, number, number]> = {
      "🐱": [220, 261.63, 329.63], // Am jazz vibe
      "🐶": [146.83, 220, 293.66], // D minor detective
      "🦝": [196, 246.94, 293.66], // G sly groove
      "🐸": [110, 164.81, 207.65], // Dark stormy rumble
      "🦉": [246.94, 329.63, 440], // Crisp clocktower night
    };
    const [r1, r2, r3] = palette[race] ?? palette["🐱"];

    if (beat === 0) {
      // Cold open slam + subtle bass pulse
      noiseBurst(0, 0.14, 900, 0.035);
      tone(r1, 0, 0.35, race === "🐸" ? "sawtooth" : "triangle", 0.055, r1 * 0.85);
      tone(r2, 0.18, 0.25, "sine", 0.04);
    } else if (beat === 1) {
      // Tram arrival horn / screech + double chime
      noiseBurst(0.05, 0.22, 1600, 0.025);
      tone(r2 * 1.5, 0.08, 0.16, "triangle", 0.045);
      tone(r2 * 1.25, 0.26, 0.24, "triangle", 0.045);
    } else if (beat === 2) {
      // Signature race action sting!
      if (race === "🐸") {
        // Thunderclap
        noiseBurst(0, 0.45, 280, 0.08);
        tone(95, 0, 0.42, "sawtooth", 0.06, 38);
      } else if (race === "🦝") {
        // Coin cascade
        tone(988, 0.04, 0.11, "triangle", 0.05);
        tone(1319, 0.14, 0.12, "triangle", 0.05);
        tone(1568, 0.25, 0.2, "triangle", 0.055);
      } else if (race === "🦉") {
        // Clockwork chime ticks
        tone(1046, 0, 0.06, "square", 0.025);
        tone(880, 0.15, 0.06, "square", 0.025);
        tone(r3 * 2, 0.3, 0.32, "sine", 0.045);
      } else if (race === "🐶") {
        // Heartbeat thump + scent shimmer
        tone(80, 0, 0.16, "sine", 0.075, 45);
        tone(80, 0.22, 0.16, "sine", 0.065, 42);
        tone(r3 * 2, 0.35, 0.35, "triangle", 0.035);
      } else {
        // Cat rooftop whoosh + sleek chord
        noiseBurst(0, 0.22, 1200, 0.04);
        tone(r2 * 2, 0.06, 0.25, "triangle", 0.05);
        tone(r3 * 2, 0.18, 0.3, "sine", 0.045);
      }
    } else if (beat === 3) {
      // Hero card slam
      noiseBurst(0, 0.1, 600, 0.04);
      tone(r1 * 2, 0, 0.18, "sawtooth", 0.04);
      tone(r3 * 2, 0.12, 0.28, "triangle", 0.05);
    } else {
      // Final title fanfare chord
      tone(r1 * 2, 0, 0.55, "triangle", 0.05);
      tone(r2 * 2, 0.08, 0.55, "triangle", 0.05);
      tone(r3 * 2, 0.16, 0.72, "triangle", 0.06);
    }
  } catch {
    // ignore WebAudio restrictions in headless/locked browsers
  }
}
