#pragma once
#include "ascend_r550_driver/command_guard.hpp"

namespace r550 {
struct Odometry {
  double linear_scale{1}, left_scale{1}, right_scale{1};
  double x{}, y{}, yaw{}, vx{}, wz{};
  std::optional<Time> previous;
  void update(const Status &s, Time now);
};
}  // namespace r550
