/* Instagram Reels safe zones for a 1080x1920 canvas (user screenshots,
   TIMEZONE reel, 18 Dec 2026). IG overlays its own UI on top of the
   video: top bar (Reels label / camera) ~220px, right action rail
   (like/comment/share/save) icons x>~950 through the lower two-thirds, and
   the bottom block (handle, caption, audio ticker) over roughly the
   bottom 25%. Nothing important may live in those areas — only
   full-bleed decorative background may bleed into them.

   Layout contract used by every format:
   - header row (handle / mascot / pill badges) at y=248, below top UI
   - content distributed across y=336..1200, x=64..1016 (952px wide, balanced 64px margins both sides —
     guides dimensions; column centre = frame centre 540, so content
     reads centred, not left-shifted. Panel/background may extend
     under the rail icons; important TEXT is padded/centred and
     captions are capped narrower so glyphs stay clear of the rail)
   - captions in the middle-lower safe band: bottom=580, i.e. their
     lower edge sits at y=1340, above the bottom danger zone (y>1440)
     and left of the rail. */
export const SAFE = {
  width: 1080,
  height: 1920,
  /** Nothing important above this y (IG top UI). */
  topUi: 220,
  /** Header row y (handle, mascot, pill badges, ransom tiles). */
  headerTop: 248,
  /** Content zone: distribute focal content across this band. */
  contentTop: 336,
  contentBottom: 1152,
  /** Left edge of the centred content column (balanced margins). */
  left: 64,
  /** Centred column width: 64 + 952 + 64 = 1080 (centre x=540). */
  contentWidth: 952,
  /** Frame/column centre x — everything centres on this. */
  centerX: 540,
  /** Rail icons start here; keep glyphs/caption pill left of it. */
  rightRailX: 950,
  /** Caption pill max width, centred on 540 (x=140..940, rail-clear). */
  captionMaxWidth: 800,
  /** Bottom 25%: nothing important below this y. */
  bottomDangerY: 1440,
  /** Captions sit this far from the bottom (lower edge y=1340). */
  captionBottom: 548,
  /** Reserved caption band: fixed box, cards/headlines never enter. */
  captionTop: 1208,
  captionHeight: 164,
  /** Header strip height (ransom tiles / badges live only here). */
  headerHeight: 76,
} as const;

/** Height of the distributed content band (336..1200). */
export const CONTENT_HEIGHT = SAFE.contentBottom - SAFE.contentTop;

/** Largest font size (capped at maxSize) at which `text` fits
 *  `maxWidth` on one line, assuming an average glyph advance of
 *  `factor` em (Poppins ExtraBold uppercase ≈ 0.74). */
export const fitFontSize = (
  text: string,
  maxWidth: number,
  maxSize: number,
  factor = 0.74,
): number => {
  const len = Math.max(1, text.trim().length);
  return Math.max(28, Math.min(maxSize, Math.floor(maxWidth / (len * factor))));
};
