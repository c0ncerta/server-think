const fs = require('node:fs');

const {
  readJsonFileSyncRecovering,
  writeJsonFileSyncAtomic
} = require('./persistent-json');

const DEFAULT_RUNTIME_STATE = Object.freeze({
  matchDayMessageId: null,
  quickAccessMessageId: null,
  notificationMessagesByMatchId: {},
  automaticStream: null,
  automaticStream2: null,
  activeTemporaryChannel: null,
  activeTemporaryChannel2: null,
  blacklistedStreamIds: {},
  sentNotificationKeys: {},
  quickAccessSelection: {
    groupId: null,
    categoryId: null,
    page: 0
  },
  missingConfiguredStreamIds: [],
  scheduler: {
    lastSuccessfulMatchesRefreshAt: null,
    lastSuccessfulMatches: [],
    lastPlannedEvents: [],
    consecutiveSuspiciousEmptyRefreshes: 0,
    nextRefreshAt: null,
    nextPreflightByMatchId: {},
    nextDueByMatchId: {},
    slotAssignmentsByEventId: {},
    lastReconciledAt: null,
    missedDueRecoveries: 0,
    lastKnownGoodScheduleHash: null,
    providerHealthy: true,
    usingMatchesCache: false,
    degraded: false,
    configuredStreamsHealthy: true,
    lastProviderError: null,
    lastSuccessfulSource: null,
    lastSuspiciousEmptyAt: null,
    lastReliableEmptyAt: null,
    lastWatchdogAt: null,
    lastFailure: null
  }
});

function cloneDefaultState() {
  return JSON.parse(JSON.stringify(DEFAULT_RUNTIME_STATE));
}

