import { useEffect, useState, type CSSProperties } from "react";
import { getRacePortrait } from "../lib/art";
import {
  getMaskAssetPath,
  getPortraitFilterClass,
  MASK_PLACEMENTS,
  RACE_ANCHORS,
  resolveMaskKey,
} from "../lib/masks";

interface Props {
  race: string;
  maskItemKey?: string | null;
  displayEmoji?: string | null;
  photoFileId?: string | null;
  telegramId?: number;
  alt?: string;
  sizeClass?: string;
  roundedClass?: string;
  borderClass?: string;
  showEffectRing?: boolean;
}

const NECK_TOP_FADE =
  "linear-gradient(to bottom, transparent 0%, transparent 15%, rgba(0,0,0,0.92) 31%, black 42%)";
const PENDANT_TOP_FADE =
  "linear-gradient(to bottom, transparent 0%, black 16%)";
const WINGS_CENTER_FADE =
  "radial-gradient(ellipse 30% 42% at 50% 50%, rgba(0,0,0,0.06) 0%, rgba(0,0,0,0.22) 56%, rgba(0,0,0,0.88) 88%)";

function PropSprite({
  src,
  cx,
  cy,
  widthPct,
  tiltDeg = 0,
  maskGradient,
  opacity = 1,
  filter = "brightness(0.96) contrast(1.03) drop-shadow(0 3px 5px rgba(6, 8, 14, 0.8))",
}: {
  src: string;
  cx: number;
  cy: number;
  widthPct: number;
  tiltDeg?: number;
  maskGradient?: string;
  opacity?: number;
  filter?: string;
}) {
  const style: CSSProperties = {
    left: `${cx}%`,
    top: `${cy}%`,
    width: `${widthPct}%`,
    height: `${widthPct}%`,
    opacity,
    transform: `translate(-50%, -50%) rotate(${tiltDeg}deg)`,
    filter,
  };
  if (maskGradient) {
    style.maskImage = maskGradient;
    style.WebkitMaskImage = maskGradient;
  }

  return (
    <img
      src={src}
      alt=""
      draggable={false}
      className="pointer-events-none absolute select-none object-contain"
      style={style}
    />
  );
}

export function PlayerAvatar({
  race,
  maskItemKey,
  displayEmoji,
  photoFileId,
  telegramId,
  alt = "Житель",
  sizeClass = "h-10 w-10",
  roundedClass = "rounded-full",
  borderClass = "border border-amber-300/40",
  showEffectRing = false,
}: Props) {
  const [photoFailed, setPhotoFailed] = useState(false);
  useEffect(() => {
    setPhotoFailed(false);
  }, [photoFileId, telegramId]);

  const resolvedCustomPhoto =
    !photoFailed && photoFileId
      ? photoFileId.startsWith("http://") || photoFileId.startsWith("https://")
        ? photoFileId
        : telegramId
        ? `/api/player/photo/${telegramId}`
        : null
      : null;

  const maskKey = resolveMaskKey(maskItemKey, displayEmoji, race);
  const anchors = RACE_ANCHORS[race] ?? RACE_ANCHORS["🐱"];
  const maskSrc = getMaskAssetPath(maskKey);
  const placement = maskKey ? MASK_PLACEMENTS[maskKey] : undefined;
  const portraitFilter = getPortraitFilterClass(maskKey);

  const renderOverlay = () => {
    if (!maskKey || !maskSrc || !placement) return null;

    switch (placement.kind) {
      case "head": {
        const { head } = anchors;
        return (
          <>
            {/* Soft twilight sky-toned veil fading base ears/crown behind full-head masks */}
            <div
              aria-hidden
              className="pointer-events-none absolute -translate-x-1/2 -translate-y-1/2"
              style={{
                left: `${head.veilCx}%`,
                top: `${head.veilCy}%`,
                width: `${head.veilW}%`,
                height: `${head.veilH}%`,
                background: `radial-gradient(ellipse at center, rgba(22, 26, 40, ${head.veilOpacity}) 38%, rgba(22, 26, 40, ${head.veilOpacity * 0.68}) 66%, transparent 94%)`,
              }}
            />
            <PropSprite
              src={maskSrc}
              cx={head.cx}
              cy={head.cy + (placement.dy ?? 0)}
              widthPct={head.widthPct * (placement.scale ?? 1)}
              tiltDeg={head.tiltDeg}
              filter="brightness(0.95) contrast(1.03) saturate(0.97) drop-shadow(0 4px 6px rgba(6, 8, 14, 0.85))"
            />
          </>
        );
      }

      case "neck":
      case "pendant": {
        const { neck } = anchors;
        return (
          <PropSprite
            src={maskSrc}
            cx={neck.cx}
            cy={neck.cy + (placement.dy ?? 0)}
            widthPct={neck.widthPct * (placement.scale ?? 1)}
            tiltDeg={neck.tiltDeg}
            maskGradient={placement.kind === "neck" ? NECK_TOP_FADE : PENDANT_TOP_FADE}
            filter="brightness(0.94) contrast(1.04) drop-shadow(0 3px 5px rgba(6, 8, 14, 0.88))"
          />
        );
      }

      case "lapel": {
        const { lapel } = anchors;
        return (
          <PropSprite
            src={maskSrc}
            cx={lapel.cx}
            cy={lapel.cy + (placement.dy ?? 0)}
            widthPct={lapel.widthPct * (placement.scale ?? 1)}
            tiltDeg={lapel.tiltDeg + (placement.tiltOffset ?? 0)}
          />
        );
      }

      case "wings":
        return (
          <PropSprite
            src={maskSrc}
            cx={50}
            cy={66}
            widthPct={98}
            opacity={0.82}
            maskGradient={WINGS_CENTER_FADE}
            filter="brightness(1.04) drop-shadow(0 0 8px rgba(103, 232, 249, 0.45))"
          />
        );

      case "festive":
        if (maskKey === "fireworks") {
          return (
            <>
              <PropSprite
                src={maskSrc}
                cx={27}
                cy={24}
                widthPct={35}
                opacity={0.94}
                filter="brightness(1.05) drop-shadow(0 0 6px rgba(239, 177, 92, 0.45))"
              />
              <PropSprite
                src={maskSrc}
                cx={77}
                cy={27}
                widthPct={23}
                tiltDeg={24}
                opacity={0.85}
                filter="brightness(1.05) drop-shadow(0 0 5px rgba(126, 203, 161, 0.4))"
              />
            </>
          );
        }
        if (maskKey === "confetti") {
          return (
            <>
              <PropSprite src={maskSrc} cx={22} cy={30} widthPct={34} tiltDeg={-12} opacity={0.92} />
              <PropSprite src={maskSrc} cx={79} cy={34} widthPct={32} tiltDeg={165} opacity={0.88} />
            </>
          );
        }
        // party_popper
        return <PropSprite src={maskSrc} cx={28} cy={77} widthPct={31} tiltDeg={6} />;
    }
  };

  return (
    <div
      className={`relative overflow-hidden shrink-0 bg-[#171a24] ${sizeClass} ${roundedClass} ${borderClass} ${
        showEffectRing && maskKey ? "ring-1 ring-[#efb15c]/30" : ""
      }`}
    >
      <img
        src={resolvedCustomPhoto ?? getRacePortrait(race)}
        alt={alt}
        onError={() => {
          if (resolvedCustomPhoto) setPhotoFailed(true);
        }}
        className={`h-full w-full object-cover transition-all duration-300 ${
          resolvedCustomPhoto ? "" : portraitFilter
        }`}
      />
      {!resolvedCustomPhoto && renderOverlay()}
    </div>
  );
}
