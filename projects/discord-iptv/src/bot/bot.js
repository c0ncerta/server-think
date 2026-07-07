const {
  ChannelType,
  Client,
  GatewayIntentBits,
  MessageFlags,
  PermissionFlagsBits
} = require('discord.js');

const { selectNotificationChannel } = require('./channel-utils');
const {
  buildSlashCommands,
  getChannelAutocompleteChoices,
  memberHasRole
} = require('./slash-commands');
const VoiceChannelManager = require('./voice-channel-manager');
const {
  loadPlaylistDetailed,
  resolveChannel,
  resolveChannelByStreamId,
  normalizeChannelName
} = require('../utils/iptv');
const { formatDateTime } = require('../utils/time');
const {
  updateMatchDayMessage,
  buildManagedMatchNotificationPayload
} = require('./match-embed');
const {
  QUICK_ACCESS_MESSAGE_MARKER,
  QUICK_ACCESS_GROUP_BUTTON_PREFIX,
  QUICK_ACCESS_CHANNEL_PAGE_BUTTON_PREFIX,
  QUICK_ACCESS_CATEGORY_SELECT_ID,
  QUICK_ACCESS_CHANNEL_SELECT_ID,
  buildQuickAccessMessagePayload
} = require('./category-menu');
const {
  loadBroadcasterStreamMap,
  selectMappedBroadcaster
} = require('../utils/broadcaster-map');
const { loadCategoryMenuConfig } = require('../utils/category-menu-config');
const { loadFixedSchedules } = require('../utils/fixed-schedules');
const {
  loadRuntimeState,
  saveRuntimeState,
  pruneRuntimeState
} = require('../utils/runtime-state');
const {
  isFixedProgramEvent,
  getEventTitle,
  getEventChannelName,
  getEventCompetitionLabel
} = require('../utils/scheduled-events');

const DEFAULT_LOGIN_TIMEOUT_MS = 30000;
const DEFAULT_STREAM_BLACKLIST_TTL_MS = 15 * 60 * 1000;
const DEFAULT_NOTIFICATION_TTL_MS = 6 * 60 * 60 * 1000;

async function waitForClientReady({
  client,
  loginPromise,
  timeoutMs,
  logger,
  label
}) {
  let timeoutId;

  try {
    await Promise.race([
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
      new Promise((_, reject) => {
        timeoutId = setTimeout(() => {
          reject(
            new Error(
              `${label} no terminó de iniciar sesión a tiempo. Revisa el token, permisos y conexión a Discord.`
            )
          );
        }, timeoutMs);
      })
    ]);
  } catch (error) {
    logger?.error?.(`Timeout o error al esperar el evento ready de ${label}:`, error);
    throw error;
  } finally {
    clearTimeout(timeoutId);
  }
}

function cloneValue(value) {
  return JSON.parse(JSON.stringify(value));
}

class BotControl {
  constructor({ config, streamEngine, streamEngine2, logger = console, voiceChannelManager } = {}) {
    this.config = config;
    this.streamEngine = streamEngine;
    this.streamEngine2 = streamEngine2 || null;
    this.secondaryEngineDisabled = false;
    this.secondaryEngineBackup = null;
    this.logger = logger;
    this.scheduler = null;
    this.playlist = [];
    this.playlistStatus = {
      source: 'boot',
      usingCache: false,
      error: null,
      fetchedAt: null,
      cacheFetchedAt: null,
      healthy: false
    };
    this.configuredStreamCount = 0;
    this.latestMatches = [];
    this.loginTimeoutMs = DEFAULT_LOGIN_TIMEOUT_MS;
    this.voiceChannelManager = voiceChannelManager || new VoiceChannelManager({ logger });
    this.cleanupPromise = null;
    this.cleanupPromise2 = null;
    this.retryingAutomaticStream = false;
    this.retryingAutomaticStream2 = false;
    this.client = new Client({
      intents: [GatewayIntentBits.Guilds, GatewayIntentBits.GuildVoiceStates]
    });

    this.runtimeState = pruneRuntimeState(loadRuntimeState(config, undefined, logger));
    this.activeTemporaryChannel = this.runtimeState.activeTemporaryChannel || null;
    this.activeTemporaryChannel2 = this.runtimeState.activeTemporaryChannel2 || null;
    this.automaticStreamContext = this.runtimeState.automaticStream || null;
    this.automaticStreamContext2 = this.runtimeState.automaticStream2 || null;
    this.categoryMenuSelectedGroupId = this.runtimeState.quickAccessSelection?.groupId || null;
    this.categoryMenuSelectedCategoryId = this.runtimeState.quickAccessSelection?.categoryId || null;
    this.categoryMenuPage = this.runtimeState.quickAccessSelection?.page || 0;
    this.schedulerState = this.runtimeState.scheduler || null;
  }

  attachScheduler(scheduler) {
    this.scheduler = scheduler;
    this.scheduler?.setConfiguredStreamsHealthy?.(this.runtimeState.missingConfiguredStreamIds.length === 0);
  }

  async start() {
    this.registerEventHandlers();
    this.logger.log('Iniciando sesión del bot de control...');
    await waitForClientReady({
      client: this.client,
      loginPromise: this.client.login(this.config.discordBotToken),
      timeoutMs: this.loginTimeoutMs,
      logger: this.logger,
      label: 'el bot de control'
    });

    this.logger.log('Sesión del bot de control iniciada. Cargando playlist...');
    await this.refreshPlaylist();
    await this.recoverPersistentResources();
    this.logger.log('Playlist cargada. Registrando slash commands...');
    await this.registerSlashCommands();
    this.persistRuntimeState();
    this.logger.log(`Bot de control listo como ${this.client.user.tag}`);
  }

  persistRuntimeState() {
    this.runtimeState.activeTemporaryChannel = this.activeTemporaryChannel || null;
    this.runtimeState.activeTemporaryChannel2 = this.activeTemporaryChannel2 || null;
    this.runtimeState.automaticStream = this.automaticStreamContext || null;
    this.runtimeState.automaticStream2 = this.automaticStreamContext2 || null;
    this.runtimeState.quickAccessSelection = {
      groupId: this.categoryMenuSelectedGroupId || null,
      categoryId: this.categoryMenuSelectedCategoryId || null,
      page: this.categoryMenuPage || 0
    };
    this.runtimeState.scheduler = this.schedulerState || this.runtimeState.scheduler || null;
    this.runtimeState = pruneRuntimeState(this.runtimeState);
    saveRuntimeState(this.config, this.runtimeState);
  }

  getPersistedSchedulerState() {
    return this.runtimeState.scheduler || null;
  }

  updateSchedulerState(state) {
    this.schedulerState = state || null;
    this.runtimeState.scheduler = state || null;
    this.persistRuntimeState();
  }

  markNotificationSent(key, ttlMs = DEFAULT_NOTIFICATION_TTL_MS) {
    if (!key) {
      return;
    }

    this.runtimeState.sentNotificationKeys[key] = {
      expiresAt: new Date(Date.now() + ttlMs).toISOString()
    };
    this.persistRuntimeState();
  }

  hasSentNotification(key) {
    const entry = this.runtimeState.sentNotificationKeys?.[key];
    if (!entry?.expiresAt) {
      return false;
    }

    return new Date(entry.expiresAt).getTime() > Date.now();
  }

  blacklistStream(streamId, reason, ttlMs = DEFAULT_STREAM_BLACKLIST_TTL_MS) {
    if (!streamId) {
      return;
    }

    this.runtimeState.blacklistedStreamIds[String(streamId)] = {
      reason: reason || 'unknown',
      expiresAt: new Date(Date.now() + ttlMs).toISOString()
    };
    this.persistRuntimeState();
  }

  isStreamBlacklisted(streamId) {
    const entry = this.runtimeState.blacklistedStreamIds?.[String(streamId)];
    if (!entry?.expiresAt) {
      return false;
    }

    return new Date(entry.expiresAt).getTime() > Date.now();
  }

  logStructuredEvent(event, payload = {}) {
    const line = JSON.stringify({
      level: 'INFO',
      event,
      time: new Date().toISOString(),
      ...payload
    });

    if (typeof this.logger?.log === 'function') {
      this.logger.log(line);
      return;
    }

    if (typeof console?.log === 'function') {
      console.log(line);
    }
  }

  async handlePlaylistStatusTransition(previousStatus, nextStatus) {
    const previousSource = previousStatus?.source || 'boot';
    const nextSource = nextStatus?.source || 'unknown';

    if (nextSource === 'cache' && previousSource !== 'cache') {
      await this.sendDedupedOpsAlert(
        'playlist-cache-fallback',
        `Xtream no respondió correctamente y el bot está usando la caché local de playlist.${nextStatus.error ? ` Error: ${nextStatus.error}` : ''}`
      );
      return;
    }

    if (nextSource === 'error' && previousSource !== 'error') {
      await this.sendDedupedOpsAlert(
        'playlist-unavailable',
        `No se pudo cargar la playlist Xtream y no hay caché utilizable.${nextStatus.error ? ` Error: ${nextStatus.error}` : ''}`
      );
      return;
    }

    if (nextSource === 'xtream' && (previousSource === 'cache' || previousSource === 'error')) {
      await this.sendOpsAlert('La playlist Xtream vuelve a estar disponible con datos frescos.');
    }
  }

  async refreshPlaylist() {
    const previousStatus = this.playlistStatus;
    const result = await loadPlaylistDetailed(this.config, undefined, { logger: this.logger });

    this.playlist = Array.isArray(result.playlist) ? result.playlist : [];
    this.playlistStatus = {
      source: result.source,
      usingCache: Boolean(result.usingCache),
      error: result.error || null,
      fetchedAt: result.fetchedAt || new Date().toISOString(),
      cacheFetchedAt: result.cacheFetchedAt || null,
      healthy: this.playlist.length > 0
    };

    const sourceLabel = this.playlistStatus.usingCache ? 'caché' : this.playlistStatus.source;
    this.logger.log(`Canales Xtream cargados: ${this.playlist.length}. Fuente: ${sourceLabel}.`);
    await this.validateConfiguredStreamsAgainstPlaylist();
    this.playlistStatus.healthy = this.isPlaylistOperationallyHealthy();
    await this.handlePlaylistStatusTransition(previousStatus, this.playlistStatus);
    return this.playlist;
  }

  async validateConfiguredStreamsAgainstPlaylist() {
    const configuredStreams = this.collectConfiguredStreams();
    this.configuredStreamCount = configuredStreams.length;
    const playlistIds = new Set(this.playlist.map((channel) => String(channel.streamId)));
    const missing = configuredStreams
      .filter((entry) => !playlistIds.has(String(entry.streamId)))
      .map((entry) => entry.descriptor);
    const previousMissing = Array.isArray(this.runtimeState.missingConfiguredStreamIds)
      ? this.runtimeState.missingConfiguredStreamIds
      : [];

    this.scheduler?.setConfiguredStreamsHealthy?.(missing.length === 0);

    if (missing.join(',') !== previousMissing.join(',')) {
      this.runtimeState.missingConfiguredStreamIds = missing;
      this.persistRuntimeState();

      if (missing.length > 0) {
        await this.sendDedupedOpsAlert(
          `missing-configured-streams:${missing.join(',')}`,
          `Aviso IPTV: faltan streamIds configurados en la playlist actual: ${missing.join(', ')}.`
        );
      } else if (previousMissing.length > 0) {
        await this.sendOpsAlert('Aviso IPTV: todos los streamIds configurados vuelven a estar presentes en la playlist.');
      }
    }
  }

  async registerSlashCommands() {
    const guild = await this.getGuild(this.config.guildId);
    await guild.commands.set(buildSlashCommands().map((command) => command.toJSON()));
    this.logger.log(`Slash commands registrados en el servidor ${guild.id}.`);
  }

