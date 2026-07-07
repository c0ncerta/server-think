const path = require('path');

try {
  require('dotenv').config();
} catch (error) {
  if (error.code !== 'MODULE_NOT_FOUND') {
    throw error;
  }
}

const DEFAULT_TIMEZONE = 'Europe/Madrid';
const DEFAULT_COMMAND_PREFIX = '!';
const DEFAULT_MOVISTAR_LALIGA_STREAM_ID = null;
const DEFAULT_MOVISTAR_LALIGA_2_STREAM_ID = null;
const DEFAULT_CHAMPIONS_STREAM_ID = null;
const DEFAULT_RTVE_PLAY_STREAM_ID = null;
const DEFAULT_AUTHORIZED_ROLE_ID = '1490437031807942767';
const DEFAULT_STREAM_WIDTH = 1920;
const DEFAULT_STREAM_HEIGHT = 1080;
const DEFAULT_STREAM_FPS = 50;
const DEFAULT_STREAM_FALLBACK_FPS = 30;
const DEFAULT_STREAM_BITRATE_KBPS = 6000;
const DEFAULT_STREAM_MAX_BITRATE_KBPS = 9000;
const DEFAULT_STREAM_READRATE_INITIAL_BURST = 3;
const DEFAULT_MATCH_PROVIDER_PYTHON = 'python3';
const DEFAULT_DATA_DIR = 'data';
const DEFAULT_HEALTH_STALE_THRESHOLD_SECONDS = 120;
const DEFAULT_XTREAM_REQUEST_TIMEOUT_MS = 15000;
const DEFAULT_PLAYLIST_CACHE_MAX_AGE_SECONDS = 6 * 60 * 60;

// Secondary streamer defaults (720p 30fps)
const DEFAULT_STREAM_WIDTH_2 = 1280;
const DEFAULT_STREAM_HEIGHT_2 = 720;
const DEFAULT_STREAM_FPS_2 = 30;
const DEFAULT_STREAM_FALLBACK_FPS_2 = 30;
const DEFAULT_STREAM_BITRATE_KBPS_2 = 3000;
const DEFAULT_STREAM_MAX_BITRATE_KBPS_2 = 4500;
const DEFAULT_STREAM_READRATE_INITIAL_BURST_2 = 3;

function getMissingVariables(env, requiredKeys) {
  return requiredKeys.filter((key) => !env[key] || !String(env[key]).trim());
}

function isValidTimeZone(timeZone) {
  try {
    Intl.DateTimeFormat('en-US', { timeZone });
    return true;
  } catch (error) {
    return false;
  }
}

function parsePositiveInteger(value, variableName, fallbackValue) {
  if (value === undefined || value === null || value === '') {
    return fallbackValue;
  }

  const parsed = Number.parseInt(String(value), 10);
  if (!Number.isInteger(parsed) || parsed <= 0) {
    throw new Error(`${variableName} debe ser un entero positivo.`);
  }

  return parsed;
}

function resolveFromProjectRoot(projectRoot, candidatePath, fallbackPath) {
  const value = candidatePath || fallbackPath;
  if (!value) {
    return value;
  }

  return path.isAbsolute(value) ? value : path.resolve(projectRoot, value);
}

function buildSecondaryStreamerConfig(env) {
  if (!env.DISCORD_USER_TOKEN_2 || !String(env.DISCORD_USER_TOKEN_2).trim()) {
    return null;
  }

  return {
    discordUserToken: env.DISCORD_USER_TOKEN_2,
    streamWidth: parsePositiveInteger(env.STREAM_WIDTH_2, 'STREAM_WIDTH_2', DEFAULT_STREAM_WIDTH_2),
    streamHeight: parsePositiveInteger(env.STREAM_HEIGHT_2, 'STREAM_HEIGHT_2', DEFAULT_STREAM_HEIGHT_2),
    streamFps: parsePositiveInteger(env.STREAM_FPS_2, 'STREAM_FPS_2', DEFAULT_STREAM_FPS_2),
    streamFallbackFps: parsePositiveInteger(env.STREAM_FALLBACK_FPS_2, 'STREAM_FALLBACK_FPS_2', DEFAULT_STREAM_FALLBACK_FPS_2),
    streamBitrateKbps: parsePositiveInteger(env.STREAM_BITRATE_KBPS_2, 'STREAM_BITRATE_KBPS_2', DEFAULT_STREAM_BITRATE_KBPS_2),
    streamMaxBitrateKbps: parsePositiveInteger(env.STREAM_MAX_BITRATE_KBPS_2, 'STREAM_MAX_BITRATE_KBPS_2', DEFAULT_STREAM_MAX_BITRATE_KBPS_2),
    streamReadrateInitialBurst: parsePositiveInteger(env.STREAM_READRATE_INITIAL_BURST_2, 'STREAM_READRATE_INITIAL_BURST_2', DEFAULT_STREAM_READRATE_INITIAL_BURST_2)
  };
}

