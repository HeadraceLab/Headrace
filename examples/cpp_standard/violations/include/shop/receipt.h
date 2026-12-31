// Wrong on purpose: a name that breaks the C++ naming conventions. The finding comes from C++'s built-in default
// styles, which apply with or without a rules file, so it is the same without one. What the template
// cpp_standard adds is the rules file: it writes those styles into .headrace/rules.yaml, where the project can
// change them, and in a project of several language families it writes the cpp family's rules into
// .headrace/rules.cpp.yaml.
#pragma once

#include <string>

#include "shop/cart.h"

namespace shop {

class receipt_printer {
 public:
  std::string line(const Cart& cart) const;
};

}  // namespace shop
