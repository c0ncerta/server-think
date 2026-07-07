const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');

const { MatchScheduler, getTodayMatches } = require('../src/utils/scheduler');

const TEST_CACHE_PATH = path.join('/tmp', 'discord-iptv-test-matches-cache.json');

test('getTodayMatches invoca el proveedor con la fecha local configurada', async () => {
  const calls = [];
  const fakeExecFile = async (file, args) => {
    calls.push({ file, args });
    return {
      stdout: JSON.stringify({ matches: [] }),
      stderr: ''
    };
  };

  await getTodayMatches({
    timeZone: 'Europe/Madrid',
    projectRoot: '/project',
    execFile: fakeExecFile,
    now: () => new Date('2026-04-05T22:30:00.000Z'),
    logger: { error() {} },
    matchesCachePath: TEST_CACHE_PATH
  });

  assert.equal(calls.length, 1);
  assert.equal(calls[0].file, 'python3');
  assert.equal(calls[0].args[0], '/project/scripts/fetch_sofascore_matches.py');
  assert.equal(calls[0].args[1], '2026-04-06');
});

test('MatchScheduler programa partidos al arrancar y evita duplicados', async () => {
  const scheduled = [];
  const cronExpressions = [];
  const fakeCron = {
    schedule(expression) {
      cronExpressions.push(expression);
      return {
        stop() {}
      };
    }
  };

  const fakeExecFile = async () => {
    return {
      stdout: JSON.stringify({
        matches: [
          {
            id: 101,
            homeTeam: 'A',
            awayTeam: 'B',
            utcDate: '2026-04-06T18:00:00.000Z',
            competition: 'La Liga',
            status: 'SCHEDULED',
            broadcasters: [{ name: 'DAZN LaLiga', countryCode: 'ES' }]
          }
        ]
      }),
      stderr: ''
    };
  };

  const scheduler = new MatchScheduler({
    config: {
      timeZone: 'Europe/Madrid',
      projectRoot: '/project',
      matchesCachePath: TEST_CACHE_PATH
    },
    onMatchPreflight: async () => {},
    onMatchDue: async () => {},
    execFile: fakeExecFile,
    cronLib: fakeCron,
    now: () => new Date('2026-04-06T16:00:00.000Z'),
    scheduleTimeout(fn, delay) {
      scheduled.push({ fn, delay });
      return scheduled.length;
    },
    clearScheduledTimeout() {}
  });

  await scheduler.start();
  await scheduler.refreshSchedules();

  assert.equal(scheduler.getStatus().scheduledCount, 1);
  assert.equal(scheduled.length, 2);
  assert.deepEqual(cronExpressions, ['5 0 * * *', '0 11 * * *']);
});

test('MatchScheduler ignora partidos ya pasados y ejecutados', async () => {
  const scheduler = new MatchScheduler({
    config: { timeZone: 'Europe/Madrid', projectRoot: '/project' },
    onMatchDue: async () => {},
    now: () => new Date('2026-04-06T18:00:00.000Z'),
    scheduleTimeout() {
      throw new Error('No debería programar un timeout');
    },
    clearScheduledTimeout() {}
  });

  scheduler.scheduleMatch({
    id: 55,
    homeTeam: 'A',
    awayTeam: 'B',
    utcDate: '2026-04-06T17:30:00.000Z',
    competition: 'La Liga',
    status: 'SCHEDULED'
  });

  assert.equal(scheduler.getStatus().scheduledCount, 0);
});

