const test = require('node:test');
const assert = require('node:assert/strict');

const {
  formatMatchTime,
  formatLocalDate,
  getPendingMatches,
  isMatchDayEmbedMessage
} = require('../src/bot/match-embed');

test('formatMatchTime devuelve hora local', () => {
  const time = formatMatchTime('2026-04-06T19:00:00.000Z', 'Europe/Madrid');
  assert.equal(time, '21:00');
});

test('formatLocalDate devuelve fecha legible en español', () => {
  const date = formatLocalDate(new Date('2026-04-06T14:00:00.000Z'), 'Europe/Madrid');
  assert.ok(date.includes('2026'));
  assert.ok(date.includes('abril'));
});

test('buildMatchDayEmbed genera embed con partidos agrupados', async (t) => {
  const { installDiscordMock } = require('../test-support/discord-mock');
  const { teardown } = installDiscordMock();
  t.after(teardown);

  // Clear cached match-embed module so it picks up the mock
  const matchEmbedPath = require.resolve('../src/bot/match-embed');
  delete require.cache[matchEmbedPath];
  const { buildMatchDayEmbed, EMBED_COLOR, NO_MATCHES_DESCRIPTION } = require('../src/bot/match-embed');

  // Test with 0 matches
  const emptyEmbed = buildMatchDayEmbed([], 'Europe/Madrid', new Date('2026-04-06T14:00:00.000Z'));
  assert.equal(emptyEmbed.data.color, EMBED_COLOR);
  assert.ok(emptyEmbed.data.title.includes('Programación de hoy'));
  assert.equal(emptyEmbed.data.description, NO_MATCHES_DESCRIPTION);

  // Test with matches
  const matches = [
    {
      id: 1, homeTeam: 'Real Madrid', awayTeam: 'Barcelona',
      utcDate: '2026-04-06T19:00:00.000Z', competition: 'La Liga', status: 'SCHEDULED',
      broadcasters: [{ name: 'DAZN LaLiga', countryCode: 'ES' }]
    },
    {
      id: 2, homeTeam: 'PSG', awayTeam: 'Bayern',
      utcDate: '2026-04-06T20:00:00.000Z', competition: 'Champions League', status: 'SCHEDULED'
    }
  ];

  const matchEmbed = buildMatchDayEmbed(matches, 'Europe/Madrid', new Date('2026-04-06T14:00:00.000Z'));
  assert.equal(matchEmbed.data.fields.length, 1);
  assert.ok(matchEmbed.data.fields[0].name.includes('Más tarde hoy'));
  assert.ok(matchEmbed.data.fields[0].value.includes('La Liga'));
  assert.ok(matchEmbed.data.fields[0].value.includes('Real Madrid'));
  assert.ok(matchEmbed.data.fields[0].value.includes('<:dazn:1492463635765792788> DAZN LaLiga'));
  assert.ok(matchEmbed.data.fields[0].value.includes('Champions League'));
  assert.ok(matchEmbed.data.fields[0].value.includes('**21:00**'));
  assert.ok(!matchEmbed.data.fields[0].value.includes('🕒 Programado'));
  assert.equal(matchEmbed.data.thumbnail, undefined);
  assert.equal(matchEmbed.data.author.iconURL, undefined);
});

test('buildMatchDayMessagePayload usa solo tarjetas para jornadas solo de Champions', async (t) => {
  const { installDiscordMock } = require('../test-support/discord-mock');
  const { teardown } = installDiscordMock();
  t.after(teardown);

  const matchEmbedPath = require.resolve('../src/bot/match-embed');
  delete require.cache[matchEmbedPath];
  const { buildMatchDayMessagePayload } = require('../src/bot/match-embed');

  const payload = buildMatchDayMessagePayload(
    [
      {
        id: 1,
        homeTeam: 'FC Barcelona',
        homeTeamId: 83,
        awayTeam: 'Atlético Madrid',
        awayTeamId: 9906,
        utcDate: '2026-04-08T19:00:00.000Z',
        competition: 'Champions League',
        status: 'SCHEDULED',
        broadcasters: [{ name: 'M+ Liga de Campeones', countryCode: 'ES' }]
      },
      {
        id: 2,
        homeTeam: 'Paris Saint-Germain',
        homeTeamId: 1644,
        awayTeam: 'Liverpool',
        awayTeamId: 44,
        utcDate: '2026-04-08T19:00:00.000Z',
        competition: 'Champions League',
        status: 'SCHEDULED',
        broadcasters: [{ name: 'Movistar+', countryCode: 'ES' }]
      }
    ],
    'Europe/Madrid',
    new Date('2026-04-08T12:00:00.000Z')
  );

  assert.equal(payload.embeds.length, 2);
  assert.ok(payload.embeds[0].data.author.name.includes('Champions League'));
  assert.ok(payload.embeds[0].data.description.includes('FC Barcelona'));
  assert.ok(payload.embeds[0].data.description.includes('Atlético Madrid'));
  assert.ok(payload.embeds[1].data.description.includes('Paris Saint-Germain'));
  assert.ok(payload.embeds[1].data.description.includes('Liverpool'));
  assert.ok(!payload.embeds[0].data.description.includes('🏆 Champions League'));
});

