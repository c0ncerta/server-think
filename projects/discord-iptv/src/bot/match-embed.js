function getEmbedBuilder() {
  return require('discord.js').EmbedBuilder;
}

function getAttachmentBuilder() {
  return require('discord.js').AttachmentBuilder;
}

const { formatDateTime } = require('../utils/time');
const { resolveMatchLogos, resolveLeagueLogo, isLaLigaCompetition } = require('../utils/team-logos');
const { formatMatchupWithTeamEmojis, formatTeamWithEmoji } = require('../utils/team-emojis');
const {
  isFixedProgramEvent,
  getEventTitle,
  getEventDisplayMatchup,
  getEventCompetitionLabel
} = require('../utils/scheduled-events');

const EMBED_COLOR = 0xf39c12;
const LIVE_COLOR = 0xe74c3c;
const CHAMPIONS_COLOR = 0x0e1e5b;
const LALIGA_COLOR = 0xff4b44;
const NO_MATCHES_DESCRIPTION = 'No hay programación para hoy.';
const MAX_DAILY_LOGO_MATCHES = 5;
const MAX_PREMIUM_CARD_EVENTS = 3;
const SOON_WINDOW_MS = 30 * 60 * 1000;
const FIVE_MINUTES_MS = 5 * 60 * 1000;
const MATCH_DAY_MESSAGE_MARKER = 'Partidos del día';
const MATCH_DAY_TITLE_PREFIX = '📺 Programación';
const BROADCASTER_EMOJIS = [
  {
    emoji: '<:dazn:1492463635765792788>',
    aliases: ['dazn']
  },
  {
    emoji: '<:movistar:1491405350220333136>',
    aliases: ['movistar', 'movistar+', 'm+', 'm plus', 'liga de campeones']
  }
];

function normalizeBroadcasterLabel(value) {
  return String(value || '')
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9+]+/g, ' ')
    .trim()
    .replace(/\s+/g, ' ');
}

function formatMatchTime(utcDate, timeZone) {
  const date = new Date(utcDate);
  return new Intl.DateTimeFormat('es-ES', {
    timeZone,
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23'
  }).format(date);
}

function formatLocalDate(date, timeZone) {
  return new Intl.DateTimeFormat('es-ES', {
    timeZone,
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric'
  }).format(date);
}

function getDisplayBroadcaster(match) {
  if (match?.resolvedBroadcaster) {
    return String(match.resolvedBroadcaster).trim();
  }

  if (Array.isArray(match?.broadcasters) && match.broadcasters[0]?.name) {
    return String(match.broadcasters[0].name).trim();
  }

  return null;
}

function formatEventTitle(match) {
  if (isFixedProgramEvent(match)) {
    return getEventTitle(match);
  }

  return formatMatchupWithTeamEmojis(match) || getEventDisplayMatchup(match);
}

function getBroadcasterEmoji(broadcaster) {
  const normalized = normalizeBroadcasterLabel(broadcaster);
  if (!normalized) {
    return null;
  }

  const match = BROADCASTER_EMOJIS.find((entry) =>
    entry.aliases.some((alias) => normalized.includes(alias))
  );

  return match?.emoji || null;
}

function formatBroadcasterLabel(broadcaster) {
  const text = truncateLabel(broadcaster);
  if (!text) {
    return null;
  }

  const emoji = getBroadcasterEmoji(text);
  return emoji ? `${emoji} ${text}` : `📺 ${text}`;
}

function truncateLabel(value, maxLength = 46) {
  const text = String(value || '').trim();
  if (text.length <= maxLength) {
    return text;
  }

  return `${text.slice(0, maxLength - 1).trimEnd()}…`;
}

function getKickoffDate(match) {
  return new Date(match.utcDate);
}

function getStatusBadge(match, now = new Date(), explicitStatus = null) {
  if (explicitStatus === 'live') {
    return '🔴 En directo';
  }

  if (explicitStatus === 'retrying') {
    return '♻️ Reintentando';
  }

  if (explicitStatus === 'stopped') {
    return '⏹️ Finalizado';
  }

  const kickoff = getKickoffDate(match);
  const deltaMs = kickoff.getTime() - now.getTime();
  if (Number.isFinite(deltaMs) && deltaMs <= FIVE_MINUTES_MS && deltaMs >= -FIVE_MINUTES_MS) {
    return '⚡ En 5 min';
  }

  return '🕒 Programado';
}

