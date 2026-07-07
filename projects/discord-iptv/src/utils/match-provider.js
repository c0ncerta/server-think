const path = require('path');
const fs = require('node:fs');
const { execFile: nodeExecFile } = require('node:child_process');
const { promisify } = require('node:util');

const { formatDateForApi } = require('./time');
const {
  readJsonFileSyncRecovering,
  writeJsonFileSyncAtomic
} = require('./persistent-json');

const DEFAULT_MATCH_PROVIDER_TIMEOUT_MS = 15000;

function getExecFile() {
  return promisify(nodeExecFile);
}

function normalizeBroadcasters(broadcasters) {
  if (!Array.isArray(broadcasters)) {
    return [];
  }

  const seen = new Set();

  return broadcasters
    .map((item) => {
      if (!item || !item.name) {
        return null;
      }

      const normalized = {
        name: String(item.name).trim(),
        countryCode: item.countryCode ? String(item.countryCode).trim().toUpperCase() : null,
        countryName: item.countryName ? String(item.countryName).trim() : null
      };

      if (!normalized.name) {
        return null;
      }

      const dedupeKey = `${normalized.countryCode || '??'}::${normalized.name.toLowerCase()}`;
      if (seen.has(dedupeKey)) {
        return null;
      }

      seen.add(dedupeKey);
      return normalized;
    })
    .filter(Boolean);
}

function normalizeStatus(status) {
  const raw = String(status || '').trim().toLowerCase();

  if (!raw) {
    return null;
  }

  if (raw === 'scheduled' || raw === 'timed' || raw === 'notstarted') {
    return 'SCHEDULED';
  }

  if (raw === 'inprogress' || raw === 'live') {
    return 'LIVE';
  }

  if (raw === 'finished') {
    return 'FINISHED';
  }

  return raw.toUpperCase();
}

function normalizeMatchFromProvider(match) {
  if (!match || !match.id || !match.homeTeam || !match.awayTeam || !match.utcDate) {
    throw new Error('El proveedor devolvió un partido sin los campos mínimos requeridos.');
  }

  return {
    id: String(match.id),
    homeTeam: String(match.homeTeam).trim(),
    homeTeamId: match.homeTeamId ? Number(match.homeTeamId) : null,
    awayTeam: String(match.awayTeam).trim(),
    awayTeamId: match.awayTeamId ? Number(match.awayTeamId) : null,
    utcDate: String(match.utcDate).trim(),
    competition: String(match.competition || 'Otra').trim(),
    status: normalizeStatus(match.status),
    broadcasters: normalizeBroadcasters(match.broadcasters),
    resolvedBroadcaster: null
  };
}

async function fetchMatchesFromProvider({
  date,
  projectRoot,
  execFile = getExecFile(),
  matchProviderPython = 'python3',
  matchProviderScript = path.join(projectRoot, 'scripts', 'fetch_sofascore_matches.py'),
  timeoutMs = DEFAULT_MATCH_PROVIDER_TIMEOUT_MS
}) {
  const { stdout, stderr } = await execFile(
    matchProviderPython,
    [matchProviderScript, date],
    {
      cwd: projectRoot,
      timeout: timeoutMs,
      maxBuffer: 2 * 1024 * 1024
    }
  );

  let payload;
  try {
    payload = JSON.parse(stdout);
  } catch (error) {
    throw new Error(
      `El proveedor de partidos devolvió JSON inválido.${stderr ? ` STDERR: ${stderr.trim()}` : ''}`
    );
  }

  const matches = Array.isArray(payload) ? payload : payload?.matches;
  if (!Array.isArray(matches)) {
    throw new Error('El proveedor de partidos no devolvió una lista válida en "matches".');
  }

  return matches.map(normalizeMatchFromProvider);
}

function readCachedMatches(matchesCachePath, apiDate, fsModule = fs, logger = console) {
  const cache = readJsonFileSyncRecovering(matchesCachePath, {
    fallbackValue: null,
    fsModule,
    logger
  });
  if (cache?.localDate !== apiDate || !Array.isArray(cache.matches)) {
    return null;
  }

  return {
    localDate: cache.localDate,
    fetchedAt: cache.fetchedAt || null,
    matches: cache.matches.map(normalizeMatchFromProvider)
  };
}

async function getTodayMatchesDetailed({
  timeZone,
  projectRoot,
  now = () => new Date(),
  execFile = getExecFile(),
  logger = console,
  fsModule = fs,
  matchProviderPython = 'python3',
  matchProviderScript = path.join(projectRoot, 'scripts', 'fetch_sofascore_matches.py'),
  matchesCachePath = path.join(projectRoot, 'data', 'matches-cache.json')
}) {
  const requestedAt = now();
  const apiDate = formatDateForApi(requestedAt, timeZone);

  try {
    const matches = await fetchMatchesFromProvider({
      date: apiDate,
      projectRoot,
      execFile,
      matchProviderPython,
      matchProviderScript
    });

    if (matches.length > 0) {
      try {
        writeJsonFileSyncAtomic(
          matchesCachePath,
          {
            localDate: apiDate,
            fetchedAt: new Date().toISOString(),
            matches
          },
          fsModule
        );
      } catch (cacheError) {
        logger.warn?.(
          `No se pudo actualizar la caché local de partidos en ${matchesCachePath}: ${cacheError.message || cacheError}`
        );
      }
    }

    return {
      localDate: apiDate,
      fetchedAt: new Date().toISOString(),
      matches,
      source: 'provider',
      providerHealthy: true,
      usingCache: false,
      suspiciousEmpty: matches.length === 0,
      error: null
    };
  } catch (error) {
    logger.error('Error al obtener partidos del proveedor aislado:', error.message || error);

    const cache = readCachedMatches(matchesCachePath, apiDate, fsModule, logger);
    if (cache) {
      logger.warn?.(`Usando caché local de partidos para ${apiDate} tras fallo del proveedor aislado.`);
      return {
        localDate: apiDate,
        fetchedAt: cache.fetchedAt || new Date().toISOString(),
        matches: cache.matches,
        source: 'cache',
        providerHealthy: false,
        usingCache: true,
        suspiciousEmpty: false,
        error: error.message || String(error)
      };
    }

    return {
      localDate: apiDate,
      fetchedAt: new Date().toISOString(),
      matches: [],
      source: 'error',
      providerHealthy: false,
      usingCache: false,
      suspiciousEmpty: false,
      error: error.message || String(error)
    };
  }
}

async function getTodayMatches({
  timeZone,
  projectRoot,
  now = () => new Date(),
  execFile = getExecFile(),
  logger = console,
  fsModule = fs,
  matchProviderPython = 'python3',
  matchProviderScript = path.join(projectRoot, 'scripts', 'fetch_sofascore_matches.py'),
  matchesCachePath = path.join(projectRoot, 'data', 'matches-cache.json')
}) {
  const result = await getTodayMatchesDetailed({
    timeZone,
    projectRoot,
    now,
    execFile,
    logger,
    fsModule,
    matchProviderPython,
    matchProviderScript,
    matchesCachePath
  });
  return result.matches;
}

module.exports = {
  DEFAULT_MATCH_PROVIDER_TIMEOUT_MS,
  fetchMatchesFromProvider,
  getTodayMatchesDetailed,
  getTodayMatches,
  normalizeMatchFromProvider,
  readCachedMatches
};
