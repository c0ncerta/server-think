/**
 * Installs a minimal mock for the 'discord.js' module in Node's require cache.
 * Call teardown() to restore the original state.
 */

const Module = require('node:module');

function createFakeEmbed() {
  const data = {};
  return {
    data,
    setTitle(v) { data.title = v; return this; },
    setColor(v) { data.color = v; return this; },
    setFooter(v) { data.footer = v; return this; },
    setDescription(v) { data.description = v; return this; },
    setAuthor(v) { data.author = v; return this; },
    setThumbnail(v) { data.thumbnail = v; return this; },
    setImage(v) { data.image = v; return this; },
    setTimestamp(v) { data.timestamp = v; return this; },
    addFields(v) { data.fields = data.fields || []; data.fields.push(v); return this; },
    toJSON() { return data; }
  };
}

function createFakeActionRow() {
  const data = { components: [] };
  return {
    addComponents(items) {
      const list = Array.isArray(items) ? items : [items];
      data.components.push(...list.map((item) => (typeof item.toJSON === 'function' ? item.toJSON() : item)));
      return this;
    },
    toJSON() { return data; }
  };
}

function createFakeButton() {
  const data = {};
  return {
    setCustomId(v) { data.custom_id = v; return this; },
    setLabel(v) { data.label = v; return this; },
    setStyle(v) { data.style = v; return this; },
    setDisabled(v) { data.disabled = v; return this; },
    toJSON() { return data; }
  };
}

function createFakeSelectMenu() {
  const data = { options: [] };
  return {
    setCustomId(v) { data.custom_id = v; return this; },
    setPlaceholder(v) { data.placeholder = v; return this; },
    setDisabled(v) { data.disabled = v; return this; },
    addOptions(items) { data.options.push(...items); return this; },
    toJSON() { return data; }
  };
}

function installDiscordMock() {
  const originalResolve = Module._resolveFilename;
  Module._resolveFilename = function (request, ...args) {
    if (request === 'discord.js') {
      return 'discord.js';
    }
    return originalResolve.call(this, request, ...args);
  };

  const originalCache = require.cache['discord.js'];
  require.cache['discord.js'] = {
    id: 'discord.js',
    filename: 'discord.js',
    loaded: true,
    exports: {
      EmbedBuilder: function () { return createFakeEmbed(); },
      AttachmentBuilder: function (file, options) {
        return { file, name: options?.name || null };
      },
      ActionRowBuilder: function () { return createFakeActionRow(); },
      ButtonBuilder: function () { return createFakeButton(); },
      ButtonStyle: { Primary: 1, Secondary: 2 },
      StringSelectMenuBuilder: function () { return createFakeSelectMenu(); },
      ChannelType: { GuildText: 0, GuildVoice: 2 },
      Client: function () { return {}; },
      GatewayIntentBits: { Guilds: 1, GuildVoiceStates: 128 },
      MessageFlags: { Ephemeral: 64 },
      PermissionFlagsBits: { SendMessages: 2048n }
    }
  };

  return {
    createFakeEmbed,
    teardown() {
      Module._resolveFilename = originalResolve;
      if (originalCache) {
        require.cache['discord.js'] = originalCache;
      } else {
        delete require.cache['discord.js'];
      }
    }
  };
}

module.exports = { installDiscordMock, createFakeEmbed };
