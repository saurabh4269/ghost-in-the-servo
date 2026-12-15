import React from 'react';
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import type { Cue, Theme } from './types';

// Quote a family name: names like "Press Start 2P" are invalid CSS unquoted.
export const fam = (f?: string) => (f ? `"${f.replace(/"/g, '')}", ` : '') + 'Inter, system-ui, sans-serif';

// One caption at a time, 2-6 words, from a timed script (cues in seconds of film time).
// Wrap one word in *asterisks* to highlight it in the theme's accent colour.
export const Captions: React.FC<{ cues: Cue[]; theme?: Theme }> = ({ cues, theme = {} }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const cue = cues.find(c => t >= c.start && t < c.end);
  if (!cue) return null;
  const fade = 0.12;
  const op = Math.min(
    interpolate(t, [cue.start, cue.start + fade], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }),
    interpolate(t, [cue.end - fade, cue.end], [1, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }),
  );
  const rise = interpolate(t, [cue.start, cue.start + 0.2], [8, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const parts = cue.text.split(/(\*[^*]+\*)/g).filter(Boolean);
  return (
    <AbsoluteFill style={{ justifyContent: 'flex-end', alignItems: 'center', pointerEvents: 'none' }}>
      <div
        style={{
          marginBottom: theme.captionBottom ?? 90,
          padding: '14px 28px',
          borderRadius: theme.captionRadius ?? 14,
          background: theme.captionBg ?? 'rgba(10,10,14,0.72)',
          color: theme.fg ?? '#fff',
          fontFamily: fam(theme.captionFont ?? theme.font),
          fontSize: theme.captionSize ?? 44,
          lineHeight: 1.25,
          textTransform: theme.captionUpper ? 'uppercase' : 'none',
          maxWidth: 1500,
          textAlign: 'center',
          opacity: op,
          transform: `translateY(${rise}px)`,
        }}
      >
        {parts.map((p, i) =>
          p.startsWith('*') ? <span key={i} style={{ color: theme.accent ?? '#ffd23f' }}>{p.slice(1, -1)}</span> : <span key={i}>{p}</span>,
        )}
      </div>
    </AbsoluteFill>
  );
};