  registerEventHandlers() {
    this.client.on('interactionCreate', async (interaction) => {
      try {
        await this.handleInteraction(interaction);
      } catch (error) {
        this.logger.error('Error no controlado al manejar una interacción:', error);

        if (!interaction.isAutocomplete()) {
          await this.replyToInteraction(interaction, {
            content: `Hubo un error inesperado al procesar el comando: ${error.message}`,
            ephemeral: true
          });
        }
      }
    });

    this.streamEngine.on('stream-ended', async ({ reason } = {}) => {
      if (reason === 'error' && this.automaticStreamContext) {
        await this.sendDedupedOpsAlert(
          `stream-ended:error:${this.automaticStreamContext.match?.id || 'primary'}`,
          `El stream principal cayó durante el automático. Se intentará recuperar con el siguiente backup disponible.`
        );
        await this.retryAutomaticStreamAfterFailure();
        return;
      }

      if (this.automaticStreamContext) {
        await this.finalizeAutomaticStream('stopped');
      }

      await this.cleanupActiveTemporaryChannel();
    });

    if (this.streamEngine2) {
      this.streamEngine2.on('stream-ended', async ({ reason } = {}) => {
        if (reason === 'error' && this.automaticStreamContext2) {
          await this.sendDedupedOpsAlert(
            `stream-ended:error:${this.automaticStreamContext2.match?.id || 'secondary'}`,
            `El stream secundario cayó durante el automático. Se intentará recuperar con el siguiente backup disponible.`
          );
          await this.retryAutomaticStreamAfterFailure2();
          return;
        }

        if (this.automaticStreamContext2) {
          await this.finalizeAutomaticStream2('stopped');
        }

        await this.cleanupActiveTemporaryChannel2();
      });
    }
  }

  async handleInteraction(interaction) {
    if (interaction.isAutocomplete()) {
      await this.handleAutocomplete(interaction);
      return;
    }

    if (interaction.isStringSelectMenu()) {
      await this.handleSelectMenuInteraction(interaction);
      return;
    }

    if (interaction.isButton()) {
      await this.handleButtonInteraction(interaction);
      return;
    }

    if (!interaction.isChatInputCommand()) {
      return;
    }

    if (!this.userCanUseCommands(interaction.member)) {
      await this.replyToInteraction(interaction, {
        content: 'No tienes permiso para usar los comandos de este bot.',
        ephemeral: true
      });
      return;
    }

    if (interaction.commandName === 'stream') {
      await this.handleStreamInteraction(interaction);
      return;
    }

    if (interaction.commandName === 'streammatch') {
      await this.handleStreamMatchInteraction(interaction);
      return;
    }

    if (interaction.commandName === 'streamid') {
      await this.handleStreamIdInteraction(interaction);
      return;
    }

    if (interaction.commandName === 'streammatchid') {
      await this.handleStreamMatchIdInteraction(interaction);
      return;
    }

    if (interaction.commandName === 'streamid2') {
      await this.handleStreamId2Interaction(interaction);
      return;
    }

    if (interaction.commandName === 'backups') {
      await this.handleBackupsInteraction(interaction);
      return;
    }

    if (interaction.commandName === 'stop') {
      await this.handleStopInteraction(interaction);
      return;
    }

    if (interaction.commandName === 'stop2') {
      await this.handleStop2Interaction(interaction);
      return;
    }

    if (interaction.commandName === 'channels') {
      await this.handleChannelsInteraction(interaction);
      return;
    }

    if (interaction.commandName === 'secondary') {
      await this.handleSecondaryToggleInteraction(interaction);
      return;
    }

    if (interaction.commandName === 'status') {
      await this.handleStatusInteraction(interaction);
      return;
    }

    if (interaction.commandName === 'agenda') {
      await this.handleAgendaInteraction(interaction);
      return;
    }

    if (interaction.commandName === 'reconcile') {
      await this.handleReconcileInteraction(interaction);
    }
  }

  async handleAutocomplete(interaction) {
    if (!this.userCanUseCommands(interaction.member)) {
      await interaction.respond([]);
      return;
    }

    if (!['stream', 'streammatch'].includes(interaction.commandName)) {
      await interaction.respond([]);
      return;
    }

    const focusedValue = interaction.options.getFocused();
    const choices = getChannelAutocompleteChoices(this.playlist, focusedValue);
    await interaction.respond(choices);
  }

  async handleSelectMenuInteraction(interaction) {
    if (!this.userCanUseCommands(interaction.member)) {
      await this.replyToInteraction(interaction, {
        content: 'No tienes permiso para usar los accesos rápidos de este bot.',
        ephemeral: true
      });
      return;
    }

    if (interaction.customId === QUICK_ACCESS_CATEGORY_SELECT_ID) {
      await this.handleQuickAccessCategorySelection(interaction);
      return;
    }

    if (interaction.customId === QUICK_ACCESS_CHANNEL_SELECT_ID) {
      await this.handleQuickAccessChannelSelection(interaction);
    }
  }

  async handleButtonInteraction(interaction) {
    if (!this.userCanUseCommands(interaction.member)) {
      await this.replyToInteraction(interaction, {
        content: 'No tienes permiso para usar los accesos rápidos de este bot.',
        ephemeral: true
      });
      return;
    }

    if (interaction.customId?.startsWith(QUICK_ACCESS_GROUP_BUTTON_PREFIX)) {
      await this.handleQuickAccessGroupSelection(interaction);
      return;
    }

    if (interaction.customId?.startsWith(QUICK_ACCESS_CHANNEL_PAGE_BUTTON_PREFIX)) {
      await this.handleQuickAccessChannelPage(interaction);
    }
  }

  async handleQuickAccessGroupSelection(interaction) {
    const selectedGroupId =
      interaction.customId.slice(QUICK_ACCESS_GROUP_BUTTON_PREFIX.length) || null;
    this.categoryMenuSelectedGroupId = selectedGroupId;
    this.categoryMenuSelectedCategoryId = null;
    this.categoryMenuPage = 0;
    this.persistRuntimeState();

    await this.updateCategoryMenuMessage({
      channelId: interaction.channelId,
      selectedGroupId,
      selectedCategoryId: null,
      page: 0,
      interaction
    });
  }

  async handleQuickAccessChannelPage(interaction) {
    const direction = interaction.customId.slice(QUICK_ACCESS_CHANNEL_PAGE_BUTTON_PREFIX.length);
    const nextPage = direction === 'next' ? this.categoryMenuPage + 1 : this.categoryMenuPage - 1;
    this.categoryMenuPage = Math.max(0, nextPage);
    this.persistRuntimeState();

    await this.updateCategoryMenuMessage({
      channelId: interaction.channelId,
      selectedGroupId: this.categoryMenuSelectedGroupId,
      selectedCategoryId: this.categoryMenuSelectedCategoryId,
      page: this.categoryMenuPage,
      interaction
    });
  }

  async handleQuickAccessCategorySelection(interaction) {
    const selectedCategoryId = interaction.values?.[0] || null;
    const groups = this.loadQuickAccessCategories();
    const selectedGroupId =
      this.categoryMenuSelectedGroupId &&
      groups.some((group) => group.groupId === this.categoryMenuSelectedGroupId)
        ? this.categoryMenuSelectedGroupId
        : groups[0]?.groupId || null;

    this.categoryMenuSelectedGroupId = selectedGroupId;
    this.categoryMenuSelectedCategoryId = selectedCategoryId;
    this.categoryMenuPage = 0;
    this.persistRuntimeState();

    await this.updateCategoryMenuMessage({
      channelId: interaction.channelId,
      selectedGroupId,
      selectedCategoryId,
      page: 0,
      interaction
    });
  }

  async handleQuickAccessChannelSelection(interaction) {
    const streamId = interaction.values?.[0] || null;

    if (!streamId || streamId === '__empty__') {
      await this.replyToInteraction(interaction, {
        content: 'No hay canales disponibles en esa categoría ahora mismo.',
        ephemeral: true
      });
      return;
    }

    const resolution = this.resolveRequestedChannelById(streamId);
    if (!resolution.channel) {
      await this.replyToInteraction(interaction, {
        content: this.getStreamIdResolutionError(streamId, resolution),
        ephemeral: true
      });
      return;
    }

    const guildId = this.config.guildId || interaction.guildId;
    const voiceChannelId = interaction.member?.voice?.channelId || interaction.member?.voice?.channel?.id;

    if (!guildId) {
      await this.replyToInteraction(interaction, {
        content: 'No se pudo determinar el servidor de Discord para iniciar el streaming.',
        ephemeral: true
      });
      return;
    }

    if (!voiceChannelId) {
      await this.replyToInteraction(interaction, {
        content: 'Debes estar dentro de un canal de voz para usar el acceso rápido.',
        ephemeral: true
      });
      return;
    }

    try {
      const channelGuardError = await this.getManualStreamGuardError({
        engine: this.streamEngine,
        guildId,
        targetChannelId: voiceChannelId,
        label: 'La cuenta principal'
      });
      if (channelGuardError) {
        await this.replyToInteraction(interaction, {
          content: channelGuardError,
          ephemeral: true
        });
        return;
      }

      // Clean up any active automatic stream context before switching
      if (this.automaticStreamContext) {
        await this.finalizeAutomaticStream('stopped');
      }
      if (this.automaticStreamContext2) {
        await this.finalizeAutomaticStream2('stopped');
      }

      await this.streamEngine.startStreamInChannel({
        guildId,
        channelId: voiceChannelId,
        iptvUrl: resolution.channel.url
      });

      // Clean up old temporary channel after the new stream is active
      await this.cleanupActiveTemporaryChannel();
      await this.cleanupActiveTemporaryChannel2();

      await this.replyToInteraction(interaction, {
        content: `Iniciando streaming rápido de **${resolution.channel.name}** [id: ${resolution.channel.streamId}].`,
        ephemeral: true
      });
    } catch (error) {
      this.logger.error('Error al iniciar un stream desde el menú rápido:', error);
      await this.replyToInteraction(interaction, {
        content: `No se pudo iniciar el stream desde el menú rápido: ${error.message}`,
        ephemeral: true
      });
    }
  }

  async handleStreamInteraction(interaction) {
    await this.acknowledgeLongRunningInteraction(interaction, 'Preparando el stream...');

    const channelName = interaction.options.getString('canal', true);
    const resolution = this.resolveRequestedChannel(channelName);
    if (!resolution.channel) {
      await this.replyToInteraction(interaction, {
        content: this.getChannelResolutionError(channelName, resolution),
        ephemeral: true
      });
      return;
    }

    const guildId = this.config.guildId || interaction.guildId;
    const voiceChannelId = interaction.member?.voice?.channelId || interaction.member?.voice?.channel?.id;

    if (!guildId) {
      await this.replyToInteraction(interaction, {
        content: 'No se pudo determinar el servidor de Discord para iniciar el streaming.',
        ephemeral: true
      });
      return;
    }

    if (!voiceChannelId) {
      await this.replyToInteraction(interaction, {
        content: 'Debes estar dentro de un canal de voz para usar `/stream`.',
        ephemeral: true
      });
      return;
    }

    try {
      await this.streamEngine.startStreamInChannel({
        guildId,
        channelId: voiceChannelId,
        iptvUrl: resolution.channel.url
      });
      await this.replyToInteraction(interaction, {
        content: `Iniciando streaming de **${resolution.channel.name}** [id: ${resolution.channel.streamId}].`,
        ephemeral: true
      });
    } catch (error) {
      this.logger.error('Error al iniciar el streaming:', error);
      await this.replyToInteraction(interaction, {
        content: `Hubo un error al intentar iniciar el streaming: ${error.message}`,
        ephemeral: true
      });
    }
  }

  async handleStreamMatchInteraction(interaction) {
    await this.acknowledgeLongRunningInteraction(
      interaction,
      'Creando el canal temporal y preparando el stream...'
    );

    const channelName = interaction.options.getString('canal', true);
    const resolution = this.resolveRequestedChannel(channelName);
    if (!resolution.channel) {
      await this.replyToInteraction(interaction, {
        content: this.getChannelResolutionError(channelName, resolution, 'streammatchid'),
        ephemeral: true
      });
      return;
    }

    const guildId = this.config.guildId || interaction.guildId;
    if (!guildId) {
      await this.replyToInteraction(interaction, {
        content: 'No se pudo determinar el servidor de Discord para crear el canal temporal.',
        ephemeral: true
      });
      return;
    }

    try {
      const guild = await this.getGuild(guildId);
      const temporaryChannel = await this.createTemporaryChannel({
        guild,
        name: resolution.channel.name,
        mode: 'manual'
      });

      await this.streamEngine.startStreamInChannel({
        guildId,
        channelId: temporaryChannel.id,
        iptvUrl: resolution.channel.url
      });

      await this.replyToInteraction(interaction, {
        content: `Canal temporal creado: <#${temporaryChannel.id}>. Iniciando streaming de **${resolution.channel.name}** [id: ${resolution.channel.streamId}].`,
        ephemeral: true
      });
    } catch (error) {
      this.logger.error('Error al iniciar el streaming temporal:', error);
      await this.replyToInteraction(interaction, {
        content: `Hubo un error al crear el canal temporal: ${error.message}`,
        ephemeral: true
      });
    }
  }

