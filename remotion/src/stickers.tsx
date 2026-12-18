import React from "react";
import {AbsoluteFill, Easing, spring, useCurrentFrame} from "remotion";
import {FPS, Palette, Scene} from "./types";
import {MONO, POPPINS} from "./fonts";
import {SAFE, fitFontSize} from "./safe";

/* Sticker/animation packs (18 Dec 2026, @surya_kethepalli scrapbook +
   @elevatedecodes pill badges). Everything procedural/open: torn paper
   is a seeded SVG path + feTurbulence, ransom tiles are per-letter divs
   in bundled OFL fonts, emoji are original procedural SVG faces (no
   Apple/Twemoji assets), doodle arrows/checks are Lucide/Tabler-style
   stroke paths drawn with dashoffset, die-cut icons are original SVG
   paths with a white sticker outline. No GIF/Lottie assets are vendored
   (lottie-burst is a procedural ray/confetti burst), so no per-file
   licence risk. Clutter rule: MAX 2 stickers per scene, corner/side
   placement only — never over headline or captions. All positions
   obey ./safe.ts: header y>=248, lower stickers left of the right
   rail icons (x>950) and above the caption band. Only the
   torn-paper frame edges bleed full-frame (decorative). */

export const MAX_STICKERS_PER_SCENE = 2;
export const STICKER_PACKS = [
  "none", "ransom-tiles", "torn-paper", "emoji-pop", "doodle-arrows",
  "pill-badges", "lottie-burst", "die-cut-icons",
] as const;

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));
const ease = (v: number) => Easing.out(Easing.cubic)(clamp01(v));