function buildCompactMeta(match, timeZone, now = new Date(), explicitStatus = null) {
  const parts = [getStatusBadge(match, now, explicitStatus), formatMatchTime(match.utcDate, timeZone)];
  const broadcaster = getDisplayBroadcaster(match);
  if (broadcaster) {
    parts.push(formatBroadcasterLabel(broadcaster));
  }
  return parts.join(' · ');
}

function buildOverviewHeaderLine(match, timeZone) {
  return `**${formatMatchTime(match.utcDate, timeZone)}**`;
}

function buildOverviewTeamsLine(match) {
  if (isFixedProgramEvent(match)) {
    return `**${getEventTitle(match)}**`;
  }

  const home = formatTeamWithEmoji(match?.homeTeam || 'Local');
  const away = formatTeamWithEmoji(match?.awayTeam || 'Visitante');
  return `${home} vs ${away}`;
}

function buildOverviewBroadcasterLine(match) {
  const broadcaster = getDisplayBroadcaster(match);
  if (!broadcaster) {
    return null;
  }

  return `↳ ${formatBroadcasterLabel(broadcaster)}`;
}

function buildOverviewEntry(match, timeZone) {
  return [buildOverviewHeaderLine(match, timeZone), buildOverviewTeamsLine(match), buildOverviewBroadcasterLine(match)]
    .filter(Boolean)
    .join('\n');
}

function isPendingMatch(match, now = new Date()) {
  if (!match || !match.utcDate) {
    return false;
  }

  if (match.status && match.status !== 'SCHEDULED' && match.status !== 'TIMED') {
    return false;
  }

  const kickoff = new Date(match.utcDate);
  return Number.isFinite(kickoff.getTime()) && kickoff.getTime() >= now.getTime();
}

function getPendingMatches(matches, now = new Date()) {
  const list = Array.isArray(matches) ? matches : [];
  return list.filter((match) => isPendingMatch(match, now));
}

function getOverviewCompetitionLogo(pendingMatches, liveMatches = []) {
  const supportedCompetitions = new Set(
    [...liveMatches, ...pendingMatches]
      .map((match) => match?.competition)
      .filter(Boolean)
      .filter((competition) => resolveLeagueLogo(competition))
  );

  if (supportedCompetitions.size !== 1) {
    return null;
  }

  return resolveLeagueLogo(Array.from(supportedCompetitions)[0]);
}

function getCompetitionColor(competition) {
  if (isLaLigaCompetition(competition)) {
    return LALIGA_COLOR;
  }
  if (competition && competition.toLowerCase().includes('champions')) {
    return CHAMPIONS_COLOR;
  }
  return EMBED_COLOR;
}

function resolveLogoForEmbed(logo, attachmentName) {
  if (!logo) {
    return { imageUrl: null, file: null };
  }

  if (logo.type === 'file' && logo.path) {
    const AttachmentBuilder = getAttachmentBuilder();
    const fileName = `${attachmentName}.png`;
    const file = new AttachmentBuilder(logo.path, { name: fileName });
    return { imageUrl: `attachment://${fileName}`, file };
  }

  if (logo.type === 'url' && logo.url) {
    return { imageUrl: logo.url, file: null };
  }

  if (logo.path) {
    const AttachmentBuilder = getAttachmentBuilder();
    const fileName = `${attachmentName}.png`;
    const file = new AttachmentBuilder(logo.path, { name: fileName });
    return { imageUrl: `attachment://${fileName}`, file };
  }

  return { imageUrl: null, file: null };
}

function buildEmbedLogoSet(match, prefix) {
  const logos = resolveMatchLogos(match);
  const competitionLogo = resolveLeagueLogo(match?.competition);

  const homeResolved = resolveLogoForEmbed(logos.home, `${prefix}-home`);
  const awayResolved = resolveLogoForEmbed(logos.away, `${prefix}-away`);
  const competitionResolved = resolveLogoForEmbed(competitionLogo, `${prefix}-competition`);

  return {
    homeResolved,
    awayResolved,
    competitionResolved,
    files: [homeResolved.file, awayResolved.file, competitionResolved.file].filter(Boolean)
  };
}

