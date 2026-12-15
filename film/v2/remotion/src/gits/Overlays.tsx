// Film-side overlays for Ghost in the Servo, built only from ui/v2/arcade.css tokens, fonts and pixelarticons.
import React from 'react';
import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { PX } from './px';

export const C = {
  bg: '#0a061c', arena: '#110a2b', ink: '#fff4dc', dim: '#7d6fae', line: '#3a2a6e', yellow: '#ffd23f',
  pink: '#ff4fb8', cyan: '#45e6ff', red: '#ff4040', green: '#4dff88',
};
const PXF = '"Press Start 2P", monospace', VT = '"VT323", monospace';
const box = (c: string, w = 5) => `0 -${w}px 0 0 ${c}, 0 ${w}px 0 0 ${c}, -${w}px 0 0 0 ${c}, ${w}px 0 0 0 ${c}`;
const SCAN = 'repeating-linear-gradient(0deg, rgba(0,0,0,0.28) 0 2px, transparent 2px 4px)';
const toneColor = (t?: string) => (t === 'red' ? C.red : t === 'green' ? C.green : t === 'cyan' ? C.cyan : C.line);

export const Icon: React.FC<{ name: string; size: number; color: string; style?: React.CSSProperties }> = ({ name, size, color, style }) => (
  <span style={{ display: 'inline-block', width: size, height: size, color, ...style }}>
    <svg viewBox="0 0 24 24" fill="none" style={{ width: '100%', height: '100%', display: 'block', shapeRendering: 'crispEdges' }}
      dangerouslySetInnerHTML={{ __html: PX[name] }} />
  </span>
);

const useT = () => { const f = useCurrentFrame(); const { fps } = useVideoConfig(); return { f, t: f / fps, fps }; };

// The stamp's entry: scale 0.6 -> 1 in steps(3) over 0.25 s.
const stampScale = (t: number) => (t >= 0.25 ? 1 : 0.6 + 0.4 * Math.floor((t / 0.25) * 3) / 3);

// ---------------------------------------------------------------- log strip / data strip
export type StripProps = { text: string; tone?: 'neutral' | 'red' | 'green'; variant?: 'log' | 'data'; tag?: string; y?: number };
export const Strip: React.FC<StripProps> = ({ text, tone = 'neutral', variant = 'log', tag, y: y0 }) => {
  const y = y0 ?? (text.length > 110 ? 292 : 300);
  const { t } = useT();
  const s = stampScale(t);
  const border = toneColor(tone);
  const data = variant === 'data';
  const long = !data && text.length > 110;          // two-line variant: smaller type so it clears the arena counters
  // data strip: numbers yellow, words ink, the "·" separators dim
  const dataSpans = data
    ? text.split(/(\s·\s)/).map((part, i) => part.trim() === '·'
        ? <span key={i} style={{ color: C.dim }}>{part}</span>
        : <span key={i}>{part.split(/(\d+(?:\/\d+)?)/).map((p, j) => /^\d/.test(p) ? <span key={j} style={{ color: C.yellow }}>{p}</span> : p)}</span>)
    : null;
  return (
    <AbsoluteFill style={{ pointerEvents: 'none' }}>
      <div style={{ position: 'absolute', left: 120, right: 120, top: y, display: 'flex', justifyContent: 'center' }}>
        <div style={{ position: 'relative', transform: `scale(${s})`, background: C.bg, boxShadow: box(border) + (tone !== 'neutral' ? `, 0 0 30px ${border}55` : ''),
          padding: data ? '18px 30px' : long ? '8px 20px' : '12px 24px', display: 'flex', alignItems: 'center', gap: 22, maxWidth: 1680 }}>
          {!data && <span style={{ fontFamily: PXF, fontSize: 12, color: C.cyan, letterSpacing: 1, whiteSpace: 'nowrap' }}>{tag ?? 'QNX GUEST LOG'}</span>}
          <span style={{ fontFamily: data ? PXF : VT, fontSize: data ? 22 : long ? 26 : 30, lineHeight: data ? 1.4 : long ? 0.95 : 1.05, color: tone === 'red' && !data ? C.red : tone === 'green' && !data ? C.green : C.ink,
            letterSpacing: 1, textShadow: tone === 'neutral' ? 'none' : `0 0 10px ${border}88` }}>{data ? dataSpans : text}</span>
          <div style={{ position: 'absolute', inset: 0, background: SCAN, mixBlendMode: 'multiply' }} />
        </div>
      </div>
    </AbsoluteFill>
  );
};

