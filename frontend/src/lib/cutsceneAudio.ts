import { isSfxEnabled } from "./sounds";

let softCtx: AudioContext | null = null;

function getSoftCtx(): AudioContext | null {
  try {
    if (!softCtx) {
      const Ctor =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
      if (!Ctor) return null;
      softCtx = new Ctor();
    }
    if (softCtx.state === "suspended") {
      void softCtx.resume().catch(() => {});
    }
    return softCtx;
  } catch {
    return null;
  }
}

/** Play a very soft, warm ambient sine chord when opening scenes gently crossfade. */
export function playCutsceneChime(race: string, sceneIndex: 0 | 1 | 2, muted: boolean): void {
  if (muted || !isSfxEnabled()) return;
  const ctx = getSoftCtx();
  if (!ctx) return;

  try {
    const now = ctx.currentTime;
    const warmRoots: Record<string, [number, number, number]> = {
      "🐱": [220, 261.63, 329.63], // Am7 warm dusk
      "🐶": [196, 246.94, 293.66], // Gmaj warm lamp
      "🦝": [233.08, 293.66, 349.23], // Bb warm cozy
      "🐸": [174.61, 220, 261.63], // Fmaj calm rain
      "🦉": [246.94, 293.66, 369.99], // Bm soft night
    };
    const [n1, n2, n3] = warmRoots[race] ?? warmRoots["🐱"];
    const freqs =
      sceneIndex === 0 ? [n1, n3] : sceneIndex === 1 ? [n1, n2, n3] : [n2, n3, n1 * 2];

    freqs.forEach((f, i) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(f, now + i * 0.09);
      gain.gain.setValueAtTime(0.0001, now + i * 0.09);
      gain.gain.linearRampToValueAtTime(0.022, now + i * 0.09 + 0.14);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + i * 0.09 + 1.4);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now + i * 0.09);
      osc.stop(now + i * 0.09 + 1.45);
    });
  } catch {
    // ignore WebAudio limits
  }
}
