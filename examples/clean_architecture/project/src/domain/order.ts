export interface Order {
  id: string;
  total: number;
}

export interface OrderRepository {
  save(order: Order): void;
  all(): Order[];
}
