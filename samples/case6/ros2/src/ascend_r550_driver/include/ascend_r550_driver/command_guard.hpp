#pragma once
#include "ascend_r550_driver/protocol.hpp"
#include <chrono>

namespace r550 {
using Clock = std::chrono::steady_clock;
using Time = Clock::time_point;
enum class Reason { waiting, enabled, stopped, stale_feedback, stale_command,
                    disabled, invalid, sources, disconnected };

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
