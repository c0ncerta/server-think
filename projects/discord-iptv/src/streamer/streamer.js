const { EventEmitter } = require('node:events');

const DEFAULT_STREAM_STARTUP_GRACE_MS = 1500;
const DEFAULT_VOICE_CONNECTION_TIMEOUT_MS = 30000;
const DEFAULT_LOGIN_TIMEOUT_MS = 30000;
const STREAMER_STATES = Object.freeze({
  IDLE: 'idle',
  CONNECTING: 'connecting',
  STARTING: 'starting',
  STREAMING: 'streaming',
  ERROR: 'error'
});

function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function normalizeError(error, fallbackMessage = 'Se produjo un error inesperado al preparar el stream.') {
  if (error instanceof Error) {
    return error;
  }

  if (typeof error === 'string' && error.trim()) {
    return new Error(error);
  }

  return new Error(fallbackMessage);
}

async function withTimeout(promise, ms, timeoutMessage) {
  let timeoutId;

  try {
    return await Promise.race([
      promise,
      new Promise((_, reject) => {
        timeoutId = setTimeout(() => {
          reject(new Error(timeoutMessage));
        }, ms);
      })
    ]);
  } finally {
    clearTimeout(timeoutId);
  }
}

async function waitForClientReady({ client, loginPromise, timeoutMs, logger, label }) {
  return withTimeout(
    new Promise((resolve, reject) => {
      let settled = false;

      const cleanup = () => {
        client.off('ready', handleReady);
        client.off('clientReady', handleReady);
        client.off('error', handleError);
      };

      const settle = (handler) => (value) => {
        if (settled) {
          return;
        }

        settled = true;
        cleanup();
        handler(value);
      };

      const handleReady = settle(resolve);
      const handleError = settle(reject);

      client.once('ready', handleReady);
      client.once('clientReady', handleReady);
      client.once('error', handleError);

      Promise.resolve(loginPromise).catch(settle(reject));
    }),
    timeoutMs,
    `${label} no terminó de iniciar sesión a tiempo. Revisa el token, la conexión y si Discord ha bloqueado el acceso temporalmente.`
  ).catch((error) => {
    logger?.error?.(`Timeout o error al esperar el evento ready de ${label}:`, error);
    throw error;
  });
}

class DiscordStreamer extends EventEmitter {
  constructor(config, deps = {}) {
    super();

    const { Client } = deps.SelfbotClientModule || require('discord.js-selfbot-v13');

    this.client = new Client();
    this.streamerModulePromise = deps.StreamerModule
      ? Promise.resolve(deps.StreamerModule)
      : import('@dank074/discord-video-stream');
    this.streamerInitPromise = null;
    this.streamer = null;
    this.prepareStream = deps.prepareStream || null;
    this.playPreparedStream = deps.playStream || null;
    this.encoderFactory = deps.encoderFactory || null;
    this.normalizeVideoCodec = deps.normalizeVideoCodec || null;

    this.ffmpeg = deps.ffmpeg || require('fluent-ffmpeg');
    this.spawnSync = deps.spawnSync || require('node:child_process').spawnSync;
    this.logger = deps.logger || console;
    this.streamStartupGraceMs = deps.streamStartupGraceMs || DEFAULT_STREAM_STARTUP_GRACE_MS;
    this.voiceConnectionTimeoutMs =
      deps.voiceConnectionTimeoutMs || DEFAULT_VOICE_CONNECTION_TIMEOUT_MS;
    this.loginTimeoutMs = deps.loginTimeoutMs || DEFAULT_LOGIN_TIMEOUT_MS;

    this.token = config.discordUserToken;
    this.ffmpegPath = config.ffmpegPath;
    this.streamConfig = {
      width: config.streamWidth,
      height: config.streamHeight,
      fps: config.streamFps,
      fallbackFps: config.streamFallbackFps,
      bitrateKbps: config.streamBitrateKbps,
      maxBitrateKbps: config.streamMaxBitrateKbps,
      readrateInitialBurst: config.streamReadrateInitialBurst
    };

    this.currentCommand = null;
    this.currentOutputStream = null;
    this.currentPlaybackPromise = null;
    this.currentAbortController = null;
    this.currentStreamUrl = null;
    this.currentVoiceTarget = null;
    this.currentProfile = null;
    this.lastProfile = null;
    this.usedFallback = false;
    this.lastFailureAt = null;
    this.signalingState = { speaking: false, video: false };
    this.state = STREAMER_STATES.IDLE;
    this.lastError = null;
    this.isStopping = false;
    this.currentAttemptId = 0;
    this.pendingVoiceTarget = null;
  }

