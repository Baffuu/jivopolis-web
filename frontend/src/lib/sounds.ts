export type SfxKind = "tap" | "coin" | "travel" | "win" | "hit" | "error" | "shield" | "combo" | "event";

const STORAGE_KEY = "jivopolis_sfx";

export function isSfxEnabled(): boolean {
  try {
    return localStorage.getItem(STORAGE_KEY) !== "off";
  } catch {
    return true;
  }
}

export function setSfxEnabled(enabled: boolean): void {
  try {
    localStorage.setItem(STORAGE_KEY, enabled ? "on" : "off");
  } catch {
    // ignore storage blocks
  }
}

let sharedCtx: AudioContext | null = null;

function getCtx(): AudioContext | null {
  try {
    if (!sharedCtx) {
      const Ctor =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
      if (!Ctor) return null;
      sharedCtx = new Ctor();
    }
    if (sharedCtx.state === "suspended") {
      void sharedCtx.resume().catch(() => {});
    }
    return sharedCtx;
  } catch {
    return null;
  }
}

export function playSfx(kind: SfxKind): void {
  if (!isSfxEnabled()) return;
  const ctx = getCtx();
  if (!ctx) return;

  try {
    const now = ctx.currentTime;
    const tone = (freq: number, start: number, dur: number, type: OscillatorType, vol = 0.05) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = type;
      osc.frequency.setValueAtTime(freq, start);
      gain.gain.setValueAtTime(0.001, start);
      gain.gain.exponentialRampToValueAtTime(vol, start + 0.012);
      gain.gain.exponentialRampToValueAtTime(0.001, start + dur);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(start);
      osc.stop(start + dur + 0.01);
    };

    switch (kind) {
      case "tap":
        tone(520, now, 0.045, "sine", 0.028);
        break;
      case "coin":
        tone(987.77, now, 0.08, "triangle", 0.05);
        tone(1318.51, now + 0.055, 0.14, "triangle", 0.055);
        break;
      case "travel":
        tone(392, now, 0.09, "sine", 0.04);
        tone(523.25, now + 0.07, 0.14, "sine", 0.045);
        break;
      case "win":
        tone(523.25, now, 0.09, "triangle", 0.05);
        tone(659.25, now + 0.08, 0.09, "triangle", 0.05);
        tone(783.99, now + 0.16, 0.18, "triangle", 0.06);
        break;
      case "hit":
        tone(180, now, 0.12, "sawtooth", 0.045);
        break;
      case "error":
        tone(220, now, 0.11, "triangle", 0.04);
        tone(165, now + 0.08, 0.14, "triangle", 0.04);
        break;
      case "shield":
        tone(330, now, 0.07, "square", 0.03);
        tone(440, now + 0.06, 0.1, "triangle", 0.035);
        break;
      case "combo":
        tone(440, now, 0.06, "sawtooth", 0.035);
        tone(659.25, now + 0.055, 0.08, "sawtooth", 0.035);
        tone(880, now + 0.11, 0.14, "triangle", 0.045);
        break;
      case "event":
        tone(587.33, now, 0.09, "triangle", 0.045);
        tone(783.99, now + 0.08, 0.09, "triangle", 0.045);
        tone(1046.5, now + 0.16, 0.22, "triangle", 0.055);
        break;
    }
  } catch {
    // ignore WebAudio limits in headless environments
  }
}
