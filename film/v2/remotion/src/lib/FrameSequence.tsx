import React from 'react';
import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';

export type FrameSequenceProps = {
  dir: string;            // folder under public/ with f_00000.<ext> ... (capture/capture.mjs output)
  count: number;          // frames in the folder
  fps: number;            // fps the frames were captured at
  ext?: string;           // png | jpg
  from?: number;          // seconds into the sequence at this component's frame 0
  rate?: number;          // playback speed (1 = real time)
  hold?: boolean;         // hold the last frame after the end (else render nothing)
  fit?: 'cover' | 'contain';
  zoom?: { from?: number; to?: number; x?: number; y?: number };
  style?: React.CSSProperties;
};

const pad = (n: number) => String(n).padStart(5, '0');

// Plays a captured PNG/JPEG sequence in film time. Frame-accurate: film frame -> source frame index,
// with <Img> so the render waits for each image to load.
export const FrameSequence: React.FC<FrameSequenceProps> = ({ dir, count, fps, ext = 'png', from = 0, rate = 1, hold = true, fit = 'cover', zoom, style }) => {
  const frame = useCurrentFrame();
  const { fps: filmFps, durationInFrames } = useVideoConfig();
  const t = from + (frame / filmFps) * rate;
  let i = Math.floor(t * fps + 1e-6);
  if (i >= count) { if (!hold) return null; i = count - 1; }
  i = Math.max(0, i);
  const z = zoom ? interpolate(frame, [0, Math.max(1, durationInFrames - 1)], [zoom.from ?? 1, zoom.to ?? 1.06]) : 1;
  return (
    <AbsoluteFill style={{ overflow: 'hidden', ...style }}>
      <Img
        src={staticFile(`${dir}/f_${pad(i)}.${ext}`)}
        style={{ width: '100%', height: '100%', objectFit: fit, transform: `scale(${z})`,
          transformOrigin: `${(zoom?.x ?? 0.5) * 100}% ${(zoom?.y ?? 0.5) * 100}%` }}
      />
    </AbsoluteFill>
  );
};
