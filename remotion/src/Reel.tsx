import React from "react";
import {AbsoluteFill, Easing, Sequence, spring, useCurrentFrame} from "remotion";
import {FPS, Palette as PaletteProp, ReelProps, Scene} from "./types";
import {MONO, POPPINS} from "./fonts";
import logo from "../../assets/logo.png";
import {PillBadges, StageCubes, StickerLayer} from "./stickers";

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
   No progress bar, no slide numbers (earlier feedback). */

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
const usePal = () => React.useContext(Ctx);
const clamp01 = (v: number) => Math.max(0, Math.min(1, v));
const ease = (v: number) => Easing.out(Easing.cubic)(clamp01(v));
const words = (s: string, max: number) => s.split(/\s+/).filter(Boolean).slice(0, max).join(" ");

const Background: React.FC<{accent: string}> = ({accent}) => {
  const P = usePal();
  const frame = useCurrentFrame();
  const t = frame / FPS;
  return (
    <AbsoluteFill style={{background: `linear-gradient(170deg, ${P.base2}, ${P.base} 60%, ${P.theme?.startsWith("light") ? P.stage || P.base : "#070313"})`, overflow: "hidden"}}>
      <div style={{position: "absolute", width: 1100, height: 1100,
        left: 540 + Math.sin(t * 0.6) * 200 - 550, top: 760 + Math.cos(t * 0.5) * 240 - 550,
        borderRadius: "50%", background: `radial-gradient(circle, ${accent}2e, transparent 62%)`}} />
    </AbsoluteFill>
  );
};

const Eyebrow: React.FC<{text: string}> = ({text}) => {
  const P = usePal(); const F = useFonts();
  const frame = useCurrentFrame();
  if (!text) return null;
  return <div style={{fontFamily: F.mono, fontWeight: 700, fontSize: 30, letterSpacing: 7,
    color: P.tertiary, textTransform: "uppercase", opacity: ease(frame / 12)}}>{text}</div>;
};

const Headline: React.FC<{scene: Scene; size?: number; align?: "left" | "center"}> =
({scene, size, align = "left"}) => {
  const P = usePal(); const F = useFonts();
  const frame = useCurrentFrame();
  const ws = words(scene.headline, 9).split(/\s+/).filter(Boolean);
  const longest = Math.max(...ws.map((w) => w.length), 1);
  const fit = Math.floor(900 / (longest * 0.66));
  const fs = Math.min(size || (scene.headline.length > 30 ? 92 : scene.headline.length > 18 ? 116 : 144), fit, 150);
  const emphasis = new Set(scene.emphasis.map((w) => w.toLowerCase()));
  return (
    <div style={{fontFamily: F.headline, fontWeight: 900, fontSize: fs, lineHeight: 1.05,
      color: P.ink, textTransform: "uppercase", textAlign: align, maxWidth: 936, overflowWrap: "break-word"}}>
      {ws.map((word, i) => {
        const s = spring({frame: frame - i * 4, fps: FPS, config: {damping: 14, stiffness: 180, mass: 0.7}});
        const hot = emphasis.has(word.replace(/[^A-Za-z0-9]/g, "").toLowerCase()) || /\d/.test(word);
        return <span key={i} style={{display: "inline-block", marginRight: "0.24em",
          color: hot ? P.primary : P.ink, opacity: clamp01(s * 1.4),
          transform: `translateY(${(1 - s) * 70}px)`}}>{word}</span>;
      })}
    </div>
  );
};

const Sub: React.FC<{text: string; align?: "left" | "center"}> = ({text, align = "left"}) => {
  const P = usePal(); const F = useFonts();
  const frame = useCurrentFrame();
  if (!text) return null;
  const e = ease(frame / 16 - 0.3);
  return <div style={{fontFamily: F.headline, fontWeight: 600, fontSize: 44, color: P.dim,
    marginTop: 28, textAlign: align, opacity: e,
    transform: `translateY(${(1 - e) * 24}px)`}}>{words(text, 12)}</div>;
};

