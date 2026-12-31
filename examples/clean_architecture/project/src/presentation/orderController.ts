import { placeOrder } from '../application/placeOrder.js';
import { MemoryOrderRepository } from '../infrastructure/memoryOrderRepository.js';

const repository = new MemoryOrderRepository();

export function postOrder(body: { id: string; total: number }): string {
  return placeOrder(repository, body.id, body.total).id;
}
