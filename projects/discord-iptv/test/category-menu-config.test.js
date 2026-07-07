const test = require('node:test');
const assert = require('node:assert/strict');

const {
  loadCategoryMenuConfig,
  getCategoriesForConfiguredGroup,
  getChannelsForConfiguredCategory
} = require('../src/utils/category-menu-config');

test('loadCategoryMenuConfig ordena y filtra categorías habilitadas por grupo', () => {
  const groups = loadCategoryMenuConfig(
    { categoryMenuConfigPath: '/project/config/category-menu.json' },
    {
      readFileSync() {
        return JSON.stringify({
          groups: [
            {
              groupId: 'sports',
              label: 'Deportes',
              order: 2,
              categories: [{ categoryId: '7', label: 'Champions', enabled: true, order: 2 }]
            },
            {
              groupId: 'tv',
              label: 'TV España',
              order: 1,
              categories: [{ categoryId: '5', label: 'Fútbol España', enabled: true, order: 1 }]
            },
            {
              groupId: 'disabled',
              label: 'Oculto',
              enabled: false,
              categories: [{ categoryId: '9', label: 'No visible', enabled: true }]
            }
          ]
        });
      }
    }
  );

  assert.equal(groups.length, 2);
  assert.equal(groups[0].groupId, 'tv');
  assert.equal(groups[0].categories[0].categoryId, '5');
});

test('getChannelsForConfiguredCategory devuelve canales ordenados', () => {
  const channels = getChannelsForConfiguredCategory(
    [
      { name: 'Zeta', categoryId: '5' },
      { name: 'Alfa', categoryId: '5' },
      { name: 'Beta', categoryId: '7' }
    ],
    '5'
  );

  assert.deepEqual(channels.map((item) => item.name), ['Alfa', 'Zeta']);
});

test('getChannelsForConfiguredCategory hace fallback por nombre de categoría si cambia el id', () => {
  const channels = getChannelsForConfiguredCategory(
    [
      { name: 'Telecinco HD', categoryId: '999', categoryName: 'ES| TDT ESPAÑA VIP' },
      { name: 'La 1 HD', categoryId: '999', categoryName: 'ES| TDT ESPAÑA VIP' },
      { name: 'Otro', categoryId: '100', categoryName: 'Otra categoría' }
    ],
    { categoryId: '608', label: 'ES| TDT ESPANA VIP' }
  );

  assert.deepEqual(channels.map((item) => item.name), ['La 1 HD', 'Telecinco HD']);
});

test('getCategoriesForConfiguredGroup devuelve subcategorías del grupo activo', () => {
  const categories = getCategoriesForConfiguredGroup(
    [
      {
        groupId: 'sports',
        categories: [
          { categoryId: '7', label: 'Champions' },
          { categoryId: '8', label: 'LaLiga' }
        ]
      }
    ],
    'sports'
  );

  assert.deepEqual(categories.map((item) => item.categoryId), ['7', '8']);
});
