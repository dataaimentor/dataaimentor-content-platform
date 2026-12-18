import React from "react";
import {AbsoluteFill, Easing, Sequence, spring, useCurrentFrame} from "remotion";
import {FPS, Palette as PaletteProp, ReelProps, Scene} from "./types";
import {MONO, POPPINS} from "./fonts";
import logo from "../../assets/logo.png";
import {PillBadges, StageCubes, StickerLayer} from "./stickers";
import {CONTENT_HEIGHT, SAFE, fitFontSize} from "./safe";

/* Minimalist format system (user feedback 18 Dec 2026: previous frames
   were "full of scrap" — chrome + checklist + headline + panel +
   waveform + mascot + captions competing). Rules now: ONE focal element
   per scene, max ~12 words on screen besides captions, generous
   negative space, no microcopy, big typography, continuous motion of
   the ONE object. DIFFERENT format per archetype, from the references:
     trap      @techinseconds_daily — persistent table actor, eyebrow+headline
     list      @ultra.skills/@wdf_ai — huge title, locked rows, one card
     split     @getkeyframes — before/after halves, bold labels only
     kinetic   @datawithkrishna — ghost word, one benefit line
     screen    @wdf_ai — one pill, full-bleed proof panel
     cinematic @reach.ai_ — single subject, no text clutter
   No progress bar, no slide numbers (earlier feedback).
   Safe zones + scale (user screenshots, TIMEZONE reel): all important
   content lives inside ./safe.ts bounds — header y=248, content
   distributed y=336..1152 x=64..1016 (balanced margins, centre 540), captions y1208..1372 — and the
   ONE focal object is HUGE (hero ~88% of frame width, giant type,
   full-bleed moving background) so no half of the frame sits empty.
   Only decorative background bleeds into IG's UI areas. */

type Palette = PaletteProp;
const PALETTES: Record<string, Palette> = {
  sunset: {base: "#150830", base2: "#2a0e4f", primary: "#ff6b6b", secondary: "#ffb020",
    tertiary: "#38e1ff", ink: "#fff7ed", dim: "rgba(255,247,237,0.62)",
    success: "#2bff88", danger: "#ff4757", onPrimary: "#2a0a12"},
  ocean: {base: "#03202e", base2: "#07304a", primary: "#22d3ee", secondary: "#2dd4bf",
    tertiary: "#a78bfa", ink: "#ecfeff", dim: "rgba(236,254,255,0.62)",
    success: "#34d399", danger: "#fb7185", onPrimary: "#04202b"},
  berry: {base: "#240722", base2: "#3d0a3a", primary: "#f472b6", secondary: "#fb923c",
    tertiary: "#facc15", ink: "#fdf2f8", dim: "rgba(253,242,248,0.62)",
    success: "#4ade80", danger: "#f43f5e", onPrimary: "#2b0716"},
  royal: {base: "#1b0b3d", base2: "#2e1065", primary: "#fbbf24", secondary: "#38e1ff",
    tertiary: "#fb7185", ink: "#fffbeb", dim: "rgba(255,251,235,0.62)",
    success: "#4ade80", danger: "#f43f5e", onPrimary: "#2a1a02"},
  // Light paper (@elevatedecodes): off-white bg, stage ellipse, ink text.
  paper: {base: "#f3f4ee", base2: "#e9e7db", primary: "#1d9e57", secondary: "#4285f4",
    tertiary: "#b7791f", ink: "#1a1a1a", dim: "rgba(26,26,26,0.62)",
    success: "#1d9e57", danger: "#d92d20", onPrimary: "#ffffff",
    theme: "light-paper", stage: "#ddd7cb", highlight: "#d8c690",
    panel: "rgba(255,255,255,0.85)"},
};
const ARCHETYPE_PALETTE: Record<string, string> = {
  opportunity_alert: "paper", opportunity_card: "paper", roadmap: "berry", roadmap_series: "berry",
  handbook_carousel: "royal", free_list: "royal", community_prompt: "royal",
  oss_tool_showcase: "ocean", curiosity: "ocean", curiosity_reel: "ocean", day_series: "ocean",
  contrarian_benchmark: "sunset", motion_tutorial: "sunset", interview_trap: "sunset",
  result_first: "sunset", system_vs: "sunset",
};
type Format = "trap" | "list" | "split" | "kinetic" | "screen" | "cinematic" | "manual";
const ARCHETYPE_FORMAT: Record<string, Format> = {
  interview_trap: "trap", motion_tutorial: "trap", contrarian_benchmark: "trap",
  oss_tool_showcase: "list", free_list: "list", roadmap: "list", roadmap_series: "list",
  handbook_carousel: "list", system_vs: "split",
  opportunity_alert: "manual", opportunity_card: "manual",
  curiosity: "screen", curiosity_reel: "screen", day_series: "screen", result_first: "screen",
  community_prompt: "cinematic",
};
const formatFor = (archetype: string): Format => ARCHETYPE_FORMAT[archetype] || "cinematic";
const paletteFor = (archetype: string, topic: string): Palette => {
  const named = ARCHETYPE_PALETTE[archetype];
  if (named) return PALETTES[named];
  const names = Object.keys(PALETTES);
  let h = 0;
  for (const ch of topic) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return PALETTES[names[h % names.length]];
};
const Ctx = React.createContext<Palette>(PALETTES.sunset);
const FontCtx = React.createContext<{headline: string; mono: string}>(
  {headline: POPPINS, mono: MONO});
const useFonts = () => React.useContext(FontCtx);
const CtaCtx = React.createContext<string>("comment-thread");
/* True when header strip already shows the kicker (ransom tiles /
   pill badges): eyebrow must not duplicate it (SAMPLING defect). */
const SuppressEyebrowCtx = React.createContext<boolean>(false);
const usePal = () => React.useContext(Ctx);
const clamp01 = (v: number) => Math.max(0, Math.min(1, v));
const ease = (v: number) => Easing.out(Easing.cubic)(clamp01(v));
const words = (s: string, max: number) => s.split(/\s+/).filter(Boolean).slice(0, max).join(" ");

const Background: React.FC<{accent: string}> = ({accent}) => {
  const P = usePal();
  const frame = useCurrentFrame();
  const t = frame / FPS;
  const light = P.theme?.startsWith("light");
  return (
    <AbsoluteFill style={{background: `linear-gradient(${165 + Math.sin(t * 0.4) * 25}deg, ${P.base2}, ${P.base} 60%, ${light ? P.stage || P.base : "#070313"})`, overflow: "hidden"}}>
      {/* Full-bleed moving glow orbs + ring: decorative only, so they
          may bleed under IG UI — the frame never sits static/empty. */}
      <div style={{position: "absolute", width: 1500, height: 1500,
        left: 540 + Math.sin(t * 0.6) * 260 - 750, top: 720 + Math.cos(t * 0.5) * 300 - 750,
        borderRadius: "50%", background: `radial-gradient(circle, ${accent}${light ? "1f" : "38"}, transparent 62%)`}} />
      <div style={{position: "absolute", width: 1100, height: 1100,
        left: 180 + Math.cos(t * 0.45) * 220 - 550, top: 1500 + Math.sin(t * 0.55) * 260 - 550,
        borderRadius: "50%", background: `radial-gradient(circle, ${P.tertiary}${light ? "14" : "26"}, transparent 62%)`}} />
      {/* Heavy-motion layer (19 Dec): deterministic particle field +
          moving grid + scan sweep — background never sits static.
          Patterns: Remotion spring/interpolate, GSAP stagger/parallax,
          Motion variants; VidIQ proprietary = patterns only. */}
      {Array.from({length: 42}).map((_, i) => {
        const seed = (i * 2654435761) % 1000 / 1000;
        const x = (seed * 1080 + Math.sin(t * (0.5 + seed) + i) * 46 + 1080) % 1080;
        const y = ((seed * 1920 - t * (70 + seed * 130)) % 1920 + 1920) % 1920;
        const sz = 4 + seed * 10;
        return <div key={i} style={{position: "absolute", left: x, top: y, width: sz, height: sz,
          borderRadius: "50%", background: i % 3 ? accent : P.tertiary,
          opacity: 0.16 + 0.3 * Math.abs(Math.sin(t * 1.7 + i * 1.3))}} />;
      })}
      <div style={{position: "absolute", inset: -200,
        backgroundImage: `linear-gradient(${accent}14 2px, transparent 2px), linear-gradient(90deg, ${accent}14 2px, transparent 2px)`,
        backgroundSize: "120px 120px",
        transform: `translate(${(t * 26) % 120}px, ${(t * 18) % 120}px) rotate(-4deg)`}} />
      <div style={{position: "absolute", left: 0, right: 0, height: 180,
        top: ((t * 340) % 2200) - 200,
        background: `linear-gradient(180deg, transparent, ${accent}20, transparent)`}} />
      <div style={{position: "absolute", width: 980, height: 980,
        left: SAFE.centerX - 490 + Math.sin(t * 0.35) * 60, top: 740 - 490 + Math.cos(t * 0.3) * 60,
        borderRadius: "50%", border: `3px solid ${accent}${light ? "22" : "2e"}`}} />
    </AbsoluteFill>
  );
};

