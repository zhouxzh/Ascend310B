#include "ascend_r550_driver/odometry.hpp"
#include <cmath>

namespace r550 {
void Odometry::update(const Status &s, Time now) {
  vx = linear_scale * s.vx;
  wz = (s.wz >= 0 ? left_scale : right_scale) * s.wz;
  auto last = previous;
  previous = now;
  if (!last || now <= *last || now - *last > std::chrono::milliseconds(150)) return;
  const double dt = std::chrono::duration<double>(now - *last).count();
  const double mid = yaw + wz * dt / 2;
  x += vx * dt * std::cos(mid);
  y += vx * dt * std::sin(mid);
  yaw = std::remainder(yaw + wz * dt, 2 * std::acos(-1.));
}
}  // namespace r550
