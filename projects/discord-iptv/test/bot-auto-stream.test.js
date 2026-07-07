const test = require('node:test');
const assert = require('node:assert/strict');

// Install discord.js mock before requiring BotControl (which imports discord.js-dependent modules)
const { installDiscordMock } = require('../test-support/discord-mock');
const { teardown: globalTeardown } = installDiscordMock();

const BotControl = require('../src/bot/bot');

test('autoStreamMatch emite usando el broadcaster mapeado', async () => {
  const notifications = [];
  const streamCalls = [];
  const context = new BotControl({
    config: {
      broadcasterStreamMapPath: '/project/config/broadcaster-stream-map.json',
      guildId: 'guild-1',
      voiceTemplateChannelId: 'template-1',
      timeZone: 'Europe/Madrid',
      runtimeStatePath: '/tmp/runtime-state.json'
    },
    logger: { warn() {}, error() {}, log() {} },
    streamEngine: {
      async startStreamInChannel(payload) {
        streamCalls.push(payload);
      },
      on() {}
    },
    voiceChannelManager: {
      async createTemporaryVoiceChannel() {
        return { id: 'voice-1' };
      },
      async deleteTemporaryVoiceChannel() {}
    }
  });
  context.persistRuntimeState = () => {};
  context.resolveRequestedChannelById = (streamId) => {
    assert.equal(streamId, '555');
    return {
      channel: {
        name: 'DAZN LaLiga',
        url: 'http://iptv.example.com/live/555.ts',
        streamId: '555'
      },
      reason: null
    };
  };
  context.getGuild = async () => ({ id: 'guild-1', channels: { cache: new Map(), fetch: async () => null } });
  context.upsertMatchNotification = async (match, payload) => {
    notifications.push(payload);
    return { id: `message-${match.id}` };
  };
  context.updateMatchDayEmbed = async () => {};
  context.sendDedupedNotification = async (key, message) => {
    notifications.push(message);
  };
  context.sendDedupedOpsAlert = async (key, message) => {
    notifications.push(message);
  };

  const fs = require('node:fs');
  const originalReadFileSync = fs.readFileSync;
  fs.readFileSync = () =>
    JSON.stringify({
      broadcasters: [
        {
          name: 'DAZN LaLiga',
          streams: [{ streamId: '555', quality: 'hd', priority: 1 }],
          aliases: []
        }
      ]
    });

  try {
    await context.autoStreamMatch({
      id: '1',
      homeTeam: 'Girona',
      awayTeam: 'Villarreal',
      competition: 'La Liga',
      utcDate: '2026-04-06T19:00:00.000Z',
      broadcasters: [{ name: 'DAZN LaLiga', countryCode: 'ES' }]
    });
  } finally {
    fs.readFileSync = originalReadFileSync;
  }

  assert.equal(streamCalls.length, 1);
  assert.equal(streamCalls[0].channelId, 'voice-1');
  assert.equal(notifications.length, 2);
  assert.equal(notifications[0].content, '@everyone');
  assert.match(notifications[1].embeds[0].data.description, /DAZN LaLiga/);
});

test('autoStreamMatch usa el siguiente backup si falla el primero', async () => {
  const notifications = [];
  const streamCalls = [];

  const context = new BotControl({
    config: {
      broadcasterStreamMapPath: '/project/config/broadcaster-stream-map.json',
      guildId: 'guild-1',
      voiceTemplateChannelId: 'template-1',
      timeZone: 'Europe/Madrid',
      runtimeStatePath: '/tmp/runtime-state.json'
    },
    logger: { warn() {}, error() {}, log() {} },
    streamEngine: {
      async startStreamInChannel(payload) {
        streamCalls.push(payload);
        if (payload.iptvUrl.includes('/555.ts')) {
          throw new Error('Canal principal caído');
        }
      },
      on() {}
    },
    voiceChannelManager: {
      async createTemporaryVoiceChannel() {
        return { id: 'voice-1' };
      },
      async deleteTemporaryVoiceChannel() {}
    }
  });
  context.persistRuntimeState = () => {};
  context.resolveRequestedChannelById = (streamId) => {
    if (streamId === '555') {
      return {
        channel: {
          name: 'DAZN LaLiga HEVC',
          url: 'http://iptv.example.com/live/555.ts',
          streamId: '555'
        },
        reason: null
      };
    }

    return {
      channel: {
        name: 'DAZN LaLiga HD',
        url: 'http://iptv.example.com/live/556.ts',
        streamId: '556'
      },
      reason: null
    };
  };
  context.getGuild = async () => ({ id: 'guild-1', channels: { cache: new Map(), fetch: async () => null } });
  context.upsertMatchNotification = async (match, payload) => {
    notifications.push(payload);
    return { id: `message-${match.id}` };
  };
  context.updateMatchDayEmbed = async () => {};
  context.sendDedupedNotification = async (key, message) => {
    notifications.push(message);
  };
  context.sendDedupedOpsAlert = async (key, message) => {
    notifications.push(message);
  };

  const fs = require('node:fs');
  const originalReadFileSync = fs.readFileSync;
  fs.readFileSync = () =>
    JSON.stringify({
      broadcasters: [
        {
          name: 'DAZN LaLiga',
          streams: [
            { streamId: '555', quality: 'hevc', priority: 1 },
            { streamId: '556', quality: 'hd', priority: 2 }
          ],
          aliases: []
        }
      ]
    });

  try {
    await context.autoStreamMatch({
      id: '1',
      homeTeam: 'Girona',
      awayTeam: 'Villarreal',
      competition: 'La Liga',
      utcDate: '2026-04-06T19:00:00.000Z',
      broadcasters: [{ name: 'DAZN LaLiga', countryCode: 'ES' }]
    });
  } finally {
    fs.readFileSync = originalReadFileSync;
  }

  assert.equal(streamCalls.length, 2);
  assert.equal(context.automaticStreamContext.activeCandidate.streamId, '556');
});

