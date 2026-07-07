const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const { loadTeamEmojiMap, formatMatchupWithTeamEmojis } = require('../src/utils/team-emojis');

test('loadTeamEmojiMap ignora placeholders REEMPLAZAR_', () => {
  const tempPath = path.join(os.tmpdir(), `team-emojis-placeholders-${Date.now()}.json`);
  fs.writeFileSync(
    tempPath,
    JSON.stringify([
      { team: 'FC Barcelona', emoji: 'REEMPLAZAR_BARCELONA' },
      { team: 'Atlético Madrid', emoji: '<:atleti:123>', aliases: ['Atletico Madrid'] }
    ])
  );

  const map = loadTeamEmojiMap(tempPath);

  fs.unlinkSync(tempPath);

  assert.equal(map.has('fc barcelona'), false);
  assert.equal(map.get('atletico madrid'), '<:atleti:123>');
});

test('formatMatchupWithTeamEmojis usa fallback a texto si no hay emoji configurado', () => {
  const tempPath = path.join(os.tmpdir(), `team-emojis-empty-${Date.now()}.json`);
  fs.writeFileSync(tempPath, '[]');

  const value = formatMatchupWithTeamEmojis(
    {
      homeTeam: 'FC Barcelona',
      awayTeam: 'Atlético Madrid'
    },
    tempPath
  );

  fs.unlinkSync(tempPath);

  assert.equal(value, '**FC Barcelona** vs **Atlético Madrid**');
});
