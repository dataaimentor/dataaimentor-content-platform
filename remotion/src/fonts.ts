import {cancelRender, continueRender, delayRender} from "remotion";
// Open-source fonts already shipped in the repo (fonts/, OFL licences).
// Bundled by webpack — no network fetch at render time (Actions + local).
import poppinsRegular from "../../fonts/Poppins-Regular.ttf";
import poppinsMedium from "../../fonts/Poppins-Medium.ttf";
import poppinsBold from "../../fonts/Poppins-Bold.ttf";
import jetbrainsMono from "../../fonts/JetBrainsMono-Regular.ttf";

export const POPPINS = "Poppins";
export const MONO = "JetBrains Mono";

const handle = delayRender("Loading bundled fonts");
Promise.all(
  [
    [POPPINS, poppinsRegular, "400"],
    [POPPINS, poppinsMedium, "600"],
    [POPPINS, poppinsBold, "700"],
    [POPPINS, poppinsBold, "800"],
    [POPPINS, poppinsBold, "900"],
    [MONO, jetbrainsMono, "400"],
    [MONO, jetbrainsMono, "700"],
  ].map(([family, url, weight]) => {
    const face = new FontFace(family as string, `url(${url})`, {
      weight: weight as string,
    });
    return face.load().then((loaded) => document.fonts.add(loaded));
  }),
)
  .then(() => continueRender(handle))
  .catch((err) => cancelRender(err));
