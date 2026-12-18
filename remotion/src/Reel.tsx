import React from "react";
import {
  AbsoluteFill,
  Easing,
  Sequence,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import {FPS, ReelProps, Scene} from "./types";
import {MONO, POPPINS} from "./fonts";

const LIME = "#2bff88";
const CYAN = "#38e1ff";
const RED = "#ff4757";
const AMBER = "#ffb020";
const INK = "#f4fff8";
const DIM = "rgba(244,255,248,0.55)";
const PANEL = "rgba(10,22,16,0.92)";
const LINE = "rgba(43,255,136,0.35)";

// Deterministic pseudo-random so every render is identical.
const rand = (seed: number) => {
  const x = Math.sin(seed * 127.1 + 311.7) * 43758.5453;
  return x - Math.floor(x);
};
const clamp01 = (v: number) => Math.max(0, Math.min(1, v));
const ease = (v: number) => Easing.out(Easing.cubic)(clamp01(v));

/* ---------------- background: glow, moving grid, particles, ghost word --- */
const Background: React.FC<{ghost: string; accent: string}> = ({ghost, accent}) => {
  const frame = useCurrentFrame();
  const t = frame / FPS;
  const glowX = 540 + Math.sin(t * 0.7) * 260;
  const glowY = 620 + Math.cos(t * 0.55) * 300;
  const pulse = 0.75 + Math.sin(t * 2.4) * 0.25;
  return (
    <AbsoluteFill style={{background: "#040805", overflow: "hidden"}}>
      <div
        style={{
          position: "absolute",
          width: 1300,
          height: 1300,
          left: glowX - 650,
          top: glowY - 650,
          borderRadius: "50%",
          background: `radial-gradient(circle, ${accent}33 0%, transparent 62%)`,
          opacity: pulse,
        }}
      />
      <div
        style={{
          position: "absolute",
          inset: -120,
          backgroundImage:
            "radial-gradient(rgba(244,255,248,0.13) 2px, transparent 2px)",
          backgroundSize: "56px 56px",
          transform: `translate(${(frame * 0.6) % 56}px, ${(frame * 0.35) % 56}px)`,
        }}
      />
      {Array.from({length: 26}).map((_, i) => {
        const speed = 26 + rand(i) * 60;
        const y = 1980 - ((frame * speed) / FPS + rand(i + 50) * 1980) % 2100;
        const x = rand(i + 100) * 1080 + Math.sin(t * (0.6 + rand(i)) + i) * 34;
        const s = 3 + rand(i + 200) * 7;
        return (
          <div
            key={i}
            style={{
              position: "absolute",
              left: x,
              top: y,
              width: s,
              height: s,
              borderRadius: s,
              background: i % 4 === 0 ? CYAN : LIME,
              opacity: 0.25 + rand(i + 300) * 0.55,
              boxShadow: `0 0 ${s * 3}px ${i % 4 === 0 ? CYAN : LIME}`,
            }}
          />
        );
      })}
      <div
        style={{
          position: "absolute",
          top: 760 + Math.sin(t * 0.5) * 26,
          left: -40 + Math.sin(t * 0.33) * 60,
          fontFamily: POPPINS,
          fontWeight: 900,
          fontSize: 300,
          letterSpacing: -8,
          color: "rgba(244,255,248,0.055)",
          whiteSpace: "nowrap",
        }}
      >
        {ghost}
      </div>
      <div
        style={{
          position: "absolute",
          inset: 0,
          background:
            "linear-gradient(180deg, rgba(0,0,0,0.55), transparent 22%, transparent 72%, rgba(0,0,0,0.72))",
        }}
      />
    </AbsoluteFill>
  );
};

/* ---------------- mascot: pixel bot walking across the frame ------------ */
const Mascot: React.FC<{progress: number; sceneIndex: number}> = ({
  progress,
  sceneIndex,
}) => {
  const frame = useCurrentFrame();
  const walk = sceneIndex % 2 === 0 ? progress : 1 - progress;
  const x = 70 + walk * 820;
  const bob = Math.abs(Math.sin(frame * 0.55)) * 16;
  const legSwing = Math.sin(frame * 0.55) * 26;
  const blink = frame % 110 > 102 ? 0.12 : 1;
  const flip = sceneIndex % 2 === 0 ? 1 : -1;
  return (
    <div
      style={{
        position: "absolute",
        left: x,
        bottom: 318 - bob,
        width: 92,
        height: 112,
        transform: `scaleX(${flip})`,
        zIndex: 30,
        filter: "drop-shadow(0 14px 22px rgba(0,0,0,0.65))",
      }}
    >
      <div style={{position: "absolute", left: 43, top: -26, width: 6, height: 28, background: LIME}} />
      <div
        style={{
          position: "absolute",
          left: 34,
          top: -44,
          width: 24,
          height: 24,
          borderRadius: 12,
          background: frame % 30 < 15 ? LIME : CYAN,
          boxShadow: `0 0 26px ${LIME}`,
        }}
      />
      <div
        style={{
          position: "absolute",
          inset: "0 0 26px 0",
          borderRadius: 20,
          background: "linear-gradient(160deg,#123524,#07130c)",
          border: `3px solid ${LIME}`,
        }}
      >
        <div style={{position: "absolute", left: 20, top: 30, width: 16, height: 22 * blink, borderRadius: 8, background: LIME}} />
        <div style={{position: "absolute", right: 20, top: 30, width: 16, height: 22 * blink, borderRadius: 8, background: LIME}} />
        <div style={{position: "absolute", left: 32, top: 62, width: 28, height: 6, borderRadius: 3, background: CYAN}} />
      </div>
      <div style={{position: "absolute", left: 14, bottom: 0, width: 16, height: 34, borderRadius: 8, background: LIME, transform: `rotate(${legSwing}deg)`, transformOrigin: "top center"}} />
      <div style={{position: "absolute", right: 14, bottom: 0, width: 16, height: 34, borderRadius: 8, background: CYAN, transform: `rotate(${-legSwing}deg)`, transformOrigin: "top center"}} />
    </div>
  );
};

/* ---------------- persistent chrome: brand, checklist, progress --------- */
const Chrome: React.FC<{
  scene: Scene;
  progress: number;
  globalProgress: number;
  handle: string;
}> = ({scene, progress, globalProgress, handle}) => {
  const frame = useCurrentFrame();
  const total = Math.max(1, scene.checklist.length);
  return (
    <div style={{position: "absolute", top: 0, left: 0, right: 0, zIndex: 40, padding: "44px 56px 0"}}>
      <div style={{height: 10, borderRadius: 5, background: "rgba(244,255,248,0.14)", overflow: "hidden"}}>
        <div
          style={{
            height: "100%",
            width: `${globalProgress * 100}%`,
            background: `linear-gradient(90deg, ${CYAN}, ${LIME})`,
            boxShadow: `0 0 18px ${LIME}`,
          }}
        />
      </div>
      <div style={{display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 26}}>
        <div style={{display: "flex", alignItems: "center", gap: 16}}>
          <div
            style={{
              width: 58,
              height: 58,
              borderRadius: 18,
              background: `linear-gradient(140deg, ${LIME}, ${CYAN})`,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              fontFamily: POPPINS,
              fontWeight: 900,
              fontSize: 30,
              color: "#04120a",
              transform: `rotate(${Math.sin(frame * 0.08) * 5}deg)`,
            }}
          >
            D
          </div>
          <div>
            <div style={{fontFamily: POPPINS, fontWeight: 800, fontSize: 34, color: INK, lineHeight: 1.05}}>
              Data AI Mentor
            </div>
            <div style={{fontFamily: MONO, fontSize: 25, color: DIM}}>{handle}</div>
          </div>
        </div>
        <div
          style={{
            fontFamily: MONO,
            fontWeight: 700,
            fontSize: 34,
            color: "#04120a",
            background: LIME,
            borderRadius: 999,
            padding: "8px 26px",
            boxShadow: `0 0 ${18 + Math.sin(frame * 0.2) * 8}px ${LIME}88`,
          }}
        >
          {scene.unlocked}/{total}
        </div>
      </div>
      <div style={{marginTop: 30, display: "flex", flexDirection: "column", gap: 12}}>
        {scene.checklist.map((item, i) => {
          const done = i < scene.unlocked;
          const active = scene.activeIndex === i + 1;
          const tickPop = active ? ease(progress * 2.2) : done ? 1 : 0;
          const slide = interpolate(ease(progress * 1.6 - i * 0.08), [0, 1], [46, 0]);
          return (
            <div
              key={i}
              style={{
                display: "flex",
                alignItems: "center",
                gap: 18,
                padding: "15px 24px",
                borderRadius: 20,
                background: active ? "rgba(43,255,136,0.16)" : "rgba(8,18,12,0.72)",
                border: `2px solid ${active ? LIME : done ? "rgba(43,255,136,0.45)" : "rgba(244,255,248,0.14)"}`,
                opacity: done || active ? 1 : 0.5,
                transform: `translateX(${slide}px) scale(${active ? 1 + Math.sin(frame * 0.18) * 0.012 : 1})`,
                boxShadow: active ? `0 0 34px ${LIME}55` : "none",
              }}
            >
              <div
                style={{
                  width: 42,
                  height: 42,
                  borderRadius: 13,
                  flexShrink: 0,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  fontFamily: MONO,
                  fontWeight: 700,
                  fontSize: 26,
                  color: done ? "#04120a" : DIM,
                  background: done ? LIME : "rgba(244,255,248,0.10)",
                  transform: `scale(${done ? 0.6 + tickPop * 0.55 : 1}) rotate(${done ? (1 - tickPop) * -24 : 0}deg)`,
                }}
              >
                {done ? "✓" : `0${i + 1}`}
              </div>
              <div style={{fontFamily: POPPINS, fontWeight: 700, fontSize: 33, color: INK}}>
                {item}
              </div>
              {active && (
                <div style={{marginLeft: "auto", fontFamily: MONO, fontSize: 24, color: LIME}}>
                  {Math.round(clamp01(progress) * 100)}%
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};

/* ---------------- headline: word springs with highlight sweep ------------ */
const Headline: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const frame = useCurrentFrame();
  const words = scene.headline.split(/\s+/).filter(Boolean);
  const size = scene.headline.length > 34 ? 86 : scene.headline.length > 22 ? 102 : 124;
  const emphasis = new Set(scene.emphasis.map((w) => w.toLowerCase()));
  return (
    <div>
      <div
        style={{
          fontFamily: MONO,
          fontWeight: 700,
          fontSize: 30,
          letterSpacing: 6,
          color: CYAN,
          textTransform: "uppercase",
          opacity: ease(progress * 4),
          transform: `translateY(${(1 - ease(progress * 4)) * 24}px)`,
        }}
      >
        {scene.kicker}
      </div>
      <div style={{fontFamily: POPPINS, fontWeight: 900, fontSize: size, lineHeight: 1.04, color: INK, marginTop: 14, textTransform: "uppercase"}}>
        {words.map((word, i) => {
          const s = spring({frame: frame - i * 4, fps: FPS, config: {damping: 13, stiffness: 190, mass: 0.7}});
          const hot = emphasis.has(word.replace(/[^A-Za-z0-9]/g, "").toLowerCase()) || /\d/.test(word);
          return (
            <span
              key={i}
              style={{
                display: "inline-block",
                marginRight: "0.24em",
                color: hot ? LIME : INK,
                opacity: clamp01(s * 1.4),
                transform: `translateY(${(1 - s) * 90}px) scale(${0.7 + s * 0.3}) rotate(${(1 - s) * -5}deg)`,
                textShadow: hot ? `0 0 34px ${LIME}77` : "0 6px 30px rgba(0,0,0,0.55)",
              }}
            >
              {word}
            </span>
          );
        })}
      </div>
      {scene.body && scene.type !== "mechanism" && (
        <div
          style={{
            fontFamily: POPPINS,
            fontWeight: 600,
            fontSize: 40,
            color: DIM,
            marginTop: 20,
            opacity: ease(progress * 3 - 0.35),
            transform: `translateY(${(1 - ease(progress * 3 - 0.35)) * 30}px)`,
          }}
        >
          {scene.body}
        </div>
      )}
    </div>
  );
};

/* ---------------- panels -------------------------------------------------- */
const PanelShell: React.FC<{
  title: string;
  progress: number;
  tilt?: number;
  children: React.ReactNode;
}> = ({title, progress, tilt = 1, children}) => {
  const frame = useCurrentFrame();
  const enter = spring({frame, fps: FPS, config: {damping: 16, stiffness: 130}});
  const scanX = ((frame * 9) % 1250) - 140;
  return (
    <div style={{perspective: 1400}}>
      <div
        style={{
          position: "relative",
          borderRadius: 30,
          background: PANEL,
          border: `2px solid ${LINE}`,
          boxShadow: "0 44px 90px rgba(0,0,0,0.62), inset 0 1px 0 rgba(255,255,255,0.08)",
          overflow: "hidden",
          opacity: clamp01(enter * 1.5),
          transform: `translateY(${(1 - enter) * 190}px) rotateX(${(1 - enter) * 16 * tilt + Math.sin(frame * 0.045) * 1.6}deg) rotateY(${Math.sin(frame * 0.037) * 2.4 * tilt}deg) scale(${0.92 + enter * 0.08 + progress * 0.03})`,
        }}
      >
        <div style={{display: "flex", alignItems: "center", gap: 12, padding: "22px 30px", borderBottom: "2px solid rgba(244,255,248,0.09)"}}>
          {[RED, AMBER, LIME].map((c, i) => (
            <div key={i} style={{width: 20, height: 20, borderRadius: 10, background: c, opacity: 0.55 + Math.sin(frame * 0.22 + i * 2) * 0.45}} />
          ))}
          <div style={{fontFamily: MONO, fontSize: 27, color: DIM, marginLeft: 12}}>{title}</div>
          <div style={{marginLeft: "auto", fontFamily: MONO, fontSize: 24, color: LIME}}>
            ● LIVE {String(Math.floor(frame / FPS)).padStart(2, "0")}:{String(frame % FPS).padStart(2, "0")}
          </div>
        </div>
        <div style={{padding: "34px 36px 40px", position: "relative"}}>{children}</div>
        <div
          style={{
            position: "absolute",
            top: 0,
            bottom: 0,
            left: scanX,
            width: 90,
            background: `linear-gradient(90deg, transparent, ${LIME}14, transparent)`,
            pointerEvents: "none",
          }}
        />
      </div>
    </div>
  );
};

const Waveform: React.FC<{color: string; bars?: number; height?: number}> = ({
  color,
  bars = 42,
  height = 120,
}) => {
  const frame = useCurrentFrame();
  return (
    <div style={{display: "flex", alignItems: "center", gap: 7, height}}>
      {Array.from({length: bars}).map((_, i) => {
        const h = 14 + Math.abs(Math.sin(frame * 0.16 + i * 0.62)) * (height - 22) * (0.45 + rand(i) * 0.55);
        return (
          <div
            key={i}
            style={{
              flex: 1,
              height: h,
              borderRadius: 6,
              background: color,
              opacity: 0.45 + Math.abs(Math.sin(frame * 0.16 + i * 0.62)) * 0.55,
              boxShadow: `0 0 14px ${color}66`,
            }}
          />
        );
      })}
    </div>
  );
};

const HookPanel: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const frame = useCurrentFrame();
  const rows = ["partition_041  98.2 GB", "partition_042   0.4 GB", "executor lost  OOM killed"];
  return (
    <PanelShell title="spark-ui · executors" progress={progress}>
      <div style={{display: "flex", justifyContent: "space-between", alignItems: "center"}}>
        <div style={{fontFamily: MONO, fontWeight: 700, fontSize: 34, color: RED}}>
          ⚠ CLIPPING · OOM
        </div>
        <div style={{fontFamily: MONO, fontSize: 30, color: AMBER}}>
          heap {Math.min(99, Math.round(62 + progress * 44))}%
        </div>
      </div>
      <div style={{marginTop: 26}}>
        <Waveform color={RED} />
      </div>
      <div style={{marginTop: 30, display: "flex", flexDirection: "column", gap: 14}}>
        {rows.map((row, i) => {
          const drop = spring({frame: frame - 14 - i * 12, fps: FPS, config: {damping: 11, stiffness: 150}});
          return (
            <div
              key={i}
              style={{
                fontFamily: MONO,
                fontSize: 32,
                color: i === 2 ? RED : INK,
                background: "rgba(255,71,87,0.10)",
                border: "2px solid rgba(255,71,87,0.35)",
                borderRadius: 16,
                padding: "16px 24px",
                opacity: clamp01(drop * 1.6),
                transform: `translateY(${(1 - drop) * -130}px) rotate(${(1 - drop) * (i % 2 ? 3 : -3)}deg)`,
              }}
            >
              {row}
            </div>
          );
        })}
      </div>
      <div style={{marginTop: 28, fontFamily: MONO, fontSize: 27, color: DIM}}>
        spill_to_disk = {Math.round(progress * 4812).toLocaleString()} MB · gc_pause 8.4s
      </div>
    </PanelShell>
  );
};

const PromisePanel: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const frame = useCurrentFrame();
  return (
    <PanelShell title="unlock_queue · 3 items" progress={progress}>
      <div style={{display: "flex", flexDirection: "column", gap: 18}}>
        {scene.checklist.map((item, i) => {
          const enter = spring({frame: frame - i * 9, fps: FPS, config: {damping: 13, stiffness: 170}});
          const shake = Math.sin(frame * 0.5 + i * 2) * (progress > 0.55 ? 3 : 0);
          return (
            <div
              key={i}
              style={{
                display: "flex",
                alignItems: "center",
                gap: 22,
                padding: "26px 30px",
                borderRadius: 22,
                background: "rgba(244,255,248,0.05)",
                border: "2px dashed rgba(244,255,248,0.28)",
                opacity: clamp01(enter * 1.5),
                transform: `translateX(${(1 - enter) * 320 + shake}px)`,
              }}
            >
              <div style={{fontSize: 46}}>🔒</div>
              <div style={{fontFamily: POPPINS, fontWeight: 800, fontSize: 40, color: INK}}>
                0{i + 1} · {item}
              </div>
              <div style={{marginLeft: "auto", fontFamily: MONO, fontSize: 26, color: AMBER}}>LOCKED</div>
            </div>
          );
        })}
      </div>
      <div style={{display: "flex", gap: 12, marginTop: 34}}>
        {[0, 1, 2].map((i) => (
          <div key={i} style={{flex: 1, height: 16, borderRadius: 8, background: "rgba(244,255,248,0.14)", overflow: "hidden"}}>
            <div style={{height: "100%", width: `${clamp01(progress * 3 - i) * 22}%`, background: AMBER}} />
          </div>
        ))}
      </div>
      <div style={{fontFamily: MONO, fontSize: 28, color: DIM, marginTop: 18}}>
        UNLOCKED 0/3 · keep watching
      </div>
    </PanelShell>
  );
};

const UnlockPanel: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const frame = useCurrentFrame();
  const pop = spring({frame, fps: FPS, config: {damping: 9, stiffness: 160}});
  return (
    <div style={{position: "relative", height: 560, display: "flex", alignItems: "center", justifyContent: "center"}}>
      {Array.from({length: 34}).map((_, i) => {
        const angle = rand(i + 7) * Math.PI * 2;
        const dist = ease(progress * 1.7) * (240 + rand(i) * 340);
        return (
          <div
            key={i}
            style={{
              position: "absolute",
              left: 470 + Math.cos(angle) * dist,
              top: 260 + Math.sin(angle) * dist * 0.72 + progress * progress * 130,
              width: 10 + rand(i + 3) * 14,
              height: 10 + rand(i + 3) * 14,
              borderRadius: i % 3 ? 4 : 999,
              background: [LIME, CYAN, AMBER][i % 3],
              opacity: 1 - progress * 0.75,
              transform: `rotate(${frame * (2 + rand(i) * 5)}deg)`,
            }}
          />
        );
      })}
      <div
        style={{
          width: 430,
          height: 430,
          borderRadius: 999,
          background: `radial-gradient(circle at 35% 30%, ${LIME}, #0a7a43)`,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          fontSize: 250,
          fontWeight: 900,
          color: "#04120a",
          fontFamily: POPPINS,
          transform: `scale(${pop}) rotate(${(1 - pop) * -18}deg)`,
          boxShadow: `0 0 ${70 + Math.sin(frame * 0.25) * 30}px ${LIME}88`,
        }}
      >
        ✓
      </div>
      <div
        style={{
          position: "absolute",
          bottom: 6,
          fontFamily: MONO,
          fontWeight: 700,
          fontSize: 36,
          color: LIME,
          letterSpacing: 4,
          opacity: ease(progress * 3 - 0.4),
        }}
      >
        UNLOCKED {scene.unlocked}/{scene.checklist.length}
      </div>
    </div>
  );
};

const MechanismPanel: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const frame = useCurrentFrame();
  const lines = scene.terminalLines.length ? scene.terminalLines : ["$ run the fix", "✓ verified in prod"];
  const totalChars = lines.join("\n").length;
  const typed = Math.floor(ease(progress * 1.25) * totalChars);
  let budget = typed;
  const visible = lines.map((line) => {
    const take = Math.max(0, Math.min(line.length, budget));
    budget -= line.length + 1;
    return line.slice(0, take);
  });
  const cursorOn = frame % 24 < 14;
  const scanned = Math.round(ease(progress) * 4812);
  return (
    <PanelShell title="~/dataaimentor · live run" progress={progress}>
      {scene.tableRows.length > 1 && (
        <div style={{marginBottom: 30}}>
          {scene.tableRows.map((row, r) => {
            const drop = spring({frame: frame - r * 10, fps: FPS, config: {damping: 12, stiffness: 160}});
            return (
              <div
                key={r}
                style={{
                  display: "flex",
                  opacity: clamp01(drop * 1.6),
                  transform: `translateY(${(1 - drop) * -90}px)`,
                  borderBottom: "2px solid rgba(244,255,248,0.09)",
                  padding: "15px 6px",
                }}
              >
                {row.map((cell, c) => (
                  <div
                    key={c}
                    style={{
                      flex: 1,
                      fontFamily: MONO,
                      fontSize: 33,
                      fontWeight: r === 0 ? 700 : 400,
                      color: r === 0 ? CYAN : c === 2 ? LIME : c === 1 ? RED : INK,
                    }}
                  >
                    {cell}
                  </div>
                ))}
              </div>
            );
          })}
        </div>
      )}
      <div style={{fontFamily: MONO, fontSize: 34, lineHeight: 1.55, minHeight: 260}}>
        {visible.map((line, i) => (
          <div key={i} style={{color: line.startsWith("✓") ? LIME : line.startsWith("$") ? CYAN : INK, whiteSpace: "pre-wrap", wordBreak: "break-all"}}>
            {line}
            {i === visible.length - 1 && cursorOn && <span style={{color: LIME}}>▋</span>}
          </div>
        ))}
      </div>
      <div style={{marginTop: 26}}>
        <Waveform color={LIME} bars={36} height={74} />
      </div>
      <div style={{display: "flex", gap: 16, marginTop: 28}}>
        {[
          [`${scanned.toLocaleString()}`, "rows scanned"],
          [`${Math.round(progress * 100)}%`, "verified"],
          [`${(8.4 - progress * 7.9).toFixed(1)}s`, "gc pause"],
        ].map(([value, label], i) => {
          const pop = spring({frame: frame - 16 - i * 8, fps: FPS, config: {damping: 12, stiffness: 180}});
          return (
            <div
              key={label}
              style={{
                flex: 1,
                borderRadius: 18,
                padding: "18px 20px",
                background: "rgba(43,255,136,0.09)",
                border: `2px solid ${LINE}`,
                opacity: clamp01(pop * 1.5),
                transform: `translateY(${(1 - pop) * 70}px) scale(${0.85 + pop * 0.15})`,
              }}
            >
              <div style={{fontFamily: MONO, fontWeight: 700, fontSize: 40, color: LIME}}>{value}</div>
              <div style={{fontFamily: MONO, fontSize: 24, color: DIM}}>{label}</div>
            </div>
          );
        })}
      </div>
      {scene.body && (
        <div style={{fontFamily: POPPINS, fontWeight: 600, fontSize: 37, color: INK, marginTop: 30, lineHeight: 1.35}}>
          {scene.body}
        </div>
      )}
    </PanelShell>
  );
};

const PayoffPanel: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const frame = useCurrentFrame();
  const count = Math.round(ease(progress * 1.5) * scene.counterTo);
  const bars = [0.92, 0.64, 0.38, 0.16];
  return (
    <PanelShell title="before → after" progress={progress}>
      <div style={{display: "flex", alignItems: "flex-end", gap: 34}}>
        <div
          style={{
            fontFamily: POPPINS,
            fontWeight: 900,
            fontSize: 250,
            lineHeight: 0.95,
            color: LIME,
            textShadow: `0 0 60px ${LIME}66`,
            transform: `scale(${1 + Math.sin(frame * 0.16) * 0.025})`,
          }}
        >
          {count}/{scene.counterTo}
        </div>
        <div style={{flex: 1, display: "flex", alignItems: "flex-end", gap: 18, height: 250, paddingBottom: 18}}>
          {bars.map((h, i) => (
            <div key={i} style={{flex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: 12}}>
              <div
                style={{
                  width: "100%",
                  height: 210 * h * ease(progress * 1.6 - i * 0.12),
                  borderRadius: "14px 14px 4px 4px",
                  background: i < 2 ? RED : LIME,
                  boxShadow: `0 0 24px ${i < 2 ? RED : LIME}55`,
                }}
              />
              <div style={{fontFamily: MONO, fontSize: 23, color: DIM}}>{["spill", "skew", "gc", "oom"][i]}</div>
            </div>
          ))}
        </div>
      </div>
      <div style={{fontFamily: POPPINS, fontWeight: 700, fontSize: 42, color: INK, marginTop: 26, lineHeight: 1.3}}>
        {scene.body}
      </div>
      <div style={{fontFamily: MONO, fontSize: 28, color: CYAN, marginTop: 22}}>
        save this · share it · follow for the next one
      </div>
    </PanelShell>
  );
};

const CtaPanel: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const frame = useCurrentFrame();
  const keyword = scene.keyword || "GUIDE";
  const typedCount = Math.floor(ease(progress * 2.4) * keyword.length);
  const sent = progress > 0.42;
  const dmIn = spring({frame: frame - Math.round(scene.durationSec * FPS * 0.5), fps: FPS, config: {damping: 13, stiffness: 150}});
  return (
    <div style={{position: "relative"}}>
      {Array.from({length: 16}).map((_, i) => {
        const rise = ((frame * (1.6 + rand(i))) + rand(i + 9) * 700) % 760;
        return (
          <div
            key={i}
            style={{
              position: "absolute",
              right: 30 + rand(i + 4) * 190,
              bottom: rise,
              fontSize: 40 + rand(i) * 34,
              opacity: 0.85 - rise / 900,
              transform: `translateX(${Math.sin(frame * 0.09 + i) * 26}px) rotate(${Math.sin(frame * 0.07 + i) * 16}deg)`,
            }}
          >
            ❤️
          </div>
        );
      })}
      <PanelShell title="comments" progress={progress} tilt={0.5}>
        <div style={{display: "flex", alignItems: "center", gap: 20}}>
          <div style={{width: 66, height: 66, borderRadius: 999, background: `linear-gradient(140deg, ${CYAN}, ${LIME})`, flexShrink: 0}} />
          <div style={{flex: 1, background: "rgba(244,255,248,0.08)", borderRadius: 999, padding: "24px 34px", fontFamily: MONO, fontWeight: 700, fontSize: 44, color: INK, minHeight: 104}}>
            {keyword.slice(0, typedCount)}
            {frame % 24 < 14 && !sent && <span style={{color: LIME}}>▋</span>}
            {typedCount === 0 && <span style={{color: DIM, fontWeight: 400}}>Add a comment…</span>}
          </div>
          <div
            style={{
              fontFamily: POPPINS,
              fontWeight: 800,
              fontSize: 34,
              color: "#04120a",
              background: sent ? CYAN : LIME,
              borderRadius: 999,
              padding: "22px 34px",
              transform: `scale(${sent ? 1.14 : 1 + Math.sin(frame * 0.22) * 0.05})`,
              boxShadow: `0 0 34px ${LIME}77`,
            }}
          >
            {sent ? "Sent ✓" : "Post"}
          </div>
        </div>
        <div
          style={{
            marginTop: 38,
            opacity: clamp01(dmIn * 1.6),
            transform: `translateY(${(1 - dmIn) * 150}px) scale(${0.9 + dmIn * 0.1})`,
            background: `linear-gradient(120deg, ${LIME}, #19d67c)`,
            borderRadius: 26,
            padding: "32px 36px",
            boxShadow: `0 30px 70px ${LIME}44`,
          }}
        >
          <div style={{fontFamily: POPPINS, fontWeight: 900, fontSize: 46, color: "#04120a"}}>
            📘 Free PDF sent to your DMs
          </div>
          <div style={{fontFamily: MONO, fontSize: 29, color: "rgba(4,18,10,0.72)", marginTop: 10}}>
            dataaimentor · just now · {keyword.toLowerCase()}.pdf
          </div>
          <div style={{display: "flex", gap: 10, marginTop: 20}}>
            {[0, 1, 2].map((i) => (
              <div
                key={i}
                style={{
                  width: 18,
                  height: 18,
                  borderRadius: 9,
                  background: "#04120a",
                  opacity: 0.35 + Math.abs(Math.sin(frame * 0.24 + i * 1.1)) * 0.65,
                  transform: `translateY(${Math.sin(frame * 0.24 + i * 1.1) * -7}px)`,
                }}
              />
            ))}
          </div>
        </div>
        <div style={{fontFamily: POPPINS, fontWeight: 700, fontSize: 39, color: INK, marginTop: 34, lineHeight: 1.35}}>
          {scene.body}
        </div>
      </PanelShell>
    </div>
  );
};

/* ---------------- captions: word-by-word, synced to scene progress ------ */
const Captions: React.FC<{scene: Scene; progress: number}> = ({scene, progress}) => {
  const words = scene.narration.split(/\s+/).filter(Boolean);
  const active = Math.min(words.length - 1, Math.floor(progress * words.length));
  const windowStart = Math.max(0, Math.min(active - 3, Math.max(0, words.length - 9)));
  const visible = words.slice(windowStart, windowStart + 9);
  return (
    <div
      style={{
        position: "absolute",
        left: 56,
        right: 56,
        bottom: 52,
        zIndex: 40,
        display: "flex",
        justifyContent: "center",
      }}
    >
      <div
        style={{
          background: "rgba(2,8,5,0.82)",
          border: "2px solid rgba(244,255,248,0.16)",
          borderRadius: 26,
          padding: "24px 34px",
          fontFamily: POPPINS,
          fontWeight: 800,
          fontSize: 44,
          lineHeight: 1.3,
          textAlign: "center",
          maxWidth: 940,
        }}
      >
        {visible.map((word, i) => {
          const idx = windowStart + i;
          const isActive = idx === active;
          return (
            <span
              key={idx}
              style={{
                display: "inline-block",
                marginRight: "0.26em",
                color: isActive ? "#04120a" : idx < active ? INK : DIM,
                background: isActive ? LIME : "transparent",
                borderRadius: 10,
                padding: isActive ? "0 12px" : "0 2px",
                transform: isActive ? "scale(1.12) translateY(-3px)" : "scale(1)",
              }}
            >
              {word}
            </span>
          );
        })}
      </div>
    </div>
  );
};

/* ---------------- one scene ---------------------------------------------- */
const SceneView: React.FC<{
  scene: Scene;
  index: number;
  startFrame: number;
  totalFrames: number;
  handle: string;
}> = ({scene, index, startFrame, totalFrames, handle}) => {
  const frame = useCurrentFrame();
  const duration = Math.round(scene.durationSec * FPS);
  const progress = clamp01(frame / Math.max(1, duration - 1));
  const enter = ease(frame / 9);
  const exit = ease((duration - frame) / 9);
  const visibility = Math.min(enter, exit);
  const camera = 1 + progress * 0.055;
  const accent = scene.type === "hook" ? RED : scene.type === "cta" ? CYAN : LIME;
  return (
    <AbsoluteFill style={{opacity: visibility}}>
      <Background ghost={scene.ghost || "DATA"} accent={accent} />
      <div
        style={{
          position: "absolute",
          inset: 0,
          transform: `scale(${camera}) translateY(${(1 - visibility) * 60}px)`,
          transformOrigin: "50% 42%",
        }}
      >
        <Chrome
          scene={scene}
          progress={progress}
          globalProgress={(startFrame + frame) / totalFrames}
          handle={handle}
        />
        <div style={{position: "absolute", top: 560, left: 56, right: 56, zIndex: 20}}>
          <Headline scene={scene} progress={progress} />
          <div style={{marginTop: 44}}>
            {scene.type === "hook" && <HookPanel scene={scene} progress={progress} />}
            {scene.type === "promise" && <PromisePanel scene={scene} progress={progress} />}
            {scene.type === "unlock" && <UnlockPanel scene={scene} progress={progress} />}
            {scene.type === "mechanism" && <MechanismPanel scene={scene} progress={progress} />}
            {scene.type === "payoff" && <PayoffPanel scene={scene} progress={progress} />}
            {scene.type === "cta" && <CtaPanel scene={scene} progress={progress} />}
            {!["hook", "promise", "unlock", "mechanism", "payoff", "cta"].includes(scene.type) && (
              <MechanismPanel scene={scene} progress={progress} />
            )}
          </div>
        </div>
        <Mascot progress={progress} sceneIndex={index} />
        <Captions scene={scene} progress={progress} />
      </div>
    </AbsoluteFill>
  );
};

export const Reel: React.FC<ReelProps> = ({scenes, handle}) => {
  const {durationInFrames} = useVideoConfig();
  let cursor = 0;
  return (
    <AbsoluteFill style={{background: "#040805"}}>
      {scenes.map((scene, i) => {
        const duration = Math.round(scene.durationSec * FPS);
        const from = cursor;
        cursor += duration;
        return (
          <Sequence key={i} from={from} durationInFrames={duration} name={`${i + 1}-${scene.type}`}>
            <SceneView
              scene={scene}
              index={i}
              startFrame={from}
              totalFrames={durationInFrames}
              handle={handle}
            />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};
