const test = require('node:test');
const assert = require('node:assert/strict');
const { EventEmitter } = require('node:events');

const DiscordStreamer = require('../src/streamer/streamer');

function createDeferred() {
  let resolve;
  let reject;
  const promise = new Promise((res, rej) => {
    resolve = res;
    reject = rej;
  });

  return { promise, resolve, reject };
}

function createStreamerHarness({ playBehaviors = [] } = {}) {
  const state = {
    joinVoiceCalls: [],
    stopStreamCalls: 0,
    leaveVoiceCalls: 0,
    signalVideoCalls: [],
    prepareCalls: [],
    playCalls: [],
    mediaConnectionCalls: [],
    logger: {
      log() {},
      warn() {},
      error() {}
    }
  };

  class FakeClient extends EventEmitter {
    login() {
      return Promise.resolve();
    }
  }

  function createMediaConnection() {
    return {
      setSpeaking(value) {
        state.mediaConnectionCalls.push({ method: 'setSpeaking', value });
      },
      setVideoStatus(value) {
        state.mediaConnectionCalls.push({ method: 'setVideoStatus', value });
      }
    };
  }

  class FakeStreamer {
    constructor(client) {
      this.client = client;
      this.voiceConnection = null;
      state.streamer = this;
    }

    async joinVoice(guildId, channelId) {
      state.joinVoiceCalls.push({ guildId, channelId });
      this.voiceConnection = {
        guildId,
        channelId,
        udp: { mediaConnection: createMediaConnection() },
        streamConnection: null
      };
      return this.voiceConnection.udp;
    }

    stopStream() {
      state.stopStreamCalls += 1;
      if (this.voiceConnection) {
        this.voiceConnection.streamConnection = undefined;
      }
    }

    leaveVoice() {
      state.leaveVoiceCalls += 1;
      this.voiceConnection = undefined;
    }

    signalVideo(enabled) {
      state.signalVideoCalls.push(enabled);
    }
  }

  const prepareStream = (input, options) => {
    state.prepareCalls.push({ input, options });

    const command = new EventEmitter();
    command.killCalls = [];
    command.kill = (signal) => {
      command.killCalls.push(signal);
    };

    const output = {
      destroyed: false,
      destroy() {
        this.destroyed = true;
      }
    };

    process.nextTick(() => {
      command.emit('start', `ffmpeg ${options.frameRate}`);
    });

    return { command, output };
  };

  const playStream = (output, streamer, options) => {
    state.playCalls.push({ output, options });
    if (streamer.voiceConnection) {
      streamer.voiceConnection.streamConnection = {
        udp: { mediaConnection: createMediaConnection() }
      };
    }

    const behavior = playBehaviors.shift();
    if (behavior) {
      return behavior({ output, streamer, options, state });
    }

    return new Promise(() => {});
  };

  const streamEngine = new DiscordStreamer(
    {
      discordUserToken: 'user-token',
      ffmpegPath: 'ffmpeg',
      streamWidth: 1920,
      streamHeight: 1080,
      streamFps: 50,
      streamFallbackFps: 30,
      streamBitrateKbps: 6000,
      streamMaxBitrateKbps: 9000,
      streamReadrateInitialBurst: 3
    },
    {
      SelfbotClientModule: { Client: FakeClient },
      StreamerModule: { Streamer: FakeStreamer, NewApi: {} },
      prepareStream,
      playStream,
      ffmpeg: { setFfmpegPath() {} },
      spawnSync: () => ({ status: 0 }),
      logger: state.logger,
      streamStartupGraceMs: 5
    }
  );

  return { state, streamEngine };
}

test('DiscordStreamer usa la NewApi y hace fallback a 1080p30 si 1080p50 falla al arrancar', async () => {
  const { streamEngine, state } = createStreamerHarness({
    playBehaviors: [
      () => Promise.reject(new Error('fallo en 50fps')),
      () => new Promise(() => {})
    ]
  });

  await streamEngine.startStreamInChannel({
    guildId: 'guild-1',
    channelId: 'voice-1',
    iptvUrl: 'http://iptv.example.com/live/123.ts'
  });

  assert.equal(state.joinVoiceCalls.length, 1);
  assert.equal(state.prepareCalls.length, 2);
  assert.equal(state.prepareCalls[0].options.frameRate, 50);
  assert.equal(state.prepareCalls[1].options.frameRate, 30);
  assert.equal(state.playCalls.length, 2);
  assert.equal(streamEngine.getStatus().state, 'streaming');
  assert.equal(streamEngine.getStatus().currentProfile, '1920x1080@30fps');
  assert.equal(streamEngine.getStatus().usedFallback, true);
  assert.equal(state.stopStreamCalls, 1);

  await streamEngine.stopStreaming();
});

test('DiscordStreamer no llama a createStream manualmente y limpia speaking/video al detener', async () => {
  const { streamEngine, state } = createStreamerHarness({
    playBehaviors: [() => new Promise(() => {})]
  });

  await streamEngine.startStreamInChannel({
    guildId: 'guild-1',
    channelId: 'voice-1',
    iptvUrl: 'http://iptv.example.com/live/456.ts'
  });

  assert.equal(streamEngine.getStatus().signalingState.speaking, true);
  assert.equal(streamEngine.getStatus().signalingState.video, true);

  await streamEngine.stopStreaming();

  assert.equal(streamEngine.getStatus().state, 'idle');
  assert.equal(streamEngine.getStatus().currentStreamUrl, null);
  assert.equal(streamEngine.getStatus().voiceTarget, null);
  assert.equal(streamEngine.getStatus().signalingState.speaking, false);
  assert.equal(streamEngine.getStatus().signalingState.video, false);
  assert.equal(state.stopStreamCalls, 1);
  assert.equal(state.leaveVoiceCalls, 1);
  assert.deepEqual(
    state.mediaConnectionCalls.slice(-2),
    [
      { method: 'setSpeaking', value: false },
      { method: 'setVideoStatus', value: false }
    ]
  );
});

test('DiscordStreamer expone el último error y emite stream-ended cuando la reproducción falla tras arrancar', async () => {
  const deferred = createDeferred();
  const { streamEngine } = createStreamerHarness({
    playBehaviors: [() => deferred.promise]
  });

  await streamEngine.startStreamInChannel({
    guildId: 'guild-1',
    channelId: 'voice-1',
    iptvUrl: 'http://iptv.example.com/live/789.ts'
  });

  const streamEnded = new Promise((resolve) => {
    streamEngine.once('stream-ended', resolve);
  });

  deferred.reject(new Error('rtp down'));
  const event = await streamEnded;

  assert.equal(event.reason, 'error');
  assert.equal(streamEngine.getStatus().state, 'error');
  assert.equal(streamEngine.getStatus().lastError, 'rtp down');
  assert.ok(streamEngine.getStatus().lastFailureAt);
});
