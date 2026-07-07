const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const { readJsonFileSyncRecovering } = require('../src/utils/persistent-json');

test('readJsonFileSyncRecovering archiva JSON corrupto y devuelve fallback', () => {
  const tempDir = fs.mkdtempSync(path.join(os.tmpdir(), 'persistent-json-'));
  const filePath = path.join(tempDir, 'runtime-state.json');
  const warnings = [];

  fs.writeFileSync(filePath, '{ invalid json', 'utf8');

  const result = readJsonFileSyncRecovering(filePath, {
    fallbackValue: { ok: true },
    logger: {
      warn(message) {
        warnings.push(message);
      }
    }
  });

  assert.deepEqual(result, { ok: true });
  assert.equal(fs.existsSync(filePath), false);
  assert.equal(
    fs.readdirSync(tempDir).some((entry) => entry.startsWith('runtime-state.json.corrupt.')),
    true
  );
  assert.match(warnings[0], /JSON persistido corrupto/);
});