// ---------------------------------------------------------------- title stinger (HIGH SCORES rainbow, letters step in)
const RAINBOW = [C.yellow, C.pink, C.cyan, C.green];
export const Stinger: React.FC<{ text: string; dim?: number; size?: number; y?: number; stepFrames?: number }> = ({ text, dim = 0.6, size = 84, y = 470, stepFrames = 1 }) => {
  const { f } = useT();
  return (
    <AbsoluteFill>
      <AbsoluteFill style={{ background: `rgba(10,6,28,${dim})` }} />
      <div style={{ position: 'absolute', left: 0, right: 0, top: y, textAlign: 'center', fontFamily: PXF, fontSize: size, letterSpacing: 4 }}>
        {[...text].map((ch, i) => (
          <span key={i} style={{ display: 'inline-block', color: RAINBOW[i % 4], textShadow: '0 0 18px currentColor',
            opacity: f >= i * stepFrames ? 1 : 0, width: ch === ' ' ? size * 0.7 : undefined }}>{ch === ' ' ? ' ' : ch}</span>
        ))}
      </div>
      <AbsoluteFill style={{ background: SCAN, mixBlendMode: 'multiply' }} />
    </AbsoluteFill>
  );
};

// ---------------------------------------------------------------- channel flip (squash to a line and back, 4 steps each way)
export const Flip: React.FC<{ dur: number }> = ({ dur }) => {
  const { f, fps } = useT();
  const n = Math.round(dur * fps), half = Math.floor(n / 2);
  // cover fraction: 0 -> 1 (closed) over the first half in 4 steps, then 1 -> 0
  const k = f < half ? Math.ceil(((f + 1) / half) * 4) / 4 : Math.max(0, 1 - Math.ceil(((f - half + 1) / (n - half)) * 4) / 4);
  const gap = 540 * (1 - k);
  return (
    <AbsoluteFill>
      <div style={{ position: 'absolute', left: 0, right: 0, top: 0, height: 540 - gap, background: '#000' }} />
      <div style={{ position: 'absolute', left: 0, right: 0, bottom: 0, height: 540 - gap, background: '#000' }} />
      {k >= 1 && <div style={{ position: 'absolute', left: 0, right: 0, top: 538, height: 4, background: C.ink, boxShadow: `0 0 20px ${C.ink}` }} />}
    </AbsoluteFill>
  );
};

// ---------------------------------------------------------------- the cabinet shell (crt, hud, footer, scanlines, glass)
export const Shell: React.FC<{ children: React.ReactNode; footL: string; footR: string; stockLost?: number; driverLost?: number; pipsDone?: number; trophy?: boolean }> =
  ({ children, footL, footR, stockLost = 3, driverLost = 0, pipsDone = 4, trophy = false }) => (
  <AbsoluteFill style={{ background: C.bg, color: C.ink, WebkitFontSmoothing: 'none' as any }}>
    <AbsoluteFill style={{ background: `radial-gradient(1400px 900px at 50% 45%, #1a0f40 0%, ${C.bg} 60%, #05030f 100%)` }} />
    <div style={{ position: 'absolute', left: 96, right: 96, top: 64, display: 'flex', justifyContent: 'space-between', alignItems: 'center', zIndex: 5 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 22, minWidth: 520 }}>
        <span style={{ fontFamily: PXF, fontSize: 20, color: C.red, textShadow: '0 0 10px rgba(255,64,64,0.6)' }}>STOCK</span>
        <span style={{ display: 'flex', gap: 10 }}>{[0, 1, 2].map(i => <Icon key={i} name="heart-fill" size={36} color={i < stockLost ? '#3a2a5e' : C.red} />)}</span>
      </div>
      <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
        {[0, 1, 2, 3].map(i => <span key={i} style={{ width: 18, height: 18, background: i < pipsDone ? C.cyan : C.line }} />)}
        <Icon name="trophy" size={26} color={trophy ? C.yellow : C.line} />
      </div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 22, minWidth: 520, justifyContent: 'flex-end' }}>
        <span style={{ display: 'flex', gap: 10 }}>{[0, 1, 2].map(i => <Icon key={i} name="heart-fill" size={36} color={i < driverLost ? '#3a2a5e' : C.red} />)}</span>
        <span style={{ fontFamily: PXF, fontSize: 20, color: C.green, textShadow: '0 0 10px rgba(77,255,136,0.6)' }}>/DEV/STS3215</span>
      </div>
    </div>
    <div style={{ position: 'absolute', left: 0, right: 0, top: 100, textAlign: 'center', fontFamily: VT, fontSize: 28, letterSpacing: 8, color: C.pink, textShadow: '0 0 10px rgba(255,79,170,0.55)' }}>GHOST IN THE SERVO</div>
    {children}
    <div style={{ position: 'absolute', left: 110, right: 110, bottom: 54, display: 'flex', justifyContent: 'space-between', fontFamily: VT, fontSize: 28, color: C.dim, letterSpacing: 2, zIndex: 5 }}>
      <span>{footL}</span><span>QNX 8.0 · QEMU · SIMULATED SERVO BUS</span><span>{footR}</span>
    </div>
    <AbsoluteFill style={{ background: SCAN, mixBlendMode: 'multiply', zIndex: 20 }} />
    <AbsoluteFill style={{ zIndex: 21, borderRadius: 48, boxShadow: 'inset 0 0 160px 40px rgba(0,0,0,0.85), inset 0 0 0 14px #000' }} />
  </AbsoluteFill>
);

