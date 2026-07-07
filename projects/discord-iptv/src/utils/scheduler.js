const FIVE_MINUTES = 5 * 60 * 1000;
const SEVEN_MINUTES = 7 * 60 * 1000;
const WATCHDOG_INTERVAL_MS = 60 * 1000;
const DEFAULT_SUSPICIOUS_EMPTY_THRESHOLD = 2;
const MISSED_MATCH_GRACE_MS = 15 * 60 * 1000;
const LATE_DUE_REARM_GRACE_MS = 30 * 1000;

const { formatDateTime, formatDateForApi } = require('./time');
const { buildTodayFixedEvents } = require('./fixed-schedules');
const { getEventTitle } = require('./scheduled-events');
const { getTodayMatches, getTodayMatchesDetailed } = require('./match-provider');

function getCronLibrary() {
  return require('node-cron');
}

function cloneValue(value) {
  return JSON.parse(JSON.stringify(value));
}

function normalizeSchedulerState(state = {}) {
  const source = state && typeof state === 'object' ? state : {};
  return {
    lastSuccessfulMatchesRefreshAt: source.lastSuccessfulMatchesRefreshAt || null,
    lastSuccessfulMatches: Array.isArray(source.lastSuccessfulMatches) ? source.lastSuccessfulMatches : [],
    lastPlannedEvents: Array.isArray(source.lastPlannedEvents) ? source.lastPlannedEvents : [],
    consecutiveSuspiciousEmptyRefreshes: Number.isInteger(source.consecutiveSuspiciousEmptyRefreshes)
      ? source.consecutiveSuspiciousEmptyRefreshes
      : 0,
    nextRefreshAt: source.nextRefreshAt || null,
    nextPreflightByMatchId:
      source.nextPreflightByMatchId && typeof source.nextPreflightByMatchId === 'object'
        ? { ...source.nextPreflightByMatchId }
        : {},
    nextDueByMatchId:
      source.nextDueByMatchId && typeof source.nextDueByMatchId === 'object'
        ? { ...source.nextDueByMatchId }
        : {},
    slotAssignmentsByEventId:
      source.slotAssignmentsByEventId && typeof source.slotAssignmentsByEventId === 'object'
        ? { ...source.slotAssignmentsByEventId }
        : {},
    lastReconciledAt: source.lastReconciledAt || null,
    missedDueRecoveries: Number.isInteger(source.missedDueRecoveries)
      ? source.missedDueRecoveries
      : 0,
    lastKnownGoodScheduleHash: source.lastKnownGoodScheduleHash || null,
    providerHealthy: typeof source.providerHealthy === 'boolean' ? source.providerHealthy : true,
    usingMatchesCache: typeof source.usingMatchesCache === 'boolean' ? source.usingMatchesCache : false,
    degraded: typeof source.degraded === 'boolean' ? source.degraded : false,
    configuredStreamsHealthy:
      typeof source.configuredStreamsHealthy === 'boolean' ? source.configuredStreamsHealthy : true,
    lastProviderError: source.lastProviderError || null,
    lastSuccessfulSource: source.lastSuccessfulSource || null,
    lastSuspiciousEmptyAt: source.lastSuspiciousEmptyAt || null,
    lastReliableEmptyAt: source.lastReliableEmptyAt || null,
    lastWatchdogAt: source.lastWatchdogAt || null,
    lastFailure: source.lastFailure && typeof source.lastFailure === 'object' ? source.lastFailure : null
  };
}

class MatchScheduler {
  constructor({
    config,
    onMatchPreflight,
    onMatchDue,
    onMatchesRefreshed,
    onStateChange,
    onOperationalAlert,
    logger = console,
    cronLib,
    execFile,
    now = () => new Date(),
    scheduleTimeout = setTimeout,
    clearScheduledTimeout = clearTimeout,
    scheduleInterval = setInterval,
    clearScheduledInterval = clearInterval,
    suspiciousEmptyThreshold = DEFAULT_SUSPICIOUS_EMPTY_THRESHOLD,
    initialState = null,
    isMatchManaged = null
  }) {
    this.config = config;
    this.onMatchPreflight = onMatchPreflight || null;
    this.onMatchDue = onMatchDue;
    this.onMatchesRefreshed = onMatchesRefreshed || null;
    this.onStateChange = onStateChange || null;
    this.onOperationalAlert = onOperationalAlert || null;
    this.logger = logger;
    this.cronLib = cronLib;
    this.execFile = execFile;
    this.now = now;
    this.scheduleTimeout = scheduleTimeout;
    this.clearScheduledTimeout = clearScheduledTimeout;
    this.scheduleInterval = scheduleInterval;
    this.clearScheduledInterval = clearScheduledInterval;
    this.suspiciousEmptyThreshold = suspiciousEmptyThreshold;
    this.isMatchManaged = typeof isMatchManaged === 'function' ? isMatchManaged : null;
    this.scheduledMatches = new Map();
    this.executedMatches = new Set();
    this.preflightedMatches = new Set();
    this.refreshTasks = [];
    this.watchdogIntervalId = null;
    this.lastRefreshAt = null;
    this.schedulerState = normalizeSchedulerState(initialState);
  }

