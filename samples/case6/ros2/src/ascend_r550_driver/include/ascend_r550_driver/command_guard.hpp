#pragma once
#include "ascend_r550_driver/protocol.hpp"
#include <chrono>

namespace r550 {
using Clock = std::chrono::steady_clock;
using Time = Clock::time_point;
enum class Reason { waiting, enabled, stopped, stale_feedback, stale_command,
                    disabled, invalid, sources, disconnected, overspeed, stale_scan, sensor_hold };

constexpr bool recoverable_navigation_fault(Reason reason) {
  return reason == Reason::stale_command || reason == Reason::stale_feedback ||
         reason == Reason::overspeed || reason == Reason::stale_scan ||
         reason == Reason::sensor_hold;
}

// Brief gyro peaks on this chassis are common at starts and reversals.
// A sustained excursion still stops the vehicle; a large peak stops immediately.
class NavigationGyroGuard {
 public:
  bool exceeded(double rate, Time now, bool depth_observation = false) {
    const double magnitude = rate < 0 ? -rate : rate;
    const double immediate_limit = depth_observation ? 1.05 : 1.0;
    const double sustained_limit = depth_observation ? .90 : .85;
    if (!(magnitude < immediate_limit)) return true;
    if (magnitude < sustained_limit) {
      since_.reset();
      return false;
    }
    if (!since_) since_ = now;
    return now - *since_ >= std::chrono::milliseconds(400);
  }
  void reset() { since_.reset(); }
 private:
  std::optional<Time> since_;
};

// Independent limits on incoming navigation commands, before serial encoding.
inline constexpr double navigation_yaw_limit = .401;
constexpr bool navigation_allowed(Velocity v) {
  return v.vx >= -.08 && v.vx <= .10 &&
         v.wz >= -navigation_yaw_limit && v.wz <= navigation_yaw_limit &&
         (v.vx != 0 || v.wz == 0);
}

// Forward-facing depth camera cannot observe blind reverse motion. Rotation
// is checked against the local map and camera by the navigation stack.
constexpr bool depth_navigation_allowed(Velocity v) {
  return v.vx >= 0 && v.vx <= .10 &&
         v.wz >= -navigation_yaw_limit && v.wz <= navigation_yaw_limit;
}

class CommandGuard {
 public:
  void feedback(const Status &s, Time now);
  void reject_sample() { stationary_ = 0; }
  bool enable(unsigned sources, Time now);
  bool clear_fault(Time now);
  // The chassis has a measurable start latency after a nonzero command.
  // Three zero frames alone are not enough: stay in the neutral command for
  // at least one second before accepting a reversal.
  bool ready(Time now) const {
    return stationary_ >= 3 && now - last_rx_ < std::chrono::milliseconds(150) &&
           now - last_motion_cmd_ >= std::chrono::seconds(1);
  }
  bool command(Velocity v, unsigned sources, Time now);
  CommandFrame output(Time now);
  void stop(Reason why, Time now);
  Reason reason() const { return reason_; }
  std::optional<Time> requested, zero_written, settled;
 private:
  Reason reason_{Reason::waiting};
  unsigned stationary_{};
  Time last_rx_{}, last_cmd_{}, last_motion_cmd_{};
  CommandFrame frame_{encode({}).value()};
};
}  // namespace r550
