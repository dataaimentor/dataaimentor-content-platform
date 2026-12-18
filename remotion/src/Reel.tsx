import React from "react";
import {AbsoluteFill, Easing, Sequence, spring, useCurrentFrame} from "remotion";
import {FPS, ReelProps, Scene} from "./types";
import {MONO, POPPINS} from "./fonts";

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

type Palette = {base: string; base2: string; primary: string; secondary: string;
  tertiary: string; ink: string; dim: string; success: string; danger: string; onPrimary: string};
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
};
const ARCHETYPE_PALETTE: Record<string, string> = {
  opportunity_alert: "berry", opportunity_card: "berry", roadmap: "berry", roadmap_series: "berry",
  handbook_carousel: "royal", free_list: "royal", community_prompt: "royal",
  oss_tool_showcase: "ocean", curiosity: "ocean", curiosity_reel: "ocean", day_series: "ocean",
  contrarian_benchmark: "sunset", motion_tutorial: "sunset", interview_trap: "sunset",
  result_first: "sunset", system_vs: "sunset",
};
type Format = "trap" | "list" | "split" | "kinetic" | "screen" | "cinematic";
const ARCHETYPE_FORMAT: Record<string, Format> = {
  interview_trap: "trap", motion_tutorial: "trap", contrarian_benchmark: "trap",
  oss_tool_showcase: "list", free_list: "list", roadmap: "list", roadmap_series: "list",
  handbook_carousel: "list", system_vs: "split",
  opportunity_alert: "kinetic", opportunity_card: "kinetic",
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
const usePal = () => React.useContext(Ctx);
const clamp01 = (v: number) => Math.max(0, Math.min(1, v));
const ease = (v: number) => Easing.out(Easing.cubic)(clamp01(v));
const words = (s: string, max: number) => s.split(/\s+/).filter(Boolean).slice(0, max).join(" ");

const Background: React.FC<{accent: string}> = ({accent}) => {
  const P = usePal();
  const frame = useCurrentFrame();
  const t = frame / FPS;
  return (
    <AbsoluteFill style={{background: `linear-gradient(170deg, ${P.base2}, ${P.base} 60%, #070313)`, overflow: "hidden"}}>
      <div style={{position: "absolute", width: 1100, height: 1100,
        left: 540 + Math.sin(t * 0.6) * 200 - 550, top: 760 + Math.cos(t * 0.5) * 240 - 550,
        borderRadius: "50%", background: `radial-gradient(circle, ${accent}2e, transparent 62%)`}} />
    </AbsoluteFill>
  );
};

const Eyebrow: React.FC<{text: string}> = ({text}) => {
  const P = usePal();
  const frame = useCurrentFrame();
  if (!text) return null;
  return <div style={{fontFamily: MONO, fontWeight: 700, fontSize: 30, letterSpacing: 7,
    color: P.tertiary, textTransform: "uppercase", opacity: ease(frame / 12)}}>{text}</div>;
};

const Headline: React.FC<{scene: Scene; size?: number; align?: "left" | "center"}> =
({scene, size, align = "left"}) => {
  const P = usePal();
  const frame = useCurrentFrame();
  const ws = words(scene.headline, 9).split(/\s+/).filter(Boolean);
  const fs = size || (scene.headline.length > 30 ? 92 : scene.headline.length > 18 ? 116 : 144);
  const emphasis = new Set(scene.emphasis.map((w) => w.toLowerCase()));
  return (
    <div style={{fontFamily: POPPINS, fontWeight: 900, fontSize: fs, lineHeight: 1.05,
      color: P.ink, textTransform: "uppercase", textAlign: align}}>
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
  const P = usePal();
  const frame = useCurrentFrame();
  if (!text) return null;
  const e = ease(frame / 16 - 0.3);
  return <div style={{fontFamily: POPPINS, fontWeight: 600, fontSize: 44, color: P.dim,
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
      background: "rgba(8,4,24,0.72)", transform: `scale(${0.97 + progress * 0.05})`}}>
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
      background: "rgba(8,4,24,0.78)", padding: "44px",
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
            background: active ? `${P.primary}1f` : "rgba(8,4,24,0.55)",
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
  const P = usePal();
  const frame = useCurrentFrame();
  const kw = scene.keyword || words(scene.headline, 2).replace(/comment/i, "").trim();
  const typed = kw.slice(0, Math.floor(ease(progress * 1.6) * kw.length));
  const sent = progress > 0.62;
  return (
    <div style={{display: "flex", flexDirection: "column", alignItems: "center", gap: 54}}>
      <div style={{fontFamily: POPPINS, fontWeight: 900, fontSize: 120, color: P.ink,
        textTransform: "uppercase", textAlign: "center", lineHeight: 1.05}}>
        Comment<br /><span style={{color: P.primary}}>{kw}</span>
      </div>
      <div style={{width: "88%", borderRadius: 999, border: `3px solid ${P.primary}88`,
        background: "rgba(8,4,24,0.75)", padding: "34px 44px", display: "flex",
        justifyContent: "space-between", alignItems: "center"}}>
        <div style={{fontFamily: MONO, fontWeight: 700, fontSize: 52, color: P.ink}}>
          {typed}<span style={{color: P.primary, opacity: frame % 20 < 12 ? 1 : 0}}>▌</span>
        </div>
        <div style={{fontFamily: POPPINS, fontWeight: 800, fontSize: 40,
          color: sent ? P.success : P.dim}}>{sent ? "Sent ✓" : "Post"}</div>
      </div>
      <div style={{fontFamily: POPPINS, fontWeight: 600, fontSize: 44, color: P.dim,
        opacity: ease(progress * 2 - 0.8)}}>Free PDF in your DMs. Follow @dataaimentor.</div>
    </div>
  );
};

const Captions: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const P = usePal();
  const ws = scene.narration.split(/\s+/).filter(Boolean);
  if (!ws.length) return null;
  const upto = Math.max(1, Math.ceil(progress * ws.length));
  const shown = ws.slice(Math.max(0, upto - 6), upto);
  return (
    <div style={{position: "absolute", left: 0, right: 0, bottom: 150, display: "flex",
      justifyContent: "center", zIndex: 50, padding: "0 60px"}}>
      <div style={{background: "rgba(5,2,16,0.82)", borderRadius: 24, padding: "20px 34px",
        fontFamily: POPPINS, fontWeight: 800, fontSize: 46, color: P.ink, textAlign: "center"}}>
        {shown.map((w, i) => (
          <span key={i} style={{color: i === shown.length - 1 ? P.secondary : P.ink}}>{w} </span>
        ))}
      </div>
    </div>
  );
};

const Frame: React.FC<{children: React.ReactNode; top?: number}> = ({children, top = 300}) => (
  <div style={{position: "absolute", top, left: 72, right: 72, zIndex: 20}}>{children}</div>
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
        <div style={{background: "rgba(5,2,16,0.85)", border: `2px solid ${P.primary}77`,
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

const SceneView: React.FC<{scene: Scene; format: Format; handle: string}> =
({scene, format, handle}) => {
  const P = usePal();
  const frame = useCurrentFrame();
  const duration = Math.round(scene.durationSec * FPS);
  const progress = clamp01(frame / Math.max(1, duration - 1));
  const visibility = Math.min(ease(frame / 8), ease((duration - frame) / 8));
  return (
    <AbsoluteFill style={{opacity: visibility}}>
      <Background accent={scene.type === "cta" ? P.secondary : P.primary} />
      <div style={{position: "absolute", inset: 0,
        transform: `scale(${1 + progress * 0.04})`, transformOrigin: "50% 45%"}}>
        <div style={{position: "absolute", top: 56, left: 72, zIndex: 40,
          fontFamily: MONO, fontSize: 30, color: P.dim}}>{handle}</div>
        {format === "trap" && <TrapScene scene={scene} progress={progress} />}
        {format === "list" && <ListScene scene={scene} progress={progress} />}
        {format === "split" && <SplitScene scene={scene} progress={progress} />}
        {format === "kinetic" && <KineticScene scene={scene} progress={progress} />}
        {format === "screen" && <ScreenScene scene={scene} progress={progress} />}
        {format === "cinematic" && <CinematicScene scene={scene} progress={progress} />}
        <Captions scene={scene} progress={progress} />
      </div>
    </AbsoluteFill>
  );
};

export const Reel: React.FC<ReelProps> = ({scenes, handle, topic, archetype}) => {
  const palette = paletteFor(archetype || "", topic || "");
  const format = formatFor(archetype || "");
  let cursor = 0;
  return (
    <Ctx.Provider value={palette}>
      <AbsoluteFill style={{background: palette.base}}>
        {scenes.map((scene, i) => {
          const duration = Math.round(scene.durationSec * FPS);
          const from = cursor;
          cursor += duration;
          return (
            <Sequence key={i} from={from} durationInFrames={duration} name={scene.type}>
              <SceneView scene={scene} format={format} handle={handle} />
            </Sequence>
          );
        })}
      </AbsoluteFill>
    </Ctx.Provider>
  );
};