  async start() {
    this.hydrateFromState();
    await this.refreshSchedules();
    const cron = this.cronLib || getCronLibrary();
    this.refreshTasks = [
      cron.schedule('5 0 * * *', () => this.refreshSchedules(), {
        timezone: this.config.timeZone
      }),
      cron.schedule('0 11 * * *', () => this.refreshSchedules(), {
        timezone: this.config.timeZone
      })
    ];
    this.startWatchdog();
    this.persistState();
  }

  stop() {
    for (const scheduled of this.scheduledMatches.values()) {
      if (scheduled.preflightTimeoutId) {
        this.clearScheduledTimeout(scheduled.preflightTimeoutId);
      }

      if (scheduled.dueTimeoutId) {
        this.clearScheduledTimeout(scheduled.dueTimeoutId);
      }
    }

    this.scheduledMatches.clear();

    for (const task of this.refreshTasks) {
      if (task && typeof task.stop === 'function') {
        task.stop();
      }
    }

    this.refreshTasks = [];

    if (this.watchdogIntervalId) {
      this.clearScheduledInterval(this.watchdogIntervalId);
      this.watchdogIntervalId = null;
    }
  }

  getStatus() {
    return {
      scheduledCount: this.scheduledMatches.size,
      executedCount: this.executedMatches.size,
      nextMatch: this.getNextScheduledMatch(),
      nextRefreshes: this.getNextRefreshes(),
      lastRefreshAt: this.lastRefreshAt,
      lastReconciledAt: this.schedulerState.lastReconciledAt,
      providerHealthy: this.schedulerState.providerHealthy,
      usingMatchesCache: this.schedulerState.usingMatchesCache,
      degraded: this.schedulerState.degraded,
      configuredStreamsHealthy: this.schedulerState.configuredStreamsHealthy,
      consecutiveSuspiciousEmptyRefreshes: this.schedulerState.consecutiveSuspiciousEmptyRefreshes,
      lastSuccessfulMatchesRefreshAt: this.schedulerState.lastSuccessfulMatchesRefreshAt,
      nextPreflightByMatchId: { ...this.schedulerState.nextPreflightByMatchId },
      nextDueByMatchId: { ...this.schedulerState.nextDueByMatchId },
      slotAssignmentsByEventId: { ...this.schedulerState.slotAssignmentsByEventId },
      lastPlannedEvents: cloneValue(this.schedulerState.lastPlannedEvents || []),
      missedDueRecoveries: this.schedulerState.missedDueRecoveries || 0,
      lastKnownGoodScheduleHash: this.schedulerState.lastKnownGoodScheduleHash || null,
      scheduledEvents: this.getScheduledEvents(),
      lastFailure: this.schedulerState.lastFailure || null
    };
  }

  getScheduledEvents() {
    return Array.from(this.scheduledMatches.values())
      .sort((left, right) => left.dueAt.getTime() - right.dueAt.getTime())
      .map((scheduled) => ({
        match: cloneValue(scheduled.match),
        preflightAt: scheduled.preflightAt.toISOString(),
        dueAt: scheduled.dueAt.toISOString()
      }));
  }

  getNextScheduledMatch() {
    const scheduled = Array.from(this.scheduledMatches.values()).sort(
      (left, right) => left.dueAt.getTime() - right.dueAt.getTime()
    );

    return scheduled[0]?.match || null;
  }

  hydrateFromState() {
    const knownMatches = Array.isArray(this.schedulerState.lastSuccessfulMatches)
      ? this.schedulerState.lastSuccessfulMatches
      : [];
    if (knownMatches.length === 0) {
      return;
    }

    this.resetMatchMarkers(knownMatches);
    for (const match of knownMatches) {
      this.scheduleMatch(match);
    }
  }

