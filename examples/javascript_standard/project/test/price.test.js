import assert from 'node:assert';
import { test } from 'node:test';

import { withVat } from '../src/price.js';

test('withVat adds a quarter', () => {
  assert.strictEqual(withVat(8), 10);
});