function splitPendingSections(matches, now = new Date()) {
  const sportsSoon = [];
  const sportsLater = [];
  const programs = [];

  for (const match of matches) {
    if (isFixedProgramEvent(match)) {
      programs.push(match);
      continue;
    }

    const kickoff = getKickoffDate(match);
    const deltaMs = kickoff.getTime() - now.getTime();
    if (Number.isFinite(deltaMs) && deltaMs <= SOON_WINDOW_MS) {
      sportsSoon.push(match);
      continue;
    }

    sportsLater.push(match);
  }

  return { sportsSoon, sportsLater, programs };
}

function groupEventsForOverview(matches) {
  const grouped = new Map();

  for (const match of matches) {
    const groupName = isFixedProgramEvent(match)
      ? `📺 ${getEventCompetitionLabel(match)}`
      : `🏆 ${getEventCompetitionLabel(match)}`;

    if (!grouped.has(groupName)) {
      grouped.set(groupName, []);
    }

    grouped.get(groupName).push(match);
  }

  return grouped;
}

function buildGroupedOverviewSections(matches, timeZone) {
  const grouped = groupEventsForOverview(matches);
  const sections = [];
  const shouldShowCompetitionHeading = grouped.size > 1;

  for (const [competition, competitionMatches] of grouped) {
    const lines = competitionMatches.map((match) => buildOverviewEntry(match, timeZone)).join('\n\n');
    sections.push(shouldShowCompetitionHeading ? `**${competition}**\n${lines}` : lines);
  }

  return sections.join('\n\n');
}

function buildMatchLogoEmbed(match, timeZone, prefix) {
  const EmbedBuilder = getEmbedBuilder();
  if (isFixedProgramEvent(match)) {
    return null;
  }

  const { competitionResolved } = buildEmbedLogoSet(match, prefix);
  if (!competitionResolved.imageUrl) {
    return null;
  }

  const broadcaster = getDisplayBroadcaster(match);
  const embed = new EmbedBuilder()
    .setColor(getCompetitionColor(match.competition))
    .setAuthor({
      name: match.competition || 'Otra competición',
      iconURL: competitionResolved.imageUrl
    })
    .setDescription(
      [
        formatMatchupWithTeamEmojis(match) || getEventDisplayMatchup(match),
        buildCompactMeta(match, timeZone),
        broadcaster ? `Se ve en · **${formatBroadcasterLabel(broadcaster)}**` : null
      ]
        .filter(Boolean)
        .join('\n')
    );

  return {
    embed,
    files: competitionResolved.file ? [competitionResolved.file] : []
  };
}

function buildPremiumEventEmbed(match, timeZone, now, prefix, explicitStatus = null) {
  const EmbedBuilder = getEmbedBuilder();
  const broadcaster = getDisplayBroadcaster(match);
  const color =
    explicitStatus === 'live' || explicitStatus === 'retrying'
      ? LIVE_COLOR
      : getCompetitionColor(match.competition);

  if (isFixedProgramEvent(match)) {
    const embed = new EmbedBuilder()
      .setColor(color)
      .setAuthor({
        name: `📺 ${getEventCompetitionLabel(match)}`
      })
    .setTitle(getEventTitle(match))
    .setDescription(
      [
        buildCompactMeta(match, timeZone, now, explicitStatus),
        broadcaster ? `Canal · **${formatBroadcasterLabel(broadcaster)}**` : null
      ]
        .filter(Boolean)
        .join('\n')
      )
      .setFooter({ text: 'Programa automático' });

    return { embed, files: [] };
  }

  const { competitionResolved } = buildEmbedLogoSet(match, prefix);
  const embed = new EmbedBuilder()
    .setColor(color)
    .setAuthor({
      name: getEventCompetitionLabel(match),
      iconURL: competitionResolved.imageUrl || undefined
    })
    .setTitle(formatEventTitle(match))
    .setDescription(
      [
        buildCompactMeta(match, timeZone, now, explicitStatus),
        broadcaster ? `Se ve en · **${formatBroadcasterLabel(broadcaster)}**` : null
      ]
        .filter(Boolean)
        .join('\n')
    )
    .setFooter({ text: explicitStatus === 'live' ? 'Partido en emisión' : 'Partido automático' });

  return {
    embed,
    files: competitionResolved.file ? [competitionResolved.file] : []
  };
}