function normalizeRuntimeState(state) {
  const normalized = cloneDefaultState();
  const source = state && typeof state === 'object' ? state : {};
  const defaultScheduler = cloneDefaultState().scheduler;

  normalized.matchDayMessageId = source.matchDayMessageId ? String(source.matchDayMessageId) : null;
  normalized.quickAccessMessageId = source.quickAccessMessageId ? String(source.quickAccessMessageId) : null;
  normalized.notificationMessagesByMatchId =
    source.notificationMessagesByMatchId && typeof source.notificationMessagesByMatchId === 'object'
      ? Object.fromEntries(
          Object.entries(source.notificationMessagesByMatchId).map(([matchId, messageId]) => [
            String(matchId),
            messageId ? String(messageId) : null
          ])
        )
      : {};
  normalized.automaticStream =
    source.automaticStream && typeof source.automaticStream === 'object'
      ? source.automaticStream
      : null;
  normalized.automaticStream2 =
    source.automaticStream2 && typeof source.automaticStream2 === 'object'
      ? source.automaticStream2
      : null;
  normalized.activeTemporaryChannel =
    source.activeTemporaryChannel && typeof source.activeTemporaryChannel === 'object'
      ? source.activeTemporaryChannel
      : null;
  normalized.activeTemporaryChannel2 =
    source.activeTemporaryChannel2 && typeof source.activeTemporaryChannel2 === 'object'
      ? source.activeTemporaryChannel2
      : null;
  normalized.blacklistedStreamIds =
    source.blacklistedStreamIds && typeof source.blacklistedStreamIds === 'object'
      ? source.blacklistedStreamIds
      : {};
  normalized.sentNotificationKeys =
    source.sentNotificationKeys && typeof source.sentNotificationKeys === 'object'
      ? source.sentNotificationKeys
      : {};
  normalized.quickAccessSelection =
    source.quickAccessSelection && typeof source.quickAccessSelection === 'object'
      ? {
          groupId: source.quickAccessSelection.groupId || null,
          categoryId: source.quickAccessSelection.categoryId || null,
          page: Number.isInteger(source.quickAccessSelection.page)
            ? source.quickAccessSelection.page
            : 0
        }
      : cloneDefaultState().quickAccessSelection;
  normalized.missingConfiguredStreamIds = Array.isArray(source.missingConfiguredStreamIds)
    ? source.missingConfiguredStreamIds.map((value) => String(value))
    : [];
  normalized.scheduler =
    source.scheduler && typeof source.scheduler === 'object'
      ? {
          lastSuccessfulMatchesRefreshAt: source.scheduler.lastSuccessfulMatchesRefreshAt || null,
          lastSuccessfulMatches: Array.isArray(source.scheduler.lastSuccessfulMatches)
            ? source.scheduler.lastSuccessfulMatches
            : [],
          lastPlannedEvents: Array.isArray(source.scheduler.lastPlannedEvents)
            ? source.scheduler.lastPlannedEvents
            : [],
          consecutiveSuspiciousEmptyRefreshes: Number.isInteger(
            source.scheduler.consecutiveSuspiciousEmptyRefreshes
          )
            ? source.scheduler.consecutiveSuspiciousEmptyRefreshes
            : 0,
          nextRefreshAt: source.scheduler.nextRefreshAt || null,
          nextPreflightByMatchId:
            source.scheduler.nextPreflightByMatchId &&
            typeof source.scheduler.nextPreflightByMatchId === 'object'
              ? Object.fromEntries(
                  Object.entries(source.scheduler.nextPreflightByMatchId).map(([key, value]) => [
                    String(key),
                    value ? String(value) : null
                  ])
                )
              : {},
          nextDueByMatchId:
            source.scheduler.nextDueByMatchId && typeof source.scheduler.nextDueByMatchId === 'object'
              ? Object.fromEntries(
                  Object.entries(source.scheduler.nextDueByMatchId).map(([key, value]) => [
                    String(key),
                    value ? String(value) : null
                  ])
                )
              : {},
          slotAssignmentsByEventId:
            source.scheduler.slotAssignmentsByEventId &&
            typeof source.scheduler.slotAssignmentsByEventId === 'object'
              ? Object.fromEntries(
                  Object.entries(source.scheduler.slotAssignmentsByEventId).map(([key, value]) => [
                    String(key),
                    value && typeof value === 'object' ? value : null
                  ])
                )
              : {},
          lastReconciledAt: source.scheduler.lastReconciledAt || null,
          missedDueRecoveries: Number.isInteger(source.scheduler.missedDueRecoveries)
            ? source.scheduler.missedDueRecoveries
            : 0,
          lastKnownGoodScheduleHash: source.scheduler.lastKnownGoodScheduleHash || null,
          providerHealthy:
            typeof source.scheduler.providerHealthy === 'boolean'
              ? source.scheduler.providerHealthy
              : defaultScheduler.providerHealthy,
          usingMatchesCache:
            typeof source.scheduler.usingMatchesCache === 'boolean'
              ? source.scheduler.usingMatchesCache
              : defaultScheduler.usingMatchesCache,
          degraded:
            typeof source.scheduler.degraded === 'boolean'
              ? source.scheduler.degraded
              : defaultScheduler.degraded,
          configuredStreamsHealthy:
            typeof source.scheduler.configuredStreamsHealthy === 'boolean'
              ? source.scheduler.configuredStreamsHealthy
              : defaultScheduler.configuredStreamsHealthy,
          lastProviderError: source.scheduler.lastProviderError || null,
          lastSuccessfulSource: source.scheduler.lastSuccessfulSource || null,
          lastSuspiciousEmptyAt: source.scheduler.lastSuspiciousEmptyAt || null,
          lastReliableEmptyAt: source.scheduler.lastReliableEmptyAt || null,
          lastWatchdogAt: source.scheduler.lastWatchdogAt || null,
          lastFailure:
            source.scheduler.lastFailure && typeof source.scheduler.lastFailure === 'object'
              ? source.scheduler.lastFailure
              : null
        }
      : defaultScheduler;

  return normalized;
}

function loadRuntimeState(config, fsModule = fs, logger = console) {
  return normalizeRuntimeState(
    readJsonFileSyncRecovering(config.runtimeStatePath, {
      fallbackValue: cloneDefaultState(),
      fsModule,
      logger
    })
  );
}

function saveRuntimeState(config, state, fsModule = fs) {
  writeJsonFileSyncAtomic(config.runtimeStatePath, normalizeRuntimeState(state), fsModule);
}

function pruneRuntimeState(state, now = new Date()) {
  const normalized = normalizeRuntimeState(state);
  const currentTime = now.getTime();

  normalized.blacklistedStreamIds = Object.fromEntries(
    Object.entries(normalized.blacklistedStreamIds).filter(([, entry]) => {
      const expiresAt = new Date(entry?.expiresAt || 0).getTime();
      return Number.isFinite(expiresAt) && expiresAt > currentTime;
    })
  );

  normalized.sentNotificationKeys = Object.fromEntries(
    Object.entries(normalized.sentNotificationKeys).filter(([, value]) => {
      const expiresAt = new Date(value?.expiresAt || 0).getTime();
      return Number.isFinite(expiresAt) && expiresAt > currentTime;
    })
  );

  return normalized;
}

module.exports = {
  DEFAULT_RUNTIME_STATE,
  cloneDefaultState,
  normalizeRuntimeState,
  loadRuntimeState,
  saveRuntimeState,
  pruneRuntimeState
};
