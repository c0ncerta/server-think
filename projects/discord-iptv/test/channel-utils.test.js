const test = require('node:test');
const assert = require('node:assert/strict');

const { selectNotificationChannel } = require('../src/bot/channel-utils');

function createChannel({ id, type = 0, canSend = true }) {
  return {
    id,
    type,
    send() {},
    permissionsFor() {
      return {
        has(permission) {
          return permission === 'SendMessages' ? canSend : false;
        }
      };
    }
  };
}

test('selectNotificationChannel usa el canal preferido si es válido', () => {
  const preferred = createChannel({ id: 'preferred' });
  const fallback = createChannel({ id: 'fallback' });

  const result = selectNotificationChannel({
    channels: [fallback, preferred],
    preferredChannelId: 'preferred',
    clientUserId: 'bot-user',
    expectedTextType: 0
  });

  assert.equal(result?.id, 'preferred');
});

test('selectNotificationChannel usa fallback si el preferido no es enviable', () => {
  const preferred = createChannel({ id: 'preferred', canSend: false });
  const fallback = createChannel({ id: 'fallback', canSend: true });

  const result = selectNotificationChannel({
    channels: [preferred, fallback],
    preferredChannelId: 'preferred',
    clientUserId: 'bot-user',
    expectedTextType: 0
  });

  assert.equal(result?.id, 'fallback');
});
