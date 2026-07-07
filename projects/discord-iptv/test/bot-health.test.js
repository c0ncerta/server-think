const test = require('node:test');
const assert = require('node:assert/strict');

const { installDiscordMock } = require('../test-support/discord-mock');
const { teardown } = installDiscordMock();

const BotControl = require('../src/bot/bot');

test('sendDedupedOpsAlert no marca la alerta si no se pudo enviar', async () => {
  const warnings = [];
  const context = new BotControl({
    config: { guildId: 'guild-1', runtimeStatePath: '/tmp/runtime-state.json' },
    logger: { warn(message) { warnings.push(message); }, error() {}, log() {} },
    streamEngine: { on() {} }
  });

  context.persistRuntimeState = () => {};
  context.getOpsAlertChannel = async () => null;

  const result = await context.sendDedupedOpsAlert('playlist-unavailable', 'fallo');

  assert.equal(result, null);
  assert.equal(context.hasSentNotification('ops:playlist-unavailable'), false);
  assert.match(warnings[0], /No se pudo entregar la alerta operativa/);
});

test('getHealthSnapshot refleja playlist no operativa si faltan streams configurados', () => {
  const context = new BotControl({
    config: { guildId: 'guild-1', runtimeStatePath: '/tmp/runtime-state.json' },
    logger: { warn() {}, error() {}, log() {} },
    streamEngine: { on() {}, client: { user: { id: 'stream-user' } }, getStatus() { return { state: 'idle' }; } }
  });

  context.client.user = { id: 'bot-user', tag: 'bot#0001' };
  context.playlist = [{ name: 'DAZN', streamId: '555' }];
  context.playlistStatus = {
    source: 'xtream',
    usingCache: false,
    error: null,
    fetchedAt: '2026-04-21T14:00:00.000Z',
    cacheFetchedAt: null,
    healthy: true
  };
  context.configuredStreamCount = 1;
  context.runtimeState.missingConfiguredStreamIds = ['DAZN -> 777'];
  context.scheduler = {
    getStatus() {
      return {
        lastRefreshAt: '2026-04-21T14:00:00.000Z',
        lastReconciledAt: '2026-04-21T14:00:00.000Z',
        providerHealthy: true,
        usingMatchesCache: false,
        configuredStreamsHealthy: false,
        degraded: false,
        nextMatch: null
      };
    }
  };

  const snapshot = context.getHealthSnapshot();

  assert.equal(snapshot.playlist.healthy, false);
  assert.equal(snapshot.scheduler.configuredStreamsHealthy, false);
  assert.equal(snapshot.playlist.missingConfiguredStreamCount, 1);
});

test('stop detiene scheduler, streamers y clientes', async () => {
  let schedulerStopped = false;
  let primaryStopped = false;
  let secondaryStopped = false;
  let botDestroyed = false;
  let primaryDestroyed = false;
  let secondaryDestroyed = false;

  const context = new BotControl({
    config: { guildId: 'guild-1', runtimeStatePath: '/tmp/runtime-state.json' },
    logger: { warn() {}, error() {}, log() {} },
    streamEngine: {
      on() {},
      async stopStreaming() { primaryStopped = true; },
      client: { destroy() { primaryDestroyed = true; } }
    },
    streamEngine2: {
      on() {},
      async stopStreaming() { secondaryStopped = true; },
      client: { destroy() { secondaryDestroyed = true; } }
    }
  });

  context.persistRuntimeState = () => {};
  context.scheduler = { stop() { schedulerStopped = true; } };
  context.client.destroy = () => { botDestroyed = true; };

  await context.stop();

  assert.equal(schedulerStopped, true);
  assert.equal(primaryStopped, true);
  assert.equal(secondaryStopped, true);
  assert.equal(botDestroyed, true);
  assert.equal(primaryDestroyed, true);
  assert.equal(secondaryDestroyed, true);
});

test.after(() => {
  teardown();
});
