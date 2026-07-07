function getDiscord() {
  return require('discord.js');
}

const {
  getCategoriesForConfiguredGroup,
  getChannelsForConfiguredCategory
} = require('../utils/category-menu-config');

const QUICK_ACCESS_MESSAGE_MARKER = 'Acceso rápido IPTV';
const QUICK_ACCESS_GROUP_BUTTON_PREFIX = 'quick-access-group:';
const QUICK_ACCESS_CHANNEL_PAGE_BUTTON_PREFIX = 'quick-access-channel-page:';
const QUICK_ACCESS_CATEGORY_SELECT_ID = 'quick-access-category';
const QUICK_ACCESS_CHANNEL_SELECT_ID = 'quick-access-channel';
const MAX_GROUP_BUTTONS_PER_ROW = 5;
const MAX_CATEGORY_OPTIONS = 25;
const MAX_CHANNEL_OPTIONS = 25;

function getManagedMessageMarker(message) {
  const footerText = message?.embeds?.[0]?.footer?.text;
  return typeof footerText === 'string' ? footerText : '';
}

function getValidSelectedGroupId(groups, selectedGroupId) {
  if (!Array.isArray(groups) || groups.length === 0) {
    return null;
  }

  if (selectedGroupId && groups.some((entry) => entry.groupId === selectedGroupId)) {
    return selectedGroupId;
  }

  return groups[0].groupId;
}

function getValidSelectedCategoryId(categories, selectedCategoryId) {
  if (!Array.isArray(categories) || categories.length === 0) {
    return null;
  }

  if (selectedCategoryId && categories.some((entry) => entry.categoryId === selectedCategoryId)) {
    return selectedCategoryId;
  }

  return categories[0].categoryId;
}

function chunk(items, size) {
  const result = [];

  for (let index = 0; index < items.length; index += size) {
    result.push(items.slice(index, index + size));
  }

  return result;
}

function buildGroupButtons(groups, selectedGroupId) {
  const { ActionRowBuilder, ButtonBuilder, ButtonStyle } = getDiscord();

  return chunk(groups, MAX_GROUP_BUTTONS_PER_ROW).map((groupChunk) =>
    new ActionRowBuilder().addComponents(
      groupChunk.map((group) =>
        new ButtonBuilder()
          .setCustomId(`${QUICK_ACCESS_GROUP_BUTTON_PREFIX}${group.groupId}`)
          .setLabel(group.label.slice(0, 80))
          .setStyle(group.groupId === selectedGroupId ? ButtonStyle.Primary : ButtonStyle.Secondary)
      )
    )
  );
}

function buildCategoryOptions(categories, playlist, selectedCategoryId) {
  return categories.slice(0, MAX_CATEGORY_OPTIONS).map((category) => {
    const channelCount = getChannelsForConfiguredCategory(playlist, category).length;
    return {
      label: `${category.label}`.slice(0, 100),
      description: `${channelCount} canales disponibles`.slice(0, 100),
      value: category.categoryId,
      default: category.categoryId === selectedCategoryId
    };
  });
}

function buildEmptyCategoryOptions() {
  return [
    {
      label: 'Sin categorías configuradas',
      description: 'Configura category-menu.json para activar este menú',
      value: '__empty_category__'
    }
  ];
}

function buildChannelOptions(channels) {
  return channels.slice(0, MAX_CHANNEL_OPTIONS).map((channel) => ({
    label: String(channel.name).slice(0, 100),
    description: `streamId ${channel.streamId}`.slice(0, 100),
    value: String(channel.streamId).slice(0, 100)
  }));
}

function buildChannelPaginationRow(currentPage, totalChannels) {
  const { ActionRowBuilder, ButtonBuilder, ButtonStyle } = getDiscord();
  const totalPages = Math.max(1, Math.ceil(totalChannels / MAX_CHANNEL_OPTIONS));

  return new ActionRowBuilder().addComponents(
    new ButtonBuilder()
      .setCustomId(`${QUICK_ACCESS_CHANNEL_PAGE_BUTTON_PREFIX}prev`)
      .setLabel('Anterior')
      .setStyle(ButtonStyle.Secondary)
      .setDisabled(currentPage <= 0),
    new ButtonBuilder()
      .setCustomId(`${QUICK_ACCESS_CHANNEL_PAGE_BUTTON_PREFIX}next`)
      .setLabel('Siguiente')
      .setStyle(ButtonStyle.Secondary)
      .setDisabled(currentPage >= totalPages - 1)
  );
}

