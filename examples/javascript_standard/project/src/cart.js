import { withVat } from './price.js';

export class Cart {
  constructor() {
    this.items = [];
  }

  add(name, price) {
    this.items.push({ name, price });
  }

  total() {
    return withVat(this.items.reduce((sum, item) => sum + item.price, 0));
  }
}