const Eyebrow: React.FC<{text: string}> = ({text}) => {
  const P = usePal(); const F = useFonts();
  const suppress = React.useContext(SuppressEyebrowCtx);
  const frame = useCurrentFrame();
  if (!text || suppress) return null;
  return <div style={{fontFamily: F.mono, fontWeight: 700, fontSize: 34, letterSpacing: 8,
    color: P.tertiary, textTransform: "uppercase", textAlign: "center", opacity: ease(frame / 12), transform: `translateY(${(1-ease(frame/12))*-30 + Math.sin(frame*0.08)*4}px)`,
    maxWidth: SAFE.contentWidth}}>{words(text, 6)}</div>;
};

const Headline: React.FC<{scene: Scene; size?: number; align?: "left" | "center";
  maxLines?: number}> =
({scene, size, align = "center", maxLines = 3}) => {
  const P = usePal(); const F = useFonts();
  const frame = useCurrentFrame();
  const ws = words(scene.headline, 9).split(/\s+/).filter(Boolean);
  const longest = Math.max(...ws.map((w) => w.length), 1);
  const fit = Math.floor(SAFE.contentWidth / (longest * 0.7));
  let fs = Math.min(size || (scene.headline.length > 30 ? 96 : scene.headline.length > 18 ? 124 : 160), fit, 176);
  /* Estimate wrapped line count (uppercase bold ≈0.68em/char) and
     shrink until the headline fits maxLines — guarantees headline +
     hero actor stay inside the safe band instead of spilling over
     the captions. */
  const estLines = (f: number) => {
    let lines = 1, cur = 0;
    for (const w of ws) {
      const ww = w.length * 0.68 * f;
      if (cur > 0 && cur + 0.3 * f + ww > SAFE.contentWidth) { lines++; cur = ww; }
      else cur += (cur > 0 ? 0.3 * f : 0) + ww;
    }
    return lines;
  };
  while (fs > 62 && estLines(fs) > maxLines) fs -= 6;
  const emphasis = new Set(scene.emphasis.map((w) => w.toLowerCase()));
  return (
    <div style={{fontFamily: F.headline, fontWeight: 900, fontSize: fs, lineHeight: 1.04,
      color: P.ink, textTransform: "uppercase", textAlign: align, maxWidth: SAFE.contentWidth, overflowWrap: "break-word"}}>
      {ws.map((word, i) => {
        const s = spring({frame: frame - i * 4, fps: FPS, config: {damping: 14, stiffness: 180, mass: 0.7}});
        const hot = emphasis.has(word.replace(/[^A-Za-z0-9]/g, "").toLowerCase()) || /\d/.test(word);
        return <span key={i} style={{display: "inline-block", marginRight: "0.24em",
          color: hot ? P.primary : P.ink, opacity: clamp01(s * 1.4),
          transform: `translateY(${(1 - s) * 70 + Math.sin(frame * 0.11 + i * 0.9) * 5}px) rotate(${Math.sin(frame * 0.07 + i) * 1.4}deg) scale(${1 + Math.sin(frame * 0.13 + i * 1.7) * 0.018})`,
          textShadow: hot ? `0 0 ${18 + Math.sin(frame * 0.2) * 10}px ${P.primary}88` : undefined}}>{word}</span>;
      })}
    </div>
  );
};

const Sub: React.FC<{text: string; align?: "left" | "center"}> = ({text, align = "center"}) => {
  const P = usePal(); const F = useFonts();
  const frame = useCurrentFrame();
  if (!text) return null;
  const e = ease(frame / 16 - 0.3);
  return <div style={{fontFamily: F.headline, fontWeight: 600, fontSize: 44, lineHeight: 1.25,
    color: P.dim, marginTop: 20, textAlign: align, opacity: e, maxWidth: SAFE.contentWidth,
    transform: `translateY(${(1 - e) * 24 + Math.sin(frame * 0.09) * 4}px)`}}>{words(text, 10)}</div>;
};

const TableActor: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const P = usePal();
  const frame = useCurrentFrame();
  const rows = scene.tableRows;
  return (
    <div style={{width: "100%", borderRadius: 36, overflow: "hidden", border: `3px solid ${P.primary}55`,
      background: P.panel || "rgba(8,4,24,0.72)", transform: `perspective(1200px) rotateX(${Math.sin(frame*0.06)*2.2}deg) rotateY(${Math.cos(frame*0.05)*2.6}deg) translateY(${Math.sin(frame*0.1)*9}px) scale(${0.97 + progress * 0.05})`,
      boxShadow: `0 40px 100px rgba(0,0,0,0.45), 0 0 ${40+Math.sin(frame*0.18)*22}px ${P.primary}44`}}>
      {rows.map((row, r) => {
        const drop = ease(frame / 14 - r * 0.22);
        const last = r === rows.length - 1;
        return (
          <div key={r} style={{display: "flex", opacity: drop,
            transform: `translateY(${(1 - drop) * -46}px)`,
            background: r === 0 ? `${P.primary}26`
              : r === 1 + (Math.floor(frame / 16) % Math.max(1, rows.length - 1))
                ? `${P.tertiary}1f`
              : last && progress > 0.55 ? `${P.success}22` : "transparent",
            borderTop: r ? "1px solid rgba(255,250,240,0.10)" : "none"}}>
            {row.map((cell, c) => (
              <div key={c} style={{flex: 1, padding: "27px 36px", fontFamily: MONO,
                fontSize: 45, lineHeight: 1.25, fontWeight: r === 0 || c === 2 ? 700 : 400,
                color: c === 1 ? P.danger : c === 2 ? P.success : P.ink}}>{cell}</div>
            ))}
          </div>
        );
      })}
    </div>
  );
};

const CodeActor: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const P = usePal();
  const frame = useCurrentFrame();
  const lines = (scene.terminalLines.length ? scene.terminalLines : ["# the fix"]).slice(0, 4);
  const totalChars = lines.join("").length || 1;
  let budget = Math.floor(ease(progress * 1.25) * totalChars);
  return (
    <div style={{width: "100%", minHeight: 380, display: "flex", flexDirection: "column",
      justifyContent: "center", borderRadius: 36, border: `3px solid ${P.tertiary}55`,
      background: P.panel || "rgba(8,4,24,0.78)", padding: "48px 52px",
      transform: `perspective(1200px) rotateX(${Math.cos(frame*0.055)*2}deg) rotateY(${Math.sin(frame*0.06)*2.4}deg) translateY(${Math.cos(frame*0.09)*9}px) scale(${0.97 + progress * 0.05})`,
      boxShadow: `0 40px 100px rgba(0,0,0,0.45), 0 0 ${40+Math.cos(frame*0.17)*22}px ${P.tertiary}44`}}>
      {lines.map((line, i) => {
        const shown = line.slice(0, Math.max(0, budget));
        budget -= line.length;
        const active = shown.length > 0 && shown.length < line.length;
        const done = line.startsWith("✓");
        return (
          <div key={i} style={{fontFamily: MONO, fontSize: 50, lineHeight: 1.58,
            color: done ? P.success : P.ink, whiteSpace: "pre-wrap", wordBreak: "break-all",
            background: i === Math.floor(frame / 18) % Math.max(1, lines.length)
              ? `${P.primary}1a` : "transparent", borderRadius: 14,
            padding: "0 14px", margin: "0 -14px"}}>
            {shown}
            {active && <span style={{color: P.primary, opacity: frame % 20 < 12 ? 1 : 0}}>▌</span>}
          </div>
        );
      })}
    </div>
  );
};

const LockedList: React.FC<{scene: Scene}> = ({scene}) => {
  const P = usePal();
  const frame = useCurrentFrame();
  return (
    <div style={{display: "flex", flexDirection: "column", gap: 20, width: "100%"}}>
      {scene.checklist.slice(0, 3).map((item, i) => {
        const done = i < scene.unlocked;
        const active = scene.activeIndex === i + 1;
        const enter = spring({frame: frame - i * 7, fps: FPS, config: {damping: 15, stiffness: 150}});
        return (
          <div key={i} style={{display: "flex", alignItems: "center", gap: 32,
            padding: "26px 40px", borderRadius: 32,
            border: `3px solid ${active ? P.primary : done ? P.success : "rgba(255,250,240,0.16)"}`,
            background: active ? `${P.primary}1f` : (P.panel || "rgba(8,4,24,0.55)"),
            opacity: done || active ? 1 : 0.45,
            transform: `translateX(${(1 - enter) * 90 + Math.sin(frame * 0.1 + i * 1.4) * 7}px) translateY(${Math.cos(frame * 0.12 + i) * 5}px) rotate(${Math.sin(frame*0.08+i)*0.7}deg) scale(${active ? 1.03 + Math.sin(frame * 0.16) * 0.018 : 1})`}}>
            <div style={{fontSize: 48, color: done ? P.success : P.dim}}>{done ? "✓" : active ? "›" : "🔒"}</div>
            <div style={{fontFamily: POPPINS, fontWeight: 800, fontSize: 47, lineHeight: 1.15, color: P.ink}}>
              {words(item, 4)}
            </div>
          </div>
        );
      })}
    </div>
  );
};

