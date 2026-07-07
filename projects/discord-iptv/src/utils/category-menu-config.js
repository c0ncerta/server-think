const fs = require('node:fs');

function normalizeCategoryLabel(value) {
  return String(value || '')
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, ' ')
    .trim()
    .replace(/\s+/g, ' ');
}

function normalizeCategoryEntry(entry, index) {
  if (!entry || !entry.categoryId) {
    return null;
  }

  return {
    categoryId: String(entry.categoryId).trim(),
    label: String(entry.label || entry.categoryId).trim(),
    enabled: entry.enabled !== false,
    order: Number.isFinite(Number(entry.order)) ? Number(entry.order) : index + 1
  };
}

function sortByOrderAndLabel(left, right) {
  return left.order - right.order || left.label.localeCompare(right.label, 'es');
}

function buildLegacyGroup(parsed) {
  const entries = Array.isArray(parsed) ? parsed : parsed?.categories;

  if (!Array.isArray(entries)) {
    throw new Error(
      'La configuración del menú de categorías debe contener "groups" o una lista legacy "categories".'
    );
  }

  const categories = entries
    .map(normalizeCategoryEntry)
    .filter((entry) => entry && entry.enabled)
    .sort(sortByOrderAndLabel);

  return [
    {
      groupId: 'general',
      label: 'Categorías',
      enabled: true,
      order: 1,
      categories
    }
  ];
}

function loadCategoryMenuConfig(config, fsModule = fs) {
  const raw = fsModule.readFileSync(config.categoryMenuConfigPath, 'utf8');
  const parsed = JSON.parse(raw);
  const rawGroups = parsed?.groups;

  if (!Array.isArray(rawGroups)) {
    return buildLegacyGroup(parsed);
  }

  return rawGroups
    .map((group, index) => {
      if (!group || !group.groupId) {
        return null;
      }

      return {
        groupId: String(group.groupId).trim(),
        label: String(group.label || group.groupId).trim(),
        enabled: group.enabled !== false,
        order: Number.isFinite(Number(group.order)) ? Number(group.order) : index + 1,
        categories: (Array.isArray(group.categories) ? group.categories : [])
          .map(normalizeCategoryEntry)
          .filter((entry) => entry && entry.enabled)
          .sort(sortByOrderAndLabel)
      };
    })
    .filter((group) => group && group.enabled && group.categories.length > 0)
    .sort(sortByOrderAndLabel);
}

function getCategoriesForConfiguredGroup(groups, groupId) {
  const selectedGroup = (Array.isArray(groups) ? groups : []).find(
    (group) => String(group.groupId) === String(groupId)
  );

  return selectedGroup?.categories || [];
}

function sortChannelsByName(channels) {
  return channels.sort((left, right) => left.name.localeCompare(right.name, 'es'));
}

function getChannelsForConfiguredCategory(playlist, categoryEntryOrId) {
  const channels = Array.isArray(playlist) ? playlist : [];
  const categoryId =
    typeof categoryEntryOrId === 'object' && categoryEntryOrId !== null
      ? String(categoryEntryOrId.categoryId || '').trim()
      : String(categoryEntryOrId || '').trim();
  const configuredLabel =
    typeof categoryEntryOrId === 'object' && categoryEntryOrId !== null
      ? normalizeCategoryLabel(categoryEntryOrId.label || '')
      : '';

  const exactIdMatches = channels.filter(
    (channel) => String(channel.categoryId || '').trim() === categoryId
  );

  if (exactIdMatches.length > 0 || !configuredLabel) {
    return sortChannelsByName(exactIdMatches);
  }

  const exactLabelMatches = channels.filter(
    (channel) => normalizeCategoryLabel(channel.categoryName || '') === configuredLabel
  );

  if (exactLabelMatches.length > 0) {
    return sortChannelsByName(exactLabelMatches);
  }

  const fuzzyLabelMatches = channels.filter((channel) => {
    const channelLabel = normalizeCategoryLabel(channel.categoryName || '');
    return (
      channelLabel &&
      (channelLabel.includes(configuredLabel) || configuredLabel.includes(channelLabel))
    );
  });

  return sortChannelsByName(fuzzyLabelMatches);
}

module.exports = {
  loadCategoryMenuConfig,
  getCategoriesForConfiguredGroup,
  getChannelsForConfiguredCategory
};
