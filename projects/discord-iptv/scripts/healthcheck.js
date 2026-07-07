const { loadConfig } = require('../src/config');
const { readHealthSnapshot, isHealthSnapshotFresh } = require('../src/utils/health');

function main() {
  const config = loadConfig();
  const snapshot = readHealthSnapshot(config);
  const maxAgeMs = config.healthStaleThresholdSeconds * 1000;

  if (!isHealthSnapshotFresh(snapshot, maxAgeMs)) {
    process.exitCode = 1;
    return;
  }

  process.exitCode = 0;
}

main();
