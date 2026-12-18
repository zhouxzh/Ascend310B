#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>

namespace r550 {

using CommandFrame = std::array<std::uint8_t, 11>;
using StatusFrame = std::array<std::uint8_t, 24>;

struct Velocity {
  double vx{}, wz{};
  double vy{}, vz{}, wx{}, wy{};  // Unsupported on Diff. Never silently discard.
};

struct Status {
  StatusFrame raw{};
  std::uint8_t stop_flag{};
  double vx{}, vy{}, wz{}, volts{};
  std::array<double, 3> accel{}, gyro{};
};

std::uint8_t bcc(const std::uint8_t *bytes, std::size_t count);
std::optional<CommandFrame> encode(Velocity cmd);
std::optional<Status> decode(const StatusFrame &frame);

struct Counters {
  std::uint64_t valid{}, bad_bcc{}, bad_tail{}, discarded{}, auxiliary{};
};

// Fixed memory, one byte per call. Only validated 24-byte status updates escape.
class Parser {
 public:
  std::optional<Status> push(std::uint8_t byte);
  const Counters &counters() const { return counters_; }

 private:
  void drop(std::size_t count);
  StatusFrame buffer_{};
  std::size_t size_{};
  Counters counters_{};
};

}  // namespace r550