  startWatchdog() {
    if (this.watchdogIntervalId) {
      return;
    }

    this.watchdogIntervalId = this.scheduleInterval(() => {
      this.reconcileSchedules({ source: 'watchdog' }).catch((error) => {
        this.registerFailure('watchdog_failed', error.message || String(error));
        this.logger.error('Error en el watchdog del scheduler:', error);
      });
    }, WATCHDOG_INTERVAL_MS);

    if (typeof this.watchdogIntervalId?.unref === 'function') {
      this.watchdogIntervalId.unref();
    }
  }

  getLastKnownMatches() {
    return Array.isArray(this.schedulerState.lastSuccessfulMatches)
      ? this.schedulerState.lastSuccessfulMatches
      : [];
  }

  computeScheduleHash(matches) {
    const list = Array.isArray(matches) ? matches : [];
    return list
      .map((match) => `${String(match.id)}|${match.utcDate || ''}|${match.status || ''}`)
      .sort()
      .join(';');
  }

  clearScheduledEntry(matchId, scheduled = this.scheduledMatches.get(matchId)) {
    if (!scheduled) {
      return;
    }

    if (scheduled.preflightTimeoutId) {
      this.clearScheduledTimeout(scheduled.preflightTimeoutId);
    }

    if (scheduled.dueTimeoutId) {
      this.clearScheduledTimeout(scheduled.dueTimeoutId);
    }

    this.scheduledMatches.delete(matchId);
  }

  async reconcileSchedules({ source = 'manual' } = {}) {
    const now = this.now();
    this.schedulerState.lastWatchdogAt = now.toISOString();
    this.schedulerState.lastReconciledAt = now.toISOString();

    const trackedMatches = this.getLastKnownMatches();
    let rearmedCount = 0;
    let lateRecoveries = 0;

    for (const match of trackedMatches) {
      const matchId = String(match.id);
      const kickoffAt = new Date(match.utcDate).getTime();
      if (!Number.isFinite(kickoffAt)) {
        continue;
      }

      if (kickoffAt + MISSED_MATCH_GRACE_MS < now.getTime()) {
        continue;
      }

      const scheduled = this.scheduledMatches.get(matchId);
      const dueAt = this.getDueTime(match);
      const preflightAt = this.getPreflightTime(match);
      const isManaged = this.isMatchManaged ? Boolean(this.isMatchManaged(match)) : false;

      let shouldRearm = false;
      let reason = null;

      if (!scheduled && !this.executedMatches.has(matchId)) {
        shouldRearm = true;
        reason = 'missing_schedule';
      } else if (scheduled) {
        if (!this.preflightedMatches.has(matchId) && preflightAt.getTime() > now.getTime() && !scheduled.preflightTimeoutId) {
          shouldRearm = true;
          reason = 'missing_preflight_timeout';
        } else if (
          !this.executedMatches.has(matchId) &&
          dueAt.getTime() + LATE_DUE_REARM_GRACE_MS <= now.getTime() &&
          !isManaged
        ) {
          shouldRearm = true;
          reason = 'late_due_recovery';
        } else if (!scheduled.dueTimeoutId && !this.executedMatches.has(matchId) && !isManaged) {
          shouldRearm = true;
          reason = 'missing_due_timeout';
        }
      }

      if (!shouldRearm) {
        continue;
      }

      if (scheduled) {
        this.clearScheduledEntry(matchId, scheduled);
      }

      if (reason === 'late_due_recovery') {
        this.schedulerState.missedDueRecoveries += 1;
        lateRecoveries += 1;
      }

      this.logStructuredEvent('scheduler_watchdog_rearm', {
        matchId,
        reason,
        source
      });
      await this.emitOperationalAlert(
        `rearm:${reason}:${matchId}`,
        `El scheduler ha rearmado **${getEventTitle(match)}** por ${reason.replaceAll('_', ' ')}.`
      );
      this.scheduleMatch(match);
      rearmedCount += 1;
    }

    this.persistState();
    return {
      source,
      trackedCount: trackedMatches.length,
      rearmedCount,
      lateRecoveries
    };
  }