  async handleStreamIdInteraction(interaction) {
    await this.acknowledgeLongRunningInteraction(interaction, 'Preparando el stream por ID...');

    const streamId = interaction.options.getString('stream_id', true);
    const resolution = this.resolveRequestedChannelById(streamId);
    if (!resolution.channel) {
      await this.replyToInteraction(interaction, {
        content: this.getStreamIdResolutionError(streamId, resolution),
        ephemeral: true
      });
      return;
    }

    const guildId = this.config.guildId || interaction.guildId;
    const voiceChannelId = interaction.member?.voice?.channelId || interaction.member?.voice?.channel?.id;

    if (!guildId) {
      await this.replyToInteraction(interaction, {
        content: 'No se pudo determinar el servidor de Discord para iniciar el streaming.',
        ephemeral: true
      });
      return;
    }

    if (!voiceChannelId) {
      await this.replyToInteraction(interaction, {
        content: 'Debes estar dentro de un canal de voz para usar `/streamid`.',
        ephemeral: true
      });
      return;
    }

    try {
      const channelGuardError = await this.getManualStreamGuardError({
        engine: this.streamEngine,
        guildId,
        targetChannelId: voiceChannelId,
        label: 'La cuenta principal'
      });
      if (channelGuardError) {
        await this.replyToInteraction(interaction, {
          content: channelGuardError,
          ephemeral: true
        });
        return;
      }

      await this.streamEngine.startStreamInChannel({
        guildId,
        channelId: voiceChannelId,
        iptvUrl: resolution.channel.url
      });
      await this.replyToInteraction(interaction, {
        content: `Iniciando streaming de **${resolution.channel.name}** [id: ${resolution.channel.streamId}].`,
        ephemeral: true
      });
    } catch (error) {
      this.logger.error('Error al iniciar el streaming por streamId:', error);
      await this.replyToInteraction(interaction, {
        content: `Hubo un error al intentar iniciar el streaming: ${error.message}`,
        ephemeral: true
      });
    }
  }

  async handleStreamMatchIdInteraction(interaction) {
    await this.acknowledgeLongRunningInteraction(
      interaction,
      'Creando el canal temporal y preparando el stream por ID...'
    );

    const streamId = interaction.options.getString('stream_id', true);
    const resolution = this.resolveRequestedChannelById(streamId);
    if (!resolution.channel) {
      await this.replyToInteraction(interaction, {
        content: this.getStreamIdResolutionError(streamId, resolution),
        ephemeral: true
      });
      return;
    }

    const guildId = this.config.guildId || interaction.guildId;
    if (!guildId) {
      await this.replyToInteraction(interaction, {
        content: 'No se pudo determinar el servidor de Discord para crear el canal temporal.',
        ephemeral: true
      });
      return;
    }

    try {
      const guild = await this.getGuild(guildId);
      const temporaryChannel = await this.createTemporaryChannel({
        guild,
        name: resolution.channel.name,
        mode: 'manual'
      });

      await this.streamEngine.startStreamInChannel({
        guildId,
        channelId: temporaryChannel.id,
        iptvUrl: resolution.channel.url
      });

      await this.replyToInteraction(interaction, {
        content: `Canal temporal creado: <#${temporaryChannel.id}>. Iniciando streaming de **${resolution.channel.name}** [id: ${resolution.channel.streamId}].`,
        ephemeral: true
      });
    } catch (error) {
      this.logger.error('Error al iniciar el streaming temporal por streamId:', error);
      await this.replyToInteraction(interaction, {
        content: `Hubo un error al crear el canal temporal: ${error.message}`,
        ephemeral: true
      });
    }
  }

  async handleBackupsInteraction(interaction) {
    const query = (interaction.options.getString('broadcaster') || '').trim().toLowerCase();
    let broadcasterMap = [];

    try {
      broadcasterMap = loadBroadcasterStreamMap(this.config);
    } catch (error) {
      await this.replyToInteraction(interaction, {
        content: `No se pudo cargar el mapa de backups: ${error.message}`,
        ephemeral: true
      });
      return;
    }

    const playlistIds = new Set(this.playlist.map((channel) => String(channel.streamId)));
    const entries = broadcasterMap.filter((entry) => !query || entry.name.toLowerCase().includes(query));

    if (entries.length === 0) {
      await this.replyToInteraction(interaction, {
        content: 'No se encontraron broadcasters con ese filtro.',
        ephemeral: true
      });
      return;
    }

    const lines = entries.slice(0, 10).map((entry) => {
      const streams = entry.streams
        .map((stream) => {
          const present = playlistIds.has(String(stream.streamId)) ? 'ok' : 'missing';
          const quality = stream.quality || 'sin calidad';
          return `#${stream.priority} ${stream.streamId} (${quality}, ${present})`;
        })
        .join(' | ');
      const secondaryStreams =
        Array.isArray(entry.secondaryStreams) && entry.secondaryStreams.length > 0
          ? entry.secondaryStreams
              .map((stream) => {
                const present = playlistIds.has(String(stream.streamId)) ? 'ok' : 'missing';
                const quality = stream.quality || 'sin calidad';
                return `#${stream.priority} ${stream.streamId} (${quality}, ${present})`;
              })
              .join(' | ')
          : null;
      return secondaryStreams
        ? `**${entry.name}**: P=${streams} || S=${secondaryStreams}`
        : `**${entry.name}**: ${streams}`;
    });

    await this.replyToInteraction(interaction, {
      content: lines.join('\n'),
      ephemeral: true
    });
  }

  async handleStreamId2Interaction(interaction) {
    await this.acknowledgeLongRunningInteraction(
      interaction,
      'Preparando el stream por ID con la cuenta secundaria...'
    );

    const secondaryEngine = this.streamEngine2;
    if (!secondaryEngine) {
      const message = this.secondaryEngineDisabled
        ? 'El streamer secundario está desactivado. Usa `/secondary` para reactivarlo primero.'
        : 'No hay un streamer secundario configurado. Configura `DISCORD_USER_TOKEN_2` y reinicia.';
      await this.replyToInteraction(interaction, {
        content: message,
        ephemeral: true
      });
      return;
    }

    const streamId = interaction.options.getString('stream_id', true);
    const resolution = this.resolveRequestedChannelById(streamId);
    if (!resolution.channel) {
      await this.replyToInteraction(interaction, {
        content: this.getStreamIdResolutionError(streamId, resolution),
        ephemeral: true
      });
      return;
    }

    const guildId = this.config.guildId || interaction.guildId;
    const voiceChannelId = interaction.member?.voice?.channelId || interaction.member?.voice?.channel?.id;

    if (!guildId) {
      await this.replyToInteraction(interaction, {
        content: 'No se pudo determinar el servidor de Discord para iniciar el streaming.',
        ephemeral: true
      });
      return;
    }

    if (!voiceChannelId) {
      await this.replyToInteraction(interaction, {
        content: 'Debes estar dentro de un canal de voz para usar `/streamid2`.',
        ephemeral: true
      });
      return;
    }

    try {
      const channelGuardError = await this.getManualStreamGuardError({
        engine: secondaryEngine,
        guildId,
        targetChannelId: voiceChannelId,
        label: 'La cuenta secundaria'
      });
      if (channelGuardError) {
        await this.replyToInteraction(interaction, {
          content: channelGuardError,
          ephemeral: true
        });
        return;
      }

      if (this.automaticStreamContext2) {
        await this.finalizeAutomaticStream2('stopped');
      }

      await secondaryEngine.startStreamInChannel({
        guildId,
        channelId: voiceChannelId,
        iptvUrl: resolution.channel.url
      });

      await this.cleanupActiveTemporaryChannel2();

      await this.replyToInteraction(interaction, {
        content: `Iniciando streaming secundario de **${resolution.channel.name}** [id: ${resolution.channel.streamId}].`,
        ephemeral: true
      });
    } catch (error) {
      this.logger.error('Error al iniciar el streaming secundario por streamId:', error);
      await this.replyToInteraction(interaction, {
        content: `Hubo un error al intentar iniciar el streaming secundario: ${error.message}`,
        ephemeral: true
      });
    }
  }

  async handleStopInteraction(interaction) {
    await this.acknowledgeLongRunningInteraction(interaction, 'Deteniendo el stream...');

    try {
      await this.streamEngine.stopStreaming();

      if (this.automaticStreamContext) {
        await this.finalizeAutomaticStream('stopped');
      }

      await this.cleanupActiveTemporaryChannel();

      await this.replyToInteraction(interaction, {
        content: 'Stream principal detenido correctamente.',
        ephemeral: true
      });
    } catch (error) {
      this.logger.error('Error al detener el streaming:', error);
      await this.replyToInteraction(interaction, {
        content: `Hubo un error al intentar detener el streaming: ${error.message}`,
        ephemeral: true
      });
    }
  }

  async handleStop2Interaction(interaction) {
    await this.acknowledgeLongRunningInteraction(interaction, 'Deteniendo el stream secundario...');

    if (!this.streamEngine2) {
      const message = this.secondaryEngineDisabled
        ? 'El streamer secundario está desactivado.'
        : 'No hay un streamer secundario configurado.';
      await this.replyToInteraction(interaction, {
        content: message,
        ephemeral: true
      });
      return;
    }

    try {
      await this.streamEngine2.stopStreaming();

      if (this.automaticStreamContext2) {
        await this.finalizeAutomaticStream2('stopped');
      }

      await this.cleanupActiveTemporaryChannel2();

      await this.replyToInteraction(interaction, {
        content: 'Stream secundario detenido correctamente.',
        ephemeral: true
      });
    } catch (error) {
      this.logger.error('Error al detener el streaming secundario:', error);
      await this.replyToInteraction(interaction, {
        content: `Hubo un error al intentar detener el stream secundario: ${error.message}`,
        ephemeral: true
      });
    }
  }

  async handleSecondaryToggleInteraction(interaction) {
    // No secondary engine was ever configured
    if (!this.streamEngine2 && !this.secondaryEngineDisabled) {
      await this.replyToInteraction(interaction, {
        content: 'No hay un streamer secundario configurado. Configura `DISCORD_USER_TOKEN_2` en el `.env` y reinicia.',
        ephemeral: true
      });
      return;
    }

    // Currently active → disable it
    if (this.streamEngine2) {
      try {
        await this.streamEngine2.stopStreaming();

        if (this.automaticStreamContext2) {
          await this.finalizeAutomaticStream2('stopped');
        }

        await this.cleanupActiveTemporaryChannel2();
      } catch (error) {
        this.logger.warn('Error al detener el streamer secundario:', error);
      }

      this.secondaryEngineBackup = this.streamEngine2;
      this.streamEngine2 = null;
      this.secondaryEngineDisabled = true;
      this.logger.log('Streamer secundario desactivado por comando /secondary.');

      await this.replyToInteraction(interaction, {
        content: '⏸️ Streamer secundario **desactivado**. Los partidos secundarios ya no se transmitirán. Usa `/secondary` de nuevo para reactivarlo.',
        ephemeral: true
      });
      return;
    }

    // Currently disabled → re-enable it
    if (this.secondaryEngineDisabled && this.secondaryEngineBackup) {
      this.streamEngine2 = this.secondaryEngineBackup;
      this.secondaryEngineBackup = null;
      this.secondaryEngineDisabled = false;
      this.logger.log('Streamer secundario reactivado por comando /secondary.');

      // Re-register stream-ended listener
      this.streamEngine2.removeAllListeners('stream-ended');
      this.streamEngine2.on('stream-ended', async ({ reason } = {}) => {
        if (reason === 'error' && this.automaticStreamContext2) {
          await this.retryAutomaticStreamAfterFailure2();
          return;
        }

        if (this.automaticStreamContext2) {
          await this.finalizeAutomaticStream2('stopped');
        }

        await this.cleanupActiveTemporaryChannel2();
      });

      await this.replyToInteraction(interaction, {
        content: '▶️ Streamer secundario **reactivado**. Los partidos secundarios volverán a transmitirse automáticamente.',
        ephemeral: true
      });
      return;
    }

    await this.replyToInteraction(interaction, {
      content: 'No se puede reactivar el streamer secundario. Reinicia el bot con `DISCORD_USER_TOKEN_2` configurado.',
      ephemeral: true
    });
  }