function buildMatchDayEmbed(matches, timeZone, now = new Date(), options = {}) {
  const EmbedBuilder = getEmbedBuilder();
  const dateStr = formatLocalDate(now, timeZone);
  const pendingMatches = getPendingMatches(matches, now);
  const liveMatches = Array.isArray(options.liveMatches) ? options.liveMatches : [];
  const liveIds = new Set(liveMatches.map((match) => String(match.id)));
  const filteredPendingMatches = pendingMatches.filter((match) => !liveIds.has(String(match.id)));
  const mode = options.mode || 'summary';
  const hasLive = liveMatches.length > 0;

  const overviewLogo = getOverviewCompetitionLogo(filteredPendingMatches, liveMatches);
  const overviewLogoResolved = resolveLogoForEmbed(overviewLogo, 'overview-league-logo');
  const embed = new EmbedBuilder()
    .setTitle('📺 Programación de hoy')
    .setColor(hasLive ? LIVE_COLOR : EMBED_COLOR)
    .setFooter({
      text: `${MATCH_DAY_MESSAGE_MARKER} · Actualizado a las ${formatDateTime(now, timeZone)}`
    });

  const authorOptions = { name: `📅 ${dateStr}` };
  if (overviewLogoResolved.imageUrl) {
    authorOptions.iconURL = overviewLogoResolved.imageUrl;
  }
  embed.setAuthor(authorOptions);

  if (overviewLogoResolved.imageUrl) {
    embed.setThumbnail(overviewLogoResolved.imageUrl);
  }

  if (mode === 'header') {
    const { sportsSoon, sportsLater, programs } = splitPendingSections(filteredPendingMatches, now);
    const totalToday = liveMatches.length + filteredPendingMatches.length;
    const nextEvent = [...liveMatches, ...filteredPendingMatches]
      .sort((left, right) => new Date(left.utcDate).getTime() - new Date(right.utcDate).getTime())[0];

    embed.setDescription(
      [
        `Hoy · **${totalToday}** evento${totalToday === 1 ? '' : 's'}`,
        liveMatches.length > 0 ? `Directo · **${liveMatches.length}**` : null,
        sportsSoon.length > 0 ? `Pronto · **${sportsSoon.length}**` : null,
        sportsLater.length > 0 ? `Más tarde · **${sportsLater.length}**` : null,
        programs.length > 0 ? `Programas · **${programs.length}**` : null
      ]
        .filter(Boolean)
        .join('  •  ')
    );

    if (nextEvent) {
      embed.addFields({
        name: 'Siguiente',
        value: buildOverviewEntry(nextEvent, timeZone),
        inline: false
      });
    }

    return embed;
  }

  if (hasLive) {
    embed.addFields({
      name: '🔴 En directo',
      value: liveMatches
        .map((match) => buildOverviewEntry(match, timeZone))
        .join('\n\n'),
      inline: false
    });
  }

  if (filteredPendingMatches.length === 0) {
    if (!hasLive) {
      embed.setDescription(NO_MATCHES_DESCRIPTION);
    }
    return embed;
  }

  const { sportsSoon, sportsLater, programs } = splitPendingSections(filteredPendingMatches, now);

  if (sportsSoon.length > 0) {
    embed.addFields({
      name: '⚡ Empieza pronto',
      value: sportsSoon
        .map((match) => buildOverviewEntry(match, timeZone))
        .join('\n\n'),
      inline: false
    });
  }

  if (sportsLater.length > 0) {
    embed.addFields({
      name: '🕒 Más tarde hoy',
      value: buildGroupedOverviewSections(sportsLater, timeZone),
      inline: false
    });
  }

  if (programs.length > 0) {
    embed.addFields({
      name: '📺 Programas',
      value: programs
        .map((match) => buildOverviewEntry(match, timeZone))
        .join('\n\n'),
      inline: false
    });
  }

  return embed;
}

