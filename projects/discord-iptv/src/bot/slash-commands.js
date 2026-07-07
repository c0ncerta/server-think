function getSlashCommandSpecs() {
  return [
    { name: 'status', description: 'Muestra el estado actual del bot.' },
    { name: 'agenda', description: 'Muestra la agenda automática planificada por el bot.' },
    { name: 'reconcile', description: 'Fuerza una reconciliación del scheduler sin reiniciar el bot.' },
    {
      name: 'channels',
      description: 'Lista canales Xtream disponibles.',
      options: [
        {
          type: 'integer',
          name: 'pagina',
          description: 'Página a mostrar.',
          required: false,
          minValue: 1
        }
      ]
    },
    {
      name: 'stream',
      description: 'Emite un canal Xtream en tu canal de voz actual.',
      options: [
        {
          type: 'string',
          name: 'canal',
          description: 'Nombre del canal Xtream.',
          required: true,
          autocomplete: true
        }
      ]
    },
    {
      name: 'streammatch',
      description: 'Crea un canal temporal y emite el canal Xtream ahí.',
      options: [
        {
          type: 'string',
          name: 'canal',
          description: 'Nombre del canal Xtream.',
          required: true,
          autocomplete: true
        }
      ]
    },
    {
      name: 'backups',
      description: 'Muestra los backups configurados por broadcaster.',
      options: [
        {
          type: 'string',
          name: 'broadcaster',
          description: 'Filtra por nombre de broadcaster.',
          required: false
        }
      ]
    },
    {
      name: 'streamid',
      description: 'Emite un canal Xtream por streamId en tu canal de voz actual.',
      options: [
        {
          type: 'string',
          name: 'stream_id',
          description: 'streamId de Xtream.',
          required: true
        }
      ]
    },
    {
      name: 'streammatchid',
      description: 'Crea un canal temporal y emite por streamId.',
      options: [
        {
          type: 'string',
          name: 'stream_id',
          description: 'streamId de Xtream.',
          required: true
        }
      ]
    },
    {
      name: 'streamid2',
      description: 'Emite por streamId usando la cuenta secundaria en tu canal de voz actual.',
      options: [
        {
          type: 'string',
          name: 'stream_id',
          description: 'streamId de Xtream.',
          required: true
        }
      ]
    },
    { name: 'stop', description: 'Detiene el stream actual.' },
    { name: 'stop2', description: 'Detiene solo el stream de la cuenta secundaria.' },
    { name: 'secondary', description: 'Activa o desactiva el streamer secundario (720p).' }
  ];
}

function buildSlashCommands() {
  const { SlashCommandBuilder } = require('discord.js');

  return getSlashCommandSpecs().map((spec) => {
    const builder = new SlashCommandBuilder()
      .setName(spec.name)
      .setDescription(spec.description);

    for (const option of spec.options || []) {
      if (option.type === 'integer') {
        builder.addIntegerOption((current) => {
          current
            .setName(option.name)
            .setDescription(option.description)
            .setRequired(Boolean(option.required));

          if (typeof option.minValue === 'number') {
            current.setMinValue(option.minValue);
          }

          return current;
        });
      }

      if (option.type === 'string') {
        builder.addStringOption((current) => {
          current
            .setName(option.name)
            .setDescription(option.description)
            .setRequired(Boolean(option.required));

          if (option.autocomplete) {
            current.setAutocomplete(true);
          }

          return current;
        });
      }
    }

    return builder;
  });
}

function memberHasRole(member, authorizedRoleId) {
  if (!member || !authorizedRoleId) {
    return false;
  }

  const memberRoles = member.roles;
  if (!memberRoles) {
    return false;
  }

  if (memberRoles.cache && typeof memberRoles.cache.has === 'function') {
    return memberRoles.cache.has(authorizedRoleId);
  }

  if (Array.isArray(memberRoles)) {
    return memberRoles.includes(authorizedRoleId);
  }

  if (Array.isArray(memberRoles._roles)) {
    return memberRoles._roles.includes(authorizedRoleId);
  }

  return false;
}

function formatAutocompleteLabel(channel) {
  const suffix = ` [id: ${channel.streamId}]`;
  const baseName = String(channel?.name || '').trim();
  const fullLabel = `${baseName}${suffix}`;

  if (fullLabel.length <= 100) {
    return fullLabel;
  }

  const availableNameLength = Math.max(1, 100 - suffix.length - 1);
  return `${baseName.slice(0, availableNameLength).trimEnd()}…${suffix}`.slice(0, 100);
}

function formatAutocompleteValue(channel) {
  return String(channel?.streamId || '').trim().slice(0, 100);
}

function getChannelAutocompleteChoices(playlist, query, limit = 25) {
  const normalizedQuery = String(query || '').toLowerCase().trim();
  const channels = Array.isArray(playlist) ? playlist : [];

  return channels
    .filter((channel) => {
      if (!normalizedQuery) {
        return true;
      }

      return channel.name.toLowerCase().includes(normalizedQuery);
    })
    .slice(0, limit)
    .map((channel) => ({
      name: formatAutocompleteLabel(channel),
      value: formatAutocompleteValue(channel)
    }));
}

module.exports = {
  getSlashCommandSpecs,
  buildSlashCommands,
  memberHasRole,
  getChannelAutocompleteChoices,
  formatAutocompleteLabel,
  formatAutocompleteValue
};
