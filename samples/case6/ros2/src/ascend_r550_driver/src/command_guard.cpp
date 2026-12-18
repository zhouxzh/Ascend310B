#include "ascend_r550_driver/command_guard.hpp"
#include <cmath>

namespace r550 {
using namespace std::chrono_literals;

void CommandGuard::stop(Reason why, Time now) {
  if (!requested) requested = now;
  reason_ = why;
  stationary_ = 0;
  frame_ = encode({}).value();
}

void CommandGuard::feedback(const Status &s, Time now) {
  output(now);  // A late packet must not revive an expired command.
  if (now - last_rx_ >= 150ms) stationary_ = 0;
  last_rx_ = now;
  if (s.stop_flag) return stop(Reason::disabled, now);
  if (s.vx || s.vy || s.wz) stationary_ = 0;
  else if (stationary_ < 3) ++stationary_;
  if (zero_written && !settled && stationary_ == 3) settled = now;
}

bool CommandGuard::clear_fault(Time now) {
  if (!ready(now) || reason_ == Reason::enabled || reason_ == Reason::disconnected) return false;
  reason_ = Reason::waiting;
  return true;
}

bool CommandGuard::enable(unsigned sources, Time now) {
  if (reason_ == Reason::enabled || stationary_ < 3 || sources != 1 ||
      now - last_rx_ >= 150ms) return false;
  requested.reset();
  zero_written.reset();
  settled.reset();
  last_cmd_ = now;
  reason_ = Reason::enabled;
  return true;
}

bool CommandGuard::command(Velocity v, unsigned sources, Time now) {
  output(now);
  if (reason_ != Reason::enabled) return false;
  auto packet = encode(v);
  if (sources != 1) stop(Reason::sources, now);
  else if (!packet || std::abs(v.vx) > .5 || std::abs(v.wz) > .5)
    stop(Reason::invalid, now);
  else {
    last_cmd_ = now;
    frame_ = *packet;
    // A stationary reading predates this new command. Do not let the
    // first motion feedback be preceded by a direction reversal.
    if (v.vx || v.wz) {
      stationary_ = 0;
      last_motion_cmd_ = now;
    }
    return true;
  }
  return false;
}

CommandFrame CommandGuard::output(Time now) {
  if (reason_ == Reason::enabled) {
    if (now - last_rx_ >= 150ms) stop(Reason::stale_feedback, now);
    else if (now - last_cmd_ >= 300ms) stop(Reason::stale_command, now);
  }
  return frame_;
}
}  // namespace r550
