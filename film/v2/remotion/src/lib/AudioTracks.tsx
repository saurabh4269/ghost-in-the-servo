import React from 'react';
import { Audio, Sequence, interpolate, staticFile, useVideoConfig } from 'remotion';
import type { MusicTrack, ResolvedVoice, Sfx } from './types';

export type Duck = { db?: number; attack?: number; release?: number };

// Gain (linear) for music/sfx at film time t: 1 away from speech, 10^(db/20) under it, with linear
// ramps of `attack` s before each voice clip and `release` s after it. Uses the known voice cue
// times, so it is exact and costs nothing at render time.
export function duckGain(t: number, voice: { at: number; dur: number }[], d: Duck = {}) {
  const floor = Math.pow(10, (d.db ?? -10) / 20), att = d.attack ?? 0.2, rel = d.release ?? 0.45;
  let g = 1;
  for (const v of voice) {
    const a = v.at, b = v.at + v.dur;
    let k = 0;
    if (t >= a && t <= b) k = 1;
    else if (t < a && t > a - att) k = (t - (a - att)) / att;
    else if (t > b && t < b + rel) k = 1 - (t - b) / rel;
    g = Math.min(g, 1 - k * (1 - floor));
  }
  return g;
}

const fadeGain = (t: number, start: number, end: number, fi = 0, fo = 0) => {
  let g = 1;
  if (fi > 0) g *= interpolate(t, [start, start + fi], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  if (fo > 0) g *= interpolate(t, [end - fo, end], [1, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  return g;
};

// Voice clips at their cue times, music beds (looped, faded, ducked under the voice) and one-shot SFX.
export const AudioTracks: React.FC<{ voice: ResolvedVoice[]; music?: MusicTrack[]; sfx?: Sfx[]; duck?: Duck; total: number }> = ({ voice, music = [], sfx = [], duck, total }) => {
  const { fps } = useVideoConfig();
  const F = (s: number) => Math.round(s * fps);
  return (
    <>
      {voice.map(v => (
        <Sequence key={`v-${v.id}`} from={F(v.at)} durationInFrames={Math.max(1, F(v.dur) + 2)} name={`voice ${v.id}`}>
          <Audio src={staticFile(v.src)} volume={v.volume} />
        </Sequence>
      ))}
      {music.map((m, i) => {
        const start = m.start ?? 0, end = m.end ?? total, len = Math.max(1, F(end - start));
        const vol = (f: number) => {
          const t = start + f / fps;
          return (m.volume ?? 0.5) * fadeGain(t, start, end, m.fadeIn ?? 1, m.fadeOut ?? 1.5) * (m.duck === false ? 1 : duckGain(t, voice, duck));
        };
        return (
          <Sequence key={`m-${i}`} from={F(start)} durationInFrames={len} name={`music ${m.src}`}>
            <Audio src={staticFile(m.src)} volume={vol} loop={!!m.loop} startFrom={F(m.from ?? 0)} />
          </Sequence>
        );
      })}
      {sfx.map((s, i) => (
        <Sequence key={`s-${i}`} from={F(s.at)} name={`sfx ${s.src}`}>
          <Audio src={staticFile(s.src)} volume={(f: number) => (s.volume ?? 0.8) * (s.duck ? duckGain(s.at + f / fps, voice, duck) : 1)} />
        </Sequence>
      ))}
    </>
  );
};
