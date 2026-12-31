import assert from 'node:assert';
import { test } from 'node:test';

import { placeOrder } from '../src/application/placeOrder.js';
import { MemoryOrderRepository } from '../src/infrastructure/memoryOrderRepository.js';

test('a placed order is saved', () => {
  const repository = new MemoryOrderRepository();
  placeOrder(repository, 'o-1', 10);
  assert.strictEqual(repository.all().length, 1);
});
