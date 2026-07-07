const fs = require('node:fs');

const {
  readJsonFileSyncRecovering,
  writeJsonFileSyncAtomic
} = require('./persistent-json');

function writeHealthSnapshot(config, snapshot, fsModule = fs) {
  writeJsonFileSyncAtomic(config.healthPath, snapshot, fsModule);
}

function readHealthSnapshot(config, fsModule = fs, logger = console) {
  return readJsonFileSyncRecovering(config.healthPath, {
    fallbackValue: null,
    fsModule,
    logger
  });
}

function isHealthSnapshotFresh(snapshot, maxAgeMs, now = new Date()) {
  if (!snapshot?.updatedAt) {
    return false;
  }

  const updatedAt = new Date(snapshot.updatedAt).getTime();
  if (!Number.isFinite(updatedAt)) {
    return false;
  }

  const schedulerHealthy =
    typeof snapshot.scheduler?.scheduleHealthy === 'boolean'
      ? snapshot.scheduler.scheduleHealthy
      : typeof snapshot.scheduler?.healthy === 'boolean'
        ? snapshot.scheduler.healthy
        : true;

  const reconciliationHealthy =
    typeof snapshot.scheduler?.reconciliationHealthy === 'boolean'
      ? snapshot.scheduler.reconciliationHealthy
      : true;

  const playlistHealthy =
    typeof snapshot.playlist?.healthy === 'boolean'
      ? snapshot.playlist.healthy
      : Boolean(snapshot.playlist?.size || 0) || !snapshot.playlist?.requiresConfiguredStreams;

  const configuredStreamsHealthy =
    typeof snapshot.scheduler?.configuredStreamsHealthy === 'boolean'
      ? snapshot.scheduler.configuredStreamsHealthy
      : true;

  return (
    now.getTime() - updatedAt <= maxAgeMs &&
    Boolean(snapshot.streamer?.ready) &&
    Boolean(snapshot.bot?.ready) &&
    playlistHealthy &&
    schedulerHealthy &&
    reconciliationHealthy &&
    configuredStreamsHealthy
  );
}

module.exports = {
  writeHealthSnapshot,
  readHealthSnapshot,
  isHealthSnapshotFresh
};