function buildMatchDayMessagePayload(matches, timeZone, now = new Date(), options = {}) {
  const pendingMatches = getPendingMatches(matches, now);
  const liveMatches = Array.isArray(options.liveMatches) ? options.liveMatches : [];
  const dailyEventCount = pendingMatches.length + liveMatches.length;
  const usePremiumCards = dailyEventCount > 0 && dailyEventCount <= MAX_PREMIUM_CARD_EVENTS;
  const championsOnly =
    pendingMatches.length > 0 &&
    liveMatches.length === 0 &&
    pendingMatches.every(
      (match) => !isFixedProgramEvent(match) && match.competition === 'Champions League'
    );

  if (championsOnly) {
    const embeds = [];
    const files = [];

    for (const [index, match] of pendingMatches.slice(0, MAX_DAILY_LOGO_MATCHES).entries()) {
      const visual = buildMatchLogoEmbed(match, timeZone, `daily-${index}`);
      if (!visual) {
        continue;
      }

      embeds.push(visual.embed);
      files.push(...visual.files);
    }

    if (embeds.length > 0) {
      return files.length > 0 ? { embeds, files } : { embeds };
    }
  }

  const overviewEmbed = buildMatchDayEmbed(pendingMatches, timeZone, now, {
    ...options,
    mode: usePremiumCards ? 'header' : 'summary'
  });
  const embeds = [overviewEmbed];
  const files = [];

  const overviewLogo = getOverviewCompetitionLogo(pendingMatches, liveMatches);
  if (overviewLogo?.type === 'file' && overviewLogo.path) {
    const AttachmentBuilder = getAttachmentBuilder();
    files.push(new AttachmentBuilder(overviewLogo.path, { name: 'overview-league-logo.png' }));
  }

  if (usePremiumCards) {
    const premiumEvents = [
      ...liveMatches.map((match) => ({ match, explicitStatus: 'live' })),
      ...pendingMatches
        .filter((match) => !liveMatches.some((liveMatch) => String(liveMatch.id) === String(match.id)))
        .map((match) => ({ match, explicitStatus: null }))
    ];

    for (const [index, item] of premiumEvents.entries()) {
      const visual = buildPremiumEventEmbed(
        item.match,
        timeZone,
        now,
        `premium-${index}`,
        item.explicitStatus
      );
      if (!visual) {
        continue;
      }

      embeds.push(visual.embed);
      files.push(...visual.files);
    }
  }

  return files.length > 0 ? { embeds, files } : { embeds };
}

function buildManagedMatchNotificationPayload(match, options = {}) {
  const EmbedBuilder = getEmbedBuilder();
  const timeZone = options.timeZone;
  const status = options.status || 'prematch';
  const broadcaster = options.broadcasterName || getDisplayBroadcaster(match) || 'Sin broadcaster resuelto';
  const streamLabel = options.streamLabel || null;
  const channelId = options.channelId || null;
  const quality = options.quality || null;
  const color = status === 'live' || status === 'retrying' ? LIVE_COLOR : getCompetitionColor(match.competition);
  const { competitionResolved } = buildEmbedLogoSet(
    match,
    `notify-${status}-${match.id || 'match'}`
  );

  const embed = new EmbedBuilder()
    .setColor(color)
    .setTitle(formatEventTitle(match))
    .setDescription(
      [
        buildCompactMeta(match, timeZone, new Date(), status === 'prematch' ? null : status),
        `${isFixedProgramEvent(match) ? '📺' : '🏆'} **${getEventCompetitionLabel(match)}**`,
        `Se ve en · **${formatBroadcasterLabel(broadcaster)}**`,
        quality ? `🎚️ Calidad · **${quality}**` : null,
        streamLabel ? `📡 Xtream · **${truncateLabel(streamLabel)}**` : null,
        status === 'retrying' ? '♻️ El bot está intentando recuperar la emisión automáticamente…' : null,
        channelId
          ? `🔊 Canal · <#${channelId}>`
          : status === 'prematch'
            ? '🔊 El stream está arrancando…'
            : null
      ]
        .filter(Boolean)
        .join('\n')
    );

  if (competitionResolved.imageUrl) {
    embed.setAuthor({
      name: getEventCompetitionLabel(match),
      iconURL: competitionResolved.imageUrl
    });
  } else {
    embed.setAuthor({
      name: getEventCompetitionLabel(match)
    });
  }

  embed.setFooter({
    text:
      status === 'retrying'
        ? isFixedProgramEvent(match)
          ? 'Programa en recuperación'
          : 'Partido en recuperación'
        : status === 'stopped'
          ? isFixedProgramEvent(match)
            ? 'Programa finalizado'
            : 'Partido finalizado'
          : isFixedProgramEvent(match)
            ? 'Programa automático'
            : 'Partido automático'
  });

  const payload = {
    content: status === 'prematch' ? '@everyone' : null,
    allowedMentions: status === 'prematch' ? { parse: ['everyone'] } : { parse: [] },
    embeds: [embed]
  };

  const files = [competitionResolved.file].filter(Boolean);
  if (files.length > 0) {
    payload.files = files;
  }

  return payload;
}