  async handleChannelsInteraction(interaction) {
    const page = Math.max(interaction.options.getInteger('pagina') || 1, 1);
    const pageSize = 20;
    const start = (page - 1) * pageSize;
    const channelsToShow = this.playlist.slice(start, start + pageSize);

    if (channelsToShow.length === 0) {
      await this.replyToInteraction(interaction, {
        content: 'No hay canales live para mostrar en esta página.',
        ephemeral: true
      });
      return;
    }

    const channelList = channelsToShow
      .map((channel, index) => `${start + index + 1}. ${channel.name} [id: ${channel.streamId}]`)
      .join('\n');

    await this.replyToInteraction(interaction, {
      content: `**Canales Xtream (Página ${page}):**\n${channelList}`,
      ephemeral: true
    });
  }

  async handleStatusInteraction(interaction) {
    const streamStatus = this.streamEngine.getStatus();
    const schedulerStatus = this.scheduler ? this.scheduler.getStatus() : null;
    const nextMatchSummary = schedulerStatus?.nextMatch
      ? `${getEventTitle(schedulerStatus.nextMatch)} (${formatDateTime(
          new Date(schedulerStatus.nextMatch.utcDate),
          this.config.timeZone
        )})`
      : 'sin eventos pendientes';
    const temporaryChannelSummary = this.activeTemporaryChannel
      ? `<#${this.activeTemporaryChannel.channelId}>`
      : 'ninguno';
    const streamProfileSummary = streamStatus.currentProfile || streamStatus.lastProfile || 'sin perfil';
    const fallbackSummary = this.automaticStreamContext?.activeCandidate?.priority
      ? `backup #${this.automaticStreamContext.activeCandidate.priority}`
      : streamStatus.usedFallback
        ? 'sí'
        : 'no';
    const signalingSummary = `voz=${streamStatus.signalingState?.speaking ? 'on' : 'off'}, vídeo=${
      streamStatus.signalingState?.video ? 'on' : 'off'
    }`;
    const lastFailureSummary = streamStatus.lastFailureAt
      ? formatDateTime(new Date(streamStatus.lastFailureAt), this.config.timeZone)
      : null;
    const activeAutomaticSummary = this.automaticStreamContext
      ? getEventTitle(this.automaticStreamContext.match)
      : 'ninguno';
    const activeBroadcaster = this.automaticStreamContext?.broadcasterName || 'ninguno';
    const activeStreamLabel =
      this.automaticStreamContext?.activeCandidate?.label ||
      this.automaticStreamContext?.activeCandidate?.resolution?.channel?.name ||
      'ninguno';
    const activeStreamQuality = this.automaticStreamContext?.activeCandidate?.quality || 'sin calidad';
    const cacheSummary = this.latestMatches.length > 0 ? `${this.latestMatches.length} eventos en memoria` : 'vacía';
    const nextRefreshSummary = Array.isArray(schedulerStatus?.nextRefreshes)
      ? schedulerStatus.nextRefreshes
          .map((value) => formatDateTime(new Date(value), this.config.timeZone))
          .join(', ')
      : 'desconocido';
    const nextPreflightSummary = schedulerStatus?.nextPreflightByMatchId
      ? Object.values(schedulerStatus.nextPreflightByMatchId)
          .filter(Boolean)
          .sort()
          .slice(0, 3)
          .map((value) => formatDateTime(new Date(value), this.config.timeZone))
          .join(', ') || 'ninguno'
      : 'ninguno';
    const nextDueSummary = schedulerStatus?.nextDueByMatchId
      ? Object.values(schedulerStatus.nextDueByMatchId)
          .filter(Boolean)
          .sort()
          .slice(0, 3)
          .map((value) => formatDateTime(new Date(value), this.config.timeZone))
          .join(', ') || 'ninguno'
      : 'ninguno';
    const missingConfigured = Array.isArray(this.runtimeState.missingConfiguredStreamIds)
      ? this.runtimeState.missingConfiguredStreamIds.join(', ')
      : '';

    const statusLines = [
      '**── Stream Principal ──**',
      `Estado: **${streamStatus.state}**`,
      `Evento automático: **${activeAutomaticSummary}**`,
      `Broadcaster: **${activeBroadcaster}**`,
      `Canal/stream: **${activeStreamLabel}**`,
      `Calidad: **${activeStreamQuality}**`,
      `Perfil: **${streamProfileSummary}**`,
      `Fallback: **${fallbackSummary}**`,
      `Señalización: **${signalingSummary}**`,
      `Canal temporal: **${temporaryChannelSummary}**`
    ];

    if (this.streamEngine2) {
      const streamStatus2 = this.streamEngine2.getStatus();
      const temporaryChannelSummary2 = this.activeTemporaryChannel2
        ? `<#${this.activeTemporaryChannel2.channelId}>`
        : 'ninguno';
      const activeAutomatic2 = this.automaticStreamContext2
        ? getEventTitle(this.automaticStreamContext2.match)
        : 'ninguno';
      const profile2 = streamStatus2.currentProfile || streamStatus2.lastProfile || 'sin perfil';

      statusLines.push(
        '',
        '**── Stream Secundario (720p) ──**',
        `Estado: **${streamStatus2.state}**`,
        `Evento automático: **${activeAutomatic2}**`,
        `Broadcaster: **${this.automaticStreamContext2?.broadcasterName || 'ninguno'}**`,
        `Perfil: **${profile2}**`,
        `Canal temporal: **${temporaryChannelSummary2}**`
      );
    }

    statusLines.push(
      '',
      '**── General ──**',
      `Canales Xtream: **${this.playlist.length}**`,
      `Eventos programados: **${schedulerStatus?.scheduledCount ?? 0}**`,
      `Siguiente evento: **${nextMatchSummary}**`,
      `Próximos refrescos: **${nextRefreshSummary}**`,
      `Próximos preflight: **${nextPreflightSummary}**`,
      `Próximos arranques: **${nextDueSummary}**`,
      `Último refresh bueno: **${
        schedulerStatus?.lastSuccessfulMatchesRefreshAt
          ? formatDateTime(new Date(schedulerStatus.lastSuccessfulMatchesRefreshAt), this.config.timeZone)
          : 'nunca'
      }**`,
      `Caché: **${cacheSummary}**`,
      `Proveedor: **${schedulerStatus?.providerHealthy ? 'ok' : 'degradado'}**`,
      `Usando caché de partidos: **${schedulerStatus?.usingMatchesCache ? 'sí' : 'no'}**`,
      `Scheduler degradado: **${schedulerStatus?.degraded ? 'sí' : 'no'}**`,
      `Streams configurados: **${schedulerStatus?.configuredStreamsHealthy ? 'ok' : 'con incidencias'}**`,
      `Última reconciliación: **${
        schedulerStatus?.lastReconciledAt
          ? formatDateTime(new Date(schedulerStatus.lastReconciledAt), this.config.timeZone)
          : 'nunca'
      }**`,
      `Recuperaciones tardías: **${schedulerStatus?.missedDueRecoveries ?? 0}**`,
      `Vacíos sospechosos seguidos: **${schedulerStatus?.consecutiveSuspiciousEmptyRefreshes ?? 0}**`
    );

    if (missingConfigured) {
      statusLines.push(`StreamIds faltantes: **${missingConfigured}**`);
    }
    if (lastFailureSummary) {
      statusLines.push(`Último fallo: **${lastFailureSummary}**`);
    }
    if (schedulerStatus?.lastFailure?.message) {
      statusLines.push(`Último fallo scheduler: **${schedulerStatus.lastFailure.message}**`);
    }
    if (streamStatus.lastError) {
      statusLines.push(`Último error: \`${streamStatus.lastError}\``);
    }

    await this.replyToInteraction(interaction, {
      content: statusLines.filter(Boolean).join('\n'),
      ephemeral: true
    });
  }

  async handleAgendaInteraction(interaction) {
    const schedulerStatus = this.scheduler ? this.scheduler.getStatus() : null;
    const scheduledEvents = Array.isArray(schedulerStatus?.scheduledEvents) ? schedulerStatus.scheduledEvents : [];

    if (scheduledEvents.length === 0) {
      await this.replyToInteraction(interaction, {
        content: 'No hay eventos automáticos planificados ahora mismo.',
        ephemeral: true
      });
      return;
    }

    const lines = scheduledEvents.slice(0, 8).map(({ match, dueAt }) => {
      const plan = this.getPlannedAutomaticCandidate(match);
      const slotLabel =
        plan.slot === 'secondary'
          ? 'secundario'
          : plan.slot === 'secondary-disabled'
            ? 'secundario desactivado'
            : 'principal';
      const candidateLabel = plan.candidate
        ? `${plan.candidate.streamId}${plan.candidate.quality ? ` (${plan.candidate.quality})` : ''}`
        : 'sin candidato';
      const promoted = plan.assignment?.promotedStreamId ? ` -> preferido ${plan.assignment.promotedStreamId}` : '';

      return `**${formatDateTime(new Date(match.utcDate), this.config.timeZone)}** · ${getEventTitle(match)} · ${getEventCompetitionLabel(match)} · slot=${slotLabel} · arranque=${formatDateTime(
        new Date(dueAt),
        this.config.timeZone
      )} · candidato=${candidateLabel}${promoted}`;
    });

    await this.replyToInteraction(interaction, {
      content: `**Agenda automática**\n${lines.join('\n')}`,
      ephemeral: true
    });
  }

  async handleReconcileInteraction(interaction) {
    await this.acknowledgeLongRunningInteraction(interaction, 'Reconciliando la agenda automática...');

    if (!this.scheduler?.reconcileSchedules) {
      await this.replyToInteraction(interaction, {
        content: 'El scheduler no está disponible ahora mismo.',
        ephemeral: true
      });
      return;
    }

    const result = await this.scheduler.reconcileSchedules({ source: 'manual-command' });
    await this.replyToInteraction(interaction, {
      content: `Reconciliación completada. Eventos rastreados: **${result.trackedCount}**. Rearmados: **${result.rearmedCount}**. Recuperaciones tardías: **${result.lateRecoveries}**.`,
      ephemeral: true
    });
  }

  userCanUseCommands(member) {
    return memberHasRole(member, this.config.authorizedRoleId);
  }

  async replyToInteraction(interaction, payload) {
    let normalizedPayload = payload;
    if (payload && Object.prototype.hasOwnProperty.call(payload, 'ephemeral') && !payload.flags) {
      const { ephemeral, ...rest } = payload;
      normalizedPayload = ephemeral ? { ...rest, flags: MessageFlags.Ephemeral } : rest;
    }

    if (interaction.deferred && !interaction.replied) {
      return interaction.editReply(normalizedPayload);
    }

    if (interaction.__codexEditReply && interaction.replied) {
      return interaction.editReply(normalizedPayload);
    }

    if (interaction.replied) {
      return interaction.followUp(normalizedPayload);
    }

    return interaction.reply(normalizedPayload);
  }

  async acknowledgeLongRunningInteraction(interaction, message) {
    if (interaction.deferred || interaction.replied) {
      return;
    }

    interaction.__codexEditReply = true;
    await interaction.reply({
      content: message,
      flags: MessageFlags.Ephemeral
    });
  }

  loadBroadcasterMapSafe() {
    return loadBroadcasterStreamMap(this.config);
  }

  loadFixedSchedulesSafe() {
    return loadFixedSchedules(this.config);
  }

  getSchedulerAssignment(matchId) {
    return this.scheduler?.getSlotAssignment?.(matchId) || null;
  }

  recordSchedulerAssignment(matchId, assignment) {
    if (!matchId || !this.scheduler?.recordSlotAssignment) {
      return;
    }

    this.scheduler.recordSlotAssignment(matchId, assignment);
  }

  prioritizeCandidates(match, candidates) {
    const list = Array.isArray(candidates) ? [...candidates] : [];
    const preferredStreamId = this.getSchedulerAssignment(match?.id)?.promotedStreamId;
    if (!preferredStreamId) {
      return list;
    }

    const preferredIndex = list.findIndex(
      (candidate) => String(candidate.streamId) === String(preferredStreamId)
    );
    if (preferredIndex <= 0) {
      return list;
    }

    return [list[preferredIndex], ...list.slice(0, preferredIndex), ...list.slice(preferredIndex + 1)];
  }