const Cta: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const P = usePal(); const F = useFonts(); const variant = React.useContext(CtaCtx);
  const frame = useCurrentFrame();
  const kw = scene.keyword || words(scene.headline, 2).replace(/comment/i, "").trim();
  const typed = kw.slice(0, Math.floor(ease(progress * 1.6) * kw.length));
  const sent = progress > 0.62;
  const stamp = variant === "keyword-stamp";
  const pill = variant === "keyword-pill";
  return (
    <div style={{display: "flex", flexDirection: "column", alignItems: "center", gap: 68,
      width: "100%",
      transform: stamp ? `rotate(-4deg) scale(${0.9 + ease(progress * 1.5) * 0.14})` : undefined,
      border: stamp ? `10px solid ${P.primary}` : undefined,
      borderRadius: stamp ? 44 : undefined, padding: stamp ? 56 : undefined}}>
      <div style={{fontFamily: POPPINS, fontWeight: 900,
        fontSize: Math.min(168, fitFontSize(kw, SAFE.contentWidth - 40, 168, 0.7)),
        color: P.ink, textTransform: "uppercase", textAlign: "center", lineHeight: 1.04}}>
        Comment<br /><span style={{color: P.primary}}>{kw}</span>
      </div>
      <div style={{width: pill ? "84%" : "100%", borderRadius: pill ? 999 : variant === "dm-card" ? 44 : 999, border: `4px solid ${P.primary}88`,
        background: P.panel || "rgba(8,4,24,0.75)", padding: "46px 54px", display: "flex",
        justifyContent: "space-between", alignItems: "center"}}>
        <div style={{fontFamily: MONO, fontWeight: 700, fontSize: 80, color: P.ink}}>
          {typed}<span style={{color: P.primary, opacity: frame % 20 < 12 ? 1 : 0}}>▌</span>
        </div>
        <div style={{fontFamily: POPPINS, fontWeight: 800, fontSize: 48,
          color: sent ? P.success : P.dim}}>{sent ? "Sent ✓" : "Post"}</div>
      </div>
      <div style={{fontFamily: F.headline, fontWeight: 600, fontSize: 52, lineHeight: 1.3,
        color: P.dim, textAlign: "center",
        opacity: ease(progress * 2 - 0.8)}}>Free PDF in your DMs. Follow @dataaimentor.</div>
    </div>
  );
};

const Captions: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const P = usePal();
  const ws = scene.narration.split(/\s+/).filter(Boolean);
  if (!ws.length) return null;
  const upto = Math.max(1, Math.ceil(progress * ws.length));
  const shown = ws.slice(Math.max(0, upto - 4), upto);
  return (
    /* Middle-lower safe band, pill centred on frame centre, rail-clear —
       never behind IG's handle/caption/audio UI at the bottom. */
    <div style={{position: "absolute", left: SAFE.left, width: SAFE.contentWidth,
      top: SAFE.captionTop, height: SAFE.captionHeight, display: "flex",
      alignItems: "center", justifyContent: "center", zIndex: 50,
      overflow: "hidden", pointerEvents: "none"}}>
      <div style={{background: P.theme?.startsWith("light") ? "rgba(255,255,255,0.92)" : "rgba(5,2,16,0.85)",
        borderRadius: 28, padding: "20px 36px", maxHeight: SAFE.captionHeight,
        fontFamily: POPPINS, fontWeight: 800, fontSize: 46, lineHeight: 1.25, color: P.ink, textAlign: "center", maxWidth: SAFE.captionMaxWidth,
        fontStyle: P.theme?.startsWith("light") ? "italic" : "normal",
        boxShadow: P.theme?.startsWith("light") ? "0 12px 36px rgba(26,26,26,0.14)" : undefined}}>
        {shown.map((w, i) => (
          <span key={i} style={{color: i === shown.length - 1 ? P.secondary : P.ink}}>{w} </span>
        ))}
      </div>
    </div>
  );
};

/* Content frame: centred column (y=336..1152, x=64..1016) as a flex
   column so scenes DISTRIBUTE their focal content across the whole
   band (space-between) instead of clustering at the top and leaving
   an empty bottom half. */
const Frame: React.FC<{children: React.ReactNode; top?: number;
  justify?: "space-between" | "center" | "flex-start";
  align?: "stretch" | "center"}> =
({children, top = SAFE.contentTop, justify = "space-between", align = "stretch"}) => (
  <div style={{position: "absolute", top, left: SAFE.left, width: SAFE.contentWidth,
    height: SAFE.contentBottom - top, zIndex: 20, display: "flex",
    flexDirection: "column", justifyContent: justify, alignItems: align,
    overflow: "hidden", gap: 28}}>
    {children}
  </div>
);

/* Thick gradient accent bar — fills the bottom of type-only scenes. */
const AccentBar: React.FC<{progress?: number}> = ({progress = 1}) => {
  const P = usePal();
  return <div style={{height: 18, borderRadius: 9, alignSelf: "stretch",
    width: `${Math.max(12, ease(progress * 4) * 100)}%`,
    background: `linear-gradient(90deg, ${P.primary}, ${P.secondary}, ${P.tertiary})`}} />;
};

/* Unlocked checklist ticks as big chips (kinetic/list payoff fill). */
const TickChips: React.FC<{scene: Scene}> = ({scene}) => {
  const P = usePal();
  const done = scene.checklist.slice(0, Math.min(2, Math.max(0, scene.unlocked)));
  if (!done.length) return <AccentBar />;
  return (
    <div style={{display: "flex", flexWrap: "wrap", gap: 22, justifyContent: "center"}}>
      {done.map((c, i) => (
        <div key={i} style={{fontFamily: MONO, fontWeight: 700, fontSize: 36,
          color: P.success, border: `3px solid ${P.success}88`, borderRadius: 999,
          padding: "14px 28px", background: P.panel || "rgba(8,4,24,0.6)"}}>
          ✓ {words(c, 4)}
        </div>
      ))}
    </div>
  );
};


/* Presenter character hero (@balasagar.webdesigner / @reach.ai_ identity
   pattern): an animated character in a saturated hoodie is the hero —
   opposite of empty kinetic text. Procedural SVG (open, no assets):
   bob, head tilt, blink, talking mouth, pointing arm. Hoodie colour =
   palette primary, so every unique combination re-skins the character. */
const Presenter: React.FC<{size?: number; point?: boolean}> = ({size = 520, point = true}) => {
  const P = usePal();
  const frame = useCurrentFrame();
  const bob = Math.sin(frame * 0.09) * 10;
  const tilt = Math.sin(frame * 0.045) * 4;
  const blink = frame % 96 > 90 ? 0.12 : 1;
  const mouth = 6 + Math.abs(Math.sin(frame * 0.55)) * 12;
  const arm = point ? 24 + Math.sin(frame * 0.07) * 8 : 18;
  const skin = "#f2c29b", hair = "#1c1420";
  return (
    <svg width={size} height={size} viewBox="0 0 520 520"
      style={{transform: `translateY(${bob}px)`, overflow: "visible",
        filter: "drop-shadow(0 42px 60px rgba(0,0,0,0.45))"}}>
      {/* pointing arm behind body */}
      <g transform={`rotate(${arm} 380 340)`}>
        <rect x={368} y={196} width={64} height={196} rx={32} fill={P.primary} />
        <circle cx={400} cy={188} r={34} fill={skin} />
        <rect x={388} y={118} width={22} height={64} rx={11} fill={skin} />
      </g>
      {/* hoodie body */}
      <path d="M110 520 C110 392 168 318 260 318 C352 318 410 392 410 520 Z" fill={P.primary} />
      <path d="M196 520 C196 452 224 414 260 414 C296 414 324 452 324 520 Z"
        fill="rgba(0,0,0,0.18)" />
      <rect x={238} y={352} width={16} height={74} rx={8} fill="#ffffff" opacity={0.9} />
      <rect x={268} y={352} width={16} height={74} rx={8} fill="#ffffff" opacity={0.9} />
      {/* resting arm */}
      <rect x={74} y={360} width={62} height={160} rx={31} fill={P.primary}
        transform="rotate(14 105 440)" />
      <circle cx={128} cy={512} r={30} fill={skin} />
      {/* head */}
      <g transform={`rotate(${tilt} 260 220)`}>
        <circle cx={260} cy={218} r={118} fill={skin} />
        <path d="M142 218 C136 116 196 66 262 68 C338 70 386 128 378 218 C352 158 316 138 260 140 C204 142 166 162 142 218 Z"
          fill={hair} />
        <ellipse cx={216} cy={232} rx={13} ry={15 * blink} fill="#17111c" />
        <ellipse cx={304} cy={232} rx={13} ry={15 * blink} fill="#17111c" />
        <path d="M192 202 Q216 190 240 202" stroke={hair} strokeWidth={9}
          fill="none" strokeLinecap="round" />
        <path d="M280 202 Q304 190 328 202" stroke={hair} strokeWidth={9}
          fill="none" strokeLinecap="round" />
        <ellipse cx={260} cy={292} rx={30} ry={mouth} fill="#7c3f2c" />
        <circle cx={178} cy={272} r={17} fill="#f0a184" opacity={0.65} />
        <circle cx={342} cy={272} r={17} fill="#f0a184" opacity={0.65} />
      </g>
      {/* headset mic — creator identity */}
      <path d="M150 210 C150 330 210 368 300 360" stroke={P.tertiary} strokeWidth={13}
        fill="none" strokeLinecap="round" />
      <circle cx={308} cy={358} r={17} fill={P.tertiary} />
    </svg>
  );
};