test('autoStreamMatch prioriza un canal DAZN PPV específico del partido si ya existe en la playlist', async () => {
  const streamCalls = [];

  const context = new BotControl({
    config: {
      broadcasterStreamMapPath: '/project/config/broadcaster-stream-map.json',
      guildId: 'guild-1',
      voiceTemplateChannelId: 'template-1',
      timeZone: 'Europe/Madrid',
      runtimeStatePath: '/tmp/runtime-state.json'
    },
    logger: { warn() {}, error() {}, log() {} },
    streamEngine: {
      async startStreamInChannel(payload) {
        streamCalls.push(payload);
      },
      on() {}
    },
    voiceChannelManager: {
      async createTemporaryVoiceChannel() {
        return { id: 'voice-1' };
      },
      async deleteTemporaryVoiceChannel() {}
    }
  });
  context.persistRuntimeState = () => {};
  context.playlist = [
    {
      name: 'Next | Elche CF - Valencia CF | LALIGA EA SPORTS | 2026-04-11 | 13:45 (GMT) | 8K EXCLUSIVE | ES: DAZN PPV 48',
      url: 'http://iptv.example.com/live/1881088.ts',
      streamId: '1881088',
      categoryId: '547',
      categoryName: 'ES| DAZN PPV'
    }
  ];
  context.resolveRequestedChannelById = (streamId) => {
    if (streamId === '839983') {
      return {
        channel: {
          name: '#### ES| DAZN LALIGA VIP HD ####',
          url: 'http://iptv.example.com/live/839983.ts',
          streamId: '839983'
        },
        reason: null
      };
    }

    return {
      channel: context.playlist[0],
      reason: null
    };
  };
  context.getGuild = async () => ({ id: 'guild-1', channels: { cache: new Map(), fetch: async () => null } });
  context.upsertMatchNotification = async (match) => ({ id: `message-${match.id}` });
  context.updateMatchDayEmbed = async () => {};
  context.sendDedupedOpsAlert = async () => {};

  const fs = require('node:fs');
  const originalReadFileSync = fs.readFileSync;
  fs.readFileSync = () =>
    JSON.stringify({
      broadcasters: [
        {
          name: 'DAZN LaLiga',
          streams: [{ streamId: '839983', quality: 'hd', priority: 1 }],
          aliases: []
        }
      ]
    });

  try {
    await context.autoStreamMatch({
      id: '1',
      homeTeam: 'Elche CF',
      awayTeam: 'Valencia CF',
      competition: 'LaLiga EA Sports',
      utcDate: '2026-04-11T13:45:00.000Z',
      broadcasters: [{ name: 'DAZN LaLiga', countryCode: 'ES' }]
    });
  } finally {
    fs.readFileSync = originalReadFileSync;
  }

  assert.equal(streamCalls.length, 1);
  assert.match(streamCalls[0].iptvUrl, /1881088\.ts$/);
  assert.equal(context.automaticStreamContext.activeCandidate.streamId, '1881088');
});

test('autoStreamMatch avisa si no existe mapeo para el broadcaster', async () => {
  const notifications = [];

  const context = new BotControl({
    config: {
      broadcasterStreamMapPath: '/project/config/broadcaster-stream-map.json',
      runtimeStatePath: '/tmp/runtime-state.json'
    },
    logger: { warn() {}, error() {}, log() {} },
    streamEngine: { on() {} },
    voiceChannelManager: {}
  });
  context.persistRuntimeState = () => {};
  context.sendDedupedNotification = async (key, message) => {
    notifications.push(message);
  };
  context.sendDedupedOpsAlert = async (key, message) => {
    notifications.push(message);
  };
  context.sendNotification = async (message) => {
    notifications.push(message);
  };

  const fs = require('node:fs');
  const originalReadFileSync = fs.readFileSync;
  fs.readFileSync = () => JSON.stringify({ broadcasters: [] });

  try {
    await context.autoStreamMatch({
      homeTeam: 'Girona',
      awayTeam: 'Villarreal',
      broadcasters: [{ name: 'DAZN LaLiga', countryCode: 'ES' }]
    });
  } finally {
    fs.readFileSync = originalReadFileSync;
  }

  assert.equal(notifications.length, 1);
  assert.match(notifications[0], /No hay mapeo Xtream/);
});

