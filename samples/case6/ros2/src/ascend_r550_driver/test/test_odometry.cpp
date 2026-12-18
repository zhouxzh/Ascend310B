#include "fixtures.hpp"
#include "ascend_r550_driver/odometry.hpp"
#include <cmath>

int main() {
  using namespace std::chrono_literals;
  r550::Odometry o;
  auto s = r550::decode(moving).value();
  r550::Time t{};
  o.update(s, t);
  CHECK(o.x == 0 && o.yaw == 0);
  o.update(s, t += 100ms);
  CHECK(std::abs(o.x - .05 * std::cos(.025)) < 1e-10);
  CHECK(std::abs(o.y + .05 * std::sin(.025)) < 1e-10);
  CHECK(o.yaw == -.05);
  o.update(s, t += 151ms);
  o.update(s, t);
  o.update(s, t -= 1ms);
  CHECK(o.yaw == -.05);
  o.left_scale = 2;
  o.linear_scale = .8;
  s.wz = .5;
  o.update(s, t += 50ms);
  CHECK(o.vx == .4 && o.wz == 1 && std::abs(o.yaw) < 1e-10);
}
