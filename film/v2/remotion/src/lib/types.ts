// The timeline JSON a film is built from. All times are in SECONDS of film time.
// Paths are relative to public/ (Remotion's staticFile root).

export type Theme = {
  font?: string;          // display font family (titles)
  captionFont?: string;   // caption font family
  fg?: string;            // text colour
  accent?: string;        // highlight colour (the *word* in a caption, title accents)
  captionBg?: string;     // caption plate background
  captionSize?: number;   // caption font size in px at 1080p
  captionBottom?: number; // caption distance from the bottom in px
  captionRadius?: number;
  captionUpper?: boolean; // uppercase captions (arcade looks)
  titleSize?: number;
};

export type FontSpec = { family: string; src: string; weight?: string | number; style?: string };

type LayerBase = {
  start: number;          // film time the layer appears
  dur: number;            // how long it stays
  fadeIn?: number;        // seconds
  fadeOut?: number;
  style?: Record<string, string | number>; // extra CSS for the layer box
};

// A captured frame sequence (capture/capture.mjs output: f_00000.png ... + manifest.json).
export type FramesLayer = LayerBase & {
  type: 'frames';
  dir: string;            // folder under public/ holding the frames and manifest.json
  from?: number;          // seconds into the sequence to start at (default 0)
  rate?: number;          // playback rate (0.5 = half speed); default 1
  hold?: boolean;         // hold the last frame past the end (default true)
  fit?: 'cover' | 'contain';
  // filled from manifest.json by calculateMetadata when omitted:
  count?: number; fps?: number; ext?: string;
  zoom?: { from?: number; to?: number; x?: number; y?: number }; // slow push-in, x/y = focus 0..1
};
export type VideoLayer = LayerBase & { type: 'video'; src: string; from?: number; rate?: number; volume?: number; muted?: boolean; fit?: 'cover' | 'contain' };
export type ImageLayer = LayerBase & { type: 'image'; src: string; kenBurns?: boolean; fit?: 'cover' | 'contain' };
export type TitleLayer = LayerBase & { type: 'title'; text: string; sub?: string; position?: 'center' | 'lower' | 'top' };
export type ColorLayer = LayerBase & { type: 'color'; color: string };
// Film-specific overlay (Ghost in the Servo: src/gits/Overlays.tsx): kind picks the component, props are passed through.
export type CustomLayer = LayerBase & { type: 'custom'; kind: 'strip' | 'stinger' | 'flip' | 'console' | 'endcard'; props?: Record<string, unknown> };
export type Layer = FramesLayer | VideoLayer | ImageLayer | TitleLayer | ColorLayer | CustomLayer;

export type Cue = { start: number; end: number; text: string };

export type VoiceCue = { id: string; at: number; volume?: number };
export type ResolvedVoice = { id: string; src: string; at: number; dur: number; text: string; volume: number };

export type MusicTrack = {
  src: string; start?: number; end?: number; volume?: number; // linear gain 0..1
  fadeIn?: number; fadeOut?: number; loop?: boolean; from?: number; duck?: boolean; // duck under the voice (default true)
};
export type Sfx = { src: string; at: number; volume?: number; duck?: boolean };

export type Timeline = {
  fps?: number; width?: number; height?: number;
  duration?: number;      // seconds; default = the end of the last layer / voice / sfx
  background?: string;
  theme?: Theme;
  fonts?: FontSpec[];
  video: Layer[];
  voice?: { dir: string; cues: VoiceCue[]; captions?: boolean; maxWords?: number };
  captions?: Cue[];       // explicit captions (added to the auto ones from the voice)
  music?: MusicTrack[];
  sfx?: Sfx[];
  duck?: { db?: number; attack?: number; release?: number }; // music/sfx gain under speech
};

// What the composition receives after calculateMetadata resolved the JSON files.
export type ResolvedTimeline = Timeline & { voiceResolved: ResolvedVoice[]; captionsResolved: Cue[]; durationResolved: number };
export type TimelineProps = { timeline: string; resolved?: ResolvedTimeline };