  async refreshSchedules() {
    const refreshStartedAt = this.now();
    const wasProviderHealthy = this.schedulerState.providerHealthy;
    const previousProviderError = this.schedulerState.lastProviderError;
    const result = await getTodayMatchesDetailed({
      timeZone: this.config.timeZone,
      projectRoot: this.config.projectRoot,
      now: this.now,
      execFile: this.execFile,
      logger: this.logger,
      matchProviderPython: this.config.matchProviderPython,
      matchProviderScript: this.config.matchProviderScript,
      matchesCachePath: this.config.matchesCachePath
    });
    const fixedEvents = buildTodayFixedEvents(this.config, { now: refreshStartedAt });

    const currentLocalDate = formatDateForApi(refreshStartedAt, this.config.timeZone);
    const hadReliableMatches =
      Array.isArray(this.schedulerState.lastSuccessfulMatches) &&
      this.schedulerState.lastSuccessfulMatches.length > 0;
    const hasScheduledMatches = this.scheduledMatches.size > 0;
    const isSuspiciousEmpty =
      result.source === 'provider' &&
      result.suspiciousEmpty &&
      (hadReliableMatches || hasScheduledMatches);

    let effectiveMatches = [...(Array.isArray(result.matches) ? result.matches : []), ...fixedEvents].sort(
      (left, right) => new Date(left.utcDate).getTime() - new Date(right.utcDate).getTime()
    );
    let shouldMutateSchedules = true;

    this.schedulerState.providerHealthy = result.providerHealthy;
    this.schedulerState.usingMatchesCache = result.usingCache;
    this.schedulerState.lastProviderError = result.error || null;

    if (isSuspiciousEmpty) {
      this.schedulerState.consecutiveSuspiciousEmptyRefreshes += 1;
      this.schedulerState.lastSuspiciousEmptyAt = refreshStartedAt.toISOString();
      this.schedulerState.degraded =
        this.schedulerState.consecutiveSuspiciousEmptyRefreshes >= this.suspiciousEmptyThreshold;
      shouldMutateSchedules = false;
      effectiveMatches = cloneValue(this.schedulerState.lastSuccessfulMatches);

      if (this.schedulerState.consecutiveSuspiciousEmptyRefreshes === 1) {
        await this.emitOperationalAlert(
          'provider-suspicious-empty:first',
          `El proveedor devolvió una lista vacía sospechosa. Se conserva la programación anterior y se esperará un segundo refresh antes de degradar el scheduler.`
        );
      }

      if (this.schedulerState.consecutiveSuspiciousEmptyRefreshes === this.suspiciousEmptyThreshold) {
        await this.emitOperationalAlert(
          'provider-suspicious-empty:degraded',
          `El proveedor ha devuelto vacío ${this.suspiciousEmptyThreshold} veces seguidas. El scheduler entra en modo degradado y conserva la última agenda válida conocida.`
        );
      }
    } else if (result.source === 'error' && !result.usingCache) {
      this.schedulerState.degraded = true;
      shouldMutateSchedules = false;
      effectiveMatches = cloneValue(this.schedulerState.lastSuccessfulMatches);
      await this.emitOperationalAlert(
        'provider-error:no-cache',
        `El proveedor de partidos ha fallado y no hay caché válida del día. Se mantiene la última programación conocida.${result.error ? ` Error: ${result.error}` : ''}`
      );
    } else {
      this.schedulerState.consecutiveSuspiciousEmptyRefreshes = 0;
      this.schedulerState.lastSuspiciousEmptyAt = null;
      this.schedulerState.degraded = !result.providerHealthy;
      this.schedulerState.lastSuccessfulMatchesRefreshAt = refreshStartedAt.toISOString();
      this.schedulerState.lastSuccessfulMatches = cloneValue(effectiveMatches);
      this.schedulerState.lastKnownGoodScheduleHash = this.computeScheduleHash(effectiveMatches);
      this.schedulerState.lastSuccessfulSource = result.source;

      if (effectiveMatches.length === 0) {
        this.schedulerState.lastReliableEmptyAt = refreshStartedAt.toISOString();
      } else {
        this.schedulerState.lastReliableEmptyAt = null;
      }

      if (result.usingCache) {
        await this.emitOperationalAlert(
          'provider-cache-fallback',
          `El proveedor de partidos ha fallado y se está usando la caché válida del día para mantener la programación.`
        );
      } else if (!isSuspiciousEmpty && (!wasProviderHealthy || previousProviderError)) {
        await this.emitOperationalAlert(
          'provider-recovered',
          `El proveedor de partidos se ha recuperado y el scheduler ha vuelto a datos frescos.`
        );
      }
    }

    if (shouldMutateSchedules) {
      const matchesById = new Map(effectiveMatches.map((match) => [String(match.id), match]));
      this.resetMatchMarkers(effectiveMatches);
      this.removeMissingMatches(matchesById);

      for (const match of effectiveMatches) {
        this.scheduleMatch(match);
      }
    } else {
      for (const match of effectiveMatches) {
        this.scheduleMatch(match);
      }
    }

    this.lastRefreshAt = refreshStartedAt.toISOString();
    this.updateNextRefreshAt();
    this.persistState();

    this.logger.log(
      `Programación actualizada: ${this.scheduledMatches.size} eventos pendientes en ${this.config.timeZone}.`
    );

    if (typeof this.onMatchesRefreshed === 'function') {
      try {
        await this.onMatchesRefreshed(effectiveMatches, {
          providerHealthy: this.schedulerState.providerHealthy,
          usingMatchesCache: this.schedulerState.usingMatchesCache,
          degraded: this.schedulerState.degraded,
          source: result.source
        });
      } catch (error) {
        this.registerFailure('on_matches_refreshed_failed', error.message || String(error));
        this.logger.error('Error en onMatchesRefreshed:', error);
      }
    }

    return effectiveMatches;
  }

