const fs = require('node:fs');

const { normalizeChannelName, normalizeStreamId } = require('./iptv');

const DISALLOWED_BROADCASTER_NAMES = new Set(
  ['Prime Video', 'Prime', 'LaLiga TV (Bar)', 'Movistar+'].map((name) => normalizeChannelName(name))
);

function isDisallowedBroadcasterName(name) {
  return DISALLOWED_BROADCASTER_NAMES.has(normalizeChannelName(name));
}

function normalizeBroadcasterEntry(entry) {
  if (!entry || !entry.name) {
    return null;
  }

  const aliases = Array.isArray(entry.aliases) ? entry.aliases : [];
  const streams = normalizeMappedStreams(entry);
  const secondaryStreams = normalizeSecondaryMappedStreams(entry);
  const streamIds = streams.map((stream) => stream.streamId);
  const secondaryStreamIds = secondaryStreams.map((stream) => stream.streamId);

  if (streamIds.length === 0) {
    return null;
  }

  return {
    name: String(entry.name).trim(),
    normalizedName: normalizeChannelName(entry.name),
    aliases: aliases
      .map((alias) => normalizeChannelName(alias))
      .filter(Boolean),
    selectionPriority: Number.isFinite(Number(entry.selectionPriority))
      ? Number(entry.selectionPriority)
      : 100,
    streams,
    streamIds,
    secondaryStreams,
    secondaryStreamIds
  };
}

function buildImplicitFallbackEntries(config) {
  const entries = [];
  const movistarLaLigaStreamId = normalizeStreamId(
    config?.movistarLaLigaStreamId || config?.laligaStreamId
  );
  const movistarLaLiga2StreamId = normalizeStreamId(
    config?.movistarLaLiga2StreamId || config?.laliga2StreamId
  );
  const rtvePlayStreamId = normalizeStreamId(config?.rtvePlayStreamId);

  if (movistarLaLigaStreamId) {
    entries.push({
      name: 'M+ LaLiga TV',
      selectionPriority: 2,
      streams: [
        {
          streamId: movistarLaLigaStreamId,
          label: 'M+ LaLiga TV',
          quality: 'legacy-env',
          priority: 1
        }
      ],
      aliases: [
        'M+ LaLiga',
        'Movistar LaLiga',
        'Movistar LaLiga TV',
        'M+ LaLiga TV 1',
        'Movistar LaLiga TV 1',
        'M LALIGA TV',
        'M+ LALIGA TV'
      ]
    });
  }

  if (movistarLaLiga2StreamId) {
    entries.push({
      name: 'M+ LaLiga TV 2',
      selectionPriority: 2,
      streams: [
        {
          streamId: movistarLaLiga2StreamId,
          label: 'M+ LaLiga TV 2',
          quality: 'legacy-env',
          priority: 1
        }
      ],
      aliases: [
        'M+ LaLiga 2',
        'Movistar LaLiga 2',
        'Movistar LaLiga TV 2',
        'M LALIGA TV 2',
        'M+ LALIGA TV 2'
      ]
    });
  }

  if (rtvePlayStreamId) {
    entries.push({
      name: 'RTVE Play',
      selectionPriority: 3,
      streams: [
        {
          streamId: rtvePlayStreamId,
          label: 'RTVE Play',
          quality: 'legacy-env',
          priority: 1
        }
      ],
      aliases: ['RTVE', 'RTVEPlay']
    });
  }

  return entries;
}

function normalizeMappedStreams(entry) {
  const explicitStreams = Array.isArray(entry?.streams) ? entry.streams : null;

  if (explicitStreams) {
    return explicitStreams
      .map((stream, index) => {
        if (!stream || (!stream.streamId && !stream.id)) {
          return null;
        }

        const streamId = normalizeStreamId(stream.streamId || stream.id);
        if (!streamId) {
          return null;
        }

        return {
          streamId,
          label: stream.label ? String(stream.label).trim() : null,
          quality: stream.quality ? String(stream.quality).trim() : null,
          priority: Number.isFinite(Number(stream.priority)) ? Number(stream.priority) : index + 1,
          enabled: stream.enabled !== false
        };
      })
      .filter((stream) => stream && stream.enabled)
      .sort((left, right) => left.priority - right.priority || left.streamId.localeCompare(right.streamId));
  }

  const legacyStreamIds = Array.isArray(entry?.streamIds)
    ? entry.streamIds
    : entry?.streamId
      ? [entry.streamId]
      : [];

  return legacyStreamIds
    .map((streamId, index) => ({
      streamId: normalizeStreamId(streamId),
      label: null,
      quality: null,
      priority: index + 1,
      enabled: true
    }))
    .filter((stream) => stream.streamId);
}

