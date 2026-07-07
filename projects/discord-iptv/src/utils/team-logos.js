const fs = require('node:fs');
const path = require('node:path');

const { normalizeChannelName } = require('./iptv');

const LALIGA_COMPETITION_KEY = normalizeChannelName('La Liga');
const CHAMPIONS_COMPETITION_KEY = normalizeChannelName('Champions League');
const LALIGA_LOGO_DIRECTORY = path.resolve(__dirname, '..', '..', 'assets', 'logos', 'laliga');
const LALIGA_LEAGUE_LOGO = path.join(LALIGA_LOGO_DIRECTORY, 'LL_RGB_v_monocromatic_negativo.png');
const SOFASCORE_TEAM_IMAGE_URL = 'https://api.sofascore.app/api/v1/team';
const CHAMPIONS_LEAGUE_LOGO_URL = 'https://api.sofascore.app/api/v1/unique-tournament/7/image/dark';

const LALIGA_TEAM_LOGOS = Object.freeze([
  {
    file: 'spain_athletic-club_3000x3000.football-logos.cc.png',
    aliases: ['athletic club', 'athletic bilbao']
  },
  {
    file: 'spain_atletico-madrid_3000x3000.football-logos.cc.png',
    aliases: ['atletico de madrid', 'atletico madrid']
  },
  {
    file: 'spain_barcelona_3000x3000.football-logos.cc.png',
    aliases: ['barcelona', 'fc barcelona']
  },
  {
    file: 'spain_celta_3000x3000.football-logos.cc.png',
    aliases: ['celta', 'celta de vigo', 'rc celta', 'rc celta de vigo']
  },
  {
    file: 'spain_deportivo_3000x3000.football-logos.cc.png',
    aliases: ['deportivo alaves', 'alaves', 'deportivo']
  },
  {
    file: 'spain_elche_3000x3000.football-logos.cc.png',
    aliases: ['elche', 'elche cf']
  },
  {
    file: 'spain_espanyol_3000x3000.football-logos.cc.png',
    aliases: ['espanyol', 'rcd espanyol']
  },
  {
    file: 'spain_getafe_3000x3000.football-logos.cc.png',
    aliases: ['getafe', 'getafe cf']
  },
  {
    file: 'spain_girona_3000x3000.football-logos.cc.png',
    aliases: ['girona', 'girona fc']
  },
  {
    file: 'spain_levante_3000x3000.football-logos.cc.png',
    aliases: ['levante', 'levante ud']
  },
  {
    file: 'spain_mallorca_3000x3000.football-logos.cc.png',
    aliases: ['mallorca', 'rcd mallorca']
  },
  {
    file: 'spain_osasuna_3000x3000.football-logos.cc.png',
    aliases: ['osasuna', 'ca osasuna']
  },
  {
    file: 'spain_oviedo_3000x3000.football-logos.cc.png',
    aliases: ['oviedo', 'real oviedo']
  },
  {
    file: 'spain_rayo-vallecano_3000x3000.football-logos.cc.png',
    aliases: ['rayo vallecano', 'rayo']
  },
  {
    file: 'spain_real-betis_3000x3000.football-logos.cc.png',
    aliases: ['real betis', 'betis']
  },
  {
    file: 'spain_real-madrid_3000x3000.football-logos.cc.png',
    aliases: ['real madrid', 'madrid']
  },
  {
    file: 'spain_real-sociedad_3000x3000.football-logos.cc.png',
    aliases: ['real sociedad', 'sociedad', 'real sociedad de futbol']
  },
  {
    file: 'spain_sevilla_3000x3000.football-logos.cc.png',
    aliases: ['sevilla', 'sevilla fc']
  },
  {
    file: 'spain_valencia_3000x3000.football-logos.cc.png',
    aliases: ['valencia', 'valencia cf']
  },
  {
    file: 'spain_villarreal_3000x3000.football-logos.cc.png',
    aliases: ['villarreal', 'villarreal cf']
  }
]);

function isLaLigaCompetition(competitionName) {
  return normalizeChannelName(competitionName) === LALIGA_COMPETITION_KEY;
}

function isChampionsCompetition(competitionName) {
  return normalizeChannelName(competitionName) === CHAMPIONS_COMPETITION_KEY;
}

function isSupportedCompetition(competitionName) {
  return isLaLigaCompetition(competitionName) || isChampionsCompetition(competitionName);
}

function toAttachmentBaseName(value) {
  return normalizeChannelName(value).replace(/\s+/g, '-') || 'team';
}

function findLogoDefinition(teamName) {
  const normalizedTeamName = normalizeChannelName(teamName);

  if (!normalizedTeamName) {
    return null;
  }

  return (
    LALIGA_TEAM_LOGOS.find((entry) =>
      entry.aliases.some((alias) => normalizeChannelName(alias) === normalizedTeamName)
    ) || null
  );
}

/**
 * Build a SofaScore CDN URL for a team logo.
 * Works for any team from any competition as long as the SofaScore team ID is available.
 */
function buildSofascoreTeamLogoUrl(teamId) {
  if (!teamId) {
    return null;
  }

  return `${SOFASCORE_TEAM_IMAGE_URL}/${teamId}/image`;
}

/**
 * Resolve a team logo. Returns either:
 * - { type: 'file', path, file, teamName, attachmentBaseName } for local files (LaLiga)
 * - { type: 'url', url, teamName } for SofaScore CDN URLs (Champions, fallback)
 * - null if no logo is available
 */
function resolveTeamLogo(teamName, competitionName, teamId) {
  if (!isSupportedCompetition(competitionName)) {
    return null;
  }

  // Try local file first (high-res LaLiga logos)
  const definition = findLogoDefinition(teamName);
  if (definition) {
    const absolutePath = path.join(LALIGA_LOGO_DIRECTORY, definition.file);
    if (fs.existsSync(absolutePath)) {
      return {
        type: 'file',
        path: absolutePath,
        file: definition.file,
        teamName,
        attachmentBaseName: toAttachmentBaseName(teamName)
      };
    }
  }

  // Fallback to SofaScore CDN URL (works for all teams)
  const cdnUrl = buildSofascoreTeamLogoUrl(teamId);
  if (cdnUrl) {
    return {
      type: 'url',
      url: cdnUrl,
      teamName
    };
  }

  return null;
}

function resolveMatchLogos(match) {
  return {
    home: resolveTeamLogo(match?.homeTeam, match?.competition, match?.homeTeamId),
    away: resolveTeamLogo(match?.awayTeam, match?.competition, match?.awayTeamId)
  };
}

/**
 * Returns the league logo info for a given competition.
 * - LaLiga: local file
 * - Champions: SofaScore CDN URL
 */
function resolveLeagueLogo(competitionName) {
  if (isLaLigaCompetition(competitionName)) {
    if (fs.existsSync(LALIGA_LEAGUE_LOGO)) {
      return { type: 'file', path: LALIGA_LEAGUE_LOGO, name: 'laliga-logo.png' };
    }
  }

  if (isChampionsCompetition(competitionName)) {
    return { type: 'url', url: CHAMPIONS_LEAGUE_LOGO_URL, name: 'champions-logo.png' };
  }

  return null;
}

module.exports = {
  LALIGA_LOGO_DIRECTORY,
  LALIGA_TEAM_LOGOS,
  SOFASCORE_TEAM_IMAGE_URL,
  CHAMPIONS_LEAGUE_LOGO_URL,
  isLaLigaCompetition,
  isChampionsCompetition,
  isSupportedCompetition,
  buildSofascoreTeamLogoUrl,
  resolveTeamLogo,
  resolveMatchLogos,
  resolveLeagueLogo
};
