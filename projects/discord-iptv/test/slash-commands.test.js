const test = require('node:test');
const assert = require('node:assert/strict');

const {
  getSlashCommandSpecs,
  getChannelAutocompleteChoices,
  memberHasRole,
  formatAutocompleteLabel
} = require('../src/bot/slash-commands');

test('getSlashCommandSpecs define los comandos esperados', () => {
  const commands = getSlashCommandSpecs();
  const commandNames = commands.map((command) => command.name);

  assert.deepEqual(commandNames, [
    'status',
    'agenda',
    'reconcile',
    'channels',
    'stream',
    'streammatch',
    'backups',
    'streamid',
    'streammatchid',
    'streamid2',
    'stop',
    'stop2',
    'secondary'
  ]);
});

test('memberHasRole acepta miembros con cache de roles', () => {
  const result = memberHasRole(
    {
      roles: {
        cache: new Map([['1490437031807942767', {}]])
      }
    },
    '1490437031807942767'
  );

  assert.equal(result, true);
});

test('memberHasRole acepta miembros con array de roles', () => {
  const result = memberHasRole(
    {
      roles: ['1490437031807942767', 'otro']
    },
    '1490437031807942767'
  );

  assert.equal(result, true);
});

test('getChannelAutocompleteChoices filtra y limita resultados', () => {
  const playlist = Array.from({ length: 30 }, (_, index) => ({
    name: `Canal ${index}`,
    streamId: `${index}`
  }));

  const result = getChannelAutocompleteChoices(playlist, 'Canal');
  assert.equal(result.length, 25);
  assert.equal(result[0].value, '0');
  assert.match(result[0].name, /\[id: 0\]/);
});

test('getChannelAutocompleteChoices filtra por texto', () => {
  const result = getChannelAutocompleteChoices(
    [
      { name: 'DAZN LaLiga', streamId: '1' },
      { name: 'Champions 2', streamId: '2' }
    ],
    'laliga'
  );

  assert.equal(result.length, 1);
  assert.equal(result[0].value, '1');
});

test('formatAutocompleteLabel recorta nombres largos sin perder el id', () => {
  const label = formatAutocompleteLabel({
    name: 'Canal extremadamente largo '.repeat(10),
    streamId: '123456'
  });

  assert.ok(label.length <= 100);
  assert.match(label, /\[id: 123456\]/);
});
