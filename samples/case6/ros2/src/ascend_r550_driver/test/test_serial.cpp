#include "fixtures.hpp"
#include "ascend_r550_driver/serial_port.hpp"
#include <fcntl.h>
#include <pty.h>
#include <poll.h>
#include <system_error>
#include <vector>
using namespace r550;
using namespace std::chrono_literals;

namespace {
int calls = 0;
ssize_t split(int fd, const void *buf, size_t n) {
  ++calls;
  if (calls == 2 || calls == 4) {
    errno = calls == 2 ? EINTR : EAGAIN;
    return -1;
  }
  return write(fd, buf, std::min(n, size_t(3)));
}

std::vector<CommandFrame> drain(int fd) {
  std::vector<CommandFrame> frames;
  CommandFrame frame;
  size_t used = 0;
  pollfd input{fd, POLLIN, 0};
  auto deadline = Clock::now() + 100ms;
  while (Clock::now() < deadline) {
    int ready = poll(&input, 1, used ? 20 : 5);
    if (ready < 0 && errno == EINTR) continue;
    CHECK(ready >= 0);
    if (!ready) break;
    auto n = read(fd, frame.data() + used, frame.size() - used);
    if (n < 0 && (errno == EAGAIN || errno == EINTR)) continue;
    CHECK(n > 0);
    used += n;
    if (used == frame.size()) {
      frames.push_back(frame);
      used = 0;
    }
  }
  CHECK(used == 0);
  return frames;
}

void guard_tests() {
  CommandGuard g;
  Time t{};
  auto arm = [&] {
    for (int i = 0; i < 3; ++i) g.feedback(*decode(idle), t += 50ms);
    CHECK(!g.enable(2, t));
    CHECK(g.enable(1, t) && g.output(t) == zero);
  };
  CHECK(!g.command({.5}, 1, t) && !g.enable(1, t));
  arm();
  CHECK(g.command({.5}, 1, t));
  CHECK(g.output(t + 149ms) == forward);
  CHECK(g.output(t += 150ms) == zero && g.reason() == Reason::stale_feedback);
  CHECK(!g.command({.5}, 1, t));
  arm();
  CHECK(g.command({.5}, 1, t));
  for (int i = 0; i < 5; ++i) g.feedback(*decode(moving), t += 50ms);
  CHECK(g.output(t + 49ms) == forward);
  CHECK(!g.command({.5}, 1, t += 50ms) && g.reason() == Reason::stale_command);
  arm();
  CHECK(g.command({.5}, 1, t));
  for (int i = 0; i < 3; ++i) g.feedback(*decode(idle), t += 50ms);
  CHECK(!g.ready(t));
  for (int i = 0; i < 8; ++i) g.feedback(*decode(idle), t += 100ms);
  g.feedback(*decode(idle), t += 50ms);
  CHECK(g.ready(t));
  g.stop(Reason::stopped, t);
  arm();
  CHECK(!g.command({.501}, 1, t) && g.reason() == Reason::invalid);
  arm();
  CHECK(!g.command({.1}, 2, t) && g.reason() == Reason::sources);
  arm();
  CHECK(g.command({.5}, 1, t));
  g.feedback(*decode(disabled), t += 50ms);
  CHECK(g.reason() == Reason::disabled && g.output(t) == zero);
}
}  // namespace

int main() {
  guard_tests();
  int master, slave;
  char path[128]{};
  CHECK(!openpty(&master, &slave, path, nullptr, nullptr));
  CHECK(!fcntl(master, F_SETFL, O_NONBLOCK));
  {
    SerialPort ro(path);
    CHECK(write(master, idle.data(), 24) == 24);
    CHECK(ro.step() && ro.latest && ro.latest->volts == 12);
    CHECK(ro.shutdown());
    CHECK(drain(master).empty());
  }
  {
    SerialPort port(path, Mode::pty_control);
    bool rejected = false;
    try { SerialPort other(path); } catch (const std::system_error &) { rejected = true; }
    CHECK(rejected);
    CHECK(write_frame(slave, forward, split));
    CHECK(drain(master) == std::vector<CommandFrame>{forward});
    CHECK(!write_frame(slave, forward, [](int,const void *,size_t) -> ssize_t {
      errno = EAGAIN; return -1;
    }));
    auto tick = [&](const StatusFrame &sample) {
      CHECK(write(master, sample.data(), 24) == 24);
      auto until = Clock::now() + 50ms;
      do { CHECK(port.step()); } while (Clock::now() < until);
    };
    for (int i = 0; i < 3; ++i) tick(idle);
    auto &g = port.guard();
    CHECK(g.enable(1, Clock::now()));
    CHECK(g.command({.5}, 1, Clock::now()));
    drain(master);
    for (int i = 0; i < 10; ++i) tick(idle);
    auto frames = drain(master);
    CHECK(!frames.empty() && frames.front() == forward && frames.back() == zero);
    bool stopped = false;
    for (auto &f : frames) {
      if (f == zero) stopped = true;
      CHECK(f == (stopped ? zero : forward));
    }
    CHECK(g.reason() == Reason::stale_command && g.requested && g.zero_written && g.settled);
    CHECK(*g.requested <= *g.zero_written && *g.zero_written <= *g.settled);
    CHECK(g.enable(1, Clock::now()) && g.command({.5}, 1, Clock::now()));
    auto bad = idle;
    bad[22] ^= 1;
    for (int i = 0; i < 5; ++i) tick(bad);
    frames = drain(master);
    CHECK(port.counters().bad_bcc == 5 && g.reason() == Reason::stale_feedback);
    CHECK(!frames.empty() && frames.back() == zero);
    CHECK(!g.command({.5}, 1, Clock::now()));
    for (int i = 0; i < 4; ++i) tick(idle);
    for (const auto &f : drain(master)) CHECK(f == zero);
    CHECK(g.enable(1, Clock::now()) && g.command({.5}, 1, Clock::now()));
    tick(idle);
    CHECK(port.shutdown());
    frames = drain(master);
    CHECK(frames.size() >= 4 && frames.front() == forward);
    for (size_t i = 1; i <= 3; ++i) CHECK(frames[frames.size()-i] == zero);
  }
  {
    SerialPort fresh(path, Mode::pty_control);
    CHECK(fresh.step() && drain(master) == std::vector<CommandFrame>{zero});
    close(master);
    CHECK(!fresh.step() && fresh.guard().reason() == Reason::disconnected);
    CHECK(!fresh.shutdown());
  }
  close(slave);
}