/* Receipt card + dual text layer (@balasagar.webdesigner): spoken
   caption line (Captions) PLUS a huge caps receipt callout every beat —
   tool/topic name, real domain, proof stat >=180px, benefit. No proof
   in the brief = no receipt rendered (never invented numbers). */
const ReceiptCard: React.FC<{scene: Scene; progress: number; compact?: boolean}> = ({scene, progress, compact}) => {
  const P = usePal(); const F = useFonts();
  const frame = useCurrentFrame();
  const r = scene.receipt;
  if (!r) return null;
  const enter = spring({frame, fps: FPS, config: {damping: 14, stiffness: 150, mass: 0.8}});
  const statCap = compact ? 118 : 196;
  const statSize = Math.min(statCap, fitFontSize(r.stat, SAFE.contentWidth - 120, statCap, 0.66));
  return (
    <div style={{width: "100%", borderRadius: 40, padding: compact ? "36px 44px" : "52px 56px",
      background: P.panel || "rgba(8,4,24,0.78)",
      border: `4px solid ${P.primary}88`,
      boxShadow: "0 44px 110px rgba(0,0,0,0.5)",
      transform: `translateY(${(1 - enter) * 120}px) rotate(${(1 - enter) * -2.5}deg) scale(${0.96 + progress * 0.05})`}}>
      <div style={{display: "flex", justifyContent: "space-between", alignItems: "center", gap: 28}}>
        <div style={{fontFamily: F.headline, fontWeight: 900, fontSize: 72,
          lineHeight: 1.05, color: P.ink, textTransform: "uppercase"}}>{words(r.name, 4)}</div>
        <div style={{fontFamily: MONO, fontWeight: 700, fontSize: 40, color: P.tertiary,
          border: `3px solid ${P.tertiary}77`, borderRadius: 999, padding: "14px 30px",
          whiteSpace: "nowrap"}}>{r.domain}</div>
      </div>
      <div style={{fontFamily: F.headline, fontWeight: 900, fontSize: statSize,
        lineHeight: 1.02, color: P.secondary, textTransform: "uppercase",
        marginTop: 30, transform: `scale(${1 + Math.sin(frame * 0.1) * 0.012})`,
        transformOrigin: "center", textAlign: "center"}}>{r.stat}</div>
      {!compact && <div style={{fontFamily: F.headline, fontWeight: 700, fontSize: 52,
        lineHeight: 1.25, color: P.dim, marginTop: 24}}>{words(r.benefit, 10)}</div>}
    </div>
  );
};

const TrapScene: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  if (scene.type === "cta")
    return <Frame justify="center"><Cta scene={scene} progress={progress} /></Frame>;
  if (scene.type === "unlock" || scene.type === "payoff")
    return <Frame>
      <Eyebrow text={scene.kicker} />
      <div><Headline scene={scene} size={150} maxLines={3} /><Sub text={scene.body} /></div>
      <TickChips scene={scene} />
    </Frame>;
  if (scene.type === "promise")
    return <Frame>
      <div><Eyebrow text={scene.kicker} /><div style={{height: 30}} />
        <Headline scene={scene} size={112} maxLines={3} /></div>
      {scene.checklist.length ? <LockedList scene={scene} />
        : <AccentBar progress={progress} />}
    </Frame>;
  return <Frame>
    <div><Eyebrow text={scene.kicker} /><div style={{height: 30}} />
      <Headline scene={scene} /></div>
    {scene.receipt ? <ReceiptCard scene={scene} progress={progress} />
      : scene.tableRows.length > 0 ? <TableActor scene={scene} progress={progress} />
      : <CodeActor scene={scene} progress={progress} />}
  </Frame>;
};

const ListScene: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  if (scene.type === "cta")
    return <Frame justify="center"><Cta scene={scene} progress={progress} /></Frame>;
  if (scene.type === "hook")
    return <Frame>
      <Eyebrow text={scene.kicker} />
      <div><Headline scene={scene} size={150} maxLines={3} /><Sub text={scene.body} /></div>
      <TickChips scene={scene} />
    </Frame>;
  if (scene.type === "promise" || scene.type === "payoff")
    return <Frame>
      <div><Eyebrow text={scene.kicker} /><div style={{height: 30}} />
        <Headline scene={scene} size={112} maxLines={3} /></div>
      {scene.checklist.length ? <LockedList scene={scene} />
        : <AccentBar progress={progress} />}
    </Frame>;
  const name = scene.type === "unlock" ? scene.body : scene.headline;
  return <Frame>
    <Eyebrow text={scene.kicker} />
    <div><Headline scene={{...scene, headline: name}} size={148} maxLines={3} />
      {scene.type === "mechanism" && <Sub text={scene.body} />}</div>
    <div style={{display: "flex", flexDirection: "column", gap: 40}}>
      <AccentBar progress={progress} />
      <TickChips scene={scene} />
    </div>
  </Frame>;
};

const SplitScene: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const P = usePal();
  if (scene.type === "cta")
    return <Frame justify="center"><Cta scene={scene} progress={progress} /></Frame>;
  if (scene.type !== "split")
    return <Frame>
      <Eyebrow text={scene.kicker} />
      <div><Headline scene={scene} size={150} maxLines={3} /><Sub text={scene.body} /></div>
      <TickChips scene={scene} />
    </Frame>;
  const left = (scene.terminalLines.find((l) => l.startsWith("L:")) || "L:Alone").slice(2);
  const right = (scene.terminalLines.find((l) => l.startsWith("R:")) || "R:With the system").slice(2);
  const wipe = ease(progress * 1.3);
  const label: React.CSSProperties = {fontFamily: MONO, fontWeight: 700, fontSize: 40,
    letterSpacing: 8};
  const big = (text: string, color: string) => (
    <div style={{fontFamily: POPPINS, fontWeight: 900, color,
      fontSize: Math.min(words(text, 4).length > 20 ? 94 : words(text, 4).length > 13 ? 114 : 148,
        fitFontSize(
          words(text, 4).split(/\s+/).sort((a, b) => b.length - a.length)[0] || text,
          SAFE.contentWidth, 148, 0.7)),
      textTransform: "uppercase", lineHeight: 1.04, maxWidth: SAFE.contentWidth}}>
      {words(text, 4)}
    </div>
  );
  return (
    <AbsoluteFill style={{zIndex: 20}}>
      {/* Full-bleed half backgrounds (decorative); the TEXT blocks stay
          inside the safe band: before y~360..700, after y~840..1150,
          centred, above captions/danger zone. */}
      <div style={{position: "absolute", top: 0, left: 0, right: 0, height: 780,
        background: "rgba(120,120,140,0.16)"}} />
      <div style={{position: "absolute", top: 780, left: 0, right: 0, bottom: 0,
        background: `linear-gradient(160deg, ${P.primary}3d, transparent 75%)`,
        transform: `translateY(${(1 - wipe) * 200}px)`}} />
      <div style={{position: "absolute", top: 364, left: SAFE.left, width: SAFE.contentWidth,
        display: "flex", flexDirection: "column", gap: 26, opacity: 0.85, alignItems: "center", textAlign: "center"}}>
        <div style={{...label, color: P.dim}}>BEFORE</div>
        {big(left, "#b9b9c9")}
      </div>
      <div style={{position: "absolute", top: 796, left: SAFE.left, width: SAFE.contentWidth,
        display: "flex", flexDirection: "column", gap: 22, alignItems: "center", textAlign: "center",
        transform: `translateY(${(1 - wipe) * 120}px)`}}>
        <div style={{...label, color: P.tertiary}}>AFTER</div>
        {big(right, P.ink)}
        <Sub text={scene.body} />
      </div>
      <div style={{position: "absolute", top: 780, left: SAFE.left + SAFE.contentWidth / 2,
        transform: "translate(-50%,-50%)",
        width: 168, height: 168, borderRadius: 84, background: P.primary, color: P.onPrimary,
        display: "flex", alignItems: "center", justifyContent: "center",
        fontFamily: POPPINS, fontWeight: 900, fontSize: 66,
        boxShadow: `0 0 70px ${P.primary}88`}}>VS</div>
    </AbsoluteFill>
  );
};

/* Ghost word: fit-to-width, never clipped. Long words stack into two
   balanced lines (TIMEZONE -> TIME/ZONE) so the ghost stays HUGE
   instead of shrinking to fit one line. */
