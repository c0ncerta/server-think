const test = require('node:test');
const assert = require('node:assert/strict');

const { installDiscordMock } = require('../test-support/discord-mock');

test('buildQuickAccessMessagePayload crea botones de grupo y filtra canales por subcategoría', (t) => {
  const { teardown } = installDiscordMock();
  t.after(teardown);

  // Clear cache so the module picks up the mock
  const menuPath = require.resolve('../src/bot/category-menu');
  delete require.cache[menuPath];
  const {
    QUICK_ACCESS_GROUP_BUTTON_PREFIX,
    QUICK_ACCESS_CATEGORY_SELECT_ID,
    QUICK_ACCESS_CHANNEL_SELECT_ID,
    buildQuickAccessMessagePayload
  } = require('../src/bot/category-menu');

  const payload = buildQuickAccessMessagePayload({
    groups: [
      {
        groupId: 'sports',
        label: 'Deportes',
        categories: [
          { categoryId: '5', label: 'Fútbol España', enabled: true, order: 1 },
          { categoryId: '7', label: 'Champions', enabled: true, order: 2 }
        ]
      }
    ],
    playlist: [
      { name: 'DAZN LaLiga', streamId: '100', categoryId: '5' },
      { name: 'Movistar Liga de Campeones', streamId: '200', categoryId: '7' }
    ],
    selectedGroupId: 'sports',
    selectedCategoryId: '7'
  });

  assert.equal(payload.selectedGroupId, 'sports');
  assert.equal(payload.selectedCategoryId, '7');
  assert.equal(payload.components.length, 3);
  const buttonRow = payload.components[0].toJSON();
  const categoryRow = payload.components[1].toJSON();
  const channelRow = payload.components[2].toJSON();
  assert.equal(buttonRow.components[0].custom_id, `${QUICK_ACCESS_GROUP_BUTTON_PREFIX}sports`);
  assert.equal(categoryRow.components[0].custom_id, QUICK_ACCESS_CATEGORY_SELECT_ID);
  assert.equal(channelRow.components[0].custom_id, QUICK_ACCESS_CHANNEL_SELECT_ID);
  assert.equal(channelRow.components[0].options.length, 1);
  assert.equal(channelRow.components[0].options[0].value, '200');
});

test('buildQuickAccessMessagePayload encuentra canales aunque Xtream cambie el categoryId', (t) => {
  const { teardown } = installDiscordMock();
  t.after(teardown);

  const menuPath = require.resolve('../src/bot/category-menu');
  delete require.cache[menuPath];
  const { buildQuickAccessMessagePayload } = require('../src/bot/category-menu');

  const payload = buildQuickAccessMessagePayload({
    groups: [
      {
        groupId: 'tv',
        label: 'TV España',
        categories: [{ categoryId: '608', label: 'ES| TDT ESPANA VIP', enabled: true, order: 1 }]
      }
    ],
    playlist: [
      { name: 'Telecinco HD', streamId: '840232', categoryId: '999', categoryName: 'ES| TDT ESPAÑA VIP' }
    ],
    selectedGroupId: 'tv',
    selectedCategoryId: '608'
  });

  const categoryRow = payload.components[1].toJSON();
  const channelRow = payload.components[2].toJSON();

  assert.match(categoryRow.components[0].options[0].description, /1 canales disponibles/);
  assert.equal(channelRow.components[0].options[0].value, '840232');
});

test('buildQuickAccessMessagePayload añade paginación si la subcategoría supera 25 canales', (t) => {
  const { teardown } = installDiscordMock();
  t.after(teardown);

  const menuPath = require.resolve('../src/bot/category-menu');
  delete require.cache[menuPath];
  const {
    QUICK_ACCESS_CHANNEL_PAGE_BUTTON_PREFIX,
    buildQuickAccessMessagePayload
  } = require('../src/bot/category-menu');

  const payload = buildQuickAccessMessagePayload({
    groups: [
      {
        groupId: 'sports',
        label: 'Deportes',
        categories: [{ categoryId: '5', label: 'Fútbol España', enabled: true, order: 1 }]
      }
    ],
    playlist: Array.from({ length: 30 }, (_, index) => ({
      name: `Canal ${index}`,
      streamId: String(index),
      categoryId: '5'
    })),
    selectedGroupId: 'sports',
    selectedCategoryId: '5',
    page: 1
  });

  assert.equal(payload.page, 1);
  assert.equal(payload.components.length, 4);
  const paginationRow = payload.components[3].toJSON();
  assert.equal(
    paginationRow.components[0].custom_id,
    `${QUICK_ACCESS_CHANNEL_PAGE_BUTTON_PREFIX}prev`
  );
});
