#pragma once

#include <vector>

namespace shop {

constexpr int kVatPercent = 25;

class Cart {
 public:
  void addItem(int cents);
  int total() const;

 private:
  std::vector<int> prices_;
};

}  // namespace shop