test('MatchScheduler conserva la agenda tras un primer vacío sospechoso y degrada al segundo', async () => {
  let refreshIndex = 0;
  const alerts = [];
  const scheduled = [];
  const payloads = [
    {
      stdout: JSON.stringify({
        matches: [
          {
            id: 201,
            homeTeam: 'Barca',
            awayTeam: 'Atleti',
            utcDate: '2026-04-08T19:00:00.000Z',
            competition: 'Champions League',
            status: 'SCHEDULED',
            broadcasters: [{ name: 'Movistar Liga de Campeones', countryCode: 'ES' }]
          }
        ]
      }),
      stderr: ''
    },
    {
      stdout: JSON.stringify({ matches: [] }),
      stderr: ''
    },
    {
      stdout: JSON.stringify({ matches: [] }),
      stderr: ''
    }
  ];

  const scheduler = new MatchScheduler({
    config: {
      timeZone: 'Europe/Madrid',
      projectRoot: '/project',
      matchesCachePath: TEST_CACHE_PATH
    },
    onMatchDue: async () => {},
    onMatchesRefreshed: async () => {},
    onOperationalAlert: async ({ message }) => {
      alerts.push(message);
    },
    execFile: async () => payloads[refreshIndex++],
    now: () => new Date('2026-04-08T16:00:00.000Z'),
    scheduleTimeout(fn, delay) {
      scheduled.push({ fn, delay });
      return scheduled.length;
    },
    clearScheduledTimeout() {}
  });

  await scheduler.refreshSchedules();
  assert.equal(scheduler.getStatus().scheduledCount, 1);
  assert.equal(scheduler.getStatus().degraded, false);

  await scheduler.refreshSchedules();
  assert.equal(scheduler.getStatus().scheduledCount, 1);
  assert.equal(scheduler.getStatus().consecutiveSuspiciousEmptyRefreshes, 1);
  assert.equal(scheduler.getStatus().degraded, false);

  await scheduler.refreshSchedules();
  assert.equal(scheduler.getStatus().scheduledCount, 1);
  assert.equal(scheduler.getStatus().consecutiveSuspiciousEmptyRefreshes, 2);
  assert.equal(scheduler.getStatus().degraded, true);
  assert.equal(alerts.length, 2);
});

test('MatchScheduler reconcile rearma un evento perdido desde la última agenda válida', async () => {
  const scheduled = [];
  const scheduler = new MatchScheduler({
    config: { timeZone: 'Europe/Madrid', projectRoot: '/project' },
    onMatchDue: async () => {},
    initialState: {
      lastSuccessfulMatches: [
        {
          id: 'fixed-1',
          title: 'La Isla de las Tentaciones',
          kind: 'fixed_program',
          utcDate: '2026-04-13T19:45:00.000Z',
          competition: 'Programas',
          status: 'SCHEDULED'
        }
      ]
    },
    now: () => new Date('2026-04-13T18:30:00.000Z'),
    scheduleTimeout(fn, delay) {
      scheduled.push({ fn, delay });
      return scheduled.length;
    },
    clearScheduledTimeout() {}
  });

  const result = await scheduler.reconcileSchedules({ source: 'manual-test' });

  assert.equal(result.rearmedCount, 1);
  assert.equal(scheduler.getStatus().scheduledCount, 1);
  assert.equal(scheduled.length, 1);
});

test('MatchScheduler reconcile dispara recuperación tardía si falta el due timeout', async () => {
  const scheduled = [];
  const scheduler = new MatchScheduler({
    config: { timeZone: 'Europe/Madrid', projectRoot: '/project' },
    onMatchDue: async () => {},
    initialState: {
      lastSuccessfulMatches: [
        {
          id: 'match-77',
          homeTeam: 'A',
          awayTeam: 'B',
          utcDate: '2026-04-06T16:10:00.000Z',
          competition: 'La Liga',
          status: 'SCHEDULED'
        }
      ]
    },
    now: () => new Date('2026-04-06T16:06:00.000Z'),
    scheduleTimeout(fn, delay) {
      scheduled.push({ fn, delay });
      return scheduled.length;
    },
    clearScheduledTimeout() {}
  });

  scheduler.scheduledMatches.set('match-77', {
    match: scheduler.getStatus().lastPlannedEvents[0] || {
      id: 'match-77',
      homeTeam: 'A',
      awayTeam: 'B',
      utcDate: '2026-04-06T16:10:00.000Z',
      competition: 'La Liga',
      status: 'SCHEDULED'
    },
    preflightAt: new Date('2026-04-06T16:03:00.000Z'),
    dueAt: new Date('2026-04-06T16:05:00.000Z'),
    preflightTimeoutId: null,
    dueTimeoutId: null
  });

  const result = await scheduler.reconcileSchedules({ source: 'manual-test' });

  assert.equal(result.lateRecoveries, 1);
  assert.equal(scheduler.getStatus().missedDueRecoveries, 1);
  assert.equal(scheduled.length, 1);
});