const ghostLines = (ghost: string): string[] => {
  const g = (ghost || "GO").toUpperCase().replace(/[^A-Z0-9 ]/g, "").trim() || "GO";
  const parts = g.split(/\s+/).filter(Boolean);
  if (parts.length > 1) return parts.slice(0, 2);
  if (g.length <= 5) return [g];
  const mid = Math.ceil(g.length / 2);
  return [g.slice(0, mid), g.slice(mid)];
};

const KineticScene: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const P = usePal();
  const frame = useCurrentFrame();
  if (scene.type === "cta")
    return <Frame justify="center"><Cta scene={scene} progress={progress} /></Frame>;
  const lines = ghostLines(scene.ghost);
  const longest = lines.reduce((a, l) => (l.length > a.length ? l : a), "");
  const ghostSize = fitFontSize(longest, SAFE.width - 96, lines.length > 1 ? 420 : 460, 0.72);
  return (
    <AbsoluteFill style={{zIndex: 20}}>
      <div style={{position: "absolute", top: lines.length > 1 ? 330 : 470, left: 48,
        width: SAFE.width - 96, fontFamily: POPPINS, fontWeight: 900,
        fontSize: ghostSize, lineHeight: 0.98, letterSpacing: -6,
        color: P.theme?.startsWith("light") ? "rgba(26,26,26,0.08)" : "rgba(255,250,240,0.09)",
        whiteSpace: "nowrap",
        transform: `translateX(${Math.sin(frame * 0.02) * 22}px)`}}>
        {lines.map((l, i) => <div key={i}>{l}</div>)}
      </div>
      <Frame>
        <Eyebrow text={scene.kicker} />
        <div><Headline scene={scene} size={150} maxLines={3} /><Sub text={scene.body} /></div>
        <TickChips scene={scene} />
      </Frame>
    </AbsoluteFill>
  );
};

const ScreenScene: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const P = usePal();
  if (scene.type === "cta")
    return <Frame justify="center"><Cta scene={scene} progress={progress} /></Frame>;
  const active = scene.checklist[Math.max(0, (scene.activeIndex || 1) - 1)] || scene.headline;
  return (
    <AbsoluteFill style={{zIndex: 20}}>
      {/* Proof pill below the header row, left of the rail. */}
      <div style={{position: "absolute", top: SAFE.contentTop, left: SAFE.left,
        width: SAFE.contentWidth, display: "flex", justifyContent: "center"}}>
        <div style={{background: P.panel || "rgba(5,2,16,0.85)", border: `3px solid ${P.primary}77`,
          borderRadius: 999, padding: "26px 48px", fontFamily: POPPINS, fontWeight: 800,
          fontSize: 50, color: P.ink}}>✓ {words(active, 5)}</div>
      </div>
      <Frame top={484}>
        <Headline scene={scene} size={104} />
        {scene.receipt ? <ReceiptCard scene={scene} progress={progress} />
          : scene.tableRows.length ? <TableActor scene={scene} progress={progress} />
          : <CodeActor scene={scene} progress={progress} />}
      </Frame>
    </AbsoluteFill>
  );
};

const CinematicScene: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const P = usePal();
  const frame = useCurrentFrame();
  if (scene.type === "cta")
    return <Frame justify="center"><Cta scene={scene} progress={progress} /></Frame>;
  return (
    <Frame justify="center" align="center">
      <div style={{display: "flex", flexDirection: "column", alignItems: "center", gap: 46,
        width: "100%"}}>
        <Presenter size={scene.receipt ? 300 : 560} />
        <Headline scene={scene} size={scene.receipt ? 88 : 160} align="center" maxLines={3} />
        {scene.receipt
          ? <ReceiptCard scene={scene} progress={progress} compact />
          : <Sub text={scene.body} align="center" />}
      </div>
    </Frame>
  );
};



/* Manual/book-on-stage format (@elevatedecodes transfer): one hero book
   standing on an elliptical stage, floating pastel cubes, pill badges
   (handle left, category right), sand highlight bar behind sub-head,
   numbered curriculum cards for promise/mechanism beats. Calm object-led
   motion — the light-paper opposite of the dark kinetic formats.
   Opportunity template beats map onto existing scene types:
   hook=announcement, promise=proof/curriculum, mechanism=card detail,
   payoff=code/DM proof, cta=acted keyword CTA. */
const ManualScene: React.FC<{scene: Scene; progress: number; handle: string;
  category: string; seed: number}> = ({scene, progress, handle, category, seed}) => {
  const P = usePal(); const F = useFonts();
  const frame = useCurrentFrame();
  if (scene.type === "cta")
    return <Frame justify="center"><Cta scene={scene} progress={progress} /></Frame>;
  const rise = spring({frame, fps: FPS, config: {damping: 15, stiffness: 110, mass: 0.9}});
  const bob = Math.sin(frame * 0.05) * 8;
  const cards = scene.checklist.slice(0, 3);
  /* Guides structure/dimensions transfer ONLY (not guides style/format):
     1080x1920, centred column x64..1016 (balanced margins), header row, ONE focal panel in
     y336..1152, captions reserved below, 2-4 labelled elements the
     narration introduces in order, screen = labels not transcript.
     CHECKS defects fixed: no fixed-height empty gradient book (panel
     is content-sized and FILLED: kicker/headline/rows-or-diagram/
     keyword), no duplicate headline in body strip, ink-on-base text
     (contrast >=4.5 by palette construction) instead of white on a
     bright gradient, cards inside the panel so nothing can overlap
     the caption band. Heavy motion: rise+bob+tilt, staggered rows,
     animated diagram bars, cubes, camera/background from SceneView. */
  const norm = (t: string) => t.toLowerCase().replace(/[^a-z0-9 ]/g, "").trim();
  const body = scene.body && !norm(scene.headline).includes(norm(words(scene.body, 6)))
    && !norm(words(scene.body, 9)).includes(norm(words(scene.headline, 5)))
    ? words(scene.body, 12) : "";
  return (
    <AbsoluteFill style={{zIndex: 20}}>
      <StageCubes P={P} seed={seed} />
      <PillBadges P={P} handle={handle} category={category} />
      <div style={{position: "absolute", top: SAFE.contentTop, left: SAFE.left,
        width: SAFE.contentWidth, maxHeight: SAFE.contentBottom - SAFE.contentTop,
        zIndex: 10, overflow: "hidden",
        transform: `translateY(${(1 - rise) * 120 + bob}px) ` +
          `perspective(1400px) rotateY(${-6 + Math.sin(frame * 0.035) * 3}deg)`,
        borderRadius: 44, border: `5px solid ${P.primary}`,
        background: `linear-gradient(160deg, ${P.base2}, ${P.base} 72%)`,
        boxShadow: "36px 54px 90px rgba(0,0,0,0.38)",
        padding: "40px 48px", display: "flex", flexDirection: "column", gap: 24}}>
        <div style={{height: 16, borderRadius: 8, flexShrink: 0,
          background: `linear-gradient(90deg, ${P.primary}, ${P.secondary}, ${P.tertiary})`,
          transform: `scaleX(${0.35 + ease(progress * 1.4) * 0.65})`,
          transformOrigin: "center"}} />
        <div style={{fontFamily: F.mono, fontSize: 34, letterSpacing: 6,
          color: P.tertiary, textTransform: "uppercase", fontWeight: 700, textAlign: "center"}}>
          {words(scene.kicker || category || "Data & AI", 4)}</div>
        <div style={{fontFamily: F.headline, fontWeight: 900, fontSize: 68,
          lineHeight: 1.06, color: P.ink, overflowWrap: "break-word", textAlign: "center"}}>
          {words(scene.headline, 7)}</div>
        {cards.length ? (
          <div style={{display: "flex", flexDirection: "column", gap: 20}}>
            {cards.map((card, i) => {
              const enter = spring({frame: frame - 8 - i * 7, fps: FPS,
                config: {damping: 14, stiffness: 160}});
              const active = scene.activeIndex === i + 1 || i < scene.unlocked;
              return (
                <div key={i} style={{display: "flex", alignItems: "center", gap: 26,
                  borderRadius: 28, padding: "20px 28px",
                  background: P.panel || "rgba(255,255,255,0.10)",
                  border: `4px solid ${active ? P.primary : `${P.primary}44`}`,
                  opacity: clamp01(enter * 1.5),
                  transform: `translateX(${(1 - enter) * 90 + Math.sin(frame * 0.06 + i * 1.4) * 5}px)`}}>
                  <div style={{fontFamily: F.mono, fontWeight: 800, fontSize: 42,
                    color: P.primary, flexShrink: 0}}>
                    {String(i + 1).padStart(2, "0")}</div>
                  <div style={{fontFamily: F.headline, fontWeight: 800, fontSize: 38,
                    color: P.ink, lineHeight: 1.14}}>{words(card, 5)}</div>
                  <div style={{marginLeft: "auto", fontSize: 44, flexShrink: 0,
                    color: active ? P.success : P.dim}}>{active ? "✓" : "🔒"}</div>
                </div>);
            })}
          </div>
        ) : (
          <>
            {body ? <div style={{fontFamily: F.headline, fontWeight: 700, textAlign: "center",
              fontSize: 42, lineHeight: 1.25, color: P.ink}}>{body}</div> : null}
            {/* Animated diagram actor INSIDE the panel (reserved row):
                bars grow in narration order, never overlay cards/captions. */}
            <div style={{display: "flex", alignItems: "flex-end", gap: 26,
              height: 150, paddingTop: 6}}>
              {[0.35, 0.6, 0.45, 0.85, 1].map((h, i) => (
                <div key={i} style={{flex: 1, borderRadius: "18px 18px 6px 6px",
                  height: `${Math.max(12, h * ease(progress * 1.5 - i * 0.1) * 100)}%`,
                  background: `linear-gradient(180deg, ${P.secondary}, ${P.primary})`,
                  transform: `translateY(${Math.sin(frame * 0.09 + i * 1.2) * 5}px)`}} />
              ))}
            </div>
          </>
        )}
        {scene.keyword ? (
          <div style={{alignSelf: "center", fontFamily: F.mono, fontWeight: 700,
            fontSize: 42, color: "#14532d", background: "#dff2e3",
            borderRadius: 999, padding: "18px 38px",
            transform: `scale(${1 + Math.sin(frame * 0.14) * 0.03})`}}>
            Comment {scene.keyword}</div>) : null}
      </div>
    </AbsoluteFill>
  );
};