  async ensureStreamerReady() {
    if (this.streamer) {
      return this.streamer;
    }

    if (!this.streamerInitPromise) {
      this.streamerInitPromise = (async () => {
        const streamerModule = await this.streamerModulePromise;
        const Streamer = streamerModule.Streamer;
        const prepareStream =
          this.prepareStream || streamerModule.prepareStream || streamerModule.NewApi?.prepareStream;
        const playPreparedStream =
          this.playPreparedStream || streamerModule.playStream || streamerModule.NewApi?.playStream;
        const encoderFactory =
          this.encoderFactory ||
          streamerModule.Encoders?.software?.({
            x264: { preset: 'superfast', tune: 'zerolatency' },
            x265: { preset: 'superfast', tune: 'zerolatency' }
          }) ||
          (() => ({}));
        const normalizeVideoCodec =
          this.normalizeVideoCodec || streamerModule.Utils?.normalizeVideoCodec || ((codec) => codec);

        if (typeof Streamer !== 'function') {
          throw new Error(
            'La versión instalada de @dank074/discord-video-stream no expone Streamer.'
          );
        }

        if (typeof prepareStream !== 'function' || typeof playPreparedStream !== 'function') {
          throw new Error(
            'La versión instalada de @dank074/discord-video-stream no expone prepareStream/playStream.'
          );
        }

        if (typeof encoderFactory !== 'function') {
          throw new Error(
            'La versión instalada de @dank074/discord-video-stream no expone Encoders.software().'
          );
        }

        this.prepareStream = prepareStream;
        this.playPreparedStream = playPreparedStream;
        this.encoderFactory = encoderFactory;
        this.normalizeVideoCodec = normalizeVideoCodec;
        this.streamer = new Streamer(this.client);

        return this.streamer;
      })();
    }

    try {
      return await this.streamerInitPromise;
    } finally {
      this.streamerInitPromise = null;
    }
  }

  checkFfmpeg() {
    this.ffmpeg.setFfmpegPath(this.ffmpegPath);

    const versionResult = this.spawnSync(this.ffmpegPath, ['-version'], {
      stdio: 'ignore',
      encoding: 'utf8'
    });

    if (versionResult.error || versionResult.status !== 0) {
      throw new Error(
        `No se pudo ejecutar FFmpeg en "${this.ffmpegPath}". Configura FFMPEG_PATH o añade ffmpeg al PATH.`
      );
    }
  }

  async login() {
    await this.ensureStreamerReady();

    this.state = STREAMER_STATES.CONNECTING;
    this.logger.log('Iniciando sesión del self-bot de streaming...');

    await waitForClientReady({
      client: this.client,
      loginPromise: this.client.login(this.token),
      timeoutMs: this.loginTimeoutMs,
      logger: this.logger,
      label: 'el self-bot de streaming'
    });

    this.logger.log(`Self-bot listo como ${this.client.user.tag}`);
    this.state = STREAMER_STATES.IDLE;
  }

  getStatus() {
    return {
      state: this.state,
      lastError: this.lastError,
      currentStreamUrl: this.currentStreamUrl,
      voiceTarget: this.currentVoiceTarget,
      currentProfile: this.currentProfile,
      lastProfile: this.lastProfile,
      usedFallback: this.usedFallback,
      lastFailureAt: this.lastFailureAt,
      signalingState: { ...this.signalingState }
    };
  }

  async startStreamInChannel({ guildId, channelId, iptvUrl }) {
    await this.ensureStreamerReady();

    const isSameTarget =
      this.currentVoiceTarget &&
      this.currentVoiceTarget.guildId === guildId &&
      this.currentVoiceTarget.channelId === channelId;
    const hasActiveStream =
      Boolean(this.currentCommand) || Boolean(this.currentPlaybackPromise) || Boolean(this.currentStreamUrl);

    if (hasActiveStream) {
      if (isSameTarget && this.currentStreamUrl === iptvUrl) {
        throw new Error('Ese canal ya se está transmitiendo.');
      }

      await this.stopStreaming();
    }

    await this.joinVoiceChannel(guildId, channelId);
    await this.startStreaming(iptvUrl);
  }

