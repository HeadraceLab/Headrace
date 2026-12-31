#include <cassert>

#include "shop/cart.h"

int main() {
  shop::Cart cart;
  cart.addItem(40);
  cart.addItem(40);
  assert(cart.total() == 100);
  return 0;
}
