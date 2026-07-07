const test = require('node:test');
const assert = require('node:assert/strict');

const VoiceChannelManager = require('../src/bot/voice-channel-manager');

test('createTemporaryVoiceChannel clona el canal plantilla con el nombre pedido', async () => {
  const cloneCalls = [];
  const templateChannel = {
    id: 'template',
    type: 2,
    clone: async (options) => {
      cloneCalls.push(options);
      return { id: 'cloned', ...options };
    }
  };
  const guild = {
    channels: {
      cache: new Map([['template', templateChannel]]),
      fetch: async () => templateChannel
    }
  };

  const manager = new VoiceChannelManager();
  const result = await manager.createTemporaryVoiceChannel({
    guild,
    templateChannelId: 'template',
    name: 'Real Madrid vs Barca'
  });

  assert.equal(result.id, 'cloned');
  assert.equal(cloneCalls[0].name, 'Real Madrid vs Barca');
});

test('deleteTemporaryVoiceChannel borra el canal si existe', async () => {
  let deleted = false;
  const channel = {
    async delete() {
      deleted = true;
    }
  };

  const manager = new VoiceChannelManager();
  await manager.deleteTemporaryVoiceChannel(channel);
  assert.equal(deleted, true);
});