  getPlannedAutomaticCandidate(match, slotOverride = null) {
    const slot = slotOverride || this.selectEngineForMatch(match);
    if (slot === 'secondary-disabled') {
      return { slot, candidate: null, broadcasterName: this.getPreferredBroadcasterName(match) };
    }

    let selection = null;
    if (!isFixedProgramEvent(match)) {
      try {
        selection = selectMappedBroadcaster(match, this.loadBroadcasterMapSafe());
      } catch (error) {
        selection = null;
      }
    }

    const candidates = this.prioritizeCandidates(
      match,
      this.buildAutomaticCandidates(match, selection, {
        skipBlacklisted: true,
        slot
      })
    );

    return {
      slot,
      candidate: candidates[0] || null,
      broadcasterName: selection?.broadcaster?.name || this.getPreferredBroadcasterName(match),
      assignment: this.getSchedulerAssignment(match?.id)
    };
  }

  collectConfiguredStreams() {
    const configured = [];

    try {
      const broadcasterMap = this.loadBroadcasterMapSafe();
      for (const entry of broadcasterMap) {
        for (const stream of entry.streams || []) {
          configured.push({
            streamId: String(stream.streamId),
            descriptor: `${entry.name} [principal] -> ${stream.streamId}`,
            sourceType: 'broadcaster',
            sourceName: entry.name
          });
        }

        for (const stream of entry.secondaryStreams || []) {
          configured.push({
            streamId: String(stream.streamId),
            descriptor: `${entry.name} [secundario] -> ${stream.streamId}`,
            sourceType: 'broadcaster',
            sourceName: entry.name
          });
        }
      }
    } catch (error) {
      this.logger.warn(`No se pudo cargar el mapa broadcaster -> streamId para verificación: ${error.message}`);
    }

    try {
      const fixedSchedules = this.loadFixedSchedulesSafe();
      for (const entry of fixedSchedules) {
        for (const streamId of entry.streamIds || []) {
          configured.push({
            streamId: String(streamId),
            descriptor: `${entry.displayTitle || entry.title} [fijo] -> ${streamId}`,
            sourceType: 'fixed_program',
            sourceName: entry.displayTitle || entry.title
          });
        }
      }
    } catch (error) {
      this.logger.warn(`No se pudo cargar la programación fija para verificación: ${error.message}`);
    }

    return configured;
  }

  isInfrastructureStreamError(error) {
    const message = String(error?.message || error || '').toLowerCase();
    return ['voice', 'join', 'video', 'speaking', 'signal', 'signaling', 'rtc'].some((fragment) =>
      message.includes(fragment)
    );
  }

  getPreferredBroadcasterName(match, broadcasterMap = null) {
    if (isFixedProgramEvent(match)) {
      return Array.isArray(match?.broadcasters) ? match.broadcasters[0]?.name || null : null;
    }

    if (match?.resolvedBroadcaster) {
      return String(match.resolvedBroadcaster).trim();
    }

    const rawBroadcaster = Array.isArray(match?.broadcasters) ? match.broadcasters[0]?.name : null;

    try {
      const mapEntries = broadcasterMap || this.loadBroadcasterMapSafe();
      const selection = selectMappedBroadcaster(match, mapEntries);
      return selection?.broadcaster?.name || rawBroadcaster || null;
    } catch (error) {
      return rawBroadcaster || null;
    }
  }

  decorateMatchesForDisplay(matches) {
    const list = Array.isArray(matches) ? matches : [];
    if (list.length === 0) {
      return [];
    }

    let broadcasterMap = null;
    try {
      broadcasterMap = this.loadBroadcasterMapSafe();
    } catch (error) {
      broadcasterMap = null;
    }

    return list.map((match) => ({
      ...match,
      resolvedBroadcaster: this.getPreferredBroadcasterName(match, broadcasterMap)
    }));
  }

  buildAutomaticCandidates(match, selection, { skipBlacklisted = false, slot = 'primary' } = {}) {
    if (isFixedProgramEvent(match)) {
      return (Array.isArray(match.streamCandidates) ? match.streamCandidates : [])
        .filter((stream) => !skipBlacklisted || !this.isStreamBlacklisted(stream.streamId))
        .map((stream) => {
          const resolution = this.resolveRequestedChannelById(stream.streamId);
          return {
            ...stream,
            resolution
          };
        })
        .filter((candidate) => candidate.resolution.channel);
    }

    const directEventCandidates = this.buildDirectEventCandidates(match, selection, {
      skipBlacklisted
    });
    match.resolvedBroadcaster = selection.broadcaster.name;

    const candidatePool =
      slot === 'secondary' &&
      Array.isArray(selection.mapping.secondaryStreams) &&
      selection.mapping.secondaryStreams.length > 0
        ? selection.mapping.secondaryStreams
        : selection.mapping.streams;

    const mappedCandidates = candidatePool
      .filter((stream) => !skipBlacklisted || !this.isStreamBlacklisted(stream.streamId))
      .map((stream) => {
        const resolution = this.resolveRequestedChannelById(stream.streamId);
        return {
          ...stream,
          resolution
        };
      })
      .filter((candidate) => candidate.resolution.channel);

    return [...directEventCandidates, ...mappedCandidates];
  }

  buildDirectEventCandidates(match, selection, { skipBlacklisted = false } = {}) {
    if (!selection?.broadcaster?.name || !Array.isArray(this.playlist) || this.playlist.length === 0) {
      return [];
    }

    const normalizedBroadcaster = normalizeChannelName(selection.broadcaster.name);
    if (!normalizedBroadcaster.includes('dazn')) {
      return [];
    }

    const normalizedCompetition = normalizeChannelName(match?.competition || '');
    const homeTeam = normalizeChannelName(match?.homeTeam || '');
    const awayTeam = normalizeChannelName(match?.awayTeam || '');

    if (!homeTeam || !awayTeam || !normalizedCompetition) {
      return [];
    }

    const directChannels = this.playlist
      .filter((channel) => {
        if (!channel?.streamId || (skipBlacklisted && this.isStreamBlacklisted(channel.streamId))) {
          return false;
        }

        const combined = normalizeChannelName(
          `${channel.name || ''} ${channel.categoryName || ''}`
        );

        if (!combined.includes(homeTeam) || !combined.includes(awayTeam)) {
          return false;
        }

        if (!combined.includes('dazn ppv')) {
          return false;
        }

        if (normalizedCompetition.includes('laliga') && !combined.includes('laliga')) {
          return false;
        }

        if (normalizedCompetition.includes('hypermotion') && !combined.includes('hypermotion')) {
          return false;
        }

        return true;
      })
      .sort((left, right) => {
        const leftLabel = normalizeChannelName(left.name || '');
        const rightLabel = normalizeChannelName(right.name || '');
        const leftScore =
          (leftLabel.includes('live') ? 0 : leftLabel.includes('next') ? 1 : 2);
        const rightScore =
          (rightLabel.includes('live') ? 0 : rightLabel.includes('next') ? 1 : 2);

        return leftScore - rightScore || String(left.streamId).localeCompare(String(right.streamId));
      })
      .map((channel, index) => ({
        streamId: String(channel.streamId),
        label: channel.name,
        quality: 'event-ppv',
        priority: index + 1,
        resolution: {
          channel,
          reason: null
        }
      }));

    return directChannels;
  }

  isMatchAlreadyManaged(matchId) {
    const normalizedMatchId = String(matchId);
    return (
      String(this.automaticStreamContext?.match?.id || '') === normalizedMatchId ||
      String(this.automaticStreamContext2?.match?.id || '') === normalizedMatchId
    );
  }

  getCandidateStartIndex(candidateStreams, activeCandidate) {
    if (!Array.isArray(candidateStreams) || candidateStreams.length === 0) {
      return 0;
    }

    if (!activeCandidate?.streamId) {
      return 0;
    }

    const currentIndex = candidateStreams.findIndex(
      (candidate) => String(candidate.streamId) === String(activeCandidate.streamId)
    );

    if (currentIndex < 0) {
      return 0;
    }

    return currentIndex + 1;
  }

  async ensureAutomaticChannelForContext(context, tempChannelKey) {
    const activeChannel = this[tempChannelKey];
    if (activeChannel?.guildId && activeChannel?.channelId) {
      const guild = await this.getGuild(activeChannel.guildId).catch(() => null);
      const existingChannel = guild
        ? guild.channels.cache.get(activeChannel.channelId) ||
          (await guild.channels.fetch(activeChannel.channelId).catch(() => null))
        : null;

      if (existingChannel) {
        return existingChannel;
      }
    }

    const guild = await this.getGuild(this.config.guildId);
    return this.createTemporaryChannelForSlot({
      guild,
      name: getEventChannelName(context.match),
      mode: 'automatic-retry',
      tempChannelKey
    });
  }

  async preflightMatch(match) {
    const broadcasters = Array.isArray(match?.broadcasters) ? match.broadcasters : [];
    if (!isFixedProgramEvent(match) && broadcasters.length === 0) {
      return;
    }

    let selection = null;
    if (!isFixedProgramEvent(match)) {
      let broadcasterMap;
      try {
        broadcasterMap = this.loadBroadcasterMapSafe();
      } catch (error) {
        this.logger.warn(`No se pudo cargar el mapa broadcaster -> streamId para preflight: ${error.message}`);
        return;
      }

      selection = selectMappedBroadcaster(match, broadcasterMap);
      if (!selection) {
        return;
      }
    }

    const selectedSlot = this.selectEngineForMatch(match);
    if (selectedSlot === 'secondary-disabled') {
      this.recordSchedulerAssignment(match.id, {
        slot: 'secondary',
        omittedByPolicy: true,
        reason: 'secondary_disabled'
      });
      await this.sendDedupedOpsAlert(
        `preflight-secondary-disabled:${match.id}`,
        `Se omitió el preflight de **${getEventTitle(match)}** porque el streamer secundario está desactivado.`
      );
      return;
    }

    const slot = selectedSlot === 'secondary' ? 'secondary' : 'primary';
    const candidates = this.prioritizeCandidates(
      match,
      this.buildAutomaticCandidates(match, selection, {
        skipBlacklisted: true,
        slot
      })
    );
    if (candidates.length === 0) {
      return;
    }

    const primary = candidates[0];
    const probeResult = this.probeStreamSource(primary.resolution.channel.url);

    if (!probeResult.ok) {
      this.blacklistStream(primary.streamId, probeResult.message || 'probe_failed');
      const promotedCandidate = this.prioritizeCandidates(
        match,
        this.buildAutomaticCandidates(match, selection, {
          skipBlacklisted: true,
          slot
        })
      )[0];
      this.recordSchedulerAssignment(match.id, {
        slot,
        promotedStreamId: promotedCandidate?.streamId || null,
        promotedReason: 'preflight_failed',
        preferredBroadcaster: selection?.broadcaster?.name || this.getPreferredBroadcasterName(match)
      });
      this.logStructuredEvent('stream_preflight_failed', {
        matchId: String(match.id),
        broadcaster: selection?.broadcaster?.name || this.getPreferredBroadcasterName(match),
        streamId: primary.streamId,
        reason: probeResult.message || 'probe_failed'
      });
    } else {
      this.recordSchedulerAssignment(match.id, {
        slot,
        promotedStreamId: primary.streamId,
        promotedReason: 'preflight_ok',
        preferredBroadcaster: selection?.broadcaster?.name || this.getPreferredBroadcasterName(match)
      });
      this.logStructuredEvent('stream_preflight_ok', {
        matchId: String(match.id),
        broadcaster: selection?.broadcaster?.name || this.getPreferredBroadcasterName(match),
        streamId: primary.streamId
      });
    }
  }

