const GUILD_VOICE_CHANNEL_TYPE = 2;

class VoiceChannelManager {
  constructor({ logger = console } = {}) {
    this.logger = logger;
  }

  async createTemporaryVoiceChannel({ guild, templateChannelId, name }) {
    if (!guild) {
      throw new Error('No se pudo determinar el servidor de Discord.');
    }

    if (!templateChannelId) {
      throw new Error(
        'Falta VOICE_TEMPLATE_CHANNEL_ID. No se puede crear un canal temporal sin canal plantilla.'
      );
    }

    const templateChannel =
      guild.channels.cache.get(templateChannelId) || (await guild.channels.fetch(templateChannelId));

    if (!templateChannel) {
      throw new Error(`No existe el canal plantilla ${templateChannelId}.`);
    }

    if (templateChannel.type !== GUILD_VOICE_CHANNEL_TYPE) {
      throw new Error('VOICE_TEMPLATE_CHANNEL_ID debe apuntar a un canal de voz.');
    }

    return templateChannel.clone({
      name: this.formatChannelName(name)
    });
  }

  async deleteTemporaryVoiceChannel(channel) {
    if (!channel) {
      return;
    }

    try {
      if (typeof channel.delete === 'function') {
        await channel.delete('Limpieza de canal temporal de streaming');
      }
    } catch (error) {
      this.logger.warn(`No se pudo borrar el canal temporal ${channel.id}: ${error.message}`);
    }
  }

  formatChannelName(name) {
    return String(name || 'Partido en directo').trim().slice(0, 100);
  }
}

module.exports = VoiceChannelManager;
