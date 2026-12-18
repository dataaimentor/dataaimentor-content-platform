import {cancelRender, continueRender, delayRender} from "remotion";
// Open-source fonts shipped in the repo (fonts/, OFL licences), bundled by
// webpack — no network fetch at render time. Font pairing rotates per reel
// (uniqueness engine): Poppins / Space Grotesk / Archivo / Sora / Manrope
// headlines with JetBrains Mono / IBM Plex Mono, plus OFL marker-display
// Caveat / Patrick Hand (@elevatedecodes light-paper format).
import poppinsRegular from "../../fonts/Poppins-Regular.ttf";
import poppinsMedium from "../../fonts/Poppins-Medium.ttf";
import poppinsBold from "../../fonts/Poppins-Bold.ttf";
import jetbrainsMono from "../../fonts/JetBrainsMono-Regular.ttf";
import spaceGrotesk from "../../fonts/SpaceGrotesk.ttf";
import archivo from "../../fonts/Archivo.ttf";
import sora from "../../fonts/Sora.ttf";
import manrope from "../../fonts/Manrope.ttf";
import plexMono from "../../fonts/IBMPlexMono-Regular.ttf";
import plexMonoBold from "../../fonts/IBMPlexMono-Bold.ttf";
import caveat from "../../fonts/Caveat.ttf";
import patrickHand from "../../fonts/PatrickHand.ttf";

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
    ["Space Grotesk", spaceGrotesk, "400 700"],
    ["Archivo", archivo, "400 900"],
    ["Sora", sora, "400 800"],
    ["Manrope", manrope, "400 800"],
    ["IBM Plex Mono", plexMono, "400"],
    ["IBM Plex Mono", plexMonoBold, "700"],
    ["Caveat", caveat, "400 700"],
    ["Patrick Hand", patrickHand, "400"],
  ].map(([family, url, weight]) => {
    const face = new FontFace(family as string, `url(${url})`, {
      weight: weight as string,
    });
    return face.load().then((loaded) => document.fonts.add(loaded));
  }),
)
  .then(() => continueRender(handle))
  .catch((err) => cancelRender(err));