const TableActor: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const P = usePal();
  const frame = useCurrentFrame();
  const rows = scene.tableRows.length ? scene.tableRows
    : [["", "before", "after"], ["rows", "guessed", "verified"], ["result", "breaks", "ships"]];
  return (
    <div style={{borderRadius: 28, overflow: "hidden", border: `2px solid ${P.primary}55`,
      background: P.panel || "rgba(8,4,24,0.72)", transform: `scale(${0.97 + progress * 0.05})`}}>
      {rows.map((row, r) => {
        const drop = ease(frame / 14 - r * 0.22);
        const last = r === rows.length - 1;
        return (
          <div key={r} style={{display: "flex", opacity: drop,
            transform: `translateY(${(1 - drop) * -46}px)`,
            background: r === 0 ? `${P.primary}26` : last && progress > 0.55 ? `${P.success}22` : "transparent",
            borderTop: r ? "1px solid rgba(255,250,240,0.10)" : "none"}}>
            {row.map((cell, c) => (
              <div key={c} style={{flex: 1, padding: "30px 34px", fontFamily: MONO,
                fontSize: 40, fontWeight: r === 0 || c === 2 ? 700 : 400,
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
    <div style={{borderRadius: 28, border: `2px solid ${P.tertiary}55`,
      background: P.panel || "rgba(8,4,24,0.78)", padding: "44px",
      transform: `scale(${0.97 + progress * 0.05})`}}>
      {lines.map((line, i) => {
        const shown = line.slice(0, Math.max(0, budget));
        budget -= line.length;
        const active = shown.length > 0 && shown.length < line.length;
        const done = line.startsWith("✓");
        return (
          <div key={i} style={{fontFamily: MONO, fontSize: 42, lineHeight: 1.55,
            color: done ? P.success : P.ink, whiteSpace: "pre-wrap", wordBreak: "break-all"}}>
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
    <div style={{display: "flex", flexDirection: "column", gap: 26}}>
      {scene.checklist.slice(0, 3).map((item, i) => {
        const done = i < scene.unlocked;
        const active = scene.activeIndex === i + 1;
        const enter = spring({frame: frame - i * 7, fps: FPS, config: {damping: 15, stiffness: 150}});
        return (
          <div key={i} style={{display: "flex", alignItems: "center", gap: 28,
            padding: "40px 44px", borderRadius: 28,
            border: `3px solid ${active ? P.primary : done ? P.success : "rgba(255,250,240,0.16)"}`,
            background: active ? `${P.primary}1f` : (P.panel || "rgba(8,4,24,0.55)"),
            opacity: done || active ? 1 : 0.45,
            transform: `translateX(${(1 - enter) * 90}px) scale(${active ? 1 + Math.sin(frame * 0.16) * 0.012 : 1})`}}>
            <div style={{fontSize: 52, color: done ? P.success : P.dim}}>{done ? "✓" : active ? "›" : "🔒"}</div>
            <div style={{fontFamily: POPPINS, fontWeight: 800, fontSize: 52, color: P.ink}}>
              {words(item, 5)}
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
    <div style={{display: "flex", flexDirection: "column", alignItems: "center", gap: 54,
      transform: stamp ? `rotate(-4deg) scale(${0.9 + ease(progress * 1.5) * 0.14})` : undefined,
      border: stamp ? `8px solid ${P.primary}` : undefined,
      borderRadius: stamp ? 36 : undefined, padding: stamp ? 48 : undefined}}>
      <div style={{fontFamily: POPPINS, fontWeight: 900, fontSize: 120, color: P.ink,
        textTransform: "uppercase", textAlign: "center", lineHeight: 1.05}}>
        Comment<br /><span style={{color: P.primary}}>{kw}</span>
      </div>
      <div style={{width: pill ? "72%" : "88%", borderRadius: pill ? 999 : variant === "dm-card" ? 36 : 999, border: `3px solid ${P.primary}88`,
        background: P.panel || "rgba(8,4,24,0.75)", padding: "34px 44px", display: "flex",
        justifyContent: "space-between", alignItems: "center"}}>
        <div style={{fontFamily: MONO, fontWeight: 700, fontSize: 52, color: P.ink}}>
          {typed}<span style={{color: P.primary, opacity: frame % 20 < 12 ? 1 : 0}}>▌</span>
        </div>
        <div style={{fontFamily: POPPINS, fontWeight: 800, fontSize: 40,
          color: sent ? P.success : P.dim}}>{sent ? "Sent ✓" : "Post"}</div>
      </div>
      <div style={{fontFamily: F.headline, fontWeight: 600, fontSize: 44, color: P.dim,
        opacity: ease(progress * 2 - 0.8)}}>Free PDF in your DMs. Follow @dataaimentor.</div>
    </div>
  );
};

const Captions: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const P = usePal();
  const ws = scene.narration.split(/\s+/).filter(Boolean);
  if (!ws.length) return null;
  const upto = Math.max(1, Math.ceil(progress * ws.length));
  const shown = ws.slice(Math.max(0, upto - 5), upto);
  return (
    <div style={{position: "absolute", left: 0, right: 0, bottom: 104, display: "flex",
      justifyContent: "center", zIndex: 50, padding: "0 60px"}}>
      <div style={{background: P.theme?.startsWith("light") ? "rgba(255,255,255,0.88)" : "rgba(5,2,16,0.82)",
        borderRadius: 24, padding: "20px 34px",
        fontFamily: POPPINS, fontWeight: 800, fontSize: 42, color: P.ink, textAlign: "center", maxWidth: 880,
        fontStyle: P.theme?.startsWith("light") ? "italic" : "normal",
        boxShadow: P.theme?.startsWith("light") ? "0 12px 36px rgba(26,26,26,0.14)" : undefined}}>
        {shown.map((w, i) => (
          <span key={i} style={{color: i === shown.length - 1 ? P.secondary : P.ink}}>{w} </span>
        ))}
      </div>
    </div>
  );
};

const Frame: React.FC<{children: React.ReactNode; top?: number}> = ({children, top = 300}) => (
  <div style={{position: "absolute", top, left: 84, right: 84, zIndex: 20}}>{children}</div>
);

const TrapScene: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  if (scene.type === "cta") return <Frame top={520}><Cta scene={scene} progress={progress} /></Frame>;
  if (scene.type === "unlock" || scene.type === "payoff")
    return <Frame top={640}><Eyebrow text={scene.kicker} /><div style={{height: 30}} />
      <Headline scene={scene} size={150} /><Sub text={scene.body} /></Frame>;
  if (scene.type === "promise")
    return <Frame><Eyebrow text={scene.kicker} /><div style={{height: 26}} />
      <Headline scene={scene} /><div style={{height: 64}} /><LockedList scene={scene} /></Frame>;
  const useTable = scene.tableRows.length > 0 || scene.type === "hook";
  return <Frame><Eyebrow text={scene.kicker} /><div style={{height: 26}} />
    <Headline scene={scene} /><div style={{height: 70}} />
    {useTable ? <TableActor scene={scene} progress={progress} />
              : <CodeActor scene={scene} progress={progress} />}</Frame>;
};

const ListScene: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const P = usePal();
  if (scene.type === "cta") return <Frame top={520}><Cta scene={scene} progress={progress} /></Frame>;
  if (scene.type === "hook")
    return <Frame top={560}><Eyebrow text={scene.kicker} /><div style={{height: 30}} />
      <Headline scene={scene} size={150} /><Sub text={scene.body} /></Frame>;
  if (scene.type === "promise" || scene.type === "payoff")
    return <Frame><Eyebrow text={scene.kicker} /><div style={{height: 26}} />
      <Headline scene={scene} /><div style={{height: 64}} /><LockedList scene={scene} /></Frame>;
  const sweep = ease(progress * 1.4);
  const name = scene.type === "unlock" ? scene.body : scene.headline;
  return <Frame top={600}><Eyebrow text={scene.kicker} /><div style={{height: 30}} />
    <Headline scene={{...scene, headline: name}} size={140} />
    <div style={{height: 12, borderRadius: 6, marginTop: 44, width: `${sweep * 100}%`,
      background: `linear-gradient(90deg, ${P.primary}, ${P.secondary})`}} />
    {scene.type === "mechanism" && <Sub text={scene.body} />}</Frame>;
};

const SplitScene: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const P = usePal();
  if (scene.type === "cta") return <Frame top={520}><Cta scene={scene} progress={progress} /></Frame>;
  if (scene.type !== "split")
    return <Frame top={560}><Eyebrow text={scene.kicker} /><div style={{height: 30}} />
      <Headline scene={scene} size={132} /><Sub text={scene.body} /></Frame>;
  const left = (scene.terminalLines.find((l) => l.startsWith("L:")) || "L:Alone").slice(2);
  const right = (scene.terminalLines.find((l) => l.startsWith("R:")) || "R:With the system").slice(2);
  const wipe = ease(progress * 1.3);
  return (
    <AbsoluteFill style={{zIndex: 20}}>
      <div style={{position: "absolute", top: 0, left: 0, right: 0, height: "50%",
        background: "rgba(120,120,140,0.16)", display: "flex", flexDirection: "column",
        justifyContent: "center", padding: "0 84px", opacity: 0.8}}>
        <div style={{fontFamily: MONO, fontSize: 34, letterSpacing: 6, color: P.dim}}>BEFORE</div>
        <div style={{fontFamily: POPPINS, fontWeight: 900, fontSize: 104, color: "#b9b9c9",
          textTransform: "uppercase", lineHeight: 1.05}}>{words(left, 4)}</div>
      </div>
      <div style={{position: "absolute", bottom: 0, left: 0, right: 0, height: "50%",
        background: `linear-gradient(160deg, ${P.primary}33, transparent)`,
        display: "flex", flexDirection: "column", justifyContent: "center", padding: "0 84px",
        transform: `translateY(${(1 - wipe) * 260}px)`}}>
        <div style={{fontFamily: MONO, fontSize: 34, letterSpacing: 6, color: P.tertiary}}>AFTER</div>
        <div style={{fontFamily: POPPINS, fontWeight: 900, fontSize: 104, color: P.ink,
          textTransform: "uppercase", lineHeight: 1.05}}>{words(right, 4)}</div>
        <Sub text={scene.body} />
      </div>
      <div style={{position: "absolute", top: "50%", left: "50%", transform: "translate(-50%,-50%)",
        width: 130, height: 130, borderRadius: 65, background: P.primary, color: P.onPrimary,
        display: "flex", alignItems: "center", justifyContent: "center",
        fontFamily: POPPINS, fontWeight: 900, fontSize: 52,
        boxShadow: `0 0 60px ${P.primary}88`}}>VS</div>
    </AbsoluteFill>
  );
};

const KineticScene: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const P = usePal();
  const frame = useCurrentFrame();
  if (scene.type === "cta") return <Frame top={520}><Cta scene={scene} progress={progress} /></Frame>;
  return (
    <AbsoluteFill style={{zIndex: 20}}>
      <div style={{position: "absolute", top: 620, left: -30, fontFamily: POPPINS, fontWeight: 900,
        fontSize: 340, letterSpacing: -10, color: "rgba(255,250,240,0.07)", whiteSpace: "nowrap",
        transform: `translateX(${Math.sin(frame * 0.02) * 40}px)`}}>
        {(scene.ghost || "GO").toUpperCase()}
      </div>
      <Frame top={640}>
        <Eyebrow text={scene.kicker} /><div style={{height: 30}} />
        <Headline scene={scene} size={156} /><Sub text={scene.body} />
        <div style={{marginTop: 50, fontFamily: MONO, fontSize: 36, color: P.secondary}}>
          {scene.checklist.slice(0, Math.max(0, scene.unlocked)).map((c) => `✓ ${words(c, 4)}`).join("   ")}
        </div>
      </Frame>
    </AbsoluteFill>
  );
};

const ScreenScene: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const P = usePal();
  if (scene.type === "cta") return <Frame top={520}><Cta scene={scene} progress={progress} /></Frame>;
  const active = scene.checklist[Math.max(0, (scene.activeIndex || 1) - 1)] || scene.headline;
  return (
    <AbsoluteFill style={{zIndex: 20}}>
      <div style={{position: "absolute", top: 90, left: 0, right: 0, display: "flex", justifyContent: "center"}}>
        <div style={{background: P.panel || "rgba(5,2,16,0.85)", border: `2px solid ${P.primary}77`,
          borderRadius: 999, padding: "22px 44px", fontFamily: POPPINS, fontWeight: 800,
          fontSize: 42, color: P.ink}}>✓ {words(active, 5)}</div>
      </div>
      <Frame top={420}>
        <Headline scene={scene} size={104} /><div style={{height: 64}} />
        {scene.tableRows.length ? <TableActor scene={scene} progress={progress} />
          : <CodeActor scene={scene} progress={progress} />}
      </Frame>
    </AbsoluteFill>
  );
};

const CinematicScene: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const P = usePal();
  const frame = useCurrentFrame();
  if (scene.type === "cta") return <Frame top={520}><Cta scene={scene} progress={progress} /></Frame>;
  return (
    <Frame top={620}>
      <div style={{display: "flex", flexDirection: "column", alignItems: "center", gap: 56}}>
        <div style={{width: 150, height: 150, borderRadius: 44,
          background: `linear-gradient(140deg, ${P.primary}, ${P.tertiary})`,
          transform: `translateY(${Math.sin(frame * 0.08) * 14}px) rotate(${Math.sin(frame * 0.05) * 4}deg)`,
          display: "flex", alignItems: "center", justifyContent: "center",
          fontFamily: POPPINS, fontWeight: 900, fontSize: 76, color: P.onPrimary}}>D</div>
        <Headline scene={scene} size={140} align="center" />
        <Sub text={scene.body} align="center" />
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
  if (scene.type === "cta") return <Frame top={520}><Cta scene={scene} progress={progress} /></Frame>;
  const rise = spring({frame, fps: FPS, config: {damping: 15, stiffness: 110, mass: 0.9}});
  const bob = Math.sin(frame * 0.05) * 12;
  const cards = scene.checklist.slice(0, 3);
  const showCards = (scene.type === "promise" || scene.type === "mechanism") && cards.length > 0;
  return (
    <AbsoluteFill style={{zIndex: 20}}>
      <StageCubes P={P} seed={seed} />
      <PillBadges P={P} handle={handle} category={category} />
      <div style={{position: "absolute", top: 1280, left: "50%",
        transform: "translateX(-50%)", width: 760, height: 190,
        borderRadius: "50%", background: P.stage || "#ddd7cb",
        boxShadow: "inset 0 18px 44px rgba(26,26,26,0.12)"}} />
      <div style={{position: "absolute", top: 560, left: "50%", zIndex: 10,
        transform: `translate(-50%, ${(1 - rise) * 180 + bob}px) ` +
          `perspective(1300px) rotateY(${-16 + Math.sin(frame * 0.035) * 7}deg)`,
        width: 520, height: 700, borderRadius: "18px 36px 36px 18px",
        background: `linear-gradient(155deg, ${P.primary}, ${P.secondary})`,
        boxShadow: "34px 54px 90px rgba(26,26,26,0.30)",
        padding: "64px 56px", display: "flex", flexDirection: "column", gap: 30}}>
        <div style={{position: "absolute", left: 0, top: 0, bottom: 0, width: 34,
          borderRadius: "18px 0 0 18px", background: "rgba(0,0,0,0.22)"}} />
        <div style={{fontFamily: F.mono, fontSize: 30, letterSpacing: 5,
          color: "rgba(255,255,255,0.85)", textTransform: "uppercase"}}>
          {scene.kicker || category || "Data & AI"}</div>
        <div style={{fontFamily: F.headline, fontWeight: 900, fontSize: 76,
          lineHeight: 1.08, color: "#ffffff"}}>
          {words(scene.headline, 7)}</div>
        {scene.keyword ? (
          <div style={{marginTop: "auto", alignSelf: "flex-start",
            fontFamily: F.mono, fontWeight: 700, fontSize: 36, color: "#14532d",
            background: "#dff2e3", borderRadius: 999, padding: "16px 32px"}}>
            Comment {scene.keyword}</div>) : null}
      </div>
      <Frame top={1400}>
        <div style={{display: "inline-block",
          background: `linear-gradient(transparent 58%, ${P.highlight || "#d8c690"} 58%)`,
          padding: "0 14px"}}>
          <Sub text={scene.body} />
        </div>
        {showCards && (
          <div style={{display: "flex", gap: 24, marginTop: 44}}>
            {cards.map((card, i) => {
              const enter = spring({frame: frame - 8 - i * 7, fps: FPS,
                config: {damping: 14, stiffness: 160}});
              const active = scene.activeIndex === i + 1 || i < scene.unlocked;
              return (
                <div key={i} style={{flex: 1, borderRadius: 26, padding: "30px 28px",
                  background: P.panel || "rgba(255,255,255,0.85)",
                  border: `3px solid ${active ? P.primary : "rgba(26,26,26,0.12)"}`,
                  opacity: clamp01(enter * 1.5),
                  transform: `translateY(${(1 - enter) * 90}px)`}}>
                  <div style={{fontFamily: F.mono, fontWeight: 700, fontSize: 34,
                    color: P.primary}}>{String(i + 1).padStart(2, "0")}</div>
                  <div style={{fontFamily: F.headline, fontWeight: 800, fontSize: 38,
                    color: P.ink, marginTop: 12, lineHeight: 1.15}}>
                    {words(card, 4)}</div>
                  <div style={{display: "flex", gap: 10, marginTop: 22}}>
                    {[0, 1, 2].map((d) => (
                      <div key={d} style={{width: 20, height: 20, borderRadius: 10,
                        background: d <= i ? P.secondary : "rgba(26,26,26,0.18)"}} />
                    ))}
                  </div>
                </div>);
            })}
          </div>)}
      </Frame>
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
        <path d="M-40 1500 C 360 900, 720 1300, 1120 500" fill="none"
          stroke={P.tertiary} strokeWidth={7} strokeLinecap="round"
          strokeDasharray={1900} strokeDashoffset={1900 * (1 - e)}
          style={{filter: `drop-shadow(0 0 18px ${P.tertiary})`}} /></svg>;
    case "draw-svg-trace":
      return <svg style={{position: "absolute", inset: 0, zIndex: 30}} viewBox="0 0 1080 1920">
        <rect x={90} y={330} width={900} height={980} rx={44} fill="none"
          stroke={P.secondary} strokeWidth={6} strokeDasharray={3800}
          strokeDashoffset={3800 * (1 - e)} /></svg>;
    case "chart-live-grow":
      return <div style={{position: "absolute", left: 90, right: 90, bottom: 330,
        display: "flex", alignItems: "flex-end", gap: 26, height: 320, zIndex: 30}}>
        {[0.35, 0.55, 0.45, 0.8, 1].map((h, i) => (
          <div key={i} style={{flex: 1, height: `${h * ease(progress * 1.5 - i * 0.12) * 100}%`,
            borderRadius: 18, background: `linear-gradient(180deg, ${P.secondary}, ${P.primary})`}} />))}
      </div>;
    case "gauge-readout": {
      const angle = -120 + e * 240;
      return <div style={{position: "absolute", right: 90, top: 240, width: 300, height: 300,
        borderRadius: "50%", border: `16px solid ${P.primary}66`, zIndex: 30}}>
        <div style={{position: "absolute", left: "50%", top: "50%", width: 12, height: 120,
          background: P.secondary, borderRadius: 6, transformOrigin: "50% 0",
          transform: `translate(-50%,0) rotate(${angle}deg)`}} />
        <div style={{position: "absolute", inset: 0, display: "flex", alignItems: "center",
          justifyContent: "center", fontFamily: MONO, fontWeight: 700, fontSize: 64,
          color: P.ink}}>{Math.round(e * 100)}</div></div>;
    }
    case "cursor-click-proof": {
      const x = 200 + e * 560, y = 1300 - e * 420;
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
          <div style={{width: 520, height: 520, borderRadius: "50%",
            border: `10px solid ${P.secondary}`,
            opacity: 1 - (progress - 0.3) * 3,
            transform: `scale(${0.4 + (progress - 0.3) * 2.4})`}} /></div>) : null;
    case "grain-dissolve-out":
      return <AbsoluteFill style={{zIndex: 45, opacity: progress * 0.5,
        background: "repeating-conic-gradient(rgba(255,255,255,0.16) 0 2deg, transparent 2deg 5deg)",
        mixBlendMode: "overlay"}} />;
    case "countdown-scatter":
      return <div style={{position: "absolute", top: 210, right: 90, zIndex: 30,
        fontFamily: MONO, fontWeight: 700, fontSize: 120, color: P.secondary,
        transform: `rotate(${(1 - e) * -14}deg) scale(${1.6 - e * 0.6})`}}>
        {Math.max(1, 3 - Math.floor(progress * 3))}</div>;
    case "timeline-travel":
      return <div style={{position: "absolute", left: 90, right: 90, bottom: 360, zIndex: 30}}>
        <div style={{height: 10, borderRadius: 5, background: "rgba(255,250,240,0.18)"}}>
          <div style={{height: "100%", width: `${e * 100}%`, borderRadius: 5,
            background: P.tertiary}} /></div>
        <div style={{width: 44, height: 44, borderRadius: 22, background: P.secondary,
          marginTop: -27, marginLeft: `calc(${e * 100}% - 22px)`}} /></div>;
    case "chip-select-blackout":
      return <div style={{position: "absolute", top: 230, left: 0, right: 0, zIndex: 30,
        display: "flex", justifyContent: "center", gap: 22}}>
        {["A", "B", "C"].map((c, i) => (
          <div key={c} style={{padding: "20px 46px", borderRadius: 999,
            fontFamily: MONO, fontWeight: 700, fontSize: 44,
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
    case "crash-zoom-hook": return `scale(${1.32 - spr * 0.32})`;
    case "crash-zoom-punch": return `scale(${1 + Math.sin(Math.min(1, progress * 2.4) * Math.PI) * 0.22})`;
    case "letterspace-materialize": return `scale(${0.94 + e * 0.06})`;
    case "orbit-title-open": return `perspective(1200px) rotateY(${(1 - e) * 38}deg) scale(${0.9 + e * 0.1})`;
    case "blur-slide-words": return `translateX(${(1 - e) * 160}px)`;
    case "gradient-word-sweep": return `scale(${0.98 + progress * 0.05})`;
    case "flying-words-assemble": return `translateY(${(1 - spr) * 220}px) rotate(${(1 - spr) * -5}deg)`;
    case "countdown-scatter": return `scale(${1 + Math.sin(progress * Math.PI * 3) * 0.03})`;
    case "deck-deal-flyin": return `translateX(${(1 - spr) * 700}px) rotate(${(1 - spr) * 9}deg)`;
    case "card-stack-fan": return `perspective(1100px) rotateY(${(1 - e) * -24}deg) rotate(${(1 - e) * 4}deg)`;
    case "row-embed-slide": return `translateY(${(1 - e) * 180}px)`;
    case "draw-svg-trace": return `scale(${0.96 + e * 0.06})`;
    case "card-flip-reveal": return `perspective(1200px) rotateY(${(1 - e) * 92}deg)`;
    case "bottom-push-wipe": return `translateY(${(1 - e) * 520}px)`;
    case "circle-iris-match": return `scale(${0.82 + e * 0.2})`;
    case "gradient-wipe": return `translateX(${(1 - e) * -240}px)`;
    case "depth-layer-drift": return `translate(${Math.sin(frame * 0.03) * 26}px, ${Math.cos(frame * 0.025) * 20}px) scale(1.05)`;
    case "tilt-glide": return `perspective(1200px) rotateX(${(1 - e) * 14}deg) rotateY(${(1 - e) * -10}deg) translateY(${(1 - e) * 90}px)`;
    case "overhead-tour": return `scale(${1.12 - progress * 0.1}) translateY(${progress * -40}px)`;
    case "chart-live-grow": return `translateY(${(1 - e) * 70}px)`;
    case "gauge-readout": return `scale(${0.97 + progress * 0.04})`;
    case "before-after-scrub": return `translateX(${(progress - 0.5) * 90}px)`;
    case "timeline-travel": return `translateX(${(0.5 - progress) * 120}px) scale(1.04)`;
    case "glow-flyline": return `scale(${0.98 + progress * 0.05})`;
    case "impact-feedback": {
      const hit = progress > 0.3 && progress < 0.5 ? Math.sin(frame * 2.4) * 9 : 0;
      return `translate(${hit}px, ${-hit}px) scale(${1 + (progress > 0.3 ? 0.03 : 0)})`;
    }
    case "aurora-bg-flip": return `scale(${1.03 + Math.sin(frame * 0.04) * 0.02})`;
    case "cursor-click-proof": return `scale(${1 + (progress > 0.72 ? 0.025 : 0)})`;
    case "chip-select-blackout": return `scale(${0.98 + e * 0.03})`;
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
  const base: React.CSSProperties = {
    position: "absolute", right: 76, bottom: 330, width: 104, height: 104,
    zIndex: 38, display: "flex", alignItems: "center", justifyContent: "center",
    fontFamily: POPPINS, fontWeight: 900, fontSize: 54, color: P.onPrimary,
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
      background: `linear-gradient(170deg, ${P.base2}, ${P.base} 65%)`,
      display: "flex", flexDirection: "column", alignItems: "center",
      justifyContent: "center", padding: "0 84px", gap: 48}}>
      <img src={logo} style={{width: 240, height: 240, borderRadius: 56,
        objectFit: "cover", boxShadow: `0 24px 80px ${P.primary}55`}} />
      <Headline scene={scene} size={128} align="center" />
      {scene.keyword ? (
        <div style={{fontFamily: F.mono, fontWeight: 700, fontSize: 42,
          color: P.onPrimary, background: P.secondary, borderRadius: 999,
          padding: "20px 44px"}}>Comment {scene.keyword} · free PDF</div>) : null}
      <div style={{fontFamily: F.mono, fontSize: 34, color: P.dim}}>{handle}</div>
    </AbsoluteFill>
  );
};

const Outro: React.FC<{handle: string}> = ({handle}) => {
  const P = usePal(); const F = useFonts();
  const frame = useCurrentFrame();
  const enter = ease(frame / 12);
  const actions: Array<[string, string]> = [["♥", "Like"], ["💬", "Comment"], ["↗", "Share"]];
  return (
    <AbsoluteFill style={{zIndex: 60, opacity: enter,
      background: `linear-gradient(170deg, ${P.base2}f2, ${P.base}f5 65%)`,
      display: "flex", flexDirection: "column", alignItems: "center",
      justifyContent: "center", padding: "0 84px", gap: 52}}>
      <img src={logo} style={{width: 280, height: 280, borderRadius: 64,
        objectFit: "cover", boxShadow: `0 24px 80px ${P.primary}55`,
        transform: `scale(${0.9 + enter * 0.1})`}} />
      <div style={{display: "flex", gap: 72}}>
        {actions.map(([icon, label], i) => {
          const pop = spring({frame: frame - 6 - i * 6, fps: FPS,
            config: {damping: 12, stiffness: 200}});
          return (
            <div key={label} style={{display: "flex", flexDirection: "column",
              alignItems: "center", gap: 14, transform: `scale(${pop})`}}>
              <div style={{fontSize: 92, color: P.primary}}>{icon}</div>
              <div style={{fontFamily: F.headline, fontWeight: 800, fontSize: 40,
                color: P.ink}}>{label}</div>
            </div>);
        })}
      </div>
      <div style={{fontFamily: F.headline, fontWeight: 900, fontSize: 64,
        color: P.ink, textAlign: "center", lineHeight: 1.15, maxWidth: 900}}>
        Follow <span style={{color: P.primary}}>{handle}</span><br />
        for Data &amp; AI learning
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
  return (
    <AbsoluteFill style={{opacity: visibility}}>
      <Background accent={scene.type === "cta" ? P.secondary : P.primary} />
      <div style={{position: "absolute", inset: 0,
        transform: recipeTransform(scene.recipe || "", frame, progress),
        filter: recipeFilter(scene.recipe || "", progress),
        transformOrigin: layout === "offset-right" ? "62% 45%"
          : layout === "bottom-third" ? "50% 68%"
          : layout === "top-heavy" ? "50% 28%" : "50% 45%"}}>
        {format !== "manual" && stickerPack !== "pill-badges" && (
          <div style={{position: "absolute", top: 56, left: 72, zIndex: 40,
            fontFamily: MONO, fontSize: 30, color: P.dim}}>{handle}</div>)}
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
        <Mascot kind={mascot} />
        <Captions scene={scene} progress={progress} />
      </div>
    </AbsoluteFill>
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
            <Outro handle={handle} />
          </Sequence>) : null}
      </AbsoluteFill>
    </CtaCtx.Provider>
    </FontCtx.Provider>
    </Ctx.Provider>
  );
};