function buildQuickAccessMessagePayload({
  groups,
  playlist,
  selectedGroupId,
  selectedCategoryId,
  page = 0
}) {
  const {
    ActionRowBuilder,
    EmbedBuilder,
    StringSelectMenuBuilder
  } = getDiscord();

  const validSelectedGroupId = getValidSelectedGroupId(groups, selectedGroupId);
  const categories = getCategoriesForConfiguredGroup(groups, validSelectedGroupId);
  const validSelectedCategoryId = getValidSelectedCategoryId(categories, selectedCategoryId);
  const selectedCategory = categories.find((entry) => entry.categoryId === validSelectedCategoryId) || null;
  const availableChannels = validSelectedCategoryId
    ? getChannelsForConfiguredCategory(
        playlist,
        selectedCategory || { categoryId: validSelectedCategoryId }
      )
    : [];
  const selectedGroup = groups.find((entry) => entry.groupId === validSelectedGroupId) || null;
  const totalPages = Math.max(1, Math.ceil(availableChannels.length / MAX_CHANNEL_OPTIONS));
  const validPage = Math.min(Math.max(page, 0), totalPages - 1);
  const displayedChannels = availableChannels.slice(
    validPage * MAX_CHANNEL_OPTIONS,
    validPage * MAX_CHANNEL_OPTIONS + MAX_CHANNEL_OPTIONS
  );
  const embed = new EmbedBuilder()
    .setColor(0x3498db)
    .setTitle('Acceso rápido IPTV')
    .setDescription(
      selectedCategory
        ? [
            'Selecciona arriba un grupo, luego una subcategoría y finalmente un canal para iniciar el stream directamente.',
            selectedGroup ? `Grupo actual: **${selectedGroup.label}**` : null,
            `Categoría actual: **${selectedCategory.label}**`,
            `Canales disponibles: **${availableChannels.length}**${
              availableChannels.length > MAX_CHANNEL_OPTIONS
                ? ` (página ${validPage + 1}/${totalPages}, mostrando ${displayedChannels.length})`
                : ''
            }`
          ]
            .filter(Boolean)
            .join('\n')
        : 'No hay categorías rápidas configuradas todavía.'
    )
    .setFooter({ text: QUICK_ACCESS_MESSAGE_MARKER });

  const categoryMenu = new StringSelectMenuBuilder()
    .setCustomId(QUICK_ACCESS_CATEGORY_SELECT_ID)
    .setPlaceholder(
      categories.length > 0
        ? 'Selecciona una categoría'
        : 'No hay categorías configuradas'
    )
    .setDisabled(categories.length === 0)
    .addOptions(
      categories.length > 0
        ? buildCategoryOptions(categories, playlist, validSelectedCategoryId)
        : buildEmptyCategoryOptions()
    );

  const channelMenu = new StringSelectMenuBuilder()
    .setCustomId(QUICK_ACCESS_CHANNEL_SELECT_ID)
    .setPlaceholder(
      availableChannels.length > 0
        ? 'Selecciona un canal'
        : selectedCategory
          ? 'No hay canales en esta categoría'
          : 'Selecciona antes una categoría'
    )
    .setDisabled(availableChannels.length === 0);

  if (displayedChannels.length > 0) {
    channelMenu.addOptions(buildChannelOptions(displayedChannels));
  } else {
    channelMenu.addOptions([
      {
        label: 'Sin canales disponibles',
        description: 'No hay canales para esta categoría ahora mismo',
        value: '__empty__'
      }
    ]);
  }

  return {
    embeds: [embed],
    components: [
      ...buildGroupButtons(groups, validSelectedGroupId),
      new ActionRowBuilder().addComponents(categoryMenu),
      new ActionRowBuilder().addComponents(channelMenu),
      ...(availableChannels.length > MAX_CHANNEL_OPTIONS
        ? [buildChannelPaginationRow(validPage, availableChannels.length)]
        : [])
    ],
    selectedGroupId: validSelectedGroupId,
    selectedCategoryId: validSelectedCategoryId,
    page: validPage
  };
}

module.exports = {
  QUICK_ACCESS_MESSAGE_MARKER,
  QUICK_ACCESS_GROUP_BUTTON_PREFIX,
  QUICK_ACCESS_CHANNEL_PAGE_BUTTON_PREFIX,
  QUICK_ACCESS_CATEGORY_SELECT_ID,
  QUICK_ACCESS_CHANNEL_SELECT_ID,
  getManagedMessageMarker,
  buildQuickAccessMessagePayload
};