  resetMatchMarkers(matches) {
    const validIds = new Set((Array.isArray(matches) ? matches : []).map((match) => String(match.id)));
    this.executedMatches = new Set(Array.from(this.executedMatches).filter((matchId) => validIds.has(matchId)));
    this.preflightedMatches = new Set(
      Array.from(this.preflightedMatches).filter((matchId) => validIds.has(matchId))
    );
    this.schedulerState.slotAssignmentsByEventId = Object.fromEntries(
      Object.entries(this.schedulerState.slotAssignmentsByEventId || {}).filter(([matchId]) => validIds.has(matchId))
    );
  }

  removeMissingMatches(matchesById) {
    for (const [matchId, scheduled] of this.scheduledMatches.entries()) {
      const latestMatch = matchesById.get(matchId);

      if (!latestMatch) {
        this.clearScheduledEntry(matchId, scheduled);
        continue;
      }

      const latestDueAt = this.getDueTime(latestMatch);
      const latestPreflightAt = this.getPreflightTime(latestMatch);
      if (
        latestDueAt.getTime() !== scheduled.dueAt.getTime() ||
        latestPreflightAt.getTime() !== scheduled.preflightAt.getTime() ||
        latestMatch.status !== scheduled.match.status
      ) {
        this.clearScheduledEntry(matchId, scheduled);
      }
    }
  }

  scheduleMatch(match) {
    const matchId = String(match.id);

    if (this.executedMatches.has(matchId) || this.scheduledMatches.has(matchId)) {
      return;
    }

    if (match.status && match.status !== 'SCHEDULED' && match.status !== 'TIMED') {
      return;
    }

    const preflightAt = this.getPreflightTime(match);
    const dueAt = this.getDueTime(match);
    const kickoffAt = new Date(match.utcDate);
    if (Number.isNaN(dueAt.getTime()) || Number.isNaN(kickoffAt.getTime())) {
      this.logger.warn(`No se pudo programar el partido ${matchId}: fecha inválida.`);
      return;
    }

    const now = this.now();
    let dueDelay = dueAt.getTime() - now.getTime();
    if (dueDelay <= 0) {
      const matchStillRecoverable = kickoffAt.getTime() + MISSED_MATCH_GRACE_MS > now.getTime();
      if (!matchStillRecoverable) {
        this.logger.log(
          `Se omite ${getEventTitle(match)}: la hora de arranque (${formatDateTime(
            dueAt,
            this.config.timeZone
          )}) ya ha pasado demasiado.`
        );
        return;
      }

      dueDelay = 0;
    }

    let preflightTimeoutId = null;
    const preflightDelay = preflightAt.getTime() - now.getTime();
    if (typeof this.onMatchPreflight === 'function' && !this.preflightedMatches.has(matchId)) {
      preflightTimeoutId = this.scheduleTimeout(async () => {
        this.preflightedMatches.add(matchId);
        this.persistState();

        try {
          await this.onMatchPreflight(match);
        } catch (error) {
          this.registerFailure('match_preflight_failed', error.message || String(error), matchId);
          this.logger.error('Error al ejecutar el preflight de un partido programado:', error);
        }
      }, Math.max(0, preflightDelay));
    }

    const dueTimeoutId = this.scheduleTimeout(async () => {
      this.scheduledMatches.delete(matchId);
      this.executedMatches.add(matchId);
      this.persistState();

      try {
        await this.onMatchDue(match);
      } catch (error) {
        this.registerFailure('match_due_failed', error.message || String(error), matchId);
        this.logger.error('Error al ejecutar un partido programado:', error);
      }
    }, dueDelay);

    this.scheduledMatches.set(matchId, { match, preflightAt, dueAt, preflightTimeoutId, dueTimeoutId });
    this.persistState();
  }