test('buildMatchDayMessagePayload usa emojis inline de equipos cuando están configurados', async (t) => {
  const fs = require('node:fs');
  const os = require('node:os');
  const path = require('node:path');
  const { installDiscordMock } = require('../test-support/discord-mock');
  const { teardown } = installDiscordMock();
  t.after(teardown);

  const tempPath = path.join(os.tmpdir(), `team-emojis-${Date.now()}.json`);
  fs.writeFileSync(
    tempPath,
    JSON.stringify([
      { team: 'FC Barcelona', emoji: '<:barca:123>' },
      { team: 'Atlético Madrid', emoji: '<:atleti:456>', aliases: ['Atletico Madrid'] }
    ])
  );
  const previousPath = process.env.TEAM_EMOJI_MAP_PATH;
  process.env.TEAM_EMOJI_MAP_PATH = tempPath;

  t.after(() => {
    process.env.TEAM_EMOJI_MAP_PATH = previousPath;
    fs.unlinkSync(tempPath);
  });

  const matchEmbedPath = require.resolve('../src/bot/match-embed');
  const teamEmojiPath = require.resolve('../src/utils/team-emojis');
  delete require.cache[matchEmbedPath];
  delete require.cache[teamEmojiPath];
  const { buildMatchDayMessagePayload } = require('../src/bot/match-embed');

  const payload = buildMatchDayMessagePayload(
    [
      {
        id: 1,
        homeTeam: 'FC Barcelona',
        awayTeam: 'Atlético Madrid',
        utcDate: '2026-04-08T19:00:00.000Z',
        competition: 'Champions League',
        status: 'SCHEDULED',
        broadcasters: [{ name: 'M+ Liga de Campeones', countryCode: 'ES' }]
      }
    ],
    'Europe/Madrid',
    new Date('2026-04-08T12:00:00.000Z')
  );

  assert.ok(payload.embeds[0].data.description.includes('<:barca:123>'));
  assert.ok(payload.embeds[0].data.description.includes('<:atleti:456>'));
});

test('buildMatchDayMessagePayload usa emojis de broadcaster para DAZN y Movistar', async (t) => {
  const { installDiscordMock } = require('../test-support/discord-mock');
  const { teardown } = installDiscordMock();
  t.after(teardown);

  const matchEmbedPath = require.resolve('../src/bot/match-embed');
  delete require.cache[matchEmbedPath];
  const { buildMatchDayMessagePayload } = require('../src/bot/match-embed');

  const payload = buildMatchDayMessagePayload(
    [
      {
        id: 1,
        homeTeam: 'Girona FC',
        awayTeam: 'Villarreal CF',
        utcDate: '2026-04-06T19:00:00.000Z',
        competition: 'La Liga',
        status: 'SCHEDULED',
        broadcasters: [{ name: 'DAZN LaLiga', countryCode: 'ES' }]
      },
      {
        id: 2,
        homeTeam: 'Real Madrid',
        awayTeam: 'FC Barcelona',
        utcDate: '2026-04-06T20:00:00.000Z',
        competition: 'La Liga',
        status: 'SCHEDULED',
        broadcasters: [{ name: 'Movistar Liga de Campeones', countryCode: 'ES' }]
      }
    ],
    'Europe/Madrid',
    new Date('2026-04-06T12:00:00.000Z')
  );

  assert.ok(payload.embeds[1].data.description.includes('<:dazn:1492463635765792788> DAZN LaLiga'));
  assert.ok(
    payload.embeds[2].data.description.includes(
      '<:movistar:1491405350220333136> Movistar Liga de Campeones'
    )
  );
});