/* ShotCraft per-recipe animation branching: every recipe card is a
   distinct Remotion behaviour (transform + one overlay), selected per
   beat from the storyboard. Minimalist: one focal object, overlay is
   accent only. Unknown recipe = plain push-in (fallback safe). */
const RecipeOverlay: React.FC<{recipe: string; progress: number}> = ({recipe, progress}) => {
  const P = usePal();
  const frame = useCurrentFrame();
  const e = ease(progress * 1.3);
  switch (recipe) {
    case "glow-flyline":
      return <svg style={{position: "absolute", inset: 0, zIndex: 30}} viewBox="0 0 1080 1920">
        <path d="M40 1160 C 340 720, 600 1040, 850 400" fill="none"
          stroke={P.tertiary} strokeWidth={7} strokeLinecap="round"
          strokeDasharray={1900} strokeDashoffset={1900 * (1 - e)}
          style={{filter: `drop-shadow(0 0 18px ${P.tertiary})`}} /></svg>;
    case "draw-svg-trace":
      return <svg style={{position: "absolute", inset: 0, zIndex: 30}} viewBox="0 0 1080 1920">
        <rect x={SAFE.left - 14} y={SAFE.contentTop - 14} width={SAFE.contentWidth + 28} height={CONTENT_HEIGHT + 28} rx={48} fill="none"
          stroke={P.secondary} strokeWidth={6} strokeDasharray={3800}
          strokeDashoffset={3800 * (1 - e)} /></svg>;
    case "chart-live-grow-disabled-collides":
      return <div style={{position: "absolute", left: SAFE.left, width: SAFE.contentWidth,
        top: 820, display: "flex", alignItems: "flex-end", gap: 28, height: 330, zIndex: 30}}>
        {[0.35, 0.55, 0.45, 0.8, 1].map((h, i) => (
          <div key={i} style={{flex: 1, height: `${h * ease(progress * 1.5 - i * 0.12) * 100}%`,
            borderRadius: 18, background: `linear-gradient(180deg, ${P.secondary}, ${P.primary})`}} />))}
      </div>;
    case "gauge-readout-disabled-collides": {
      const angle = -120 + e * 240;
      return <div style={{position: "absolute", left: SAFE.rightRailX - 340, top: SAFE.contentTop, width: 340, height: 340,
        borderRadius: "50%", border: `16px solid ${P.primary}66`, zIndex: 30}}>
        <div style={{position: "absolute", left: "50%", top: "50%", width: 12, height: 120,
          background: P.secondary, borderRadius: 6, transformOrigin: "50% 0",
          transform: `translate(-50%,0) rotate(${angle}deg)`}} />
        <div style={{position: "absolute", inset: 0, display: "flex", alignItems: "center",
          justifyContent: "center", fontFamily: MONO, fontWeight: 700, fontSize: 64,
          color: P.ink}}>{Math.round(e * 100)}</div></div>;
    }
    case "cursor-click-proof-disabled-collides": {
      const x = 150 + e * 500, y = 1080 - e * 460;
      const click = progress > 0.72 ? 1 - (progress - 0.72) * 2 : 0;
      return <div style={{position: "absolute", left: x, top: y, zIndex: 40}}>
        <div style={{fontSize: 84, color: P.ink, textShadow: "0 6px 24px rgba(0,0,0,0.6)"}}>➤</div>
        {click > 0 && <div style={{position: "absolute", left: -30, top: -30,
          width: 130, height: 130, borderRadius: "50%",
          border: `7px solid ${P.secondary}`, opacity: click,
          transform: `scale(${1.6 - click})`}} />}</div>;
    }
    case "aurora-bg-flip":
      return <AbsoluteFill style={{zIndex: 5, opacity: 0.55,
        background: `linear-gradient(${120 + frame * 1.6}deg, ${P.primary}44, ${P.tertiary}33, ${P.secondary}44)`,
        filter: "blur(60px)", transform: `scale(${1.2 + Math.sin(frame * 0.05) * 0.12})`}} />;
    case "impact-feedback":
      return progress > 0.3 && progress < 0.62 ? (
        <div style={{position: "absolute", inset: 0, zIndex: 35, display: "flex",
          alignItems: "center", justifyContent: "center"}}>
          <div style={{width: 680, height: 680, borderRadius: "50%",
            border: `10px solid ${P.secondary}`,
            opacity: 1 - (progress - 0.3) * 3,
            transform: `scale(${0.4 + (progress - 0.3) * 2.4})`}} /></div>) : null;
    case "grain-dissolve-out":
      return <AbsoluteFill style={{zIndex: 45, opacity: progress * 0.5,
        background: "repeating-conic-gradient(rgba(255,255,255,0.16) 0 2deg, transparent 2deg 5deg)",
        mixBlendMode: "overlay"}} />;
    case "countdown-scatter-disabled-collides":
      return <div style={{position: "absolute", top: SAFE.headerTop, left: SAFE.rightRailX - 150, zIndex: 30,
        fontFamily: MONO, fontWeight: 700, fontSize: 150, color: P.secondary,
        transform: `rotate(${(1 - e) * -14}deg) scale(${1.6 - e * 0.6})`}}>
        {Math.max(1, 3 - Math.floor(progress * 3))}</div>;
    case "timeline-travel-disabled-collides":
      return <div style={{position: "absolute", left: SAFE.left, width: SAFE.contentWidth, top: 1090, zIndex: 30}}>
        <div style={{height: 14, borderRadius: 7, background: "rgba(255,250,240,0.18)"}}>
          <div style={{height: "100%", width: `${e * 100}%`, borderRadius: 5,
            background: P.tertiary}} /></div>
        <div style={{width: 56, height: 56, borderRadius: 28, background: P.secondary,
          marginTop: -35, marginLeft: `calc(${e * 100}% - 28px)`}} /></div>;
    case "chip-select-blackout-disabled-collides":
      return <div style={{position: "absolute", top: SAFE.contentTop, left: SAFE.left,
        width: SAFE.contentWidth, zIndex: 30,
        display: "flex", justifyContent: "center", gap: 26}}>
        {["A", "B", "C"].map((c, i) => (
          <div key={c} style={{padding: "26px 60px", borderRadius: 999,
            fontFamily: MONO, fontWeight: 700, fontSize: 54,
            background: i === 1 && progress > 0.45 ? P.primary : (P.panel || "rgba(8,4,24,0.7)"),
            color: i === 1 && progress > 0.45 ? P.onPrimary : P.dim,
            opacity: i !== 1 && progress > 0.45 ? 0.3 : 1}}>{c}</div>))}
      </div>;
    default:
      return null;
  }
};

