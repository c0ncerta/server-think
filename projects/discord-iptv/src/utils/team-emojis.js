const fs = require('node:fs');
const path = require('node:path');

const { normalizeChannelName } = require('./iptv');

const DEFAULT_TEAM_EMOJI_MAP_PATH = path.resolve(
  __dirname,
  '..',
  '..',
  'config',
  'team-emojis.json'
);

function loadTeamEmojiMap(configPath = process.env.TEAM_EMOJI_MAP_PATH || DEFAULT_TEAM_EMOJI_MAP_PATH) {
  if (!configPath || !fs.existsSync(configPath)) {
    return new Map();
  }

  try {
    const raw = JSON.parse(fs.readFileSync(configPath, 'utf8'));

    if (Array.isArray(raw)) {
      return new Map(
        raw
          .filter((entry) => entry && entry.team && entry.emoji)
          .flatMap((entry) => {
            const aliases = [entry.team, ...(Array.isArray(entry.aliases) ? entry.aliases : [])];
            return aliases
              .map((alias) => normalizeChannelName(alias))
              .filter(Boolean)
              .map((alias) => [alias, String(entry.emoji).trim()])
              .filter(([, emoji]) => emoji && !emoji.startsWith('REEMPLAZAR_'));
          })
      );
    }

    if (raw && typeof raw === 'object') {
      return new Map(
        Object.entries(raw)
          .map(([teamName, emoji]) => [normalizeChannelName(teamName), String(emoji).trim()])
          .filter(
            ([teamName, emoji]) => teamName && emoji && !emoji.startsWith('REEMPLAZAR_')
          )
      );
    }
  } catch (error) {
    return new Map();
  }

  return new Map();
}

function getTeamEmoji(teamName, configPath) {
  if (!teamName) {
    return null;
  }

  const emojiMap = loadTeamEmojiMap(configPath);
  return emojiMap.get(normalizeChannelName(teamName)) || null;
}

function formatTeamWithEmoji(teamName, configPath) {
  const emoji = getTeamEmoji(teamName, configPath);
  return emoji ? `${emoji} ${teamName}` : teamName;
}

function formatMatchupWithTeamEmojis(match, configPath) {
  const home = formatTeamWithEmoji(match?.homeTeam || 'Local', configPath);
  const away = formatTeamWithEmoji(match?.awayTeam || 'Visitante', configPath);
  return `**${home}** vs **${away}**`;
}

module.exports = {
  DEFAULT_TEAM_EMOJI_MAP_PATH,
  loadTeamEmojiMap,
  getTeamEmoji,
  formatTeamWithEmoji,
  formatMatchupWithTeamEmojis
};
