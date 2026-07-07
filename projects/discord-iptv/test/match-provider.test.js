const test = require('node:test');
const assert = require('node:assert/strict');

const {
  fetchMatchesFromProvider,
  getTodayMatchesDetailed,
  getTodayMatches
} = require('../src/utils/match-provider');

test('fetchMatchesFromProvider normaliza partidos válidos del proveedor', async () => {
  const matches = await fetchMatchesFromProvider({
    date: '2026-04-06',
    projectRoot: '/project',
    execFile: async () => ({
      stdout: JSON.stringify({
        matches: [
          {
            id: 123,
            homeTeam: 'Girona',
            awayTeam: 'Villarreal',
            utcDate: '2026-04-06T19:00:00.000Z',
            competition: 'La Liga',
            status: 'notstarted',
            broadcasters: [
              { name: 'DAZN LaLiga', countryCode: 'es', countryName: 'Spain' },
              { name: 'DAZN LaLiga', countryCode: 'ES', countryName: 'Spain' }
            ]
          }
        ]
      }),
      stderr: ''
    })
  });

  assert.equal(matches.length, 1);
  assert.equal(matches[0].id, '123');
  assert.equal(matches[0].status, 'SCHEDULED');
  assert.equal(matches[0].broadcasters.length, 1);
  assert.equal(matches[0].broadcasters[0].countryCode, 'ES');
});

test('fetchMatchesFromProvider falla con JSON inválido', async () => {
  await assert.rejects(
    () =>
      fetchMatchesFromProvider({
        date: '2026-04-06',
        projectRoot: '/project',
        execFile: async () => ({
          stdout: 'not-json',
          stderr: 'boom'
        })
      }),
    /JSON inválido/
  );
});

test('getTodayMatches devuelve [] si el proveedor falla', async () => {
  const calls = [];
  const matches = await getTodayMatches({
    timeZone: 'Europe/Madrid',
    projectRoot: '/project',
    execFile: async () => {
      throw new Error('provider down');
    },
    logger: {
      error(...args) {
        calls.push(args.join(' '));
      }
    }
  });

  assert.deepEqual(matches, []);
  assert.equal(calls.length, 1);
});

test('getTodayMatches usa caché válida si falla el proveedor', async () => {
  const logs = [];
  const matches = await getTodayMatches({
    timeZone: 'Europe/Madrid',
    projectRoot: '/project',
    execFile: async () => {
      throw new Error('provider down');
    },
    fsModule: {
      readFileSync() {
        return JSON.stringify({
          localDate: '2026-04-06',
          fetchedAt: '2026-04-06T10:00:00.000Z',
          matches: [
            {
              id: 1,
              homeTeam: 'Girona',
              awayTeam: 'Villarreal',
              utcDate: '2026-04-06T19:00:00.000Z',
              competition: 'La Liga',
              status: 'scheduled',
              broadcasters: [{ name: 'DAZN LaLiga', countryCode: 'ES' }]
            }
          ]
        });
      }
    },
    matchesCachePath: '/project/data/matches-cache.json',
    now: () => new Date('2026-04-06T12:00:00.000Z'),
    logger: {
      error(...args) {
        logs.push(args.join(' '));
      },
      warn(...args) {
        logs.push(args.join(' '));
      }
    }
  });

  assert.equal(matches.length, 1);
  assert.equal(matches[0].homeTeam, 'Girona');
  assert.equal(logs.length, 2);
});

test('getTodayMatchesDetailed marca vacío sospechoso cuando el proveedor responde []', async () => {
  const result = await getTodayMatchesDetailed({
    timeZone: 'Europe/Madrid',
    projectRoot: '/project',
    execFile: async () => ({
      stdout: JSON.stringify({ matches: [] }),
      stderr: ''
    }),
    logger: { error() {}, warn() {} },
    matchesCachePath: '/project/data/matches-cache.json',
    fsModule: {
      mkdirSync() {},
      renameSync() {},
      writeFileSync() {}
    }
  });

  assert.equal(result.source, 'provider');
  assert.equal(result.providerHealthy, true);
  assert.equal(result.usingCache, false);
  assert.equal(result.suspiciousEmpty, true);
  assert.deepEqual(result.matches, []);
});