const recipeTransform = (recipe: string, frame: number, progress: number): string => {
  const e = ease(progress * 1.35);
  const spr = spring({frame, fps: FPS, config: {damping: 13, stiffness: 170, mass: 0.8}});
  switch (recipe) {
    case "crash-zoom-hook": return `scale(${1.06 - spr * 0.06})`;
    case "crash-zoom-punch": return `scale(${1 + Math.sin(Math.min(1, progress * 2.4) * Math.PI) * 0.07})`;
    case "letterspace-materialize": return `scale(${0.94 + e * 0.06})`;
    case "orbit-title-open": return `perspective(1200px) rotateY(${(1 - e) * 38}deg) scale(${0.9 + e * 0.1})`;
    case "blur-slide-words": return `translateX(${(1 - e) * 160}px)`;
    case "gradient-word-sweep": return `scale(${0.98 + progress * 0.05})`;
    case "flying-words-assemble": return `translateY(${(1 - spr) * 90}px)`;
    case "countdown-scatter-disabled-collides": return `scale(${1 + Math.sin(progress * Math.PI * 3) * 0.03})`;
    case "deck-deal-flyin": return `translateX(${(1 - spr) * 140}px) rotate(${(1 - spr) * 3}deg)`;
    case "card-stack-fan": return `perspective(1100px) rotateY(${(1 - e) * -24}deg) rotate(${(1 - e) * 4}deg)`;
    case "row-embed-slide": return `translateY(${(1 - e) * 180}px)`;
    case "draw-svg-trace": return `scale(${0.96 + e * 0.06})`;
    case "card-flip-reveal": return `perspective(1200px) rotateY(${(1 - e) * 92}deg)`;
    case "bottom-push-wipe": return `translateY(${(1 - e) * 120}px)`;
    case "circle-iris-match": return `scale(${0.82 + e * 0.2})`;
    case "gradient-wipe": return `translateX(${(1 - e) * -240}px)`;
    case "depth-layer-drift": return `translate(${Math.sin(frame * 0.03) * 26}px, ${Math.cos(frame * 0.025) * 20}px) scale(1.05)`;
    case "tilt-glide": return `perspective(1200px) rotateX(${(1 - e) * 14}deg) rotateY(${(1 - e) * -10}deg) translateY(${(1 - e) * 90}px)`;
    case "overhead-tour": return `scale(${1.12 - progress * 0.1}) translateY(${progress * -40}px)`;
    case "chart-live-grow-disabled-collides": return `translateY(${(1 - e) * 70}px)`;
    case "gauge-readout-disabled-collides": return `scale(${0.97 + progress * 0.04})`;
    case "before-after-scrub": return `translateX(${(progress - 0.5) * 90}px)`;
    case "timeline-travel-disabled-collides": return `translateX(${(0.5 - progress) * 120}px) scale(1.04)`;
    case "glow-flyline": return `scale(${0.98 + progress * 0.05})`;
    case "impact-feedback": {
      const hit = progress > 0.3 && progress < 0.5 ? Math.sin(frame * 2.4) * 9 : 0;
      return `translate(${hit}px, ${-hit}px) scale(${1 + (progress > 0.3 ? 0.03 : 0)})`;
    }
    case "aurora-bg-flip": return `scale(${1.03 + Math.sin(frame * 0.04) * 0.02})`;
    case "cursor-click-proof-disabled-collides": return `scale(${1 + (progress > 0.72 ? 0.025 : 0)})`;
    case "chip-select-blackout-disabled-collides": return `scale(${0.98 + e * 0.03})`;
    case "typing-materialize": return `translateY(${(1 - e) * 60}px)`;
    case "beat-cut": return `scale(${1 + (Math.floor(frame / 8) % 2) * 0.045})`;
    case "speed-ramp-freeze": return `scale(${progress < 0.45 ? 1 + progress * 0.18 : 1.08})`;
    case "list-theme-cycle": return `rotate(${Math.sin(frame * 0.05) * 1.6}deg) scale(1.02)`;
    case "logo-lockup": return `scale(${0.82 + spr * 0.18})`;
    case "comment-thread-cta": return `translateY(${(1 - spr) * 160}px)`;
    case "grain-dissolve-out": return `scale(${1 + progress * 0.06})`;
    default: return `scale(${1 + progress * 0.04})`;
  }
};

const recipeFilter = (recipe: string, progress: number): string => {
  const e = ease(progress * 1.35);
  if (recipe === "blur-slide-words") return `blur(${(1 - e) * 16}px)`;
  if (recipe === "letterspace-materialize") return `blur(${(1 - e) * 10}px)`;
  if (recipe === "circle-iris-match") return `brightness(${0.6 + e * 0.4})`;
  if (recipe === "speed-ramp-freeze" && progress >= 0.45 && progress < 0.62)
    return "saturate(1.7)";
  return "none";
};

const Mascot: React.FC<{kind: string}> = ({kind}) => {
  const P = usePal();
  const frame = useCurrentFrame();
  if (!kind || kind === "none") return null;
  const bob = Math.sin(frame * 0.09) * 12;
  /* Top-right safe corner: below IG top UI, above the right rail
     (rail occupies the lower two-thirds), header corner, above rail icons. */
  const base: React.CSSProperties = {
    position: "absolute", top: SAFE.headerTop, right: 52, width: 128, height: 128,
    zIndex: 38, display: "flex", alignItems: "center", justifyContent: "center",
    fontFamily: POPPINS, fontWeight: 900, fontSize: 66, color: P.onPrimary,
    background: `linear-gradient(140deg, ${P.primary}, ${P.tertiary})`,
    transform: `translateY(${bob}px) rotate(${Math.sin(frame * 0.06) * 6}deg)`,
  };
  const shape: React.CSSProperties =
    kind === "orb" ? {borderRadius: "50%"} :
    kind === "cube" ? {borderRadius: 26} :
    kind === "ring" ? {borderRadius: "50%", background: "transparent",
      border: `16px solid ${P.primary}`, color: P.primary} :
    kind === "spark" ? {borderRadius: 18, transform: `${base.transform} rotate(45deg)`} :
    {borderRadius: 34};
  if (kind === "bot")
    return <div style={{position: "absolute", top: SAFE.headerTop - 26, right: 30,
      zIndex: 38}}><Presenter size={196} point={false} /></div>;
  return <div style={{...base, ...shape}}>{kind === "ring" ? "" : "D"}</div>;
};

/* First 1s poster frame (hook poster / cover) and last 2s outro.
   Poster overlays the opening second; outro overlays the final two
   seconds of the CTA scene — total duration unchanged, audio untouched. */
const Poster: React.FC<{scene: Scene; handle: string}> = ({scene, handle}) => {
  const P = usePal(); const F = useFonts();
  const frame = useCurrentFrame();
  const out = ease((frame - 22) / 8);
  return (
    <AbsoluteFill style={{zIndex: 60, opacity: 1 - out,
      background: `linear-gradient(170deg, ${P.base2}, ${P.base} 65%)`}}>
      <Background accent={P.primary} />
      {/* Centred in the balanced column (x=64..1016, centre 540):
          strong hook headline big + keyword pill, first 1s cover. */}
      <div style={{position: "absolute", top: SAFE.topUi + 20, left: SAFE.left,
        width: SAFE.contentWidth, height: SAFE.bottomDangerY - SAFE.topUi - 20,
        display: "flex", flexDirection: "column", alignItems: "center",
        justifyContent: "center", gap: 34, overflow: "hidden"}}>
        <div style={{display: "flex", alignItems: "flex-end", gap: 32,
          transform: `translateY(${Math.sin(frame * 0.12) * 8}px) scale(${0.9 + spring({frame, fps: FPS, config: {damping: 12, stiffness: 160}}) * 0.1})`}}>
          <Presenter size={260} />
          <img src={logo} style={{width: 150, height: 150, borderRadius: 46,
            objectFit: "cover", boxShadow: `0 30px 100px ${P.primary}55`}} />
        </div>
        <div style={{fontFamily: F.headline, fontWeight: 900, textAlign: "center",
          fontSize: Math.min(132, fitFontSize(words(scene.headline, 7), SAFE.contentWidth, 132, 0.34)),
          lineHeight: 1.08, color: P.ink, textTransform: "uppercase",
          maxWidth: SAFE.contentWidth,
          transform: `scale(${0.94 + spring({frame, fps: FPS, config: {damping: 13, stiffness: 170}}) * 0.06})`}}>
          {words(scene.headline, 7)}</div>
        {scene.keyword ? (
          <div style={{fontFamily: F.mono, fontWeight: 700, fontSize: 44,
            color: P.onPrimary, background: P.secondary, borderRadius: 999,
            padding: "22px 50px", textAlign: "center"}}>Comment {scene.keyword} · free PDF</div>) : null}
        <div style={{fontFamily: F.mono, fontSize: 40, color: P.dim}}>{handle}</div>
      </div>
    </AbsoluteFill>
  );
};