  async joinVoiceChannel(guildId, channelId) {
    await this.ensureStreamerReady();

    if (
      this.currentVoiceTarget &&
      this.currentVoiceTarget.guildId === guildId &&
      this.currentVoiceTarget.channelId === channelId &&
      this.streamer.voiceConnection
    ) {
      return;
    }

    try {
      this.state = STREAMER_STATES.CONNECTING;

      if (this.streamer.voiceConnection) {
        await this.cleanupSession({
          leaveVoice: true,
          emitEnded: false,
          clearLastError: false,
          nextState: STREAMER_STATES.CONNECTING
        });
      }

      this.pendingVoiceTarget = { guildId, channelId };
      this.currentVoiceTarget = { guildId, channelId };
      this.logger.log(`Solicitando unión al canal de voz guild=${guildId} channel=${channelId}.`);

      await withTimeout(
        this.streamer.joinVoice(guildId, channelId),
        this.voiceConnectionTimeoutMs,
        'Discord no respondió al unirse al canal de voz a tiempo.'
      );

      this.pendingVoiceTarget = null;
      this.setSignalingState({ speaking: false, video: false });
      this.state = STREAMER_STATES.IDLE;
      this.lastError = null;
      this.logger.log('Unido al canal de voz. Esperando inicio del streaming.');
    } catch (error) {
      const normalizedError = normalizeError(error, 'No se pudo unir al canal de voz.');
      await this.cleanupSession({
        leaveVoice: true,
        emitEnded: false,
        clearLastError: false,
        nextState: STREAMER_STATES.ERROR
      });
      this.state = STREAMER_STATES.ERROR;
      this.lastError = normalizedError.message;
      this.lastFailureAt = new Date().toISOString();
      this.logger.error('Error al unirse al canal de voz:', normalizedError);
      throw normalizedError;
    }
  }

  async startStreaming(iptvUrl) {
    if (!this.streamer?.voiceConnection) {
      throw new Error('No hay una conexión de voz activa para iniciar el streaming.');
    }

    this.state = STREAMER_STATES.STARTING;
    this.lastError = null;
    this.currentStreamUrl = iptvUrl;
    this.usedFallback = false;

    const profiles = this.buildStreamProfiles();
    let lastFailure = null;

    for (let index = 0; index < profiles.length; index += 1) {
      const profile = profiles[index];

      try {
        await this.startProfileAttempt(profile, iptvUrl);
        this.usedFallback = index > 0;
        return;
      } catch (error) {
        lastFailure = normalizeError(
          error,
          `No se pudo iniciar el streaming con el perfil ${profile.label}.`
        );

        await this.cleanupSession({
          leaveVoice: false,
          emitEnded: false,
          clearLastError: false,
          nextState: STREAMER_STATES.CONNECTING
        });

        if (index < profiles.length - 1) {
          this.logger.warn(
            `Fallo al iniciar con ${profile.label}. Probando fallback: ${lastFailure.message}`
          );
        }
      }
    }

    const normalizedError =
      lastFailure || new Error('No se pudo iniciar el streaming con ningún perfil disponible.');

    this.lastError = normalizedError.message;
    this.lastFailureAt = new Date().toISOString();

    await this.cleanupSession({
      leaveVoice: true,
      emitEnded: false,
      clearLastError: false,
      nextState: STREAMER_STATES.ERROR
    });

    this.state = STREAMER_STATES.ERROR;
    this.lastError = normalizedError.message;
    this.logger.error('Error al iniciar el streaming:', normalizedError);
    throw normalizedError;
  }

