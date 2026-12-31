import type { Order, OrderRepository } from '../domain/order.js';

export function placeOrder(repository: OrderRepository, id: string, total: number): Order {
  const order = { id, total };
  repository.save(order);
  return order;
}