function normalizeSecondaryMappedStreams(entry) {
  const explicitStreams = Array.isArray(entry?.secondaryStreams) ? entry.secondaryStreams : null;

  if (explicitStreams) {
    return explicitStreams
      .map((stream, index) => {
        if (!stream || (!stream.streamId && !stream.id)) {
          return null;
        }

        const streamId = normalizeStreamId(stream.streamId || stream.id);
        if (!streamId) {
          return null;
        }

        return {
          streamId,
          label: stream.label ? String(stream.label).trim() : null,
          quality: stream.quality ? String(stream.quality).trim() : null,
          priority: Number.isFinite(Number(stream.priority)) ? Number(stream.priority) : index + 1,
          enabled: stream.enabled !== false
        };
      })
      .filter((stream) => stream && stream.enabled)
      .sort((left, right) => left.priority - right.priority || left.streamId.localeCompare(right.streamId));
  }

  const legacyStreamIds = Array.isArray(entry?.secondaryStreamIds)
    ? entry.secondaryStreamIds
    : entry?.secondaryStreamId
      ? [entry.secondaryStreamId]
      : [];

  return legacyStreamIds
    .map((streamId, index) => ({
      streamId: normalizeStreamId(streamId),
      label: null,
      quality: null,
      priority: index + 1,
      enabled: true
    }))
    .filter((stream) => stream.streamId);
}

function loadBroadcasterStreamMap(config, fsModule = fs) {
  const raw = fsModule.readFileSync(config.broadcasterStreamMapPath, 'utf8');
  const parsed = JSON.parse(raw);
  const entries = Array.isArray(parsed) ? parsed : parsed?.broadcasters;

  if (!Array.isArray(entries)) {
    throw new Error('El mapa broadcaster -> streamId debe contener una lista "broadcasters".');
  }

  const normalizedEntries = entries.map((entry) => normalizeBroadcasterEntry(entry)).filter(Boolean);
  const existingNames = new Set(normalizedEntries.map((entry) => entry.normalizedName));
  const implicitEntries = buildImplicitFallbackEntries(config)
    .map((entry) => normalizeBroadcasterEntry(entry))
    .filter((entry) => entry && !existingNames.has(entry.normalizedName));

  return [...normalizedEntries, ...implicitEntries];
}

function resolveBroadcasterMapping(mapEntries, broadcasterName) {
  const normalized = normalizeChannelName(broadcasterName);
  if (!normalized) {
    return null;
  }

  if (isDisallowedBroadcasterName(normalized)) {
    return null;
  }

  return (
    mapEntries.find(
      (entry) =>
        entry.normalizedName === normalized || entry.aliases.includes(normalized)
    ) || null
  );
}

function selectMappedBroadcaster(match, mapEntries) {
  const broadcasters = Array.isArray(match?.broadcasters) ? match.broadcasters : [];
  const mappedCandidates = [];

  broadcasters.forEach((broadcaster, index) => {
    const mapping = resolveBroadcasterMapping(mapEntries, broadcaster.name);
    if (mapping) {
      mappedCandidates.push({
        broadcaster,
        mapping,
        originalIndex: index
      });
    }
  });

  if (mappedCandidates.length === 0) {
    return null;
  }

  mappedCandidates.sort((left, right) => {
    return (
      left.mapping.selectionPriority - right.mapping.selectionPriority ||
      left.originalIndex - right.originalIndex
    );
  });

  return {
    broadcaster: mappedCandidates[0].broadcaster,
    mapping: mappedCandidates[0].mapping
  };
}

module.exports = {
  loadBroadcasterStreamMap,
  resolveBroadcasterMapping,
  selectMappedBroadcaster,
  normalizeMappedStreams,
  isDisallowedBroadcasterName
};