  async startProfileAttempt(profile, iptvUrl) {
    const attemptId = ++this.currentAttemptId;
    const abortController = new AbortController();
    const encoderOptions = this.buildEncoderOptions(profile);
    const playbackOptions = this.buildPlaybackOptions(profile);
    const prepared = this.prepareStream(iptvUrl, encoderOptions, abortController.signal);
    const transcoderPromise =
      prepared.promise && typeof prepared.promise.then === 'function'
        ? prepared.promise
        : new Promise(() => {});
    const playbackPromise = Promise.resolve(
      this.playPreparedStream(prepared.output, this.streamer, playbackOptions, abortController.signal)
    );

    this.currentAbortController = abortController;
    this.currentCommand = prepared.command;
    this.currentOutputStream = prepared.output;
    this.currentPlaybackPromise = playbackPromise;
    this.currentStreamUrl = iptvUrl;
    this.currentProfile = profile.label;
    this.lastProfile = profile.label;

    if (typeof prepared.command?.once === 'function') {
      prepared.command.once('start', () => {
        this.logger.log(`FFmpeg iniciado para el perfil ${profile.label}.`);
      });
    }

    const earlyFailure = Promise.race([
      transcoderPromise.then(() => {
        throw new Error(`FFmpeg terminó antes de estabilizarse con ${profile.label}.`);
      }),
      playbackPromise.then(() => {
        throw new Error(`El stream terminó antes de estabilizarse con ${profile.label}.`);
      })
    ]);

    await Promise.race([delay(this.streamStartupGraceMs), earlyFailure]);

    if (!this.isAttemptActive(attemptId) || this.isStopping || abortController.signal.aborted) {
      throw new Error('El intento de streaming fue cancelado antes de estabilizarse.');
    }

    this.setSignalingState({ speaking: true, video: true });
    this.state = STREAMER_STATES.STREAMING;
    this.lastError = null;
    this.logger.log(`Streaming activo con perfil ${profile.label}.`);

    this.monitorPlayback(attemptId, abortController, transcoderPromise, playbackPromise, profile);
  }

  monitorPlayback(attemptId, abortController, transcoderPromise, playbackPromise, profile) {
    Promise.race([
      transcoderPromise.then(() => ({
        source: 'ffmpeg',
        message: `FFmpeg finalizó inesperadamente con ${profile.label}.`
      })),
      playbackPromise.then(() => ({
        source: 'playback',
        message: `La reproducción finalizó inesperadamente con ${profile.label}.`
      }))
    ])
      .then(async (result) => {
        if (!this.isAttemptActive(attemptId) || this.isStopping || abortController.signal.aborted) {
          return;
        }

        await this.handlePlaybackFailure(new Error(result.message));
      })
      .catch(async (error) => {
        if (!this.isAttemptActive(attemptId) || this.isStopping || abortController.signal.aborted) {
          return;
        }

        await this.handlePlaybackFailure(
          normalizeError(error, `Error en la reproducción RTP/UDP con ${profile.label}.`)
        );
      });
  }

  async handlePlaybackFailure(error) {
    const normalizedError = normalizeError(
      error,
      `Error en el envío RTP/UDP (${this.currentProfile || this.lastProfile || 'sin perfil'}).`
    );

    this.lastError = normalizedError.message;
    this.lastFailureAt = new Date().toISOString();
    this.state = STREAMER_STATES.ERROR;
    this.logger.error(
      `Error en el envío RTP/UDP (${this.currentProfile || this.lastProfile || 'sin perfil'}):`,
      normalizedError
    );

    await this.cleanupSession({
      leaveVoice: true,
      emitEnded: true,
      clearLastError: false,
      nextState: STREAMER_STATES.ERROR,
      reason: 'error'
    });

    this.state = STREAMER_STATES.ERROR;
    this.lastError = normalizedError.message;
  }

  buildStreamProfiles() {
    const primaryProfile = {
      width: this.streamConfig.width,
      height: this.streamConfig.height,
      fps: this.streamConfig.fps,
      label: `${this.streamConfig.width}x${this.streamConfig.height}@${this.streamConfig.fps}fps`
    };

    if (this.streamConfig.fallbackFps === this.streamConfig.fps) {
      return [primaryProfile];
    }

    return [
      primaryProfile,
      {
        width: this.streamConfig.width,
        height: this.streamConfig.height,
        fps: this.streamConfig.fallbackFps,
        label: `${this.streamConfig.width}x${this.streamConfig.height}@${this.streamConfig.fallbackFps}fps`
      }
    ];
  }

  buildEncoderOptions(profile) {
    return {
      width: profile.width,
      height: profile.height,
      frameRate: profile.fps,
      videoCodec: this.normalizeVideoCodec('H264'),
      bitrateVideo: this.streamConfig.bitrateKbps,
      bitrateVideoMax: this.streamConfig.maxBitrateKbps,
      bitrateAudio: 128,
      includeAudio: true,
      encoder: this.encoderFactory,
      hardwareAcceleratedDecoding: false,
      minimizeLatency: true
    };
  }