function loadConfig(env = process.env) {
  const missingVariables = getMissingVariables(env, [
    'DISCORD_BOT_TOKEN',
    'DISCORD_USER_TOKEN',
    'XTREAM_BASE_URL',
    'XTREAM_USERNAME',
    'XTREAM_PASSWORD',
    'GUILD_ID'
  ]);

  if (missingVariables.length > 0) {
    throw new Error(
      `Faltan variables de entorno obligatorias: ${missingVariables.join(', ')}`
    );
  }

  const timeZone = env.BOT_TIMEZONE || DEFAULT_TIMEZONE;
  if (!isValidTimeZone(timeZone)) {
    throw new Error(`BOT_TIMEZONE no es válida: ${timeZone}`);
  }

  const streamWidth = parsePositiveInteger(
    env.STREAM_WIDTH,
    'STREAM_WIDTH',
    DEFAULT_STREAM_WIDTH
  );
  const streamHeight = parsePositiveInteger(
    env.STREAM_HEIGHT,
    'STREAM_HEIGHT',
    DEFAULT_STREAM_HEIGHT
  );
  const streamFps = parsePositiveInteger(env.STREAM_FPS, 'STREAM_FPS', DEFAULT_STREAM_FPS);
  const streamFallbackFps = parsePositiveInteger(
    env.STREAM_FALLBACK_FPS,
    'STREAM_FALLBACK_FPS',
    DEFAULT_STREAM_FALLBACK_FPS
  );
  const streamBitrateKbps = parsePositiveInteger(
    env.STREAM_BITRATE_KBPS,
    'STREAM_BITRATE_KBPS',
    DEFAULT_STREAM_BITRATE_KBPS
  );
  const streamMaxBitrateKbps = parsePositiveInteger(
    env.STREAM_MAX_BITRATE_KBPS,
    'STREAM_MAX_BITRATE_KBPS',
    DEFAULT_STREAM_MAX_BITRATE_KBPS
  );
  const streamReadrateInitialBurst = parsePositiveInteger(
    env.STREAM_READRATE_INITIAL_BURST,
    'STREAM_READRATE_INITIAL_BURST',
    DEFAULT_STREAM_READRATE_INITIAL_BURST
  );
  const projectRoot = path.resolve(__dirname, '..', '..');

  const secondaryStreamer = buildSecondaryStreamerConfig(env);

  return {
    discordBotToken: env.DISCORD_BOT_TOKEN,
    discordUserToken: env.DISCORD_USER_TOKEN,
    discordApplicationId: env.DISCORD_APPLICATION_ID || null,
    xtreamBaseUrl: env.XTREAM_BASE_URL,
    xtreamUsername: env.XTREAM_USERNAME,
    xtreamPassword: env.XTREAM_PASSWORD,
    guildId: env.GUILD_ID,
    voiceTemplateChannelId: env.VOICE_TEMPLATE_CHANNEL_ID || null,
    commandPrefix: env.COMMAND_PREFIX || DEFAULT_COMMAND_PREFIX,
    footballApiKey: env.FOOTBALL_API_KEY || null,
    movistarLaLigaStreamId:
      env.MOVISTAR_LALIGA_ID || env.LALIGA_STREAM_ID || DEFAULT_MOVISTAR_LALIGA_STREAM_ID,
    laligaStreamId:
      env.MOVISTAR_LALIGA_ID || env.LALIGA_STREAM_ID || DEFAULT_MOVISTAR_LALIGA_STREAM_ID,
    movistarLaLiga2StreamId:
      env.MOVISTAR_LALIGA_2_ID || env.LALIGA_2_STREAM_ID || DEFAULT_MOVISTAR_LALIGA_2_STREAM_ID,
    laliga2StreamId:
      env.MOVISTAR_LALIGA_2_ID || env.LALIGA_2_STREAM_ID || DEFAULT_MOVISTAR_LALIGA_2_STREAM_ID,
    championsStreamId: env.CHAMPIONS_STREAM_ID || DEFAULT_CHAMPIONS_STREAM_ID,
    rtvePlayStreamId: env.RTVE_PLAY_STREAM_ID || DEFAULT_RTVE_PLAY_STREAM_ID,
    matchDayChannelId: env.MATCH_DAY_CHANNEL_ID || null,
    quickAccessChannelId: env.QUICK_ACCESS_CHANNEL_ID || env.MATCH_DAY_CHANNEL_ID || null,
    notifyChannelId: env.NOTIFY_CHANNEL_ID || null,
    opsAlertChannelId: env.OPS_ALERT_CHANNEL_ID || null,
    authorizedRoleId: env.AUTHORIZED_ROLE_ID || DEFAULT_AUTHORIZED_ROLE_ID,
    timeZone,
    ffmpegPath: env.FFMPEG_PATH || 'ffmpeg',
    streamWidth,
    streamHeight,
    streamFps,
    streamFallbackFps,
    streamBitrateKbps,
    streamMaxBitrateKbps,
    streamReadrateInitialBurst,
    projectRoot,
    matchProviderPython: env.MATCH_PROVIDER_PYTHON || DEFAULT_MATCH_PROVIDER_PYTHON,
    matchProviderScript: resolveFromProjectRoot(
      projectRoot,
      env.MATCH_PROVIDER_SCRIPT,
      'scripts/fetch_sofascore_matches.py'
    ),
    broadcasterStreamMapPath: resolveFromProjectRoot(
      projectRoot,
      env.BROADCASTER_STREAM_MAP_PATH,
      'config/broadcaster-stream-map.json'
    ),
    categoryMenuConfigPath: resolveFromProjectRoot(
      projectRoot,
      env.CATEGORY_MENU_CONFIG_PATH,
      'config/category-menu.json'
    ),
    fixedSchedulesPath: resolveFromProjectRoot(
      projectRoot,
      env.FIXED_SCHEDULES_PATH,
      'config/fixed-schedules.json'
    ),
    dataDir: resolveFromProjectRoot(projectRoot, env.DATA_DIR, DEFAULT_DATA_DIR),
    runtimeStatePath: resolveFromProjectRoot(
      projectRoot,
      env.RUNTIME_STATE_PATH,
      path.join(env.DATA_DIR || DEFAULT_DATA_DIR, 'runtime-state.json')
    ),
    matchesCachePath: resolveFromProjectRoot(
      projectRoot,
      env.MATCHES_CACHE_PATH,
      path.join(env.DATA_DIR || DEFAULT_DATA_DIR, 'matches-cache.json')
    ),
    healthPath: resolveFromProjectRoot(
      projectRoot,
      env.HEALTH_PATH,
      path.join(env.DATA_DIR || DEFAULT_DATA_DIR, 'health.json')
    ),
    playlistCachePath: resolveFromProjectRoot(
      projectRoot,
      env.PLAYLIST_CACHE_PATH,
      path.join(env.DATA_DIR || DEFAULT_DATA_DIR, 'playlist-cache.json')
    ),
    healthStaleThresholdSeconds: parsePositiveInteger(
      env.HEALTH_STALE_THRESHOLD_SECONDS,
      'HEALTH_STALE_THRESHOLD_SECONDS',
      DEFAULT_HEALTH_STALE_THRESHOLD_SECONDS
    ),
    xtreamRequestTimeoutMs: parsePositiveInteger(
      env.XTREAM_REQUEST_TIMEOUT_MS,
      'XTREAM_REQUEST_TIMEOUT_MS',
      DEFAULT_XTREAM_REQUEST_TIMEOUT_MS
    ),
    playlistCacheMaxAgeSeconds: parsePositiveInteger(
      env.PLAYLIST_CACHE_MAX_AGE_SECONDS,
      'PLAYLIST_CACHE_MAX_AGE_SECONDS',
      DEFAULT_PLAYLIST_CACHE_MAX_AGE_SECONDS
    ),
    secondaryStreamer
  };
}