test('handleQuickAccessChannelSelection inicia stream directo en el canal de voz actual', async () => {
  const replies = [];
  const calls = [];

  const context = new BotControl({
    config: {
      guildId: 'guild-1',
      runtimeStatePath: '/tmp/runtime-state.json'
    },
    streamEngine: {
      async startStreamInChannel(payload) {
        calls.push(payload);
      },
      on() {}
    },
    voiceChannelManager: {}
  });
  context.resolveRequestedChannelById = (streamId) => {
    assert.equal(streamId, '12345');
    return {
      channel: {
        name: 'DAZN LaLiga',
        url: 'http://iptv.example.com/live/12345.ts',
        streamId: '12345'
      },
      reason: null
    };
  };
  context.replyToInteraction = async (interaction, payload) => {
    replies.push(payload);
  };
  context.logger = { error() {} };

  await context.handleQuickAccessChannelSelection({
    values: ['12345'],
    guildId: 'guild-1',
    member: {
      voice: {
        channelId: 'voice-1'
      }
    }
  });

  assert.equal(calls.length, 1);
  assert.equal(calls[0].channelId, 'voice-1');
  assert.match(replies[0].content, /streaming rápido/i);
});

test('autoStreamMatch no deriva al principal si el secundario está desactivado', async () => {
  const notifications = [];
  const streamCalls = [];

  const context = new BotControl({
    config: {
      broadcasterStreamMapPath: '/project/config/broadcaster-stream-map.json',
      guildId: 'guild-1',
      voiceTemplateChannelId: 'template-1',
      timeZone: 'Europe/Madrid',
      runtimeStatePath: '/tmp/runtime-state.json'
    },
    logger: { warn() {}, error() {}, log() {} },
    streamEngine: {
      async startStreamInChannel(payload) {
        streamCalls.push(payload);
      },
      on() {}
    },
    streamEngine2: null,
    voiceChannelManager: {}
  });

  context.persistRuntimeState = () => {};
  context.secondaryEngineDisabled = true;
  context.sendDedupedNotification = async (key, message) => {
    notifications.push(message);
  };
  context.sendDedupedOpsAlert = async (key, message) => {
    notifications.push(message);
  };

  await context.autoStreamMatch({
    id: '2',
    homeTeam: 'PSG',
    awayTeam: 'Liverpool',
    competition: 'Champions League',
    utcDate: '2026-04-08T19:00:00.000Z',
    broadcasters: [{ name: 'Movistar Liga de Campeones', countryCode: 'ES' }]
  });

  assert.equal(streamCalls.length, 0);
  assert.equal(notifications.length, 1);
  assert.match(notifications[0], /streamer secundario está desactivado/i);
});

test('handleStreamId2Interaction usa el streamer secundario en el canal de voz actual', async () => {
  const replies = [];
  const calls = [];

  const context = new BotControl({
    config: {
      guildId: 'guild-1',
      runtimeStatePath: '/tmp/runtime-state.json'
    },
    streamEngine: { on() {} },
    streamEngine2: {
      async startStreamInChannel(payload) {
        calls.push(payload);
      },
      on() {}
    },
    voiceChannelManager: {}
  });

  context.resolveRequestedChannelById = (streamId) => {
    assert.equal(streamId, '67890');
    return {
      channel: {
        name: 'M+ Liga de Campeones',
        url: 'http://iptv.example.com/live/67890.ts',
        streamId: '67890'
      },
      reason: null
    };
  };
  context.replyToInteraction = async (interaction, payload) => {
    replies.push(payload);
  };
  context.logger = { error() {} };
  context.acknowledgeLongRunningInteraction = async () => {};
  context.cleanupActiveTemporaryChannel2 = async () => {};

  await context.handleStreamId2Interaction({
    guildId: 'guild-1',
    options: {
      getString(name) {
        assert.equal(name, 'stream_id');
        return '67890';
      }
    },
    member: {
      voice: {
        channelId: 'voice-2'
      }
    }
  });

  assert.equal(calls.length, 1);
  assert.equal(calls[0].channelId, 'voice-2');
  assert.match(replies[0].content, /streaming secundario/i);
});