  probeStreamSource(url) {
    const spawnSync = this.streamEngine?.spawnSync;
    if (typeof spawnSync !== 'function') {
      return { ok: true };
    }

    const ffprobePath = this.config.ffmpegPath.includes('ffmpeg')
      ? this.config.ffmpegPath.replace(/ffmpeg$/, 'ffprobe')
      : 'ffprobe';
    const result = spawnSync(
      ffprobePath,
      ['-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=codec_type', '-of', 'json', url],
      {
        encoding: 'utf8',
        timeout: 7000
      }
    );

    if (result.error || result.status !== 0) {
      return { ok: false, message: result.error?.message || result.stderr || 'ffprobe failed' };
    }

    try {
      const parsed = JSON.parse(result.stdout || '{}');
      if (!Array.isArray(parsed.streams) || parsed.streams.length === 0) {
        return { ok: false, message: 'ffprobe no detectó vídeo' };
      }
    } catch (error) {
      return { ok: false, message: 'ffprobe devolvió JSON inválido' };
    }

    return { ok: true };
  }

  // Determines which engine handles a match. La Liga → primary, everything else → secondary (if available).
  selectEngineForMatch(match) {
    if (match?.preferredSlot === 'primary') {
      return 'primary';
    }

    if (match?.preferredSlot === 'secondary') {
      if (this.streamEngine2) {
        return 'secondary';
      }

      if (this.secondaryEngineDisabled) {
        return 'secondary-disabled';
      }
    }

    const competition = (match?.competition || '').trim().toLowerCase();
    const isLaLiga = competition.includes('la liga') || competition.includes('laliga');

    if (!isLaLiga) {
      if (this.streamEngine2) {
        return 'secondary';
      }

      if (this.secondaryEngineDisabled) {
        return 'secondary-disabled';
      }
    }

    return 'primary';
  }

  async autoStreamMatch(match) {
    if (this.isMatchAlreadyManaged(match?.id)) {
      this.logStructuredEvent('stream_skip_duplicate_match', {
        matchId: String(match?.id || ''),
        reason: 'already-managed'
      });
      return;
    }

    const engineSlot = this.selectEngineForMatch(match);

    if (engineSlot === 'secondary-disabled') {
      this.recordSchedulerAssignment(match.id, {
        slot: 'secondary',
        omittedByPolicy: true,
        reason: 'secondary_disabled'
      });
      await this.sendDedupedOpsAlert(
        `secondary-disabled:${match.id}`,
        `El streamer secundario está desactivado. No se emitirá automáticamente **${getEventTitle(match)}** hasta reactivarlo con \`/secondary\`.`
      );
      return;
    }

    if (engineSlot === 'secondary') {
      return this.autoStreamMatchWithEngine(match, {
        engine: this.streamEngine2,
        contextKey: 'automaticStreamContext2',
        tempChannelKey: 'activeTemporaryChannel2',
        label: 'secundario (720p)'
      });
    }

    return this.autoStreamMatchWithEngine(match, {
      engine: this.streamEngine,
      contextKey: 'automaticStreamContext',
      tempChannelKey: 'activeTemporaryChannel',
      label: 'principal'
    });
  }

  async autoStreamMatchWithEngine(match, { engine, contextKey, tempChannelKey, label }) {
    const broadcasters = Array.isArray(match?.broadcasters) ? match.broadcasters : [];
    if (!isFixedProgramEvent(match) && broadcasters.length === 0) {
      const errorMessage = `No se encontró canal de TV para ${getEventTitle(match)}.`;
      this.logger.warn(errorMessage);
      await this.sendDedupedOpsAlert(`no-tv:${match.id}`, errorMessage);
      return;
    }

    let selection = null;
    if (!isFixedProgramEvent(match)) {
      let broadcasterMap;
      try {
        broadcasterMap = this.loadBroadcasterMapSafe();
      } catch (error) {
        const errorMessage = `No se pudo cargar el mapa broadcaster -> streamId: ${error.message}`;
        this.logger.error(errorMessage);
        await this.sendDedupedOpsAlert(`broadcaster-map-error:${match.id}`, errorMessage);
        return;
      }

      selection = selectMappedBroadcaster(match, broadcasterMap);
      if (!selection) {
        const broadcasterList = broadcasters.map((item) => item.name).join(', ');
        const errorMessage = `No hay mapeo Xtream para ${getEventTitle(match)}. Broadcasters detectados: ${broadcasterList}.`;
        this.logger.warn(errorMessage);
        await this.sendDedupedOpsAlert(`no-mapping:${match.id}`, errorMessage);
        return;
      }
    }

    const slot = label.includes('secundario') ? 'secondary' : 'primary';
    const candidateStreams = this.prioritizeCandidates(
      match,
      this.buildAutomaticCandidates(match, selection, {
        skipBlacklisted: true,
        slot
      })
    );
    if (candidateStreams.length === 0) {
      const configuredStreamIds = isFixedProgramEvent(match)
        ? (Array.isArray(match.streamCandidates) ? match.streamCandidates : []).map((stream) => stream.streamId)
        : slot === 'secondary' &&
            Array.isArray(selection.mapping.secondaryStreamIds) &&
            selection.mapping.secondaryStreamIds.length > 0
          ? selection.mapping.secondaryStreamIds
          : selection.mapping.streamIds;
      const sourceName = isFixedProgramEvent(match)
        ? this.getPreferredBroadcasterName(match) || getEventTitle(match)
        : selection.broadcaster.name;
      const errorMessage = `No hay canales Xtream válidos para ${sourceName} [${label}]. Backups configurados: ${configuredStreamIds.join(', ')}.`;
      this.logger.warn(errorMessage);
      await this.sendDedupedOpsAlert(`no-valid-backups:${match.id}`, errorMessage);
      return;
    }

    if (!this.config.guildId || !this.config.voiceTemplateChannelId) {
      const errorMessage =
        'No se puede iniciar el streaming automático porque faltan GUILD_ID o VOICE_TEMPLATE_CHANNEL_ID.';
      this.logger.warn(errorMessage);
      await this.sendDedupedOpsAlert(`missing-voice-config:${match.id}`, errorMessage);
      return;
    }

    try {
      const guild = await this.getGuild(this.config.guildId);
      const temporaryChannel = await this.createTemporaryChannelForSlot({
        guild,
        name: getEventChannelName(match),
        mode: 'automatic',
        tempChannelKey
      });

      this.logger.log(`Auto-stream [${label}]: ${getEventTitle(match)} → canal <#${temporaryChannel.id}>`);

      const preMatchMessage = await this.upsertMatchNotification(
        match,
        buildManagedMatchNotificationPayload(match, {
          timeZone: this.config.timeZone,
          channelId: temporaryChannel.id,
          status: 'prematch',
          broadcasterName: selection?.broadcaster?.name || this.getPreferredBroadcasterName(match)
        })
      );

      const chosenCandidate = await this.tryAutomaticCandidatesWithEngine({
        engine,
        match,
        broadcasterName: selection?.broadcaster?.name || this.getPreferredBroadcasterName(match),
        candidateStreams,
        channelId: temporaryChannel.id
      });

      if (!chosenCandidate) {
        await this.finalizeAutomaticStreamForSlot(contextKey, 'error', match);
        await this.cleanupTemporaryChannelForSlot(tempChannelKey);
        return;
      }

      this[contextKey] = {
        match: cloneValue(match),
        broadcasterName: selection?.broadcaster?.name || this.getPreferredBroadcasterName(match),
        candidateStreams: candidateStreams.map((candidate) => ({
          streamId: candidate.streamId,
          label: candidate.label,
          quality: candidate.quality,
          priority: candidate.priority,
          resolution: candidate.resolution
        })),
        activeCandidate: {
          streamId: chosenCandidate.streamId,
          label: chosenCandidate.label,
          quality: chosenCandidate.quality,
          priority: chosenCandidate.priority,
          resolution: chosenCandidate.resolution
        },
        channelId: temporaryChannel.id,
        notificationMessageId: preMatchMessage?.id || this.runtimeState.notificationMessagesByMatchId[String(match.id)] || null,
        startedAt: new Date().toISOString()
      };
      this.recordSchedulerAssignment(match.id, {
        slot,
        promotedStreamId: chosenCandidate.streamId,
        promotedReason: chosenCandidate.priority > 1 ? 'fallback_active' : 'primary_candidate',
        preferredBroadcaster: selection?.broadcaster?.name || this.getPreferredBroadcasterName(match)
      });
      this.persistRuntimeState();

      await this.upsertMatchNotification(
        match,
        buildManagedMatchNotificationPayload(match, {
          timeZone: this.config.timeZone,
          channelId: temporaryChannel.id,
          status: 'live',
          broadcasterName: selection?.broadcaster?.name || this.getPreferredBroadcasterName(match),
          streamLabel: chosenCandidate.resolution.channel.name,
          quality: chosenCandidate.quality
        })
      );
      await this.updateMatchDayEmbed(this.latestMatches);
    } catch (error) {
      this.logger.error(`Error en streaming automático [${label}]:`, error);
      await this.sendDedupedOpsAlert(
        `auto-stream-error:${match.id}`,
        `No se pudo iniciar **${getEventTitle(match)}** [${label}]: ${error.message}`
      );
    }
  }

  async tryAutomaticCandidates({ match, broadcasterName, candidateStreams, channelId, startFrom = 0 }) {
    return this.tryAutomaticCandidatesWithEngine({
      engine: this.streamEngine,
      match,
      broadcasterName,
      candidateStreams,
      channelId,
      startFrom
    });
  }

  async tryAutomaticCandidatesWithEngine({ engine, match, broadcasterName, candidateStreams, channelId, startFrom = 0 }) {
    let lastError = null;

    for (let index = startFrom; index < candidateStreams.length; index += 1) {
      const candidate = candidateStreams[index];
      if (this.isStreamBlacklisted(candidate.streamId)) {
        continue;
      }

      try {
        await engine.startStreamInChannel({
          guildId: this.config.guildId,
          channelId,
          iptvUrl: candidate.resolution.channel.url
        });

        this.logStructuredEvent('stream_started', {
          matchId: String(match.id),
          broadcaster: broadcasterName,
          streamId: candidate.streamId,
          quality: candidate.quality || null,
          priority: candidate.priority
        });
        return candidate;
      } catch (error) {
        if (this.isInfrastructureStreamError(error)) {
          try {
            await engine.startStreamInChannel({
              guildId: this.config.guildId,
              channelId,
              iptvUrl: candidate.resolution.channel.url
            });

            this.logStructuredEvent('stream_recovered_after_infra_retry', {
              matchId: String(match.id),
              broadcaster: broadcasterName,
              streamId: candidate.streamId,
              quality: candidate.quality || null,
              priority: candidate.priority
            });
            await this.sendDedupedOpsAlert(
              `infra-retry-success:${match.id}:${candidate.streamId}`,
              `La emisión de **${getEventTitle(match)}** se recuperó tras un reintento de infraestructura con el stream **${candidate.streamId}**.`
            );
            return candidate;
          } catch (retryError) {
            lastError = retryError;
          }
        } else {
          lastError = error;
        }
        this.blacklistStream(candidate.streamId, lastError?.message || error.message || 'stream_start_failed');
        this.logStructuredEvent('stream_fallback', {
          matchId: String(match.id),
          broadcaster: broadcasterName,
          streamId: candidate.streamId,
          quality: candidate.quality || null,
          priority: candidate.priority,
          error: lastError?.message || error.message || String(error)
        });
        this.logger.warn(
          `Fallo al arrancar el stream automático con ${broadcasterName} [id: ${candidate.streamId}] (intento ${candidate.priority}/${candidateStreams.length}):`,
          lastError?.message || error.message || error
        );
      }
    }

    await this.sendDedupedOpsAlert(
      `backups-exhausted:${match.id}`,
      `Se agotaron los backups de **${broadcasterName}** para **${getEventTitle(match)}**. Último error: ${lastError?.message || 'desconocido'}`
    );
    return null;
  }

  async retryAutomaticStreamAfterFailure() {
    return this.retryAutomaticStreamForSlot({
      engine: this.streamEngine,
      contextKey: 'automaticStreamContext',
      tempChannelKey: 'activeTemporaryChannel',
      retryFlagKey: 'retryingAutomaticStream'
    });
  }

  async retryAutomaticStreamAfterFailure2() {
    return this.retryAutomaticStreamForSlot({
      engine: this.streamEngine2,
      contextKey: 'automaticStreamContext2',
      tempChannelKey: 'activeTemporaryChannel2',
      retryFlagKey: 'retryingAutomaticStream2'
    });
  }

