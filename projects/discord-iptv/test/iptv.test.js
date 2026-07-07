const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const {
  buildXtreamLiveUrl,
  loadPlaylist,
  loadPlaylistDetailed,
  normalizeChannelName,
  normalizeStreamId,
  resolveChannel,
  resolveChannelByStreamId
} = require('../src/utils/iptv');

const playlist = [
  { name: 'M+ Liga de Campeones', url: 'one', streamId: '1001' },
  { name: 'M+ Liga de Campeones 2', url: 'two', streamId: '1002' },
  { name: 'DAZN LaLiga', url: 'three', streamId: '1003' }
];

test('normalizeChannelName elimina tildes y caracteres extra', () => {
  assert.equal(normalizeChannelName('  M+ LÍGA   de Campeones '), 'm liga de campeones');
});

test('buildXtreamLiveUrl construye la URL reproducible estándar', () => {
  assert.equal(
    buildXtreamLiveUrl({
      baseUrl: 'https://iptv.example.com/',
      username: 'user',
      password: 'pass',
      streamId: 123
    }),
    'https://iptv.example.com/live/user/pass/123.ts'
  );
});

test('normalizeStreamId limpia el valor del identificador', () => {
  assert.equal(normalizeStreamId(' 00123 '), '00123');
});

test('loadPlaylist carga canales live desde Xtream', async () => {
  const calls = [];
  const fakeHttpClient = {
    async get(url, options) {
      calls.push({ url, options });
      if (options.params.action === 'get_live_categories') {
        return {
          data: [
            { category_id: '5', category_name: 'Fútbol España' },
            { category_id: '7', category_name: 'Champions' }
          ]
        };
      }

      return {
        data: [
          { name: 'Canal 1', stream_id: 11, category_id: '5' },
          { name: 'Canal 2', stream_id: 12, category_id: '7' }
        ]
      };
    }
  };

  const result = await loadPlaylist(
    {
      xtreamBaseUrl: 'https://iptv.example.com/',
      xtreamUsername: 'user',
      xtreamPassword: 'pass'
    },
    fakeHttpClient
  );

  assert.equal(calls.length, 2);
  assert.equal(calls[0].url, 'https://iptv.example.com/player_api.php');
  assert.equal(calls[0].options.params.action, 'get_live_streams');
  assert.equal(result.length, 2);
  assert.equal(result[0].url, 'https://iptv.example.com/live/user/pass/11.ts');
  assert.equal(result[0].categoryName, 'Fútbol España');
});

test('loadPlaylist usa category_ids como fallback si Xtream no trae category_id', async () => {
  const fakeHttpClient = {
    async get(url, options) {
      if (options.params.action === 'get_live_categories') {
        return {
          data: [{ category_id: '608', category_name: 'ES| TDT ESPAÑA VIP' }]
        };
      }

      return {
        data: [
          { name: 'Telecinco HD', stream_id: 840232, category_ids: ['608', '549'] }
        ]
      };
    }
  };

  const result = await loadPlaylist(
    {
      xtreamBaseUrl: 'https://iptv.example.com/',
      xtreamUsername: 'user',
      xtreamPassword: 'pass'
    },
    fakeHttpClient
  );

  assert.equal(result[0].categoryId, '608');
  assert.equal(result[0].categoryName, 'ES| TDT ESPAÑA VIP');
});

test('loadPlaylistDetailed aplica timeout y guarda caché cuando Xtream responde', async () => {
  const tempDir = fs.mkdtempSync(path.join(os.tmpdir(), 'iptv-playlist-'));
  const playlistCachePath = path.join(tempDir, 'playlist-cache.json');
  const calls = [];
  const fakeHttpClient = {
    async get(url, options) {
      calls.push({ url, options });
      if (options.params.action === 'get_live_categories') {
        return { data: [{ category_id: '5', category_name: 'Fútbol España' }] };
      }

      return {
        data: [{ name: 'Canal 1', stream_id: 11, category_id: '5' }]
      };
    }
  };

  const result = await loadPlaylistDetailed(
    {
      xtreamBaseUrl: 'https://iptv.example.com/',
      xtreamUsername: 'user',
      xtreamPassword: 'pass',
      xtreamRequestTimeoutMs: 4321,
      playlistCachePath,
      playlistCacheMaxAgeSeconds: 300
    },
    fakeHttpClient
  );

  assert.equal(result.source, 'xtream');
  assert.equal(result.usingCache, false);
  assert.equal(result.playlist.length, 1);
  assert.equal(calls[0].options.timeout, 4321);
  assert.match(fs.readFileSync(playlistCachePath, 'utf8'), /Canal 1/);
});

test('loadPlaylistDetailed usa caché local si Xtream falla', async () => {
  const tempDir = fs.mkdtempSync(path.join(os.tmpdir(), 'iptv-playlist-'));
  const playlistCachePath = path.join(tempDir, 'playlist-cache.json');
  fs.writeFileSync(
    playlistCachePath,
    JSON.stringify({
      fetchedAt: new Date().toISOString(),
      playlist: [{ name: 'Canal cache', url: 'cached', streamId: '99', categoryId: null, categoryName: null }]
    })
  );

  const fakeHttpClient = {
    async get() {
      throw new Error('Xtream timeout');
    }
  };

  const result = await loadPlaylistDetailed(
    {
      xtreamBaseUrl: 'https://iptv.example.com/',
      xtreamUsername: 'user',
      xtreamPassword: 'pass',
      playlistCachePath,
      playlistCacheMaxAgeSeconds: 300
    },
    fakeHttpClient
  );

  assert.equal(result.source, 'cache');
  assert.equal(result.usingCache, true);
  assert.equal(result.playlist[0].streamId, '99');
  assert.match(result.error, /Xtream timeout/);
});

test('resolveChannel prioriza la coincidencia exacta', () => {
  const result = resolveChannel(playlist, 'DAZN LaLiga');
  assert.equal(result.channel?.url, 'three');
  assert.equal(result.reason, null);
});

test('resolveChannel detecta coincidencia parcial única', () => {
  const result = resolveChannel(playlist, 'campeones 2');
  assert.equal(result.channel?.url, 'two');
});

test('resolveChannel informa ambigüedad si hay varias coincidencias parciales', () => {
  const result = resolveChannel(playlist, 'liga de campeones');
  assert.equal(result.channel, null);
  assert.equal(result.reason, 'ambiguous');
  assert.equal(result.matches.length, 2);
});

test('resolveChannel informa not_found cuando no encuentra canal', () => {
  const result = resolveChannel(playlist, 'Eurosport');
  assert.equal(result.channel, null);
  assert.equal(result.reason, 'not_found');
});

test('resolveChannelByStreamId encuentra el canal por id', () => {
  const result = resolveChannelByStreamId(playlist, '1002');
  assert.equal(result.channel?.url, 'two');
  assert.equal(result.reason, null);
});

test('resolveChannelByStreamId falla con id inválido', () => {
  const result = resolveChannelByStreamId(playlist, 'abc');
  assert.equal(result.channel, null);
  assert.equal(result.reason, 'invalid_id');
});

test('resolveChannelByStreamId falla con id inexistente', () => {
  const result = resolveChannelByStreamId(playlist, '9999');
  assert.equal(result.channel, null);
  assert.equal(result.reason, 'not_found');
});