// ---------------------------------------------------------------- bonus-round console (replays committed guest-log lines)
export type ConsoleLine = { at: number; text: string; tone?: 'header' | 'red' | 'adopted' | 'pass' | 'ink' };
export type ConsoleProps = { lines: ConsoleLine[]; offAt?: number; onAt?: number; redAt?: number; greenAt?: number; passAt?: number };
const lineColor = (l: ConsoleLine) => (l.tone === 'header' ? C.cyan : l.tone === 'red' ? C.red : C.ink);
const Line: React.FC<{ l: ConsoleLine }> = ({ l }) => {
  if (l.tone === 'adopted' || l.tone === 'pass') {
    const key = l.tone === 'adopted' ? 'adopted' : 'PASS';
    const i = l.text.lastIndexOf(key);
    return <>{l.text.slice(0, i)}<span style={{ color: C.green, textShadow: `0 0 10px ${C.green}88` }}>{key}</span>{l.text.slice(i + key.length)}</>;
  }
  return <span style={{ color: lineColor(l), textShadow: l.tone === 'red' ? `0 0 10px ${C.red}88` : 'none' }}>{l.text}</span>;
};
export const Console: React.FC<ConsoleProps> = ({ lines, offAt = 1e9, onAt = 1e9, redAt = 1e9, greenAt = 1e9, passAt = 1e9 }) => {
  const { t, f, fps } = useT();
  const shown = lines.filter(l => t >= l.at);
  const visible = shown.slice(-11);
  const border = t >= greenAt ? C.green : t >= redAt ? C.red : C.line;
  const glow = t >= greenAt ? ', 0 0 40px rgba(77,255,136,0.25)' : t >= redAt ? ', 0 0 40px rgba(255,64,64,0.35)' : '';
  // CRT power-off (6 frames to a line, 3 to a dot), black, then power-on reversed (9 frames) with a 1-frame flash.
  const fo = (t - offAt) * fps, fn = (t - onAt) * fps;
  let sx = 1, sy = 1, black = false, flash = 0;
  if (t >= offAt && t < onAt) {
    if (fo < 6) sy = Math.max(0.004, 1 - (fo + 1) / 6);
    else if (fo < 9) { sy = 0.004; sx = Math.max(0.003, 1 - (fo - 5) / 3); }
    else black = true;
  } else if (t >= onAt && fn < 9) {
    if (fn < 3) { sy = 0.004; sx = Math.min(1, (fn + 1) / 3); }
    else sy = Math.min(1, (fn - 2) / 6);
    if (Math.floor(fn) === 8) flash = 0.35;
  }
  const cursorOn = Math.floor(t * 2) % 2 === 0;
  const passed = t >= passAt;
  return (
    <AbsoluteFill style={{ background: '#000' }}>
      {!black && (
        <AbsoluteFill style={{ transform: `scale(${sx}, ${sy})`, filter: sy < 1 ? 'brightness(2.2)' : undefined }}>
          <Shell footL="QNX GUEST CONSOLE" footR="REPLAYED FROM LOG" stockLost={3} driverLost={0} pipsDone={4}>
            <div style={{ position: 'absolute', left: 0, right: 0, top: 136, textAlign: 'center' }}>
              <div style={{ fontFamily: PXF, fontSize: 22, color: C.yellow, letterSpacing: 4, textShadow: '0 0 12px rgba(255,210,63,0.7)' }}>BONUS ROUND</div>
              <div style={{ marginTop: 22, fontFamily: PXF, fontSize: 58, letterSpacing: 2, color: C.ink, display: 'flex', justifyContent: 'center', alignItems: 'center', gap: 26,
                textShadow: '-3px 0 0 rgba(255,79,184,0.75), 3px 0 0 rgba(69,230,255,0.65), 0 0 24px rgba(255,244,220,0.25)' }}>
                <Icon name="zap" size={52} color={C.red} style={{ filter: `drop-shadow(0 0 8px ${C.red})` }} />KILL THE REFEREE</div>
              <div style={{ marginTop: 18, fontFamily: VT, fontSize: 40, color: C.cyan, letterSpacing: 2, textShadow: '0 0 10px rgba(69,230,255,0.5)' }}>SIGNAL 9 WHILE THE ARM HOLDS</div>
            </div>
            <div style={{ position: 'absolute', left: 96, right: 96, top: 368, height: 470, background: C.arena, overflow: 'hidden', boxShadow: box(border, 6) + glow }}>
              <div style={{ position: 'absolute', left: '-40%', right: '-40%', bottom: -10, height: '52%', opacity: 0.3, transformOrigin: '50% 100%', transform: 'perspective(260px) rotateX(58deg)',
                backgroundImage: 'linear-gradient(rgba(255,79,184,0.5) 2px, transparent 2px), linear-gradient(90deg, rgba(255,79,184,0.5) 2px, transparent 2px)', backgroundSize: '64px 48px',
                backgroundPosition: 'center bottom', WebkitMaskImage: 'linear-gradient(to top, #000 30%, transparent 100%)' }} />
              <div style={{ position: 'absolute', left: 28, right: 300, top: 24, fontFamily: VT, fontSize: 30, lineHeight: '38px', color: C.ink, letterSpacing: 0.5 }}>
                {visible.map((l, i) => <div key={i} style={{ whiteSpace: 'nowrap' }}><Line l={l} /></div>)}
                <span style={{ display: 'inline-block', width: 14, height: 26, background: C.ink, opacity: cursorOn ? 1 : 0, verticalAlign: 'middle' }} />
              </div>
              <div style={{ position: 'absolute', right: 26, top: 20, textAlign: 'right' }}>
                <span style={{ display: 'block', fontFamily: PXF, fontSize: 52, color: passed ? C.yellow : C.dim, textShadow: passed ? '0 0 14px rgba(255,210,63,0.6)' : 'none' }}>{passed ? '0' : '-'}</span>
                <span style={{ display: 'block', marginTop: 10, fontFamily: PXF, fontSize: 14, color: C.dim, letterSpacing: 2 }}>MOVED</span>
              </div>
            </div>
          </Shell>
        </AbsoluteFill>
      )}
      {flash > 0 && <AbsoluteFill style={{ background: `rgba(255,244,220,${flash})` }} />}
    </AbsoluteFill>
  );
};