function getConfigWarnings(config) {
  const warnings = [];

  if (!config.matchDayChannelId) {
    warnings.push(
      'MATCH_DAY_CHANNEL_ID no está configurado. El embed de partidos del día no se enviará.'
    );
  }

  if (!config.voiceTemplateChannelId) {
    warnings.push(
      'VOICE_TEMPLATE_CHANNEL_ID no está configurado. Los canales temporales no podrán arrancar sin ese valor.'
    );
  }

  return warnings;
}

module.exports = {
  DEFAULT_COMMAND_PREFIX,
  DEFAULT_TIMEZONE,
  DEFAULT_AUTHORIZED_ROLE_ID,
  DEFAULT_MOVISTAR_LALIGA_STREAM_ID,
  DEFAULT_MOVISTAR_LALIGA_2_STREAM_ID,
  DEFAULT_CHAMPIONS_STREAM_ID,
  DEFAULT_RTVE_PLAY_STREAM_ID,
  DEFAULT_STREAM_WIDTH,
  DEFAULT_STREAM_HEIGHT,
  DEFAULT_STREAM_FPS,
  DEFAULT_STREAM_FALLBACK_FPS,
  DEFAULT_STREAM_BITRATE_KBPS,
  DEFAULT_STREAM_MAX_BITRATE_KBPS,
  DEFAULT_STREAM_READRATE_INITIAL_BURST,
  DEFAULT_MATCH_PROVIDER_PYTHON,
  DEFAULT_DATA_DIR,
  DEFAULT_HEALTH_STALE_THRESHOLD_SECONDS,
  DEFAULT_XTREAM_REQUEST_TIMEOUT_MS,
  DEFAULT_PLAYLIST_CACHE_MAX_AGE_SECONDS,
  loadConfig,
  getConfigWarnings
};
