import { MemoryOrderRepository } from '../infrastructure/memoryOrderRepository.js';

export function invoiceTotal(): number {
  return new MemoryOrderRepository().all().reduce((sum, order) => sum + order.total, 0);
}
