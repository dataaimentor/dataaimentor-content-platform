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
};

export type ReelProps = {
  topic: string;
  archetype?: string;
  handle: string;
  scenes: Scene[];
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
    },
  ],
};
