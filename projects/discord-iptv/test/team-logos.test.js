const test = require('node:test');
const assert = require('node:assert/strict');

const { resolveTeamLogo, resolveMatchLogos, buildSofascoreTeamLogoUrl, resolveLeagueLogo } = require('../src/utils/team-logos');

test('resolveTeamLogo resuelve aliases de La Liga con fichero local', () => {
  const gironaLogo = resolveTeamLogo('Girona FC', 'La Liga');
  const atleticoLogo = resolveTeamLogo('Atlético de Madrid', 'La Liga');

  assert.equal(gironaLogo?.type, 'file');
  assert.ok(gironaLogo?.path.endsWith('spain_girona_3000x3000.football-logos.cc.png'));
  assert.equal(atleticoLogo?.type, 'file');
  assert.ok(atleticoLogo?.path.endsWith('spain_atletico-madrid_3000x3000.football-logos.cc.png'));
});

test('resolveTeamLogo devuelve URL de SofaScore para Champions con teamId', () => {
  const psgLogo = resolveTeamLogo('PSG', 'Champions League', 1644);

  assert.equal(psgLogo?.type, 'url');
  assert.ok(psgLogo.url.includes('/1644/image'));
});

test('resolveMatchLogos devuelve null si no hay teamId ni logo local', () => {
  const logos = resolveMatchLogos({
    homeTeam: 'PSG',
    awayTeam: 'Bayern',
    competition: 'Champions League'
  });

  assert.equal(logos.home, null);
  assert.equal(logos.away, null);
});

test('resolveMatchLogos devuelve URLs para Champions con teamIds', () => {
  const logos = resolveMatchLogos({
    homeTeam: 'PSG',
    homeTeamId: 1644,
    awayTeam: 'Bayern Munich',
    awayTeamId: 2828,
    competition: 'Champions League'
  });

  assert.equal(logos.home?.type, 'url');
  assert.ok(logos.home.url.includes('/1644/'));
  assert.equal(logos.away?.type, 'url');
  assert.ok(logos.away.url.includes('/2828/'));
});

test('buildSofascoreTeamLogoUrl construye la URL correcta', () => {
  assert.ok(buildSofascoreTeamLogoUrl(2829).includes('/2829/image'));
  assert.equal(buildSofascoreTeamLogoUrl(null), null);
});

test('resolveLeagueLogo devuelve logo de LaLiga local y Champions por URL', () => {
  const laligaLogo = resolveLeagueLogo('La Liga');
  assert.equal(laligaLogo?.type, 'file');
  assert.ok(laligaLogo.path.includes('laliga'));

  const championsLogo = resolveLeagueLogo('Champions League');
  assert.equal(championsLogo?.type, 'url');
  assert.ok(championsLogo.url.includes('unique-tournament/7'));
});
