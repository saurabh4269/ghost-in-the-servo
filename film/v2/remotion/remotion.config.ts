import { Config } from '@remotion/cli/config';

// Shared defaults for every film. The render wrapper (../prajna/render.sh) passes the rest.
Config.setVideoImageFormat('jpeg');
Config.setJpegQuality(92);
Config.setPixelFormat('yuv420p');
Config.setCodec('h264');
Config.setCrf(18);
Config.setOverwriteOutput(true);
Config.setChromiumOpenGlRenderer('swangle'); // software GL: works on headless Linux nodes without a GPU display
