#include "ascend_r550_driver/protocol.hpp"

#include <cmath>
#include <cstring>

namespace r550 {
namespace {
int signed_word(const std::uint8_t *p) {
  const int word = p[0] * 256 + p[1];
  return word < 32768 ? word : word - 65536;
}

bool put_word(std::uint8_t *p, double value) {
  if (!std::isfinite(value) || value < -32.768 || value > 32.767) return false;
  const double scaled = value * 1000.;
  const auto word = static_cast<std::uint16_t>(static_cast<int>(scaled));
  p[0] = static_cast<std::uint8_t>(word >> 8);
  p[1] = static_cast<std::uint8_t>(word);
  return true;
}
}  // namespace

std::uint8_t bcc(const std::uint8_t *bytes, std::size_t count) {
  std::uint8_t sum = 0;
  for (std::size_t i = 0; i < count; ++i) sum ^= bytes[i];
  return sum;
}

std::optional<CommandFrame> encode(Velocity cmd) {
  CommandFrame out{};
  if (cmd.vy != 0 || cmd.vz != 0 || cmd.wx != 0 || cmd.wy != 0 ||
      !put_word(&out[3], cmd.vx) || !put_word(&out[7], cmd.wz)) return std::nullopt;
  out[0] = 0x7b;
  out[9] = bcc(out.data(), 9);
  out[10] = 0x7d;
  return out;
}

std::optional<Status> decode(const StatusFrame &f) {
  if (f[0] != 0x7b || f[23] != 0x7d || bcc(f.data(), 22) != f[22]) return std::nullopt;
  Status s{};
  s.raw = f;
  s.stop_flag = f[1];
  s.vx = signed_word(&f[2]) / 1000.;
  s.vy = signed_word(&f[4]) / 1000.;
  s.wz = signed_word(&f[6]) / 1000.;
  for (std::size_t i = 0; i < 3; ++i) {
    s.accel[i] = signed_word(&f[8 + i * 2]) / 1671.84;
    s.gyro[i] = signed_word(&f[14 + i * 2]) * .00026644;
  }
  s.volts = (f[20] * 256 + f[21]) / 1000.;
  return s;
}

void Parser::drop(std::size_t count) {
  size_ -= count;
  std::memmove(buffer_.data(), buffer_.data() + count, size_);
}

std::optional<Status> Parser::push(std::uint8_t byte) {
  buffer_[size_++] = byte;
  while (size_) {
    const auto head = buffer_[0];
    const std::size_t length = head == 0x7b ? 24 : head == 0xfa ? 19 : head == 0x7c ? 8 : 0;
    if (!length) {
      ++counters_.discarded;
      drop(1);
      continue;
    }
    if (size_ < length) break;
    const auto tail = head == 0x7b ? 0x7d : head == 0xfa ? 0xfc : 0x7f;
    if (buffer_[length - 1] != tail) {
      ++counters_.bad_tail;
    } else if (bcc(buffer_.data(), length - 2) != buffer_[length - 2]) {
      ++counters_.bad_bcc;
    } else if (head != 0x7b) {
      ++counters_.auxiliary;
      drop(length);
      continue;
    } else {
      ++counters_.valid;
      size_ = 0;
      return decode(buffer_);
    }
    // A bad candidate may contain the beginning of the next good packet.
    drop(1);
    ++counters_.discarded;
  }
  return std::nullopt;
}
}  // namespace r550