/* Deterministic seeded jitter: same pack never repeats identically. */
const rng = (seed: number) => {
  let a = (seed >>> 0) || 1;
  return () => {
    a |= 0; a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
};

/* Sticker entrance physics: spring scale 0.6 -> 1.08 -> 1, rotate settle,
   white die-cut outline via drop-shadow stack. */
const Pop: React.FC<{delay?: number; rotate?: number; style?: React.CSSProperties;
  children: React.ReactNode}> = ({delay = 0, rotate = 0, style, children}) => {
  const frame = useCurrentFrame();
  const s = spring({frame: frame - delay, fps: FPS,
    config: {damping: 11, stiffness: 210, mass: 0.7}});
  return (
    <div style={{position: "absolute", zIndex: 42, opacity: clamp01(s * 1.6),
      transform: `scale(${0.6 + s * 0.48 - Math.max(0, s - 1) * 0.08}) ` +
        `rotate(${rotate * (2 - s)}deg)`,
      filter: "drop-shadow(0 0 0 #fff) drop-shadow(3px 0 0 #fff) " +
        "drop-shadow(-3px 0 0 #fff) drop-shadow(0 3px 0 #fff) " +
        "drop-shadow(0 -3px 0 #fff) drop-shadow(0 14px 28px rgba(0,0,0,0.35))",
      ...style}}>
      {children}
    </div>
  );
};

const tornEdge = (seed: number, flip: boolean): string => {
  const r = rng(seed + (flip ? 7919 : 104729));
  const pts: string[] = [];
  for (let x = 0; x <= 1080; x += 54) {
    pts.push(`${x},${flip ? 1920 - 26 - r() * 44 : 26 + r() * 44}`);
  }
  return flip
    ? `M0,1920 L${pts.join(" L")} L1080,1920 Z`
    : `M0,0 L1080,0 L${[...pts].reverse().join(" L")} Z`;
};

const TornPaper: React.FC<{P: Palette; seed: number}> = ({P, seed}) => (
  <svg style={{position: "absolute", inset: 0, zIndex: 41}} viewBox="0 0 1080 1920">
    <defs>
      <filter id={`deckle-${seed % 997}`}>
        <feTurbulence type="fractalNoise" baseFrequency="0.012 0.05"
          numOctaves={2} seed={seed % 997} result="n" />
        <feDisplacementMap in="SourceGraphic" in2="n" scale={16} />
      </filter>
    </defs>
    {[false, true].map((flip) => (
      <path key={String(flip)} d={tornEdge(seed, flip)}
        fill={P.theme?.startsWith("light") ? "#fffdf4" : "#f3ead8"}
        filter={`url(#deckle-${seed % 997})`} opacity={0.96} />
    ))}
  </svg>
);

const TILE_FONTS = [POPPINS, "Caveat", "Patrick Hand", "Archivo",
  "Space Grotesk", MONO];
const RansomTiles: React.FC<{P: Palette; seed: number; text: string}> =
({P, seed, text}) => {
  const frame = useCurrentFrame();
  const r = rng(seed);
  const clean = text.replace(/[^A-Za-z0-9 ]/g, "").toUpperCase().trim();
  /* Zone contract: ransom strip is ONE row inside the 76px header.
     Long kickers (SAMPLING reel: "PROOF, NOT PROMISE" wrapped to two
     rows over the headline) are skipped entirely — never wrapped,
     never shrunk to unreadable, never overlapping content. */
  if (!clean || clean.length > 12) return null;
  const letters = clean.split("");
  const tile = Math.min(58, Math.floor((SAFE.contentWidth - letters.length * 8) / letters.length));
  return (
    <div style={{position: "absolute", top: SAFE.headerTop, left: SAFE.left,
      width: SAFE.contentWidth, zIndex: 42,
      display: "flex", justifyContent: "center", gap: 8, flexWrap: "nowrap", height: SAFE.headerHeight, overflow: "hidden", alignItems: "center"}}>
      {letters.map((ch, i) => {
        const rot = (r() - 0.5) * 13;
        const font = TILE_FONTS[Math.floor(r() * TILE_FONTS.length)];
        const dark = r() > 0.28;
        const s = spring({frame: frame - i * 3, fps: FPS,
          config: {damping: 12, stiffness: 230, mass: 0.6}});
        if (ch === " ") return <div key={i} style={{width: Math.floor(tile * 0.55)}} />;
        return (
          <div key={i} style={{
            fontFamily: font, fontWeight: 900, fontSize: Math.floor(tile * 0.72), lineHeight: 1,
            width: tile, height: tile, display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0, color: dark ? "#fff8ea" : "#161616",
            background: dark ? "#161616" : (P.highlight || "#d8c690"),
            transform: `rotate(${rot * 0.5}deg) scale(${0.7 + s * 0.3})`,
            opacity: clamp01(s * 1.7),
            boxShadow: "0 10px 24px rgba(0,0,0,0.35)"}}>{ch}</div>
        );
      })}
    </div>
  );
};

/* Original procedural emoji faces (open subset, drawn in code). */
const EmojiFace: React.FC<{kind: number; P: Palette; size?: number}> =
({kind, P, size = 150}) => {
  const face = ["#ffd93b", "#ffb020", P.secondary][kind % 3];
  return (
    <svg width={size} height={size} viewBox="0 0 100 100">
      <circle cx={50} cy={50} r={46} fill={face} stroke="#fff" strokeWidth={5} />
      {kind % 3 === 2 ? (
        <>
          <path d="M32 34 l3.5 7 7.5 1 -5.5 5 1.5 7.5 -7 -4 -7 4 1.5 -7.5 -5.5 -5 7.5 -1 Z"
            fill="#161616" />
          <path d="M68 34 l3.5 7 7.5 1 -5.5 5 1.5 7.5 -7 -4 -7 4 1.5 -7.5 -5.5 -5 7.5 -1 Z"
            fill="#161616" />
        </>
      ) : (
        <>
          <circle cx={35} cy={42} r={5.5} fill="#161616" />
          <circle cx={65} cy={42} r={5.5} fill="#161616" />
        </>
      )}
      {kind % 3 === 1
        ? <path d="M34 66 Q50 84 66 66" fill="none" stroke="#161616"
            strokeWidth={6} strokeLinecap="round" />
        : <path d="M32 63 Q50 80 68 63" fill="none" stroke="#161616"
            strokeWidth={6} strokeLinecap="round" />}
      <circle cx={26} cy={58} r={7} fill="#ff8fa3" opacity={0.75} />
      <circle cx={74} cy={58} r={7} fill="#ff8fa3" opacity={0.75} />
    </svg>
  );
};

const EmojiPop: React.FC<{P: Palette; seed: number}> = ({P, seed}) => {
  const frame = useCurrentFrame();
  const bob = Math.sin(frame * 0.11) * 10;
  return (
    <>
      <Pop delay={4} rotate={-8} style={{top: SAFE.headerTop, right: 52,
        marginTop: bob}}>
        <EmojiFace kind={seed} P={P} size={150} />
      </Pop>
      <Pop delay={14} rotate={9} style={{top: 900, right: SAFE.width - SAFE.rightRailX,
        marginTop: -bob}}>
        <EmojiFace kind={seed + 1} P={P} size={132} />
      </Pop>
    </>
  );
};

/* Lucide/Tabler-style stroke doodles, stroke-drawn. */
const DoodleArrows: React.FC<{P: Palette; progress: number}> =
({P, progress}) => {
  const e = ease(progress * 1.5);
  const draw = (len: number) => ({
    strokeDasharray: len, strokeDashoffset: len * (1 - e),
  });
  return (
    <svg style={{position: "absolute", inset: 0, zIndex: 42}}
      viewBox="0 0 1080 1920" fill="none" strokeLinecap="round"
      strokeLinejoin="round">
      <path d="M110 540 C 260 420, 430 420, 540 530" stroke={P.primary}
        strokeWidth={13} {...draw(560)} />
      <path d="M478 492 L542 534 L486 582" stroke={P.primary}
        strokeWidth={13} {...draw(180)} />
    </svg>
  );
};

export const PillBadges: React.FC<{P: Palette; handle: string;
  category: string}> = ({P, handle, category}) => {
  /* Guides structure transfer (dimensions only, not style): header row
     lives INSIDE the centred column (x64..1016, balanced margins) as one flex row — pills
     shrink/auto-fit, never clip at frame edges or sit on the rail
     (CHECKS defect: both pills overflowed both edges). */
  const cat = (category || "Data & AI").split(/\s+/).slice(0, 3).join(" ");
  const catSize = fitFontSize(cat, 330, 38, 0.58);
  const handleSize = fitFontSize(handle, 300, 38, 0.62);
  return (
    <div style={{position: "absolute", top: SAFE.headerTop, left: SAFE.left,
      width: SAFE.contentWidth, height: SAFE.headerHeight, zIndex: 42,
      display: "flex", alignItems: "center", justifyContent: "space-between",
      gap: 20, overflow: "hidden"}}>
      <div style={{fontFamily: MONO, fontWeight: 700, fontSize: handleSize,
        color: P.ink, background: P.panel || "rgba(8,4,24,0.85)",
        border: `2px solid ${P.primary}88`, borderRadius: 999,
        padding: "16px 30px", whiteSpace: "nowrap", flexShrink: 1}}>{handle}</div>
      <div style={{fontFamily: POPPINS, fontWeight: 800, fontSize: catSize,
        color: "#14532d", background: "#dff2e3", borderRadius: 999,
        padding: "16px 30px", textTransform: "capitalize",
        whiteSpace: "nowrap", flexShrink: 1}}>{cat}</div>
    </div>
  );
};

/* Procedural burst (lottie-burst without vendored Lottie assets). */
const LottieBurst: React.FC<{P: Palette; seed: number; progress: number}> =
({P, seed, progress}) => {
  const r = rng(seed);
  const rays = Array.from({length: 14}, (_, i) => ({
    angle: (i / 14) * Math.PI * 2 + r() * 0.3,
    len: 120 + r() * 150, w: 14 + r() * 16,
    color: [P.primary, P.secondary, P.tertiary][i % 3],
  }));
  const e = ease(progress * 1.7);
  return (
    <svg style={{position: "absolute", top: SAFE.headerTop, right: 40, zIndex: 42}}
      width={360} height={360} viewBox="0 0 380 380">
      {rays.map((ray, i) => (
        <line key={i} x1={190 + Math.cos(ray.angle) * 44 * e}
          y1={190 + Math.sin(ray.angle) * 44 * e}
          x2={190 + Math.cos(ray.angle) * (44 + ray.len) * e}
          y2={190 + Math.sin(ray.angle) * (44 + ray.len) * e}
          stroke={ray.color} strokeWidth={ray.w} strokeLinecap="round"
          opacity={1 - progress * 0.35} />
      ))}
      <circle cx={190} cy={190} r={40 * e + 6} fill={P.secondary}
        stroke="#fff" strokeWidth={7} />
    </svg>
  );
};

/* Original die-cut SVG icons (database / bolt / book), white outline. */
const DieCutIcon: React.FC<{kind: number; P: Palette; size?: number}> =
({kind, P, size = 158}) => {
  const fill = [P.primary, P.secondary, P.tertiary][kind % 3];
  const paths = [
    <g key="db"><ellipse cx={50} cy={26} rx={30} ry={13} />
      <path d="M20 26 v48 c0 7 13 13 30 13 s30-6 30-13 V26" />
      <path d="M20 50 c0 7 13 13 30 13 s30-6 30-13" /></g>,
    <path key="bolt" d="M56 6 L22 56 h22 L40 94 L78 40 H54 Z" />,
    <g key="book"><path d="M24 14 h44 a8 8 0 0 1 8 8 v64 H32 a8 8 0 0 1-8-8 Z" />
      <path d="M24 78 a8 8 0 0 1 8-8 h44" /></g>,
  ];
  return (
    <svg width={size} height={size} viewBox="0 0 100 100" fill={fill}
      stroke="#fff" strokeWidth={5} strokeLinejoin="round">
      {paths[kind % 3]}
    </svg>
  );
};

const DieCutIcons: React.FC<{P: Palette; seed: number}> = ({P, seed}) => {
  const frame = useCurrentFrame();
  const bob = Math.sin(frame * 0.1) * 9;
  return (
    <>
      <Pop delay={5} rotate={7} style={{top: SAFE.headerTop, right: 52, marginTop: bob}}>
        <DieCutIcon kind={seed} P={P} size={168} />
      </Pop>
      <Pop delay={15} rotate={-7} style={{top: 900, right: SAFE.width - SAFE.rightRailX,
        marginTop: -bob}}>
        <DieCutIcon kind={seed + 1} P={P} size={140} />
      </Pop>
    </>
  );
};

export const StickerLayer: React.FC<{
  pack: string; P: Palette; scene: Scene; seed: number;
  progress: number; handle: string; category: string;
  maxStickers?: number;
}> = ({pack, P, scene, seed, progress, handle, category, maxStickers}) => {
  const cap = Math.min(maxStickers ?? MAX_STICKERS_PER_SCENE,
    MAX_STICKERS_PER_SCENE);
  if (cap <= 0 || !pack || pack === "none") return null;
  const sceneSeed = seed + scene.headline.length * 131 +
    (scene.keyword || "").length * 17;
  /* Each pack renders at most `cap` sticker elements (clutter-safe):
     torn-paper frame = 1, ransom strip = 1, burst = 1, the rest = 2
     corner stickers. CTA scene keeps only pill badges so the acted
     comment box stays the single focal element. */
  if (scene.type === "cta" && pack !== "pill-badges") return null;
  switch (pack) {
    case "torn-paper":
      return <TornPaper P={P} seed={sceneSeed} />;
    case "ransom-tiles":
      return <RansomTiles P={P} seed={sceneSeed}
        text={scene.kicker || scene.keyword || scene.ghost || "DATA AI"} />;
    case "emoji-pop":
      return <EmojiPop P={P} seed={sceneSeed} />;
    case "doodle-arrows":
      return <DoodleArrows P={P} progress={progress} />;
    case "pill-badges":
      return <PillBadges P={P} handle={handle} category={category} />;
    case "lottie-burst":
      return <LottieBurst P={P} seed={sceneSeed} progress={progress} />;
    case "die-cut-icons":
      return <DieCutIcons P={P} seed={sceneSeed} />;
    default:
      return null;
  }
};

export const StageCubes: React.FC<{P: Palette; seed: number}> =
({P, seed}) => {
  const frame = useCurrentFrame();
  const pastels = ["#a8bfa5", "#d9a7a0", "#93a7c4", "#d8c690", P.tertiary];
  const r = rng(seed || 7);
  const cubes = Array.from({length: 5}, (_, i) => ({
    left: SAFE.left + r() * 620, top: 380 + r() * 620, size: 64 + r() * 84,
    color: pastels[i % pastels.length], phase: r() * 6.28,
  }));
  return (
    <AbsoluteFill style={{zIndex: 6, pointerEvents: "none"}}>
      {cubes.map((c, i) => (
        <div key={i} style={{position: "absolute", left: c.left, top: c.top,
          width: c.size, height: c.size, borderRadius: c.size * 0.24,
          background: `linear-gradient(140deg, ${c.color}, ${c.color}99)`,
          opacity: 0.75,
          transform: `translateY(${Math.sin(frame * 0.045 + c.phase) * 20}px) ` +
            `rotate(${Math.sin(frame * 0.03 + c.phase) * 14}deg)`,
          boxShadow: "0 22px 44px rgba(26,26,26,0.16)"}} />
      ))}
    </AbsoluteFill>
  );
};
