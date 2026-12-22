import { getRacePortrait, getTitleLabel } from "./art";
import { getMaskAssetPath } from "./masks";
import { Player } from "../types/game";

function loadImage(src: string): Promise<HTMLImageElement | null> {
  return new Promise((resolve) => {
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => resolve(img);
    img.onerror = () => resolve(null);
    img.src = src;
  });
}

export async function generatePlayerPosterBlob(player: Player): Promise<Blob | null> {
  const canvas = document.createElement("canvas");
  canvas.width = 1080;
  canvas.height = 600;
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;

  // Deep twilight gradient backdrop
  const bg = ctx.createLinearGradient(0, 0, 1080, 600);
  bg.addColorStop(0, "#120e1e");
  bg.addColorStop(0.55, "#191529");
  bg.addColorStop(1, "#0d1b1e");
  ctx.fillStyle = bg;
  ctx.fillRect(0, 0, 1080, 600);

  // Subtle ambient lantern glows
  const g1 = ctx.createRadialGradient(180, 120, 20, 180, 120, 320);
  g1.addColorStop(0, "rgba(255,190,59,0.22)");
  g1.addColorStop(1, "rgba(255,190,59,0)");
  ctx.fillStyle = g1;
  ctx.fillRect(0, 0, 1080, 600);

  const g2 = ctx.createRadialGradient(930, 500, 20, 930, 500, 340);
  g2.addColorStop(0, "rgba(54,201,142,0.18)");
  g2.addColorStop(1, "rgba(54,201,142,0)");
  ctx.fillStyle = g2;
  ctx.fillRect(0, 0, 1080, 600);

  // Card frame
  ctx.strokeStyle = player.pass_1945_active ? "#ffcf56" : "rgba(245,235,212,0.22)";
  ctx.lineWidth = player.pass_1945_active ? 6 : 3;
  ctx.beginPath();
  ctx.roundRect(36, 36, 1008, 528, 36);
  ctx.stroke();

  // Avatar portrait + optional mask overlay
  const avatarX = 96;
  const avatarY = 128;
  const avatarSize = 276;
  ctx.save();
  ctx.beginPath();
  ctx.roundRect(avatarX, avatarY, avatarSize, avatarSize, 32);
  ctx.clip();
  const raceImg = await loadImage(getRacePortrait(player.race));
  if (raceImg) {
    ctx.drawImage(raceImg, avatarX, avatarY, avatarSize, avatarSize);
  } else {
    ctx.fillStyle = "#241f35";
    ctx.fillRect(avatarX, avatarY, avatarSize, avatarSize);
  }
  const maskSrc = getMaskAssetPath(player.mask_item_key);
  if (maskSrc) {
    const maskImg = await loadImage(maskSrc);
    if (maskImg) {
      ctx.drawImage(maskImg, avatarX, avatarY, avatarSize, avatarSize);
    }
  }
  ctx.restore();

  ctx.strokeStyle = player.pass_1945_active ? "#ffcf56" : "#f5ebd4";
  ctx.lineWidth = 4;
  ctx.beginPath();
  ctx.roundRect(avatarX, avatarY, avatarSize, avatarSize, 32);
  ctx.stroke();

  // Text column
  const tx = 420;
  ctx.fillStyle = "#ffcf56";
  ctx.font = "700 22px 'Rubik', sans-serif";
  ctx.fillText(
    player.pass_1945_active ? "ЖИВОПОЛИС · ✦ ЗОЛОТОЙ БИЛЕТ 19:45" : "ЖИВОПОЛИС · КАРТА ЖИТЕЛЯ",
    tx,
    118
  );

  ctx.fillStyle = "#f5ebd4";
  ctx.font = "700 58px 'Russo One', 'Rubik', sans-serif";
  ctx.fillText(player.nickname.slice(0, 18), tx, 194);

  const title = getTitleLabel(player.title_key) ?? player.story_title ?? "Житель Вокзальной";
  ctx.fillStyle = "#54e3a7";
  ctx.font = "600 26px 'Rubik', sans-serif";
  ctx.fillText(title, tx, 238);

  if (player.mood_status) {
    ctx.fillStyle = "rgba(245,235,212,0.72)";
    ctx.font = "italic 22px 'Rubik', sans-serif";
    ctx.fillText(`«${player.mood_status.slice(0, 38)}»`, tx, 278);
  }

  // Stats pills
  const stats = [
    ["УРОВЕНЬ", `${player.level}`],
    ["БАЛАНС", `$${player.balance.toLocaleString("ru-RU")}`],
    ["БАШНЯ", `${player.tower_best_floor ?? 0} эт.`],
    ["ДУЭЛИ", `${player.duel_wins ?? 0}В / ${player.duel_losses ?? 0}П`],
  ];
  stats.forEach(([label, val], idx) => {
    const col = idx % 2;
    const row = Math.floor(idx / 2);
    const sx = tx + col * 290;
    const sy = 326 + row * 94;
    ctx.fillStyle = "rgba(255,255,255,0.06)";
    ctx.beginPath();
    ctx.roundRect(sx, sy, 266, 76, 18);
    ctx.fill();
    ctx.fillStyle = "rgba(169,162,184,0.9)";
    ctx.font = "600 16px 'Rubik', sans-serif";
    ctx.fillText(label, sx + 22, sy + 28);
    ctx.fillStyle = idx === 1 ? "#ffcf56" : "#f5ebd4";
    ctx.font = "700 28px 'JetBrains Mono', monospace";
    ctx.fillText(val, sx + 22, sy + 60);
  });

  // Footer
  ctx.fillStyle = "rgba(169,162,184,0.75)";
  ctx.font = "500 20px 'Rubik', sans-serif";
  ctx.fillText(`Район: ${player.current_place}`, 96, 470);
  ctx.fillStyle = "rgba(255,207,86,0.7)";
  ctx.font = "700 19px 'JetBrains Mono', monospace";
  ctx.fillText("71.0 FM · ГОЛОС КОТАЯ", 96, 506);

  return new Promise((resolve) => canvas.toBlob((blob) => resolve(blob), "image/png"));
}
