const test = require('node:test');
const assert = require('node:assert/strict');

const {
  loadBroadcasterStreamMap,
  resolveBroadcasterMapping,
  selectMappedBroadcaster,
  isDisallowedBroadcasterName
} = require('../src/utils/broadcaster-map');

test('loadBroadcasterStreamMap carga aliases y streamIds', () => {
  const map = loadBroadcasterStreamMap(
    {
      broadcasterStreamMapPath: '/project/config/broadcaster-stream-map.json',
      movistarLaLigaStreamId: null,
      laligaStreamId: null
    },
    {
      readFileSync() {
        return JSON.stringify({
          broadcasters: [
            {
              name: 'DAZN LaLiga',
              streams: [
                { streamId: '12345', quality: 'hevc', priority: 1 },
                { streamId: '12346', quality: 'hd', priority: 2 }
              ],
              secondaryStreams: [
                { streamId: '22345', quality: 'main', priority: 1 }
              ],
              aliases: ['DAZN La Liga']
            }
          ]
        });
      }
    }
  );

  assert.equal(map.length, 1);
  assert.deepEqual(map[0].streamIds, ['12345', '12346']);
  assert.deepEqual(map[0].secondaryStreamIds, ['22345']);
  assert.equal(map[0].streams[0].quality, 'hevc');
  assert.equal(map[0].selectionPriority, 100);
  assert.ok(map[0].aliases.includes('dazn la liga'));
});

test('loadBroadcasterStreamMap añade fallback implícito para M+ LaLiga TV si existe LALIGA_STREAM_ID', () => {
  const map = loadBroadcasterStreamMap(
    {
      broadcasterStreamMapPath: '/project/config/broadcaster-stream-map.json',
      movistarLaLigaStreamId: '840555'
    },
    {
      readFileSync() {
        return JSON.stringify({
          broadcasters: [
            {
              name: 'DAZN LaLiga',
              streams: [{ streamId: '12345', quality: 'hevc', priority: 1 }]
            }
          ]
        });
      }
    }
  );

  const fallback = map.find((entry) => entry.name === 'M+ LaLiga TV');
  assert.ok(fallback);
  assert.equal(fallback.streamIds[0], '840555');
  assert.ok(fallback.aliases.includes('movistar laliga tv'));
});

test('loadBroadcasterStreamMap añade fallbacks implícitos para M+ LaLiga TV 2 y RTVE Play', () => {
  const map = loadBroadcasterStreamMap(
    {
      broadcasterStreamMapPath: '/project/config/broadcaster-stream-map.json',
      movistarLaLiga2StreamId: '840556',
      rtvePlayStreamId: '777000'
    },
    {
      readFileSync() {
        return JSON.stringify({ broadcasters: [] });
      }
    }
  );

  const laliga2 = map.find((entry) => entry.name === 'M+ LaLiga TV 2');
  const rtve = map.find((entry) => entry.name === 'RTVE Play');

  assert.ok(laliga2);
  assert.equal(laliga2.streamIds[0], '840556');
  assert.ok(laliga2.aliases.includes('movistar laliga tv 2'));
  assert.ok(rtve);
  assert.equal(rtve.streamIds[0], '777000');
});

test('resolveBroadcasterMapping resuelve por alias', () => {
  const entry = resolveBroadcasterMapping(
    [
      {
        name: 'DAZN LaLiga',
        normalizedName: 'dazn laliga',
        aliases: ['dazn la liga'],
        streamIds: ['12345']
      }
    ],
    'DAZN La Liga'
  );

  assert.equal(entry.streamIds[0], '12345');
});

test('resolveBroadcasterMapping resuelve M+ LaLiga TV con alias heredado del env legacy', () => {
  const entry = resolveBroadcasterMapping(
    [
      {
        name: 'M+ LaLiga TV',
        normalizedName: 'm laliga tv',
        aliases: ['movistar laliga tv', 'm laliga tv'],
        streamIds: ['840555']
      }
    ],
    'Movistar LaLiga TV'
  );

  assert.equal(entry.streamIds[0], '840555');
});

test('selectMappedBroadcaster devuelve el primer broadcaster con mapeo', () => {
  const selection = selectMappedBroadcaster(
    {
      broadcasters: [
        { name: 'Canal sin mapear', countryCode: 'ES' },
        { name: 'DAZN LaLiga', countryCode: 'ES' }
      ]
    },
    [
      {
        name: 'DAZN LaLiga',
        normalizedName: 'dazn laliga',
        aliases: [],
        streamIds: ['12345']
      }
    ]
  );

  assert.equal(selection.broadcaster.name, 'DAZN LaLiga');
  assert.equal(selection.mapping.streamIds[0], '12345');
});

test('selectMappedBroadcaster prioriza el broadcaster con mejor selectionPriority', () => {
  const selection = selectMappedBroadcaster(
    {
      broadcasters: [
        { name: 'Prime Video', countryCode: 'ES' },
        { name: 'Movistar Liga de Campeones', countryCode: 'ES' }
      ]
    },
    [
      {
        name: 'Prime Video',
        normalizedName: 'prime video',
        aliases: [],
        selectionPriority: 50,
        streamIds: ['99999']
      },
      {
        name: 'Movistar Liga de Campeones',
        normalizedName: 'movistar liga de campeones',
        aliases: ['m liga de campeones'],
        selectionPriority: 1,
        streamIds: ['67890']
      }
    ]
  );

  assert.equal(selection.broadcaster.name, 'Movistar Liga de Campeones');
  assert.equal(selection.mapping.streamIds[0], '67890');
});

test('selectMappedBroadcaster ignora Movistar+ si no existe mapeo específico para esa opción genérica', () => {
  const selection = selectMappedBroadcaster(
    {
      broadcasters: [{ name: 'Movistar+', countryCode: 'ES' }]
    },
    [
      {
        name: 'Movistar Liga de Campeones',
        normalizedName: 'movistar liga de campeones',
        aliases: ['m liga de campeones'],
        selectionPriority: 1,
        streamIds: ['67890']
      }
    ]
  );

  assert.equal(selection, null);
});

test('resolveBroadcasterMapping bloquea broadcasters explícitamente no válidos', () => {
  const mapEntries = [
    {
      name: 'Prime Video',
      normalizedName: 'prime video',
      aliases: [],
      streamIds: ['99999']
    },
    {
      name: 'LaLiga TV (Bar)',
      normalizedName: 'laliga tv bar',
      aliases: [],
      streamIds: ['99998']
    },
    {
      name: 'Movistar+',
      normalizedName: 'movistar',
      aliases: [],
      streamIds: ['99997']
    }
  ];

  assert.equal(resolveBroadcasterMapping(mapEntries, 'Prime Video'), null);
  assert.equal(resolveBroadcasterMapping(mapEntries, 'LaLiga TV (Bar)'), null);
  assert.equal(resolveBroadcasterMapping(mapEntries, 'Movistar+'), null);
  assert.equal(isDisallowedBroadcasterName('RTVE Play'), false);
});
