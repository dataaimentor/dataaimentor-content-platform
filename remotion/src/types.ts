export type Scene = {
  type: string;
  headline: string;
  body: string;
  narration: string;
  durationSec: number;
  kicker: string;
  ghost: string;
  checklist: string[];
  unlocked: number;
  activeIndex: number | null;
  keyword: string;
  terminalLines: string[];
  tableRows: string[][];
  counterTo: number;
  emphasis: string[];
  recipe?: string;
  recipeCategory?: string;
  receipt?: Receipt | null;
};

/* Receipt card (@balasagar.webdesigner pattern): nothing shown without
   proof — name + real domain + proof stat + benefit. Stats come from
   the brief/verified sources only; absent proof = no receipt. */
export type Receipt = {
  name: string;
  domain: string;
  stat: string;
  benefit: string;
};

export type Palette = {
  base: string; base2: string; primary: string; secondary: string;
  tertiary: string; ink: string; dim: string; success: string;
  danger: string; onPrimary: string;
  theme?: string; stage?: string; highlight?: string; panel?: string;
};

export type ReelProps = {
  topic: string;
  archetype?: string;
  handle: string;
  scenes: Scene[];
  format?: string;
  palette?: Palette | null;
  fontPair?: {id: string; headline: string; mono: string} | null;
  layout?: string;
  mascot?: string;
  ctaVariant?: string;
  comboId?: string;
  stickerPack?: string;
  stickerSeed?: number;
  maxStickersPerScene?: number;
  theme?: string;
  category?: string;
};

export const FPS = 30;

export const defaultProps: ReelProps = {
  topic: "Spark Out of Memory Errors and Disk Spill",
  handle: "@dataaimentor",
  scenes: [
    {
      type: "hook",
      headline: "Spark OOM? More memory won't fix it.",
      body: "3 fixes. One free PDF.",
      narration: "Spark OOM? More memory won't fix it.",
      durationSec: 2.6,
      kicker: "Watch this",
      ghost: "SPARK",
      checklist: ["The trap that bites in prod", "See it in code", "Partition skew"],
      unlocked: 0,
      activeIndex: null,
      keyword: "SPARKOOM",
      terminalLines: [],
      tableRows: [],
      counterTo: 3,
      emphasis: ["OOM"],
      recipe: "crash-zoom-hook",
      recipeCategory: "opening",
    },
  ],
};
