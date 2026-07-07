const fs = require('node:fs');

const {
  readJsonFileSyncRecovering,
  writeJsonFileSyncAtomic
} = require('./persistent-json');

function getHttpClient() {
  return require('axios');
}

const DEFAULT_XTREAM_REQUEST_TIMEOUT_MS = 15000;

function normalizeChannelName(value) {
  return String(value || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()
    .replace(/\s+/g, ' ');
}

function normalizeXtreamBaseUrl(baseUrl) {
  return String(baseUrl || '').trim().replace(/\/+$/, '');
}

function normalizeStreamId(streamId) {
  return String(streamId || '').trim();
}

function normalizeCategoryId(categoryId) {
  const normalized = String(categoryId || '').trim();
  return normalized || null;
}

function extractPrimaryCategoryId(item) {
  const directCategoryId = normalizeCategoryId(item?.category_id);
  if (directCategoryId) {
    return directCategoryId;
  }

  const rawCategoryIds = item?.category_ids;
  if (Array.isArray(rawCategoryIds)) {
    return normalizeCategoryId(rawCategoryIds.find(Boolean));
  }

  if (typeof rawCategoryIds === 'string') {
    const trimmed = rawCategoryIds.trim();
    if (!trimmed) {
      return null;
    }

    if (trimmed.startsWith('[')) {
      try {
        const parsed = JSON.parse(trimmed);
        if (Array.isArray(parsed)) {
          return normalizeCategoryId(parsed.find(Boolean));
        }
      } catch (error) {
        // Fall back to comma-separated parsing below.
      }
    }

    return normalizeCategoryId(trimmed.split(',').map((entry) => entry.trim()).find(Boolean));
  }

  return null;
}

function buildXtreamLiveUrl({ baseUrl, username, password, streamId }) {
  const normalizedBaseUrl = normalizeXtreamBaseUrl(baseUrl);
  return `${normalizedBaseUrl}/live/${encodeURIComponent(username)}/${encodeURIComponent(password)}/${streamId}.ts`;
}

function buildPlaylistFromXtreamResponses(config, streamsPayload, categoriesPayload) {
  const baseUrl = normalizeXtreamBaseUrl(config.xtreamBaseUrl);
  const categoryMap = new Map(
    (Array.isArray(categoriesPayload) ? categoriesPayload : [])
      .filter((item) => item && item.category_id)
      .map((item) => [String(item.category_id), String(item.category_name || '').trim() || null])
  );

  return (Array.isArray(streamsPayload) ? streamsPayload : [])
    .filter((item) => item && item.name && item.stream_id)
    .map((item) => {
      const categoryId = extractPrimaryCategoryId(item);

      return {
        name: item.name,
        url: buildXtreamLiveUrl({
          baseUrl,
          username: config.xtreamUsername,
          password: config.xtreamPassword,
          streamId: item.stream_id
        }),
        streamId: normalizeStreamId(item.stream_id),
        categoryId,
        categoryName: categoryId ? categoryMap.get(String(categoryId)) || null : null
      };
    });
}

function writePlaylistCache(config, playlist, fsModule = fs) {
  if (!config.playlistCachePath) {
    return;
  }

  writeJsonFileSyncAtomic(
    config.playlistCachePath,
    {
      fetchedAt: new Date().toISOString(),
      playlist
    },
    fsModule
  );
}

function readPlaylistCache(config, { fsModule = fs, logger = console, now = new Date() } = {}) {
  if (!config.playlistCachePath) {
    return null;
  }

  const cache = readJsonFileSyncRecovering(config.playlistCachePath, {
    fallbackValue: null,
    fsModule,
    logger,
    now
  });
  if (!cache || !Array.isArray(cache.playlist)) {
    return null;
  }

  const fetchedAt = new Date(cache.fetchedAt || 0).getTime();
  const maxAgeMs = Number(config.playlistCacheMaxAgeSeconds || 0) * 1000;
  if (!Number.isFinite(fetchedAt) || !Number.isFinite(maxAgeMs) || maxAgeMs <= 0) {
    return null;
  }

  if (now.getTime() - fetchedAt > maxAgeMs) {
    return null;
  }

  return {
    fetchedAt: cache.fetchedAt,
    playlist: cache.playlist
  };
}

async function loadPlaylistDetailed(
  config,
  httpClient = getHttpClient(),
  { fsModule = fs, logger = console, now = () => new Date() } = {}
) {
  const requestTimeoutMs = config.xtreamRequestTimeoutMs || DEFAULT_XTREAM_REQUEST_TIMEOUT_MS;
  const baseUrl = normalizeXtreamBaseUrl(config.xtreamBaseUrl);

  try {
    const [streamsResponse, categoriesResponse] = await Promise.all([
      httpClient.get(`${baseUrl}/player_api.php`, {
        timeout: requestTimeoutMs,
        params: {
          username: config.xtreamUsername,
          password: config.xtreamPassword,
          action: 'get_live_streams'
        }
      }),
      httpClient
        .get(`${baseUrl}/player_api.php`, {
          timeout: requestTimeoutMs,
          params: {
            username: config.xtreamUsername,
            password: config.xtreamPassword,
            action: 'get_live_categories'
          }
        })
        .catch(() => ({ data: [] }))
    ]);

    const playlist = buildPlaylistFromXtreamResponses(
      config,
      streamsResponse.data,
      categoriesResponse.data
    );

    if (playlist.length > 0) {
      try {
        writePlaylistCache(config, playlist, fsModule);
      } catch (cacheError) {
        logger?.warn?.(
          `No se pudo actualizar la caché local de playlist Xtream en ${config.playlistCachePath}: ${cacheError.message || cacheError}`
        );
      }
    }

    return {
      playlist,
      source: 'xtream',
      usingCache: false,
      error: null,
      fetchedAt: new Date().toISOString(),
      cacheFetchedAt: null
    };
  } catch (error) {
    const cache = readPlaylistCache(config, { fsModule, logger, now: now() });
    if (cache) {
      logger?.warn?.(
        `Usando caché local de playlist Xtream tras fallo de Xtream API: ${error.message || error}`
      );
      return {
        playlist: cache.playlist,
        source: 'cache',
        usingCache: true,
        error: error.message || String(error),
        fetchedAt: new Date().toISOString(),
        cacheFetchedAt: cache.fetchedAt || null
      };
    }

    logger?.error?.('Error al cargar los canales live desde Xtream:', error.message || error);
    return {
      playlist: [],
      source: 'error',
      usingCache: false,
      error: error.message || String(error),
      fetchedAt: new Date().toISOString(),
      cacheFetchedAt: null
    };
  }
}

async function loadPlaylist(config, httpClient = getHttpClient()) {
  const result = await loadPlaylistDetailed(config, httpClient);
  return result.playlist;
}

function resolveChannel(playlist, channelName) {
  const normalizedQuery = normalizeChannelName(channelName);
  if (!normalizedQuery) {
    return {
      channel: null,
      matches: [],
      reason: 'missing_query'
    };
  }

  const channels = Array.isArray(playlist) ? playlist : [];
  const decoratedChannels = channels.map((channel) => ({
    channel,
    normalizedName: normalizeChannelName(channel.name)
  }));

  const exactMatches = decoratedChannels.filter(
    (item) => item.normalizedName === normalizedQuery
  );

  if (exactMatches.length === 1) {
    return {
      channel: exactMatches[0].channel,
      matches: [exactMatches[0].channel],
      reason: null
    };
  }

  if (exactMatches.length > 1) {
    return {
      channel: null,
      matches: exactMatches.map((item) => item.channel),
      reason: 'ambiguous'
    };
  }

  const partialMatches = decoratedChannels.filter((item) =>
    item.normalizedName.includes(normalizedQuery)
  );

  if (partialMatches.length === 1) {
    return {
      channel: partialMatches[0].channel,
      matches: [partialMatches[0].channel],
      reason: null
    };
  }

  if (partialMatches.length > 1) {
    return {
      channel: null,
      matches: partialMatches.map((item) => item.channel),
      reason: 'ambiguous'
    };
  }

  return {
    channel: null,
    matches: [],
    reason: 'not_found'
  };
}

function resolveChannelByStreamId(playlist, streamId) {
  const normalizedId = normalizeStreamId(streamId);
  if (!normalizedId || !/^\d+$/.test(normalizedId)) {
    return {
      channel: null,
      reason: 'invalid_id'
    };
  }

  const channels = Array.isArray(playlist) ? playlist : [];
  const channel = channels.find((item) => normalizeStreamId(item.streamId) === normalizedId);

  if (!channel) {
    return {
      channel: null,
      reason: 'not_found'
    };
  }

  return {
    channel,
    reason: null
  };
}

function findChannel(playlist, channelName) {
  return resolveChannel(playlist, channelName).channel;
}

module.exports = {
  DEFAULT_XTREAM_REQUEST_TIMEOUT_MS,
  normalizeChannelName,
  normalizeXtreamBaseUrl,
  normalizeStreamId,
  buildXtreamLiveUrl,
  loadPlaylistDetailed,
  loadPlaylist,
  readPlaylistCache,
  findChannel,
  resolveChannel,
  resolveChannelByStreamId
};
