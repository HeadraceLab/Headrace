#include "shop/cart.h"

#include <numeric>

namespace shop {

void Cart::addItem(int cents) {
  prices_.push_back(cents);
}

int Cart::total() const {
  return std::accumulate(prices_.begin(), prices_.end(), 0) * (100 + kVatPercent) / 100;
}

}  // namespace shop