  buildPlaybackOptions(profile) {
    return {
      type: 'go-live',
      width: profile.width,
      height: profile.height,
      frameRate: profile.fps,
      readrateInitialBurst: this.streamConfig.readrateInitialBurst
    };
  }

  getActiveMediaConnection() {
    const streamConnection = this.streamer?.voiceConnection?.streamConnection;

    if (streamConnection?.webRtcConn?.mediaConnection) {
      return streamConnection.webRtcConn.mediaConnection;
    }

    if (streamConnection?.udp?.mediaConnection) {
      return streamConnection.udp.mediaConnection;
    }

    const voiceConnection = this.streamer?.voiceConnection;

    if (voiceConnection?.webRtcConn?.mediaConnection) {
      return voiceConnection.webRtcConn.mediaConnection;
    }

    if (voiceConnection?.udp?.mediaConnection) {
      return voiceConnection.udp.mediaConnection;
    }

    return null;
  }

  async disableDiscordIndicators() {
    const mediaConnection = this.getActiveMediaConnection();

    try {
      if (mediaConnection && typeof mediaConnection.setSpeaking === 'function') {
        mediaConnection.setSpeaking(false);
      }
    } catch (error) {
      this.logger.warn('No se pudo desactivar el speaking state de Discord.', error);
    }

    try {
      if (mediaConnection && typeof mediaConnection.setVideoAttributes === 'function') {
        mediaConnection.setVideoAttributes(false);
      } else if (mediaConnection && typeof mediaConnection.setVideoStatus === 'function') {
        mediaConnection.setVideoStatus(false);
      } else if (typeof this.streamer?.signalVideo === 'function') {
        this.streamer.signalVideo(false);
      }
    } catch (error) {
      this.logger.warn('No se pudo desactivar el estado de vídeo en Discord.', error);
    }

    this.setSignalingState({ speaking: false, video: false });
  }

  setSignalingState(nextState) {
    this.signalingState = {
      speaking: Boolean(nextState.speaking),
      video: Boolean(nextState.video)
    };
  }

  isAttemptActive(attemptId) {
    return attemptId === this.currentAttemptId;
  }

  // This cleanup path is intentionally idempotent so stop/error/retry flows can
  // converge on the same shutdown logic without leaving Discord state behind.
  async cleanupSession({
    leaveVoice = true,
    emitEnded = false,
    clearLastError = true,
    nextState = STREAMER_STATES.IDLE,
    reason = 'stopped'
  } = {}) {
    const hadActiveStream =
      Boolean(this.currentCommand) ||
      Boolean(this.currentPlaybackPromise) ||
      Boolean(this.currentStreamUrl) ||
      Boolean(this.currentVoiceTarget) ||
      Boolean(this.streamer?.voiceConnection);

    this.currentAttemptId += 1;
    this.isStopping = true;

    try {
      await this.disableDiscordIndicators();

      if (this.currentAbortController && !this.currentAbortController.signal.aborted) {
        this.currentAbortController.abort(new Error('Streaming detenido.'));
      }

      if (this.currentCommand && typeof this.currentCommand.kill === 'function') {
        this.currentCommand.kill('SIGTERM');
      }

      if (this.currentOutputStream && typeof this.currentOutputStream.destroy === 'function') {
        this.currentOutputStream.destroy();
      }

      if (this.streamer && typeof this.streamer.stopStream === 'function') {
        this.streamer.stopStream();
      }

      if (leaveVoice && this.streamer && typeof this.streamer.leaveVoice === 'function') {
        this.streamer.leaveVoice();
      }

      this.currentCommand = null;
      this.currentOutputStream = null;
      this.currentPlaybackPromise = null;
      this.currentAbortController = null;
      this.currentStreamUrl = null;
      this.currentProfile = null;
      this.setSignalingState({ speaking: false, video: false });
      this.state = nextState;

      if (clearLastError) {
        this.lastError = null;
      }

      if (leaveVoice) {
        this.currentVoiceTarget = null;
        this.pendingVoiceTarget = null;
      }
    } finally {
      this.isStopping = false;

      if (hadActiveStream && emitEnded) {
        this.emit('stream-ended', { reason });
      }
    }
  }

  async stopStreaming() {
    await this.cleanupSession({
      leaveVoice: true,
      emitEnded: true,
      clearLastError: true,
      nextState: STREAMER_STATES.IDLE,
      reason: 'stopped'
    });
  }
}

module.exports = DiscordStreamer;
