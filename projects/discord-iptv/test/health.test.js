const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const { isHealthSnapshotFresh, readHealthSnapshot } = require('../src/utils/health');

test('isHealthSnapshotFresh falla si la playlist no es operativa', () => {
  const now = new Date('2026-04-21T14:00:00.000Z');
  const snapshot = {
    updatedAt: '2026-04-21T13:59:30.000Z',
    streamer: { ready: true },
    bot: { ready: true },
    playlist: {
      healthy: false,
      size: 0,
      requiresConfiguredStreams: true
    },
    scheduler: {
      healthy: true,
      reconciliationHealthy: true,
      configuredStreamsHealthy: true
    }
  };

  assert.equal(isHealthSnapshotFresh(snapshot, 120000, now), false);
});

test('readHealthSnapshot recupera snapshot corrupto devolviendo null', () => {
  const tempDir = fs.mkdtempSync(path.join(os.tmpdir(), 'health-json-'));
  const healthPath = path.join(tempDir, 'health.json');

  fs.writeFileSync(healthPath, '{ nope', 'utf8');

  const snapshot = readHealthSnapshot({ healthPath }, fs, { warn() {} });
  assert.equal(snapshot, null);
  assert.equal(
    fs.readdirSync(tempDir).some((entry) => entry.startsWith('health.json.corrupt.')),
    true
  );
});
