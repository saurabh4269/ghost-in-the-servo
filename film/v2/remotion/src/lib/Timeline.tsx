import React, { useEffect, useState } from 'react';
import {
  AbsoluteFill, Img, OffthreadVideo, Sequence, continueRender, delayRender, interpolate, spring, staticFile,
  useCurrentFrame, useVideoConfig,
} from 'remotion';
import { AudioTracks } from './AudioTracks';
import { Captions, fam } from './Captions';
import { FrameSequence } from './FrameSequence';
import { Console, EndCard, Flip, Stinger, Strip } from '../gits/Overlays';
import type { FontSpec, Layer, Theme, TimelineProps } from './types';

// Load the film's own fonts (the project's ui/v2 fonts) before the first frame renders.
export const useFonts = (fonts: FontSpec[] = []) => {
  const [handle] = useState(() => (fonts.length ? delayRender('fonts') : null));
  useEffect(() => {
    if (handle === null) return;
    Promise.all(fonts.map(f => new FontFace(f.family, `url(${staticFile(f.src)})`, { weight: String(f.weight ?? 'normal'), style: f.style ?? 'normal' })
      .load().then(ff => { (document.fonts as unknown as { add(f: FontFace): void }).add(ff); })))
      .then(() => continueRender(handle))
      .catch(e => { console.error('font load failed', e); continueRender(handle); });
  }, [handle]);
};

const LayerFade: React.FC<{ l: Layer; children: React.ReactNode }> = ({ l, children }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  let op = 1;
  if (l.fadeIn) op = Math.min(op, interpolate(t, [0, l.fadeIn], [0, 1], { extrapolateRight: 'clamp' }));
  if (l.fadeOut) op = Math.min(op, interpolate(t, [l.dur - l.fadeOut, l.dur], [1, 0], { extrapolateLeft: 'clamp' }));
  return <AbsoluteFill style={{ opacity: op, ...(l.style as React.CSSProperties) }}>{children}</AbsoluteFill>;
};

export const Title: React.FC<{ text: string; sub?: string; position?: 'center' | 'lower' | 'top'; theme?: Theme }> = ({ text, sub, position = 'center', theme = {} }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const s = spring({ frame, fps, config: { damping: 200 }, durationInFrames: 18 });
  const just = position === 'center' ? 'center' : position === 'top' ? 'flex-start' : 'flex-end';
  return (
    <AbsoluteFill style={{ justifyContent: just, alignItems: position === 'lower' ? 'flex-start' : 'center', padding: position === 'lower' ? '0 0 150px 110px' : 90 }}>
      <div style={{ fontFamily: fam(theme.font), color: theme.fg ?? '#fff', fontSize: theme.titleSize ?? 84,
        lineHeight: 1.15, opacity: s, transform: `translateY(${(1 - s) * 24}px)`, textAlign: position === 'lower' ? 'left' : 'center' }}>
        {text}
        {sub ? <div style={{ fontSize: (theme.titleSize ?? 84) * 0.42, color: theme.accent ?? '#ffd23f', marginTop: 18 }}>{sub}</div> : null}
      </div>
    </AbsoluteFill>
  );
};

const renderLayer = (l: Layer, fps: number, theme?: Theme) => {
  switch (l.type) {
    case 'frames':
      return <FrameSequence dir={l.dir} count={l.count!} fps={l.fps!} ext={l.ext} from={l.from} rate={l.rate} hold={l.hold} fit={l.fit} zoom={l.zoom} />;
    case 'video':
      return <OffthreadVideo src={staticFile(l.src)} startFrom={Math.round((l.from ?? 0) * fps)} playbackRate={l.rate ?? 1}
        muted={l.muted ?? true} volume={l.volume ?? 1} style={{ width: '100%', height: '100%', objectFit: l.fit ?? 'cover' }} />;
    case 'image':
      return <KenBurns src={l.src} on={l.kenBurns ?? l.dur > 2} fit={l.fit} />;
    case 'title':
      return <Title text={l.text} sub={l.sub} position={l.position} theme={theme} />;
    case 'color':
      return <AbsoluteFill style={{ background: l.color }} />;
    case 'custom': {
      const p = (l.props ?? {}) as any;
      if (l.kind === 'strip') return <Strip {...p} />;
      if (l.kind === 'stinger') return <Stinger {...p} />;
      if (l.kind === 'flip') return <Flip dur={l.dur} />;
      if (l.kind === 'console') return <Console {...p} />;
      if (l.kind === 'endcard') return <EndCard {...p} />;
      return null;
    }
  }
};

const KenBurns: React.FC<{ src: string; on: boolean; fit?: 'cover' | 'contain' }> = ({ src, on, fit = 'cover' }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const z = on ? interpolate(frame, [0, durationInFrames], [1, 1.06]) : 1;
  return <Img src={staticFile(src)} style={{ width: '100%', height: '100%', objectFit: fit, transform: `scale(${z})` }} />;
};

// A whole film from one timeline JSON (see types.ts and public/hello/timeline.json).
export const TimelineFilm: React.FC<TimelineProps> = ({ resolved }) => {
  const { fps } = useVideoConfig();
  useFonts(resolved?.fonts);
  if (!resolved) return null;
  const F = (s: number) => Math.round(s * fps);
  return (
    <AbsoluteFill style={{ background: resolved.background ?? '#000' }}>
      {resolved.video.map((l, i) => (
        <Sequence key={i} from={F(l.start)} durationInFrames={Math.max(1, F(l.dur))} name={`${l.type} ${'dir' in l ? l.dir : 'src' in l ? l.src : 'text' in l ? l.text : 'kind' in l ? l.kind : ''}`}>
          <LayerFade l={l}>{renderLayer(l, fps, resolved.theme)}</LayerFade>
        </Sequence>
      ))}
      <Captions cues={resolved.captionsResolved} theme={resolved.theme} />
      <AudioTracks voice={resolved.voiceResolved} music={resolved.music} sfx={resolved.sfx} duck={resolved.duck} total={resolved.durationResolved} />
    </AbsoluteFill>
  );
};