test('buildMatchDayEmbed incluye programas fijos en una sección propia', async (t) => {
  const { installDiscordMock } = require('../test-support/discord-mock');
  const { teardown } = installDiscordMock();
  t.after(teardown);

  const matchEmbedPath = require.resolve('../src/bot/match-embed');
  delete require.cache[matchEmbedPath];
  const { buildMatchDayEmbed } = require('../src/bot/match-embed');

  const embed = buildMatchDayEmbed(
    [
      {
        id: 'la-isla:2026-04-13',
        kind: 'fixed_program',
        title: 'La Isla de las Tentaciones',
        utcDate: '2026-04-13T19:45:00.000Z',
        competition: 'Programas',
        status: 'SCHEDULED',
        broadcasters: [{ name: 'Telecinco', countryCode: 'ES' }]
      }
    ],
    'Europe/Madrid',
    new Date('2026-04-13T12:00:00.000Z')
  );

  assert.ok(embed.data.title.includes('Programación de hoy'));
  assert.equal(embed.data.fields.length, 1);
  assert.ok(embed.data.fields[0].name.includes('Programas'));
  assert.ok(embed.data.fields[0].value.includes('La Isla de las Tentaciones'));
  assert.ok(embed.data.fields[0].value.includes('Telecinco'));
});

test('buildMatchDayMessagePayload usa header premium y tarjetas cuando hay pocos eventos', async (t) => {
  const { installDiscordMock } = require('../test-support/discord-mock');
  const { teardown } = installDiscordMock();
  t.after(teardown);

  const matchEmbedPath = require.resolve('../src/bot/match-embed');
  delete require.cache[matchEmbedPath];
  const { buildMatchDayMessagePayload } = require('../src/bot/match-embed');

  const payload = buildMatchDayMessagePayload(
    [
      {
        id: 1,
        homeTeam: 'Girona FC',
        awayTeam: 'Villarreal',
        utcDate: '2026-04-06T19:00:00.000Z',
        competition: 'La Liga',
        status: 'SCHEDULED',
        broadcasters: [{ name: 'DAZN LaLiga', countryCode: 'ES' }]
      },
      {
        id: 'la-isla',
        kind: 'fixed_program',
        title: 'La Isla de las Tentaciones',
        utcDate: '2026-04-06T20:45:00.000Z',
        competition: 'Programas',
        status: 'SCHEDULED',
        broadcasters: [{ name: 'Telecinco', countryCode: 'ES' }]
      }
    ],
    'Europe/Madrid',
    new Date('2026-04-06T18:40:00.000Z')
  );

  assert.equal(payload.embeds.length, 3);
  assert.ok(payload.embeds[0].data.title.includes('Programación de hoy'));
  assert.ok(payload.embeds[1].data.title.includes('Girona'));
  assert.ok(payload.embeds[2].data.title.includes('La Isla de las Tentaciones'));
});

test('buildMatchDayEmbed prioriza resolvedBroadcaster frente al primer broadcaster crudo', async (t) => {
  const { installDiscordMock } = require('../test-support/discord-mock');
  const { teardown } = installDiscordMock();
  t.after(teardown);

  const matchEmbedPath = require.resolve('../src/bot/match-embed');
  delete require.cache[matchEmbedPath];
  const { buildMatchDayEmbed } = require('../src/bot/match-embed');

  const embed = buildMatchDayEmbed(
    [
      {
        id: 1,
        homeTeam: 'Real Madrid',
        awayTeam: 'Bayern Munich',
        utcDate: '2026-04-07T19:00:00.000Z',
        competition: 'Champions League',
        status: 'SCHEDULED',
        resolvedBroadcaster: 'Movistar Liga de Campeones',
        broadcasters: [
          { name: 'Prime Video', countryCode: 'ES' },
          { name: 'Movistar Liga de Campeones', countryCode: 'ES' }
        ]
      }
    ],
    'Europe/Madrid',
    new Date('2026-04-07T14:00:00.000Z')
  );

  assert.ok(
    embed.data.fields[0].value.includes(
      '<:movistar:1491405350220333136> Movistar Liga de Campeones'
    )
  );
  assert.ok(!embed.data.fields[0].value.includes('Prime Video'));
});

test('buildMatchDayEmbed usa branding de Champions cuando solo hay partidos de Champions', async (t) => {
  const { installDiscordMock } = require('../test-support/discord-mock');
  const { teardown } = installDiscordMock();
  t.after(teardown);

  const matchEmbedPath = require.resolve('../src/bot/match-embed');
  delete require.cache[matchEmbedPath];
  const { buildMatchDayEmbed } = require('../src/bot/match-embed');

  const embed = buildMatchDayEmbed(
    [
      {
        id: 1,
        homeTeam: 'Real Madrid',
        awayTeam: 'Bayern Munich',
        utcDate: '2026-04-07T19:00:00.000Z',
        competition: 'Champions League',
        status: 'SCHEDULED',
        broadcasters: [{ name: 'Movistar Liga de Campeones', countryCode: 'ES' }]
      }
    ],
    'Europe/Madrid',
    new Date('2026-04-07T14:00:00.000Z')
  );

  assert.ok(embed.data.thumbnail.includes('unique-tournament/7'));
  assert.ok(embed.data.author.iconURL.includes('unique-tournament/7'));
});

