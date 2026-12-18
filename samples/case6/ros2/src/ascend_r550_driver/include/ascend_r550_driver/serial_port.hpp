#pragma once
#include "ascend_r550_driver/command_guard.hpp"
#include <string>
#include <functional>
#include <unistd.h>

namespace r550 {
using Write = ssize_t (*)(int, const void *, size_t);
bool write_frame(int fd, const CommandFrame &frame, Write send = ::write);

enum class Mode { read_only, pty_control, suspended, calibration };
class SerialPort {
 public:
  explicit SerialPort(const std::string &path, Mode mode = Mode::read_only);
  ~SerialPort();
  SerialPort(const SerialPort &) = delete;
  SerialPort &operator=(const SerialPort &) = delete;
  // All methods run on the I/O owner. False signals a wakeup or link failure.
  bool step(int wake = -1);
  bool shutdown();
  CommandGuard &guard() { return guard_; }
  const Counters &counters() const { return parser_.counters(); }
  std::optional<Status> latest;
  Time received{};
  std::function<void(const Status &, Time)> on_sample;
  std::function<void(const CommandFrame &, Time)> on_write;
  std::uint64_t batched{};
 private:
  bool transmit(Time now);
  int fd_{-1};
  Mode mode_;
  Parser parser_;
  CommandGuard guard_;
  Time next_tx_{};
  bool tx_pending_{false};
  CommandFrame tx_frame_{};
  std::size_t tx_offset_{};
};
}  // namespace r550