  async retryAutomaticStreamForSlot({ engine, contextKey, tempChannelKey, retryFlagKey }) {
    if (!this[contextKey] || this[retryFlagKey]) {
      return;
    }

    this[retryFlagKey] = true;

    try {
      const context = this[contextKey];
      const startFrom = this.getCandidateStartIndex(context.candidateStreams, context.activeCandidate);
      const ensuredChannel = await this.ensureAutomaticChannelForContext(context, tempChannelKey);
      context.channelId = ensuredChannel.id;
      this.persistRuntimeState();

      await this.upsertMatchNotification(
        context.match,
        buildManagedMatchNotificationPayload(context.match, {
          timeZone: this.config.timeZone,
          channelId: context.channelId,
          status: 'retrying',
          broadcasterName: context.broadcasterName,
          streamLabel: context.activeCandidate?.resolution?.channel?.name || null,
          quality: context.activeCandidate?.quality || null
        })
      );
      await this.sendDedupedOpsAlert(
        `retrying:${context.match.id}:${context.activeCandidate?.streamId || 'unknown'}`,
        `Reintentando **${getEventTitle(context.match)}** tras caída del stream. Siguiente backup desde la posición ${startFrom + 1}.`
      );

      const retryCandidate = await this.tryAutomaticCandidatesWithEngine({
        engine,
        match: context.match,
        broadcasterName: context.broadcasterName,
        candidateStreams: context.candidateStreams,
        channelId: context.channelId,
        startFrom
      });

      if (!retryCandidate) {
        await this.sendDedupedOpsAlert(
          `retry-failed:${context.match.id}`,
          `No se pudo recuperar automáticamente **${getEventTitle(context.match)}**. Se agotaron los backups disponibles.`
        );
        await this.finalizeAutomaticStreamForSlot(contextKey, 'error');
        await this.cleanupTemporaryChannelForSlot(tempChannelKey);
        return;
      }

      this[contextKey].activeCandidate = {
        streamId: retryCandidate.streamId,
        label: retryCandidate.label,
        quality: retryCandidate.quality,
        priority: retryCandidate.priority,
        resolution: retryCandidate.resolution
      };
      this.recordSchedulerAssignment(context.match.id, {
        slot: contextKey === 'automaticStreamContext2' ? 'secondary' : 'primary',
        promotedStreamId: retryCandidate.streamId,
        promotedReason: 'retry_recovered',
        preferredBroadcaster: context.broadcasterName
      });
      this.persistRuntimeState();

      await this.upsertMatchNotification(
        context.match,
        buildManagedMatchNotificationPayload(context.match, {
          timeZone: this.config.timeZone,
          channelId: context.channelId,
          status: 'live',
          broadcasterName: context.broadcasterName,
          streamLabel: retryCandidate.resolution.channel.name,
          quality: retryCandidate.quality
        })
      );
      await this.sendDedupedOpsAlert(
        `retry-success:${context.match.id}:${retryCandidate.streamId}`,
        `La recuperación automática de **${getEventTitle(context.match)}** ha funcionado con el stream **${retryCandidate.streamId}**.`
      );
      await this.updateMatchDayEmbed(this.latestMatches);
    } finally {
      this[retryFlagKey] = false;
    }
  }

  async finalizeAutomaticStream(reason = 'stopped', matchOverride = null) {
    return this.finalizeAutomaticStreamForSlot('automaticStreamContext', reason, matchOverride);
  }

  async finalizeAutomaticStream2(reason = 'stopped', matchOverride = null) {
    return this.finalizeAutomaticStreamForSlot('automaticStreamContext2', reason, matchOverride);
  }

  async finalizeAutomaticStreamForSlot(contextKey, reason = 'stopped', matchOverride = null) {
    const context = this[contextKey];
    const match = matchOverride || context?.match;

    if (!match) {
      this[contextKey] = null;
      this.persistRuntimeState();
      return;
    }

    await this.upsertMatchNotification(
      match,
      buildManagedMatchNotificationPayload(match, {
        timeZone: this.config.timeZone,
        channelId: context?.channelId || null,
        status: 'stopped',
        broadcasterName: context?.broadcasterName || match.resolvedBroadcaster || null,
        streamLabel: context?.activeCandidate?.resolution?.channel?.name || null,
        quality: context?.activeCandidate?.quality || null
      })
    );

    this[contextKey] = null;
    this.persistRuntimeState();
    await this.updateMatchDayEmbed(this.latestMatches);
    this.logStructuredEvent('stream_finished', {
      matchId: String(match.id),
      reason
    });
  }

  resolveRequestedChannel(channelName) {
    const byId = this.resolveRequestedChannelById(channelName);
    if (byId.channel) {
      return byId;
    }

    return resolveChannel(this.playlist, channelName);
  }

  resolveRequestedChannelById(streamId) {
    return resolveChannelByStreamId(this.playlist, streamId);
  }

  async refreshDailyMessages(matches) {
    this.latestMatches = Array.isArray(matches) ? matches : [];
    try {
      await this.refreshPlaylist();
    } catch (error) {
      this.logger.error('No se pudo refrescar la playlist Xtream:', error);
      await this.sendDedupedOpsAlert(
        'playlist-refresh-failed',
        `No se pudo refrescar la playlist Xtream. Se mantiene la última cargada en memoria. Error: ${error.message || error}`
      );
    }
    this.latestMatches = this.decorateMatchesForDisplay(this.latestMatches);
    try {
      await this.updateMatchDayEmbed(this.latestMatches);
    } catch (error) {
      this.logger.error('No se pudo actualizar el embed diario:', error);
      await this.sendDedupedOpsAlert(
        'match-day-embed-update-failed',
        `No se pudo actualizar el embed diario de partidos: ${error.message || error}`
      );
    }

    try {
      await this.updateCategoryMenuMessage();
    } catch (error) {
      this.logger.error('No se pudo actualizar el menú rápido IPTV:', error);
      await this.sendDedupedOpsAlert(
        'quick-access-update-failed',
        `No se pudo actualizar el menú rápido IPTV: ${error.message || error}`
      );
    }
  }

  async updateMatchDayEmbed(matches) {
    if (!this.config.matchDayChannelId) {
      return;
    }

    const displayMatches = this.decorateMatchesForDisplay(matches);
    const liveMatchSources = [
      this.automaticStreamContext?.match,
      this.automaticStreamContext2?.match
    ].filter(Boolean);
    const liveMatches = liveMatchSources.length > 0
      ? this.decorateMatchesForDisplay(liveMatchSources)
      : [];

    const result = await updateMatchDayMessage({
      client: this.client,
      channelId: this.config.matchDayChannelId,
      matches: displayMatches,
      timeZone: this.config.timeZone,
      logger: this.logger,
      messageId: this.runtimeState.matchDayMessageId,
      liveMatches
    });

    if (result?.messageId) {
      this.runtimeState.matchDayMessageId = result.messageId;
      this.persistRuntimeState();
      return result;
    }

    if (!result) {
      throw new Error('No se recibió resultado al actualizar el embed diario.');
    }

    return result;
  }

  loadQuickAccessCategories() {
    try {
      return loadCategoryMenuConfig(this.config);
    } catch (error) {
      this.logger.warn(`No se pudo cargar la configuración del menú rápido: ${error.message}`);
      return [];
    }
  }

  async updateCategoryMenuMessage({
    channelId = this.config.quickAccessChannelId || this.config.matchDayChannelId,
    selectedGroupId = this.categoryMenuSelectedGroupId,
    selectedCategoryId = this.categoryMenuSelectedCategoryId,
    page = this.categoryMenuPage,
    interaction = null
  } = {}) {
    if (!channelId) {
      return;
    }

    const groups = this.loadQuickAccessCategories();
    const payload = buildQuickAccessMessagePayload({
      groups,
      playlist: this.playlist,
      selectedGroupId,
      selectedCategoryId,
      page
    });
    this.categoryMenuSelectedGroupId = payload.selectedGroupId;
    this.categoryMenuSelectedCategoryId = payload.selectedCategoryId;
    this.categoryMenuPage = payload.page || 0;
    this.persistRuntimeState();

    const messagePayload = {
      embeds: payload.embeds,
      components: payload.components
    };

    if (interaction) {
      await interaction.update(messagePayload);
      if (interaction.message?.id) {
        this.runtimeState.quickAccessMessageId = interaction.message.id;
        this.persistRuntimeState();
      }
      return;
    }

    const channel =
      this.client.channels.cache.get(channelId) ||
      (await this.client.channels.fetch(channelId).catch(() => null));

    if (!channel || typeof channel.send !== 'function') {
      return;
    }

    let botMessage = null;
    if (this.runtimeState.quickAccessMessageId) {
      botMessage = await channel.messages.fetch(this.runtimeState.quickAccessMessageId).catch(() => null);
    }

    if (!botMessage) {
      const messages = await channel.messages.fetch({ limit: 20 });
      botMessage = messages.find(
        (msg) =>
          msg.author.id === this.client.user.id &&
          typeof msg.embeds?.[0]?.footer?.text === 'string' &&
          msg.embeds[0].footer.text.startsWith(QUICK_ACCESS_MESSAGE_MARKER)
      );
    }

    if (botMessage) {
      const edited = await botMessage.edit(messagePayload);
      this.runtimeState.quickAccessMessageId = edited.id;
      this.persistRuntimeState();
      this.logger.log('Menú rápido IPTV actualizado.');
    } else {
      const created = await channel.send(messagePayload);
      this.runtimeState.quickAccessMessageId = created.id;
      this.persistRuntimeState();
      this.logger.log('Menú rápido IPTV enviado.');
    }
  }

  getChannelResolutionError(channelName, resolution, streamIdCommand = 'streamid') {
    if (resolution.reason === 'ambiguous') {
      const suggestions = resolution.matches
        .slice(0, 5)
        .map((channel) => `${channel.name} [id: ${channel.streamId}]`)
        .join(', ');
      return `El canal "${channelName}" es ambiguo. Usa \`/${streamIdCommand}\` con uno de estos IDs: ${suggestions}`;
    }

    if (resolution.reason === 'missing_query') {
      return 'Debes indicar un nombre de canal válido.';
    }

    return `No se encontró el canal "${channelName}" en Xtream.`;
  }

  getStreamIdResolutionError(streamId, resolution) {
    if (resolution.reason === 'invalid_id') {
      return `El streamId "${streamId}" no es válido.`;
    }

    return `No se encontró ningún canal con streamId "${streamId}".`;
  }

  async getManualStreamGuardError({ engine, guildId, targetChannelId, label }) {
    if (!engine?.client?.user?.id || !guildId || !targetChannelId) {
      return null;
    }

    const status = engine.getStatus?.() || null;
    if (
      status?.voiceTarget?.guildId === guildId &&
      status?.voiceTarget?.channelId === targetChannelId &&
      status?.state &&
      status.state !== 'idle'
    ) {
      return `${label} ya está ocupada en ese canal. Si quieres reiniciar ese stream, deténlo primero.`;
    }

    const guild =
      engine.client.guilds?.cache?.get(guildId) ||
      (await engine.client.guilds?.fetch?.(guildId).catch(() => null));
    if (!guild) {
      return null;
    }

    const member =
      guild.members?.cache?.get(engine.client.user.id) ||
      (await guild.members?.fetch?.(engine.client.user.id).catch(() => null));
    const currentChannelId = member?.voice?.channelId || null;

    if (currentChannelId && currentChannelId !== targetChannelId) {
      return `${label} ya está metida en otro canal de voz. Detén ese stream antes de moverla aquí.`;
    }

    return null;
  }

  async getGuild(guildId) {
    return this.client.guilds.cache.get(guildId) || this.client.guilds.fetch(guildId);
  }

  async createTemporaryChannel({ guild, name, mode }) {
    return this.createTemporaryChannelForSlot({
      guild,
      name,
      mode,
      tempChannelKey: 'activeTemporaryChannel'
    });
  }

  async createTemporaryChannelForSlot({ guild, name, mode, tempChannelKey }) {
    await this.cleanupTemporaryChannelForSlot(tempChannelKey);

    const channel = await this.voiceChannelManager.createTemporaryVoiceChannel({
      guild,
      templateChannelId: this.config.voiceTemplateChannelId,
      name
    });

    this[tempChannelKey] = {
      guildId: guild.id,
      channelId: channel.id,
      mode
    };
    this.persistRuntimeState();

    return channel;
  }

  async cleanupActiveTemporaryChannel() {
    return this.cleanupTemporaryChannelForSlot('activeTemporaryChannel');
  }

