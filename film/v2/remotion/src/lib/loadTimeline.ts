import { CalculateMetadataFunction, staticFile } from 'remotion';
import type { Cue, FramesLayer, ResolvedTimeline, ResolvedVoice, Timeline, TimelineProps } from './types';

const getJSON = async (p: string) => {
  const r = await fetch(staticFile(p));
  if (!r.ok) throw new Error(`cannot load public/${p} (HTTP ${r.status})`);
  return r.json();
};

// "[laughs] It just... wanders off." -> "It just... wanders off."  (audio tags are never shown)
export const stripTags = (s: string) => s.replace(/\[[^\]]*\]/g, ' ').replace(/\s+/g, ' ').trim();

// Split a spoken line into caption chunks of <= maxWords words, timed by word count inside the clip.
// (ElevenLabs word timestamps are not reliable enough for subtitles; see hackathon-demo-video.)
export function captionsFromVoice(v: ResolvedVoice[], maxWords = 6): Cue[] {
  const out: Cue[] = [];
  for (const c of v) {
    const words = stripTags(c.text).split(' ').filter(Boolean);
    if (!words.length) continue;
    // break at sentence ends first, then by length
    const chunks: string[][] = [];
    let cur: string[] = [];
    for (const w of words) {
      cur.push(w);
      if (cur.length >= maxWords || /[.!?…]$/.test(w)) { chunks.push(cur); cur = []; }
    }
    if (cur.length) chunks.push(cur);
    const lead = 0.12, speak = Math.max(0.3, c.dur - lead - 0.1);
    let t = c.at + lead;
    for (const ch of chunks) {
      const d = speak * (ch.join(' ').length / words.join(' ').length);
      out.push({ start: t, end: t + d, text: ch.join(' ') });
      t += d;
    }
  }
  return out;
}

export const timelineMetadata: CalculateMetadataFunction<TimelineProps> = async ({ props }) => {
  const tl: Timeline = await getJSON(props.timeline);
  const fps = tl.fps ?? 30;

  // frame sequences: fill count / fps / ext from capture's manifest.json
  for (const l of tl.video) {
    if (l.type !== 'frames') continue;
    const f = l as FramesLayer;
    if (f.count == null || f.fps == null || f.ext == null) {
      const m = await getJSON(`${f.dir}/manifest.json`);
      f.count ??= m.frames; f.fps ??= m.fps; f.ext ??= m.ext;
    }
  }

  // voice: durations and text from voice/el.py's lines.json
  let voiceResolved: ResolvedVoice[] = [];
  if (tl.voice) {
    const lines = await getJSON(`${tl.voice.dir}/lines.json`);
    const byId: Record<string, { file: string; dur: number; text: string }> = {};
    for (const l of lines.lines) byId[l.id] = l;
    voiceResolved = tl.voice.cues.map(c => {
      const l = byId[c.id];
      if (!l) throw new Error(`voice cue ${c.id} not in ${tl.voice!.dir}/lines.json`);
      return { id: c.id, src: `${tl.voice!.dir}/${l.file}`, at: c.at, dur: l.dur, text: l.text, volume: c.volume ?? 1 };
    });
    const sorted = [...voiceResolved].sort((a, b) => a.at - b.at);
    for (let i = 1; i < sorted.length; i++)
      if (sorted[i - 1].at + sorted[i - 1].dur > sorted[i].at + 0.01)
        console.warn(`voice ${sorted[i - 1].id} overlaps ${sorted[i].id}`);
  }
  const captionsResolved = [
    ...(tl.voice && tl.voice.captions !== false ? captionsFromVoice(voiceResolved, tl.voice.maxWords) : []),
    ...(tl.captions ?? []),
  ].sort((a, b) => a.start - b.start);

  const ends = [
    ...tl.video.map(l => l.start + l.dur),
    ...voiceResolved.map(v => v.at + v.dur),
    ...(tl.sfx ?? []).map(s => s.at + 0.5),
  ];
  const durationResolved = tl.duration ?? Math.max(1, ...ends);
  const resolved: ResolvedTimeline = { ...tl, voiceResolved, captionsResolved, durationResolved };
  return {
    durationInFrames: Math.max(1, Math.round(durationResolved * fps)),
    fps,
    width: tl.width ?? 1920,
    height: tl.height ?? 1080,
    props: { ...props, resolved },
  };
};