test('autoStreamMatch emite un programa fijo con streamId directo en el slot principal', async () => {
  const notifications = [];
  const streamCalls = [];

  const context = new BotControl({
    config: {
      guildId: 'guild-1',
      voiceTemplateChannelId: 'template-1',
      timeZone: 'Europe/Madrid',
      runtimeStatePath: '/tmp/runtime-state.json'
    },
    logger: { warn() {}, error() {}, log() {} },
    streamEngine: {
      async startStreamInChannel(payload) {
        streamCalls.push(payload);
      },
      on() {}
    },
    voiceChannelManager: {
      async createTemporaryVoiceChannel({ name }) {
        return { id: 'voice-tv', name };
      },
      async deleteTemporaryVoiceChannel() {}
    }
  });

  context.persistRuntimeState = () => {};
  context.resolveRequestedChannelById = (streamId) => {
    assert.equal(streamId, '840232');
    return {
      channel: {
        name: 'Telecinco',
        url: 'http://iptv.example.com/live/840232.ts',
        streamId: '840232'
      },
      reason: null
    };
  };
  context.getGuild = async () => ({ id: 'guild-1', channels: { cache: new Map(), fetch: async () => null } });
  context.upsertMatchNotification = async (match, payload) => {
    notifications.push(payload);
    return { id: `message-${match.id}` };
  };
  context.updateMatchDayEmbed = async () => {};
  context.sendDedupedOpsAlert = async (key, message) => {
    notifications.push(message);
  };

  await context.autoStreamMatch({
    id: 'la-isla:2026-04-13',
    kind: 'fixed_program',
    title: 'La Isla de las Tentaciones',
    competition: 'Programas',
    utcDate: '2026-04-13T19:45:00.000Z',
    status: 'SCHEDULED',
    preferredSlot: 'primary',
    channelName: 'La Isla de las Tentaciones',
    broadcasters: [{ name: 'Telecinco', countryCode: 'ES' }],
    streamCandidates: [{ streamId: '840232', label: 'Telecinco', quality: 'main', priority: 1 }]
  });

  assert.equal(streamCalls.length, 1);
  assert.equal(streamCalls[0].channelId, 'voice-tv');
  assert.equal(context.automaticStreamContext.match.kind, 'fixed_program');
  assert.match(notifications[0].embeds[0].data.title, /La Isla de las Tentaciones/);
});

test('handleAgendaInteraction muestra slot y candidato planificado', async () => {
  const replies = [];
  const context = new BotControl({
    config: {
      timeZone: 'Europe/Madrid',
      runtimeStatePath: '/tmp/runtime-state.json'
    },
    streamEngine: { on() {} },
    voiceChannelManager: {}
  });

  context.scheduler = {
    getStatus() {
      return {
        scheduledEvents: [
          {
            match: {
              id: 'la-isla:2026-04-13',
              kind: 'fixed_program',
              title: 'La Isla de las Tentaciones',
              competition: 'Programas',
              utcDate: '2026-04-13T19:45:00.000Z',
              preferredSlot: 'primary',
              streamCandidates: [{ streamId: '840232', label: 'Telecinco', quality: 'main', priority: 1 }],
              broadcasters: [{ name: 'Telecinco', countryCode: 'ES' }]
            },
            dueAt: '2026-04-13T19:40:00.000Z'
          }
        ]
      };
    },
    getSlotAssignment() {
      return { promotedStreamId: '840232' };
    }
  };
  context.resolveRequestedChannelById = () => ({
    channel: {
      name: 'Telecinco',
      url: 'http://iptv.example.com/live/840232.ts',
      streamId: '840232'
    },
    reason: null
  });
  context.replyToInteraction = async (interaction, payload) => {
    replies.push(payload);
  };

  await context.handleAgendaInteraction({});

  assert.match(replies[0].content, /La Isla de las Tentaciones/);
  assert.match(replies[0].content, /slot=principal/);
  assert.match(replies[0].content, /840232/);
});

test('handleReconcileInteraction ejecuta la reconciliación manual del scheduler', async () => {
  const replies = [];
  const context = new BotControl({
    config: {
      runtimeStatePath: '/tmp/runtime-state.json'
    },
    streamEngine: { on() {} },
    voiceChannelManager: {}
  });

  context.scheduler = {
    async reconcileSchedules() {
      return {
        trackedCount: 3,
        rearmedCount: 1,
        lateRecoveries: 1
      };
    }
  };
  context.acknowledgeLongRunningInteraction = async () => {};
  context.replyToInteraction = async (interaction, payload) => {
    replies.push(payload);
  };

  await context.handleReconcileInteraction({});

  assert.match(replies[0].content, /Reconciliación completada/);
  assert.match(replies[0].content, /Rearmados: \*\*1\*\*/);
});

// Cleanup global mock at the end
test.after(() => {
  globalTeardown();
});
