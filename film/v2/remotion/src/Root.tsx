import React from 'react';
import { Composition } from 'remotion';
import { timelineMetadata } from './lib/loadTimeline';
import { TimelineFilm } from './lib/Timeline';
import type { TimelineProps } from './lib/types';

// Every film is one <Composition> driven by its own timeline JSON under public/.
// Duration, fps and size come from the JSON (calculateMetadata), so nothing here is hard-coded.
const film = (id: string, timeline: string) => (
  <Composition<any, TimelineProps>
    key={id}
    id={id}
    component={TimelineFilm}
    defaultProps={{ timeline }}
    calculateMetadata={timelineMetadata}
    // placeholders; calculateMetadata replaces them from the JSON
    durationInFrames={30}
    fps={30}
    width={1920}
    height={1080}
  />
);

export const RemotionRoot: React.FC = () => (
  <>
    {film('GhostInTheServo', 'gits/timeline.json')}
  </>
);
