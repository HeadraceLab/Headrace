cmake_minimum_required(VERSION 3.20)
project(shop CXX)

set(CMAKE_CXX_STANDARD 17)

add_library(shop src/cart.cpp)
target_include_directories(shop PUBLIC include)

enable_testing()
add_executable(cart_test tests/cart_test.cpp)
target_link_libraries(cart_test shop)
add_test(NAME cart_test COMMAND cart_test)