const Outro: React.FC<{handle: string; keyword?: string}> = ({handle, keyword}) => {
  const P = usePal(); const F = useFonts();
  const frame = useCurrentFrame();
  const enter = ease(frame / 12);
  const actions: Array<[string, string]> = [["\u2665", "Like"], ["\uD83D\uDCAC", "Comment"], ["\u2197", "Share"]];
  /* Last-2s outro contract (owner, 19 Dec): repo logo prominent,
     Follow @dataaimentor, Comment KEYWORD for the free PDF — one
     centred column (balanced margins), fixed sizes that sum well
     under the band height, no overlap/clipping/rail collision.
     Spoken CTA narration carries the same ask (reel_generator). */
  return (
    <AbsoluteFill style={{zIndex: 60, opacity: enter,
      background: `linear-gradient(170deg, ${P.base2}, ${P.base} 65%)`}}>
      <Background accent={P.secondary} />
      <div style={{position: "absolute", top: SAFE.topUi + 28, left: SAFE.left,
        width: SAFE.contentWidth, height: SAFE.bottomDangerY - SAFE.topUi - 56,
        display: "flex", flexDirection: "column", alignItems: "center",
        justifyContent: "center", gap: 40, overflow: "hidden"}}>
        <div style={{position: "relative", width: 360, height: 360, flexShrink: 0,
          display: "flex", alignItems: "center", justifyContent: "center"}}>
        <img src={logo} style={{width: 320, height: 320, borderRadius: 72,
          objectFit: "cover", flexShrink: 0,
          boxShadow: `0 24px 80px ${P.primary}55`,
          transform: `translateY(${Math.sin(frame * 0.14) * 10}px) rotate(${Math.sin(frame * 0.07) * 3}deg) scale(${0.82 + spring({frame, fps: FPS, config: {damping: 10, stiffness: 170, mass: 0.8}}) * 0.2 + Math.sin(frame * 0.18) * 0.015})`}} />
        <div style={{position: "absolute", width: 360 + Math.sin(frame * 0.2) * 24,
          height: 360 + Math.sin(frame * 0.2) * 24, borderRadius: "50%",
          border: `5px solid ${P.primary}66`, opacity: 0.55 + Math.sin(frame * 0.2) * 0.3,
          transform: `rotate(${frame * 1.6}deg)`, zIndex: -1,
          borderTopColor: P.secondary, pointerEvents: "none"}} />
        </div>
        <div style={{fontFamily: F.headline, fontWeight: 900, fontSize: 72,
          color: P.ink, textAlign: "center", lineHeight: 1.15,
          maxWidth: SAFE.contentWidth}}>
          Follow <span style={{color: P.primary}}>{handle}</span><br />
          for Data &amp; AI learning
        </div>
        {keyword ? (
          <div style={{fontFamily: F.mono, fontWeight: 700, textAlign: "center",
            fontSize: Math.min(54, fitFontSize(`Comment ${keyword} for the free PDF`, SAFE.contentWidth - 96, 54, 0.62)),
            color: P.onPrimary, background: P.secondary, borderRadius: 999,
            padding: "26px 48px", maxWidth: SAFE.contentWidth, lineHeight: 1.2}}>
            Comment {keyword} for the free PDF
          </div>) : null}
        <div style={{display: "flex", gap: 72}}>
          {actions.map(([icon, label], i) => {
            const pop = spring({frame: frame - 6 - i * 6, fps: FPS,
              config: {damping: 12, stiffness: 200}});
            return (
              <div key={label} style={{display: "flex", flexDirection: "column",
                alignItems: "center", gap: 10, transform: `scale(${pop})`}}>
                <div style={{fontSize: 84, lineHeight: 1, color: P.primary}}>{icon}</div>
                <div style={{fontFamily: F.headline, fontWeight: 800, fontSize: 42,
                  color: P.ink}}>{label}</div>
              </div>);
          })}
        </div>
      </div>
    </AbsoluteFill>
  );
};

const SceneView: React.FC<{scene: Scene; format: Format; handle: string;
  layout: string; mascot: string; stickerPack: string; stickerSeed: number;
  maxStickers: number; category: string}> =
({scene, format, handle, layout, mascot, stickerPack, stickerSeed,
  maxStickers, category}) => {
  const P = usePal();
  const frame = useCurrentFrame();
  const duration = Math.round(scene.durationSec * FPS);
  const progress = clamp01(frame / Math.max(1, duration - 1));
  const visibility = Math.min(ease(frame / 8), ease((duration - frame) / 8));
  /* Continuous camera: slow push + parallax pan + micro roll every
     frame; entrance whip + exit slide/blur transition (no static
     >0.5s, no slideshow cuts). Seed varies direction per reel. */
  const dir = stickerSeed % 2 ? 1 : -1;
  const cam = `translate(${dir * (progress - 0.5) * 34 + Math.sin(frame * 0.045) * 10}px, ${Math.cos(frame * 0.04) * 12 - progress * 18}px) rotate(${Math.sin(frame * 0.03) * 0.55}deg) scale(${1.0 + progress * 0.022 + Math.sin(frame * 0.06) * 0.004})`;
  const transIn = ease(frame / 10), transOut = ease((duration - frame) / 10);
  const trans = `translateX(${dir * ((1 - transIn) * 90 - (1 - transOut) * 90)}px)`;
  const blur = (1 - Math.min(transIn, transOut)) * 7;
  return (
    <SuppressEyebrowCtx.Provider value={stickerPack === "ransom-tiles" || stickerPack === "pill-badges"}>
    <AbsoluteFill style={{opacity: visibility}}>
      <Background accent={scene.type === "cta" ? P.secondary : P.primary} />
      <div style={{position: "absolute", inset: 0,
        transform: `${cam} ${trans} ${recipeTransform(scene.recipe || "", frame, progress)}`,
        filter: `${recipeFilter(scene.recipe || "", progress)} blur(${blur}px)`,
        transformOrigin: layout === "bottom-third" ? "50% 55%"
          : layout === "top-heavy" ? "50% 32%" : "50% 42%"}}>
        {format !== "manual" && stickerPack !== "pill-badges" &&
          stickerPack !== "ransom-tiles" && (
          <div style={{position: "absolute", top: SAFE.headerTop + 14, left: SAFE.left,
            zIndex: 40, fontFamily: MONO, fontWeight: 700, fontSize: 38,
            color: P.dim}}>{handle}</div>)}
        {format === "trap" && <TrapScene scene={scene} progress={progress} />}
        {format === "list" && <ListScene scene={scene} progress={progress} />}
        {format === "split" && <SplitScene scene={scene} progress={progress} />}
        {format === "kinetic" && <KineticScene scene={scene} progress={progress} />}
        {format === "screen" && <ScreenScene scene={scene} progress={progress} />}
        {format === "cinematic" && <CinematicScene scene={scene} progress={progress} />}
        {format === "manual" && <ManualScene scene={scene} progress={progress}
          handle={handle} category={category} seed={stickerSeed} />}
        <RecipeOverlay recipe={scene.recipe || ""} progress={progress} />
        {/* Manual format already carries 2 pill-badge stickers; only a
            torn-paper frame may add (clutter cap 2/scene). */}
        <StickerLayer pack={format === "manual" && stickerPack !== "torn-paper"
            ? "none" : stickerPack} P={P} scene={scene}
          seed={stickerSeed} progress={progress} handle={handle}
          category={category} maxStickers={maxStickers} />
        {/* Mascot owns the top-right corner unless header stickers
            (pill badges / ransom tiles / manual badges) already do. */}
        {format !== "manual" && stickerPack !== "pill-badges" &&
          stickerPack !== "ransom-tiles" && stickerPack !== "emoji-pop" &&
          stickerPack !== "lottie-burst" && stickerPack !== "die-cut-icons" &&
          <Mascot kind={mascot} />}
      </div>
      {/* Captions live in their reserved band, OUTSIDE the recipe
          transform — animation can never drag them over cards. */}
      <Captions scene={scene} progress={progress} />
    </AbsoluteFill>
    </SuppressEyebrowCtx.Provider>
  );
};

export const Reel: React.FC<ReelProps> = (props) => {
  const {scenes, handle, topic, archetype} = props;
  const palette: Palette = props.palette || paletteFor(archetype || "", topic || "");
  const format = (props.format as Format) || formatFor(archetype || "");
  const fonts = props.fontPair
    ? {headline: props.fontPair.headline, mono: props.fontPair.mono}
    : {headline: POPPINS, mono: MONO};
  let cursor = 0;
  const totalFrames = scenes.reduce(
    (a, sc) => a + Math.round(sc.durationSec * FPS), 0);
  return (
    <Ctx.Provider value={palette}>
    <FontCtx.Provider value={fonts}>
    <CtaCtx.Provider value={props.ctaVariant || "comment-thread"}>
      <AbsoluteFill style={{background: palette.base}}>
        {scenes.map((scene, i) => {
          const duration = Math.round(scene.durationSec * FPS);
          const from = cursor;
          cursor += duration;
          return (
            <Sequence key={i} from={from} durationInFrames={duration} name={scene.type}>
              <SceneView scene={scene} format={format} handle={handle}
                layout={props.layout || "left-hero"} mascot={props.mascot || "orb"}
                stickerPack={props.stickerPack || "none"}
                stickerSeed={props.stickerSeed || 0}
                maxStickers={props.maxStickersPerScene ?? 2}
                category={props.category || "Data & AI"} />
            </Sequence>
          );
        })}
        {scenes.length ? (
          <Sequence from={0} durationInFrames={Math.min(FPS, totalFrames)} name="poster">
            <Poster scene={scenes[0]} handle={handle} />
          </Sequence>) : null}
        {totalFrames > FPS * 2 ? (
          <Sequence from={totalFrames - FPS * 2} durationInFrames={FPS * 2} name="outro">
            <Outro handle={handle} keyword={scenes.find((sc) => sc.keyword)?.keyword} />
          </Sequence>) : null}
      </AbsoluteFill>
    </CtaCtx.Provider>
    </FontCtx.Provider>
    </Ctx.Provider>
  );
};
