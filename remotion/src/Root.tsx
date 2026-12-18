import React from "react";
import {Composition} from "remotion";
import {Reel} from "./Reel";
import {defaultProps, FPS, ReelProps} from "./types";

export const Root: React.FC = () => (
  <Composition
    id="MotionReel"
    component={Reel}
    durationInFrames={Math.round(
      defaultProps.scenes.reduce((a, s) => a + s.durationSec, 0) * FPS,
    )}
    fps={FPS}
    width={1080}
    height={1920}
    defaultProps={defaultProps}
    calculateMetadata={({props}: {props: ReelProps}) => ({
      durationInFrames: Math.max(
        FPS,
        Math.round(props.scenes.reduce((a, s) => a + s.durationSec, 0) * FPS),
      ),
      props,
    })}
  />
);
