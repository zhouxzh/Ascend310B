#include "fixtures.hpp"
#include "ascend_r550_driver/command_guard.hpp"
#include <cmath>
using namespace r550;

int main() {
  static_assert(recoverable_navigation_fault(Reason::overspeed));
  static_assert(!recoverable_navigation_fault(Reason::stopped));
  static_assert(!recoverable_navigation_fault(Reason::disabled));
  static_assert(!recoverable_navigation_fault(Reason::invalid));
  NavigationGyroGuard gyro;
  const Time t{};
  CHECK(!gyro.exceeded(.86,t));
  CHECK(!gyro.exceeded(.87,t+std::chrono::milliseconds(399)));
  CHECK(gyro.exceeded(.86,t+std::chrono::milliseconds(400)));
  CHECK(!gyro.exceeded(.75,t+std::chrono::milliseconds(401)));
  CHECK(!gyro.exceeded(-.754,t+std::chrono::milliseconds(402)));
  CHECK(!gyro.exceeded(.8233,t+std::chrono::milliseconds(403)));
  CHECK(gyro.exceeded(1.0,t+std::chrono::milliseconds(404)));
  gyro.reset();
  CHECK(!gyro.exceeded(.74,t,true));
  CHECK(!gyro.exceeded(.92,t+std::chrono::milliseconds(1),true));
  CHECK(gyro.exceeded(.92,t+std::chrono::milliseconds(401),true));
  CHECK(gyro.exceeded(1.05,t,true));
  static_assert(navigation_allowed({.07,.22}) && navigation_allowed({-.05,-.22}));
  static_assert(navigation_allowed({.09,.30}) && navigation_allowed({-.07,-.30}));
  static_assert(navigation_allowed({.10,.401}) && navigation_allowed({-.08,-.401}));
  static_assert(!navigation_allowed({.101,0}) && !navigation_allowed({-.081,0}));
  static_assert(!navigation_allowed({.07,.402}) && !navigation_allowed({-.05,-.402}));
  static_assert(!navigation_allowed({0,.2}) && navigation_allowed({}));
  static_assert(depth_navigation_allowed({0,.25}) && depth_navigation_allowed({.05,.30}));
  static_assert(depth_navigation_allowed({.10,.401}));
  static_assert(!depth_navigation_allowed({-.001,0}) && !depth_navigation_allowed({.101,.4}));
  static_assert(!depth_navigation_allowed({.05,.402}));
  CHECK(encode({}) == zero);
  CHECK(encode({.5}) == forward);
  CHECK(encode({-.5}) == CommandFrame{0x7b,0,0,0xfe,12,0,0,0,0,0x89,0x7d});
  CHECK(encode({0,.5}) == CommandFrame{0x7b,0,0,0,0,0,0,1,0xf4,0x8e,0x7d});
  CHECK(encode({0,-.5}) == CommandFrame{0x7b,0,0,0,0,0,0,0xfe,12,0x89,0x7d});
  CHECK(encode({-.5009}) == encode({-.5}));
  CHECK(encode({-32.768,32.767}));
  CHECK(!encode({-32.769}) && !encode({0,32.768}));
  CHECK(!encode({NAN}) && !encode({0,INFINITY}) && !encode({0,0,NAN}));
  CHECK(!encode({0,0,1}) && !encode({0,0,0,1}) &&
        !encode({0,0,0,0,1}) && !encode({0,0,0,0,0,1}));
  auto s = decode(idle).value();
  CHECK(!s.stop_flag && !s.vx && !s.vy && !s.wz && s.volts == 12);
  s = decode(moving).value();
  CHECK(s.raw == moving && s.vx == .5 && s.vy == -.001 && s.wz == -.5);
  CHECK(s.volts == 12.345 && s.accel[0] == -32768/1671.84 &&
        s.accel[1] == 32767/1671.84 && s.accel[2] == 16384/1671.84);
  CHECK(s.gyro[0] == -.00026644 && s.gyro[1] == .00026644 &&
        s.gyro[2] == 0x7b7d * .00026644);
  s = decode(disabled).value();
  CHECK(s.stop_flag && s.vx == -.5 && s.wz == .5 && s.volts == 11.25);

  Parser p;
  for (int x : {0,1,2,0x7c,0,0,0,0,0,0x7c,0x7f}) CHECK(!p.push(x));
  CHECK(p.counters().auxiliary == 1 && p.counters().discarded == 3);
  auto feed = [&](const StatusFrame &f, bool good) {
    for (size_t i = 0; i < f.size(); ++i) {
      auto out = p.push(f[i]);
      CHECK(bool(out) == (good && i == 23));
      if (out) CHECK(out->raw == f);
    }
  };
  auto bad = idle;
  bad[22] ^= 1;
  feed(bad, false);
  CHECK(p.counters().bad_bcc == 1);
  bad[23] = 0;
  feed(bad, false);
  CHECK(p.counters().bad_tail == 1);
  for (size_t cut = 1; cut < 24; ++cut) {
    for (size_t i = 0; i < cut; ++i) CHECK(!p.push(moving[i]));
    feed(idle, true);
  }
  feed(moving, true);
  feed(disabled, true);
  CHECK(p.counters().valid == 25);
}
