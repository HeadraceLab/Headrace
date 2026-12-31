import type { Order, OrderRepository } from '../domain/order.js';

export class MemoryOrderRepository implements OrderRepository {
  private readonly orders: Order[] = [];

  save(order: Order): void {
    this.orders.push(order);
  }

  all(): Order[] {
    return [...this.orders];
  }
}
