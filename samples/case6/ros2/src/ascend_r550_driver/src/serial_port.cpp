#include "ascend_r550_driver/serial_port.hpp"
#include <cerrno>
#include <fcntl.h>
#include <filesystem>
#include <fstream>
#include <linux/magic.h>
#include <poll.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/vfs.h>
#include <system_error>
#include <termios.h>
#include <thread>

namespace r550 {
using namespace std::chrono_literals;

namespace {
std::size_t write_progress(int fd, const CommandFrame &frame, std::size_t offset, Write send) {
  auto deadline = Clock::now() + 10ms;
  while (Clock::now() < deadline) {
    auto n = send(fd, frame.data() + offset, frame.size() - offset);
    if (n > 0) {
      offset += n;
      if (offset == frame.size()) return offset;
    } else if (n == 0) return offset;
    else if (errno == EINTR) continue;
    else if (errno == EAGAIN || errno == EWOULDBLOCK) {
      pollfd out{fd, POLLOUT, 0};
      if (poll(&out, 1, 2) < 0 && errno != EINTR) return offset;
      if (out.revents & (POLLHUP | POLLERR | POLLNVAL)) return offset;
    } else return offset;
  }
  return offset;
}
}  // namespace

bool write_frame(int fd, const CommandFrame &frame, Write send) {
  return write_progress(fd, frame, 0, send) == frame.size();
}

SerialPort::SerialPort(const std::string &path, Mode mode) : mode_(mode) {
  const bool control = mode != Mode::read_only;
  if (mode == Mode::suspended || mode == Mode::calibration) {
    namespace fs = std::filesystem;
    std::string id;
    std::ifstream(fs::path("/sys/class/tty") / fs::path(path).filename() / "device/../serial") >> id;
    if (id != "0002" || path != fs::canonical("/dev/wheeltec_controller").string() ||
        path == fs::canonical("/dev/wheeltec_lidar").string())
      throw std::invalid_argument("invalid physical controller");
  }
  if (mode == Mode::pty_control && (path.rfind("/dev/pts/", 0) != 0 || path.size() <= 9 ||
                  path.find_first_not_of("0123456789", 9) != std::string::npos))
    throw std::invalid_argument("control requires a numeric PTY slave");
  fd_ = open(path.c_str(), (control ? O_RDWR | O_NOFOLLOW : O_RDONLY) |
             O_NOCTTY | O_CLOEXEC | O_NONBLOCK);
  if (fd_ < 0) throw std::system_error(errno, std::generic_category(), "open");
  bool exclusive = false;
  auto fail = [&](int code) {
    if (exclusive) ioctl(fd_, TIOCNXCL);
    close(fd_);
    throw std::system_error(code, std::generic_category(), "serial setup");
  };
  struct statfs fs{};
  if (mode == Mode::pty_control && (fstatfs(fd_, &fs) || fs.f_type != DEVPTS_SUPER_MAGIC)) fail(EPERM);
  if (flock(fd_, LOCK_EX | LOCK_NB) || ioctl(fd_, TIOCEXCL)) fail(errno);
  exclusive = true;
  termios t{};
  if (tcgetattr(fd_, &t)) fail(errno);
  cfmakeraw(&t);
  t.c_cflag &= ~(CSTOPB | CRTSCTS | PARENB | CSIZE);
  t.c_cflag |= CS8 | CLOCAL | CREAD;
  t.c_iflag &= ~(IXON | IXOFF | IXANY);
  t.c_cc[VMIN] = 1;
  t.c_cc[VTIME] = 0;
  if (cfsetspeed(&t, B115200) || tcsetattr(fd_, TCSANOW, &t) ||
      tcflush(fd_, TCIFLUSH)) fail(errno);
}

bool SerialPort::transmit(Time now) {
  auto next = guard_.output(now);
  if (tx_pending_) {
    // Finish the in-flight frame from its exact offset before starting any
    // new frame. Restarting a zero frame at byte zero would desynchronise the
    // receiver if the failed frame was only partially written.
    tx_offset_ = write_progress(fd_, tx_frame_, tx_offset_, ::write);
    if (tx_offset_ < tx_frame_.size()) return false;
    if (on_write) on_write(tx_frame_, Clock::now());
    tx_pending_ = false;
    tx_offset_ = 0;
  }
  auto done = write_progress(fd_, next, 0, ::write);
  if (done < next.size()) {
    if (done) {
      tx_pending_ = true;
      tx_frame_ = next;
      tx_offset_ = done;
    }
    return false;
  }
  if (on_write) on_write(next, Clock::now());
  if (guard_.requested && !guard_.zero_written) guard_.zero_written = Clock::now();
  return true;
}

bool SerialPort::step(int wake) {
  if (fd_ < 0) return false;
  auto lost = [&] {
    guard_.stop(Reason::disconnected, Clock::now());
    shutdown();
    return false;
  };
  pollfd fds[] = {{fd_, POLLIN, 0}, {wake, POLLIN, 0}};
  int n = poll(fds, 2, 5);
  if (n < 0 && errno != EINTR) return lost();
  if (fds[1].revents) return false;
  if (fds[0].revents & (POLLERR | POLLHUP | POLLNVAL)) return lost();
  if (fds[0].revents & POLLIN) {
    std::uint8_t bytes[256];
    auto count = read(fd_, bytes, sizeof bytes);
    if (!count || (count < 0 && errno != EAGAIN && errno != EINTR)) return lost();
    bool seen = false;
    for (ssize_t i = 0; i < count; ++i) {
      auto discarded = counters().discarded;
      auto s = parser_.push(bytes[i]);
      if (discarded != counters().discarded) guard_.reject_sample();
      if (s) {
        received = Clock::now();
        latest = s;
        guard_.feedback(*s, received);
        if (seen) ++batched;
        seen = true;
        if (on_sample) on_sample(*s, received);
      }
    }
  }
  auto now = Clock::now();
  if (mode_ != Mode::read_only && (now >= next_tx_ ||
      (guard_.requested && !guard_.zero_written))) {
    if (!transmit(now)) return lost();
    next_tx_ = now + 50ms;
  }
  return true;
}

bool SerialPort::shutdown() {
  if (fd_ < 0) return guard_.reason() != Reason::disconnected;
  bool ok = guard_.reason() != Reason::disconnected;
  if (ok) guard_.stop(Reason::stopped, Clock::now());
  if (mode_ != Mode::read_only) {
    for (int i = 0; i < 3; ++i) {
      if (i) std::this_thread::sleep_for(10ms);
      if (!transmit(Clock::now())) ok = false;
    }
  }
  ioctl(fd_, TIOCNXCL);
  close(fd_);
  fd_ = -1;
  if (!ok) guard_.stop(Reason::disconnected, Clock::now());
  return ok;
}

SerialPort::~SerialPort() { shutdown(); }
}  // namespace r550