test('getPendingMatches excluye partidos ya pasados o no programados', () => {
  const matches = [
    {
      id: 1,
      homeTeam: 'Getafe',
      awayTeam: 'Athletic Club',
      utcDate: '2026-04-06T12:00:00.000Z',
      competition: 'La Liga',
      status: 'FINISHED'
    },
    {
      id: 2,
      homeTeam: 'Girona',
      awayTeam: 'Villarreal',
      utcDate: '2026-04-06T19:00:00.000Z',
      competition: 'La Liga',
      status: 'SCHEDULED'
    }
  ];

  const pending = getPendingMatches(matches, new Date('2026-04-06T15:07:00.000Z'));
  assert.equal(pending.length, 1);
  assert.equal(pending[0].homeTeam, 'Girona');
});

test('buildPreMatchNotificationPayload incluye everyone y solo branding de competición si existe', async (t) => {
  const { installDiscordMock } = require('../test-support/discord-mock');
  const { teardown } = installDiscordMock();
  t.after(teardown);

  const matchEmbedPath = require.resolve('../src/bot/match-embed');
  delete require.cache[matchEmbedPath];
  const { buildPreMatchNotificationPayload } = require('../src/bot/match-embed');

  const payload = buildPreMatchNotificationPayload(
    {
      id: 'girona-villarreal',
      homeTeam: 'Girona FC',
      awayTeam: 'Villarreal',
      utcDate: '2026-04-06T19:00:00.000Z',
      competition: 'La Liga',
      broadcasters: [{ name: 'DAZN LaLiga', countryCode: 'ES' }]
    },
    {
      timeZone: 'Europe/Madrid',
      channelId: '1234567890'
    }
  );

  assert.equal(payload.content, '@everyone');
  assert.equal(payload.allowedMentions.parse[0], 'everyone');
  assert.equal(payload.embeds.length, 1);
  assert.equal(payload.files.length, 1);
  assert.ok(payload.embeds[0].data.description.includes('<:dazn:1492463635765792788> DAZN LaLiga'));
  assert.equal(payload.embeds[0].data.thumbnail, undefined);
});

test('buildPreMatchNotificationPayload usa URLs de CDN para Champions', async (t) => {
  const { installDiscordMock } = require('../test-support/discord-mock');
  const { teardown } = installDiscordMock();
  t.after(teardown);

  const matchEmbedPath = require.resolve('../src/bot/match-embed');
  delete require.cache[matchEmbedPath];
  const { buildPreMatchNotificationPayload } = require('../src/bot/match-embed');

  const payload = buildPreMatchNotificationPayload(
    {
      id: 'psg-bayern',
      homeTeam: 'PSG',
      homeTeamId: 1644,
      awayTeam: 'Bayern Munich',
      awayTeamId: 2828,
      utcDate: '2026-04-06T19:00:00.000Z',
      competition: 'Champions League',
      broadcasters: [{ name: 'Movistar Liga de Campeones', countryCode: 'ES' }]
    },
    {
      timeZone: 'Europe/Madrid',
      channelId: '1234567890'
    }
  );

  assert.equal(payload.content, '@everyone');
  assert.equal(payload.embeds.length, 1);
  // Champions uses CDN URLs - no files needed
  assert.ok(!payload.files || payload.files.length === 0);
  // The notification now brands the competition in the author and keeps both teams in title.
  assert.ok(payload.embeds[0].data.author.iconURL.includes('unique-tournament/7'));
  assert.equal(payload.embeds[0].data.thumbnail, undefined);
  assert.equal(payload.embeds[0].data.footer.text, 'Partido automático');
  assert.ok(
    payload.embeds[0].data.description.includes(
      '<:movistar:1491405350220333136> Movistar Liga de Campeones'
    )
  );
});

test('isMatchDayEmbedMessage reconoce embeds antiguos aunque no tengan marker nuevo', () => {
  const legacyMessage = {
    author: { id: 'bot-user' },
    embeds: [
      {
        title: '⚽ Partidos pendientes de hoy — lunes, 6 de abril de 2026',
        footer: { text: 'Actualizado a las 6/4/26, 17:24' }
      }
    ]
  };

  const newMessage = {
    author: { id: 'bot-user' },
    embeds: [
      {
        title: '⚽ Partidos de hoy',
        footer: { text: 'Partidos del día · Actualizado a las 7/4/26, 17:52' }
      }
    ]
  };

  assert.equal(isMatchDayEmbedMessage(legacyMessage, 'bot-user'), true);
  assert.equal(isMatchDayEmbedMessage(newMessage, 'bot-user'), true);
});