  async cleanupActiveTemporaryChannel2() {
    return this.cleanupTemporaryChannelForSlot('activeTemporaryChannel2');
  }

  async cleanupTemporaryChannelForSlot(tempChannelKey) {
    const cleanupPromiseKey = tempChannelKey === 'activeTemporaryChannel2' ? 'cleanupPromise2' : 'cleanupPromise';

    if (!this[tempChannelKey] && !this[cleanupPromiseKey]) {
      return;
    }

    if (this[cleanupPromiseKey]) {
      return this[cleanupPromiseKey];
    }

    this[cleanupPromiseKey] = (async () => {
      const activeChannel = this[tempChannelKey];
      this[tempChannelKey] = null;
      this.persistRuntimeState();

      if (!activeChannel) {
        return;
      }

      const guild = await this.getGuild(activeChannel.guildId).catch(() => null);
      const channel = guild
        ? guild.channels.cache.get(activeChannel.channelId) ||
          (await guild.channels.fetch(activeChannel.channelId).catch(() => null))
        : null;

      await this.voiceChannelManager.deleteTemporaryVoiceChannel(channel);
    })();

    try {
      await this[cleanupPromiseKey];
    } finally {
      this[cleanupPromiseKey] = null;
    }
  }

  async recoverPersistentResources() {
    await this.recoverTemporaryChannel();
    await this.recoverTemporaryChannelForSlot('activeTemporaryChannel2');
  }

  async recoverTemporaryChannel() {
    return this.recoverTemporaryChannelForSlot('activeTemporaryChannel');
  }

  async recoverTemporaryChannelForSlot(tempChannelKey) {
    const active = this[tempChannelKey];
    if (!active?.guildId || !active?.channelId) {
      return;
    }

    const guild = await this.getGuild(active.guildId).catch(() => null);
    const channel = guild
      ? guild.channels.cache.get(active.channelId) ||
        (await guild.channels.fetch(active.channelId).catch(() => null))
      : null;

    if (!channel) {
      this[tempChannelKey] = null;
      this.persistRuntimeState();
      return;
    }

    if (!channel.members || channel.members.size === 0) {
      await this.voiceChannelManager.deleteTemporaryVoiceChannel(channel);
      this[tempChannelKey] = null;
      this.persistRuntimeState();
    }
  }

  async getNotificationChannel(guildId = this.config.guildId) {
    if (!guildId) {
      return null;
    }

    const guild =
      this.client.guilds.cache.get(guildId) ||
      (await this.client.guilds.fetch(guildId).catch(() => null));
    if (!guild) {
      return null;
    }

    const channel = selectNotificationChannel({
      channels: guild.channels.cache.values(),
      preferredChannelId: this.config.notifyChannelId,
      clientUserId: this.client.user?.id,
      expectedTextType: ChannelType.GuildText
    });

    if (!channel) {
      return null;
    }

    const permissions = channel.permissionsFor(this.client.user?.id);
    if (permissions && !permissions.has(PermissionFlagsBits.SendMessages)) {
      return null;
    }

    return channel;
  }

  async getOpsAlertChannel(guildId = this.config.guildId) {
    if (!guildId) {
      return null;
    }

    const guild =
      this.client.guilds.cache.get(guildId) ||
      (await this.client.guilds.fetch(guildId).catch(() => null));
    if (!guild) {
      return null;
    }

    const preferredChannelId = this.config.opsAlertChannelId || this.config.notifyChannelId;
    const channel = selectNotificationChannel({
      channels: guild.channels.cache.values(),
      preferredChannelId,
      clientUserId: this.client.user?.id,
      expectedTextType: ChannelType.GuildText
    });

    if (!channel) {
      return null;
    }

    const permissions = channel.permissionsFor(this.client.user?.id);
    if (permissions && !permissions.has(PermissionFlagsBits.SendMessages)) {
      return null;
    }

    return channel;
  }

  async upsertMatchNotification(match, payload) {
    const channel = await this.getNotificationChannel();
    if (!channel) {
      return null;
    }

    const matchId = String(match.id);
    const existingMessageId = this.runtimeState.notificationMessagesByMatchId?.[matchId];
    let message = null;

    if (existingMessageId) {
      message = await channel.messages.fetch(existingMessageId).catch(() => null);
    }

    if (message) {
      const edited = await message.edit({ ...payload, attachments: [] });
      this.runtimeState.notificationMessagesByMatchId[matchId] = edited.id;
      this.persistRuntimeState();
      return edited;
    }

    const created = await channel.send(payload);
    this.runtimeState.notificationMessagesByMatchId[matchId] = created.id;
    this.persistRuntimeState();
    return created;
  }

  async sendDedupedNotification(key, content, ttlMs = DEFAULT_NOTIFICATION_TTL_MS) {
    if (this.hasSentNotification(key)) {
      return;
    }

    const sentMessage = await this.sendNotification(content);
    if (sentMessage) {
      this.markNotificationSent(key, ttlMs);
    }
  }

  async sendDedupedOpsAlert(key, content, ttlMs = DEFAULT_NOTIFICATION_TTL_MS) {
    const namespacedKey = `ops:${key}`;
    if (this.hasSentNotification(namespacedKey)) {
      return;
    }

    const sentMessage = await this.sendOpsAlert(content);
    if (sentMessage) {
      this.markNotificationSent(namespacedKey, ttlMs);
      return sentMessage;
    }

    this.logger.warn(`No se pudo entregar la alerta operativa ${namespacedKey}; se reintentará en la próxima ocasión.`);
    return null;
  }

  async sendNotification(content, guildId = this.config.guildId) {
    const channel = await this.getNotificationChannel(guildId);
    if (!channel) {
      return null;
    }

    const payload = typeof content === 'string' ? { content } : content;
    return channel.send(payload);
  }

  async sendOpsAlert(content, guildId = this.config.guildId) {
    const channel = await this.getOpsAlertChannel(guildId);
    if (!channel) {
      return null;
    }

    const payload = typeof content === 'string' ? { content } : content;
    return channel.send(payload);
  }

  isPlaylistOperationallyHealthy() {
    if (this.playlist.length > 0) {
      const configuredStreamsHealthy =
        this.scheduler?.getStatus?.()?.configuredStreamsHealthy ??
        this.runtimeState.missingConfiguredStreamIds.length === 0;
      return configuredStreamsHealthy !== false;
    }

    return this.configuredStreamCount === 0;
  }

  async stop() {
    this.scheduler?.stop?.();

    if (typeof this.streamEngine?.stopStreaming === 'function') {
      try {
        await this.streamEngine.stopStreaming();
      } catch (error) {
        this.logger.warn('Error al detener el streamer principal:', error);
      }
    }

    if (typeof this.streamEngine2?.stopStreaming === 'function') {
      try {
        await this.streamEngine2.stopStreaming();
      } catch (error) {
        this.logger.warn('Error al detener el streamer secundario:', error);
      }
    }

    try {
      this.persistRuntimeState();
    } catch (error) {
      this.logger.warn('No se pudo persistir el estado runtime al apagar el bot:', error);
    }

    try {
      this.client?.destroy?.();
    } catch (error) {
      this.logger.warn('No se pudo cerrar el cliente del bot de control:', error);
    }

    try {
      this.streamEngine?.client?.destroy?.();
    } catch (error) {
      this.logger.warn('No se pudo cerrar el cliente del streamer principal:', error);
    }

    try {
      this.streamEngine2?.client?.destroy?.();
    } catch (error) {
      this.logger.warn('No se pudo cerrar el cliente del streamer secundario:', error);
    }
  }

  getHealthSnapshot() {
    const schedulerStatus = this.scheduler ? this.scheduler.getStatus() : null;
    const streamStatus = this.streamEngine?.getStatus?.() || null;
    const streamStatus2 = this.streamEngine2?.getStatus?.() || null;
    const playlistHealthy = this.isPlaylistOperationallyHealthy();
    const schedulerHealthy =
      Boolean(this.client?.user) &&
      Boolean(this.streamEngine?.client?.user) &&
      Boolean(schedulerStatus?.lastRefreshAt) &&
      (
        schedulerStatus?.providerHealthy ||
        schedulerStatus?.usingMatchesCache ||
        Boolean(schedulerStatus?.lastSuccessfulMatchesRefreshAt)
      );

    const snapshot = {
      updatedAt: new Date().toISOString(),
      streamer: {
        ready: Boolean(this.streamEngine?.client?.user),
        state: streamStatus?.state || 'unknown',
        currentProfile: streamStatus?.currentProfile || streamStatus?.lastProfile || null,
        currentStreamUrl: streamStatus?.currentStreamUrl || null
      },
      bot: {
        ready: Boolean(this.client?.user),
        userTag: this.client?.user?.tag || null
      },
      playlist: {
        size: this.playlist.length || 0,
        source: this.playlistStatus.source,
        usingCache: this.playlistStatus.usingCache,
        healthy: playlistHealthy,
        requiresConfiguredStreams: this.configuredStreamCount > 0,
        configuredStreamCount: this.configuredStreamCount,
        missingConfiguredStreamCount: this.runtimeState.missingConfiguredStreamIds.length,
        fetchedAt: this.playlistStatus.fetchedAt,
        cacheFetchedAt: this.playlistStatus.cacheFetchedAt,
        lastError: this.playlistStatus.error
      },
      matches: {
        cached: this.latestMatches.length || 0,
        scheduledCount: schedulerStatus?.scheduledCount || 0,
        nextMatchId: schedulerStatus?.nextMatch?.id || null,
        lastRefreshAt: schedulerStatus?.lastRefreshAt || null
      },
      scheduler: {
        healthy: schedulerHealthy,
        scheduleHealthy: schedulerHealthy,
        reconciliationHealthy: Boolean(schedulerStatus?.lastReconciledAt || schedulerStatus?.lastRefreshAt),
        providerHealthy: schedulerStatus?.providerHealthy ?? true,
        usingMatchesCache: schedulerStatus?.usingMatchesCache ?? false,
        degraded: schedulerStatus?.degraded ?? false,
        configuredStreamsHealthy: schedulerStatus?.configuredStreamsHealthy ?? true,
        consecutiveSuspiciousEmptyRefreshes:
          schedulerStatus?.consecutiveSuspiciousEmptyRefreshes ?? 0,
        lastReconciledAt: schedulerStatus?.lastReconciledAt || null,
        missedDueRecoveries: schedulerStatus?.missedDueRecoveries ?? 0,
        nextPlannedMatch: schedulerStatus?.nextMatch
          ? {
              id: schedulerStatus.nextMatch.id,
              title: getEventTitle(schedulerStatus.nextMatch),
              homeTeam: schedulerStatus.nextMatch.homeTeam,
              awayTeam: schedulerStatus.nextMatch.awayTeam,
              utcDate: schedulerStatus.nextMatch.utcDate
            }
          : null,
        lastFailure: schedulerStatus?.lastFailure || null
      },
      automaticStream: this.automaticStreamContext
        ? {
            matchId: this.automaticStreamContext.match?.id || null,
            broadcaster: this.automaticStreamContext.broadcasterName || null,
            streamId: this.automaticStreamContext.activeCandidate?.streamId || null,
            quality: this.automaticStreamContext.activeCandidate?.quality || null,
            usingFallbackCandidate:
              Number(this.automaticStreamContext.activeCandidate?.priority || 0) > 1
          }
        : null
    };

    if (this.streamEngine2) {
      snapshot.streamer2 = {
        ready: Boolean(this.streamEngine2?.client?.user),
        state: streamStatus2?.state || 'unknown',
        currentProfile: streamStatus2?.currentProfile || streamStatus2?.lastProfile || null,
        currentStreamUrl: streamStatus2?.currentStreamUrl || null
      };
      snapshot.automaticStream2 = this.automaticStreamContext2
        ? {
            matchId: this.automaticStreamContext2.match?.id || null,
            broadcaster: this.automaticStreamContext2.broadcasterName || null,
            streamId: this.automaticStreamContext2.activeCandidate?.streamId || null,
            quality: this.automaticStreamContext2.activeCandidate?.quality || null,
            usingFallbackCandidate:
              Number(this.automaticStreamContext2.activeCandidate?.priority || 0) > 1
          }
        : null;
    }

    return snapshot;
  }
}

module.exports = BotControl;
