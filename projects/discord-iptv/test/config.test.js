const test = require('node:test');
const assert = require('node:assert/strict');

const { loadConfig } = require('../src/config');

test('loadConfig aplica valores por defecto y opcionales', () => {
  const config = loadConfig({
    DISCORD_BOT_TOKEN: 'bot-token',
    DISCORD_USER_TOKEN: 'user-token',
    XTREAM_BASE_URL: 'https://iptv.example.com',
    XTREAM_USERNAME: 'user',
    XTREAM_PASSWORD: 'pass',
    GUILD_ID: 'guild-id'
  });

  assert.equal(config.commandPrefix, '!');
  assert.equal(config.timeZone, 'Europe/Madrid');
  assert.equal(config.ffmpegPath, 'ffmpeg');
  assert.equal(config.notifyChannelId, null);
  assert.equal(config.opsAlertChannelId, null);
  assert.equal(config.authorizedRoleId, '1490437031807942767');
  assert.equal(config.streamWidth, 1920);
  assert.equal(config.streamHeight, 1080);
  assert.equal(config.streamFps, 50);
  assert.equal(config.streamFallbackFps, 30);
  assert.equal(config.streamBitrateKbps, 6000);
  assert.equal(config.streamMaxBitrateKbps, 9000);
  assert.equal(config.streamReadrateInitialBurst, 3);
  assert.equal(config.movistarLaLigaStreamId, null);
  assert.equal(config.laligaStreamId, null);
  assert.equal(config.movistarLaLiga2StreamId, null);
  assert.equal(config.laliga2StreamId, null);
  assert.equal(config.championsStreamId, null);
  assert.equal(config.rtvePlayStreamId, null);
  assert.equal(config.matchDayChannelId, null);
  assert.equal(config.quickAccessChannelId, null);
  assert.equal(config.matchProviderPython, 'python3');
  assert.ok(config.matchProviderScript.endsWith('/scripts/fetch_sofascore_matches.py'));
  assert.ok(config.broadcasterStreamMapPath.endsWith('/config/broadcaster-stream-map.json'));
  assert.ok(config.categoryMenuConfigPath.endsWith('/config/category-menu.json'));
  assert.ok(config.fixedSchedulesPath.endsWith('/config/fixed-schedules.json'));
  assert.ok(config.dataDir.endsWith('/data'));
  assert.ok(config.runtimeStatePath.endsWith('/data/runtime-state.json'));
  assert.ok(config.matchesCachePath.endsWith('/data/matches-cache.json'));
  assert.ok(config.healthPath.endsWith('/data/health.json'));
  assert.ok(config.playlistCachePath.endsWith('/data/playlist-cache.json'));
  assert.equal(config.healthStaleThresholdSeconds, 120);
  assert.equal(config.xtreamRequestTimeoutMs, 15000);
  assert.equal(config.playlistCacheMaxAgeSeconds, 21600);
});

test('loadConfig acepta MOVISTAR_LALIGA_ID y mantiene compatibilidad con el alias antiguo', () => {
  const config = loadConfig({
    DISCORD_BOT_TOKEN: 'bot-token',
    DISCORD_USER_TOKEN: 'user-token',
    XTREAM_BASE_URL: 'https://iptv.example.com',
    XTREAM_USERNAME: 'user',
    XTREAM_PASSWORD: 'pass',
    GUILD_ID: 'guild-id',
    MOVISTAR_LALIGA_ID: '840555'
  });

  assert.equal(config.movistarLaLigaStreamId, '840555');
  assert.equal(config.laligaStreamId, '840555');
});

test('loadConfig acepta MOVISTAR_LALIGA_2_ID y RTVE_PLAY_STREAM_ID', () => {
  const config = loadConfig({
    DISCORD_BOT_TOKEN: 'bot-token',
    DISCORD_USER_TOKEN: 'user-token',
    XTREAM_BASE_URL: 'https://iptv.example.com',
    XTREAM_USERNAME: 'user',
    XTREAM_PASSWORD: 'pass',
    GUILD_ID: 'guild-id',
    MOVISTAR_LALIGA_2_ID: '840556',
    RTVE_PLAY_STREAM_ID: '777000'
  });

  assert.equal(config.movistarLaLiga2StreamId, '840556');
  assert.equal(config.laliga2StreamId, '840556');
  assert.equal(config.rtvePlayStreamId, '777000');
});

test('loadConfig permite separar QUICK_ACCESS_CHANNEL_ID del canal diario', () => {
  const config = loadConfig({
    DISCORD_BOT_TOKEN: 'bot-token',
    DISCORD_USER_TOKEN: 'user-token',
    XTREAM_BASE_URL: 'https://iptv.example.com',
    XTREAM_USERNAME: 'user',
    XTREAM_PASSWORD: 'pass',
    GUILD_ID: 'guild-id',
    MATCH_DAY_CHANNEL_ID: 'daily-1',
    QUICK_ACCESS_CHANNEL_ID: 'quick-2'
  });

  assert.equal(config.matchDayChannelId, 'daily-1');
  assert.equal(config.quickAccessChannelId, 'quick-2');
});

test('loadConfig falla si faltan variables obligatorias', () => {
  assert.throws(
    () => loadConfig({ DISCORD_BOT_TOKEN: 'bot-token' }),
    /Faltan variables de entorno obligatorias/
  );
});

test('loadConfig falla si la zona horaria es inválida', () => {
  assert.throws(
    () =>
      loadConfig({
        DISCORD_BOT_TOKEN: 'bot-token',
        DISCORD_USER_TOKEN: 'user-token',
        XTREAM_BASE_URL: 'https://iptv.example.com',
        XTREAM_USERNAME: 'user',
        XTREAM_PASSWORD: 'pass',
        GUILD_ID: 'guild-id',
        BOT_TIMEZONE: 'Mars/Base'
      }),
    /BOT_TIMEZONE no es válida/
  );
});

test('loadConfig falla si una variable de perfil de stream es inválida', () => {
  assert.throws(
    () =>
      loadConfig({
        DISCORD_BOT_TOKEN: 'bot-token',
        DISCORD_USER_TOKEN: 'user-token',
        XTREAM_BASE_URL: 'https://iptv.example.com',
        XTREAM_USERNAME: 'user',
        XTREAM_PASSWORD: 'pass',
        GUILD_ID: 'guild-id',
        STREAM_FPS: '0'
      }),
    /STREAM_FPS debe ser un entero positivo/
  );
});