// ---------------------------------------------------------------- end card
export const EndCard: React.FC<{ title: string; sub: string; line: string; url: string }> = ({ title, sub, line, url }) => {
  const { f, t } = useT();
  const blinkOn = Math.floor(t) % 2 === 0;
  return (
    <Shell footL="LEROBOT #5324 · #3585 · #5372" footR="3 TRIES PER LEVEL" stockLost={3} driverLost={0} pipsDone={4} trophy>
      <Img src={staticFile('gits/ui/arm-rest.png')} style={{ position: 'absolute', left: 40, top: 420, width: 560, imageRendering: 'pixelated', opacity: 0.2, filter: 'grayscale(1) brightness(1.5)' }} />
      <Img src={staticFile('gits/ui/arm-rest.png')} style={{ position: 'absolute', right: 40, top: 420, width: 560, imageRendering: 'pixelated' }} />
      <div style={{ position: 'absolute', left: 0, right: 0, top: 300, textAlign: 'center', fontFamily: PXF, fontSize: 72, letterSpacing: 4 }}>
        {[...title].map((ch, i) => <span key={i} style={{ display: 'inline-block', color: RAINBOW[i % 4], textShadow: '0 0 18px currentColor', opacity: f >= i ? 1 : 0 }}>{ch === ' ' ? ' ' : ch}</span>)}
      </div>
      <div style={{ position: 'absolute', left: 0, right: 0, top: 420, textAlign: 'center', fontFamily: VT, fontSize: 40, color: C.cyan, letterSpacing: 2, textShadow: '0 0 10px rgba(69,230,255,0.5)' }}>{sub}</div>
      <div style={{ position: 'absolute', left: 0, right: 0, top: 530, textAlign: 'center', fontFamily: PXF, fontSize: 26, color: C.green, textShadow: '0 0 14px rgba(77,255,136,0.55)', lineHeight: 1.6 }}>{line}</div>
      <div style={{ position: 'absolute', left: '50%', top: 680, transform: 'translateX(-50%)', padding: '16px 24px', background: C.bg, fontFamily: PXF, fontSize: 28, color: C.yellow,
        textShadow: '0 0 14px rgba(255,210,63,0.7)', boxShadow: box(C.yellow), opacity: blinkOn ? 1 : 0 }}>PRESS START</div>
      <div style={{ position: 'absolute', left: 0, right: 0, top: 820, textAlign: 'center', fontFamily: VT, fontSize: 34, color: C.dim, letterSpacing: 2 }}>{url}</div>
    </Shell>
  );
};