function buildPreMatchNotificationPayload(match, { timeZone, channelId } = {}) {
  return buildManagedMatchNotificationPayload(match, { timeZone, channelId, status: 'prematch' });
}

function isMatchDayEmbedMessage(message, botUserId) {
  if (!message || message.author?.id !== botUserId) {
    return false;
  }

  const primaryEmbed = message.embeds?.[0];
  if (!primaryEmbed) {
    return false;
  }

  const footerText =
    typeof primaryEmbed.footer?.text === 'string' ? primaryEmbed.footer.text : '';
  if (footerText.startsWith(MATCH_DAY_MESSAGE_MARKER)) {
    return true;
  }

  const title = typeof primaryEmbed.title === 'string' ? primaryEmbed.title : '';
  return title.startsWith(MATCH_DAY_TITLE_PREFIX) || title.startsWith('⚽ Partidos');
}

async function updateMatchDayMessage({
  client,
  channelId,
  matches,
  timeZone,
  logger = console,
  messageId = null,
  liveMatches = []
}) {
  if (!channelId) {
    return { messageId: null, message: null };
  }

  const channel =
    client.channels.cache.get(channelId) ||
    (await client.channels.fetch(channelId).catch(() => null));

  if (!channel) {
    logger.warn(`No se encontró el canal de partidos del día: ${channelId}`);
    return { messageId: null, message: null };
  }

  if (typeof channel.send !== 'function') {
    logger.warn(`El canal ${channelId} no es un canal de texto.`);
    return { messageId: null, message: null };
  }

  const payload = buildMatchDayMessagePayload(matches, timeZone, new Date(), { liveMatches });

  try {
    let botMessage = null;

    if (messageId) {
      botMessage = await channel.messages.fetch(messageId).catch(() => null);
    }

    if (!botMessage) {
      const messages = await channel.messages.fetch({ limit: 20 });
      botMessage = messages.find((msg) => isMatchDayEmbedMessage(msg, client.user.id));
    }

    if (botMessage) {
      const edited = await botMessage.edit({ ...payload, attachments: [] });
      logger.log('Embed de partidos del día actualizado.');
      return { messageId: edited.id, message: edited };
    }

    const created = await channel.send(payload);
    logger.log('Embed de partidos del día enviado.');
    return { messageId: created.id, message: created };
  } catch (error) {
    logger.error('Error al actualizar el embed de partidos del día:', error.message);
    return { messageId: null, message: null };
  }
}

module.exports = {
  buildMatchDayEmbed,
  updateMatchDayMessage,
  formatMatchTime,
  formatLocalDate,
  getDisplayBroadcaster,
  isPendingMatch,
  getPendingMatches,
  buildMatchDayMessagePayload,
  buildMatchLogoEmbed,
  buildManagedMatchNotificationPayload,
  buildPreMatchNotificationPayload,
  isMatchDayEmbedMessage,
  MATCH_DAY_MESSAGE_MARKER,
  MATCH_DAY_TITLE_PREFIX,
  EMBED_COLOR,
  LIVE_COLOR,
  CHAMPIONS_COLOR,
  LALIGA_COLOR,
  NO_MATCHES_DESCRIPTION,
  formatBroadcasterLabel
};