  getPreflightTime(match) {
    return new Date(new Date(match.utcDate).getTime() - SEVEN_MINUTES);
  }

  getDueTime(match) {
    return new Date(new Date(match.utcDate).getTime() - FIVE_MINUTES);
  }

  getNextRefreshes() {
    const targets = [
      { hour: 0, minute: 5 },
      { hour: 11, minute: 0 }
    ];

    return targets.map((target) => this.findNextLocalTime(target.hour, target.minute).toISOString());
  }

  updateNextRefreshAt() {
    this.schedulerState.nextRefreshAt = this.getNextRefreshes()[0] || null;
  }

  findNextLocalTime(hour, minute) {
    const now = this.now();
    const start = new Date(now.getTime() + 60 * 1000);

    for (let step = 0; step < 60 * 48; step += 1) {
      const candidate = new Date(start.getTime() + step * 60 * 1000);
      const parts = new Intl.DateTimeFormat('en-GB', {
        timeZone: this.config.timeZone,
        hour: '2-digit',
        minute: '2-digit',
        hourCycle: 'h23'
      }).formatToParts(candidate);
      const partMap = Object.fromEntries(parts.map((part) => [part.type, part.value]));

      if (Number(partMap.hour) === hour && Number(partMap.minute) === minute) {
        return candidate;
      }
    }

    return start;
  }

  registerFailure(type, message, matchId = null) {
    this.schedulerState.lastFailure = {
      type,
      message,
      matchId,
      at: new Date().toISOString()
    };
    this.persistState();
  }

  logStructuredEvent(event, payload = {}) {
    const line = JSON.stringify({
      level: 'INFO',
      event,
      time: new Date().toISOString(),
      ...payload
    });

    if (typeof this.logger?.log === 'function') {
      this.logger.log(line);
      return;
    }

    console.log(line);
  }

  async emitOperationalAlert(key, message) {
    if (typeof this.onOperationalAlert !== 'function') {
      return;
    }

    try {
      await this.onOperationalAlert({ key, message });
    } catch (error) {
      this.logger.error('No se pudo emitir una alerta operativa del scheduler:', error);
    }
  }

  persistState() {
    this.schedulerState.nextPreflightByMatchId = {};
    this.schedulerState.nextDueByMatchId = {};

    for (const [matchId, scheduled] of this.scheduledMatches.entries()) {
      this.schedulerState.nextPreflightByMatchId[matchId] = scheduled.preflightAt?.toISOString?.() || null;
      this.schedulerState.nextDueByMatchId[matchId] = scheduled.dueAt?.toISOString?.() || null;
    }

    this.schedulerState.lastPlannedEvents = Array.from(this.scheduledMatches.values())
      .map((scheduled) => cloneValue(scheduled.match))
      .sort((left, right) => new Date(left.utcDate).getTime() - new Date(right.utcDate).getTime());

    this.updateNextRefreshAt();

    if (typeof this.onStateChange === 'function') {
      try {
        this.onStateChange(cloneValue(normalizeSchedulerState(this.schedulerState)));
      } catch (error) {
        this.logger.error('No se pudo persistir el estado del scheduler:', error);
      }
    }
  }

  setConfiguredStreamsHealthy(isHealthy) {
    this.schedulerState.configuredStreamsHealthy = Boolean(isHealthy);
    this.persistState();
  }

  recordSlotAssignment(matchId, assignment = {}) {
    if (!matchId) {
      return;
    }

    this.schedulerState.slotAssignmentsByEventId[String(matchId)] = {
      ...(this.schedulerState.slotAssignmentsByEventId[String(matchId)] || {}),
      ...assignment,
      updatedAt: new Date().toISOString()
    };
    this.persistState();
  }

  getSlotAssignment(matchId) {
    if (!matchId) {
      return null;
    }

    return this.schedulerState.slotAssignmentsByEventId?.[String(matchId)] || null;
  }
}

module.exports = {
  DEFAULT_SUSPICIOUS_EMPTY_THRESHOLD,
  WATCHDOG_INTERVAL_MS,
  getTodayMatches,
  MatchScheduler,
  normalizeSchedulerState
};
