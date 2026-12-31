import assert from 'node:assert';
import { test } from 'node:test';

import { Cart } from '../src/cart.js';

test('total adds the prices with VAT', () => {
  const cart = new Cart();
  cart.add('tea', 4);
  assert.strictEqual(cart.total(), 5);
});
