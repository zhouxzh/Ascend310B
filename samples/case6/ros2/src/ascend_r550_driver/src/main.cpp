#include "ascend_r550_driver/driver_node.hpp"
#include <filesystem>
#include <fstream>
#include <rclcpp/rclcpp.hpp>
#include <sys/eventfd.h>
#include <csignal>
#include <iostream>

namespace {
volatile std::sig_atomic_t wake_fd = -1;
void request_stop(int) {
  int saved = errno;
  const std::uint64_t one = 1;
  auto result = ::write(wake_fd, &one, sizeof one);
  (void)result;
  errno = saved;
}

int run(int wake) {
  auto node = std::make_shared<rclcpp::Node>("ascend_r550_driver");
  auto path = node->declare_parameter<std::string>("port", "");
  auto bench = node->declare_parameter<bool>("pty_control", false);
  auto suspended = node->declare_parameter<bool>("suspended_control", false);
  const auto axis = node->declare_parameter<std::string>("calibration_axis", "");
  const bool ground = !axis.empty();
  if (ground && (suspended || (axis != "forward" && axis != "left" && axis != "right" && axis != "room")))
    throw std::invalid_argument("invalid calibration axis or conflicting mode");
  if ((suspended || (ground && !bench)) && (bench || path != "/dev/wheeltec_controller" ||
      !std::getenv("ROS_LOCALHOST_ONLY") || std::string(std::getenv("ROS_LOCALHOST_ONLY")) != "1"))
    throw std::runtime_error("physical control requires local ROS and controller alias");
  if (path.rfind("/dev/pts/", 0) != 0) {
    namespace fs = std::filesystem;
    const auto tty = fs::canonical(path);
    std::string serial;
    std::ifstream(fs::path("/sys/class/tty") / tty.filename() / "device/../serial") >> serial;
    if (bench || path != "/dev/wheeltec_controller" || serial != "0002" ||
        tty == fs::canonical("/dev/wheeltec_lidar") ||
        tty != fs::canonical("/dev/serial/by-id/usb-WCH.CN_USB_Single_Serial_0002-if00"))
      throw std::runtime_error("R550 device identity mismatch");
    path = tty.string();
  } else if (path.find_first_not_of("0123456789", 9) != std::string::npos) {
    throw std::runtime_error("invalid PTY path");
  }
  auto mode = suspended ? r550::Mode::suspended : bench ? r550::Mode::pty_control :
              ground ? r550::Mode::calibration : r550::Mode::read_only;
  r550::SerialPort port(path, mode);
  r550::attach_publishers(*node, port);
  std::function<void()> tick;
  if (mode != r550::Mode::read_only) tick = r550::attach_control(node, port);
  std::cout << "R550_READY" << std::endl;
  auto last = port.counters();
  while (port.step(wake)) {
    if (tick) tick();
    const auto &current = port.counters();
    if (last.bad_bcc != current.bad_bcc || last.bad_tail != current.bad_tail) {
      auto ns = std::chrono::duration_cast<std::chrono::nanoseconds>(
          r550::Clock::now().time_since_epoch()).count();
      std::cout << "rejected " << ns << ' ' << current.bad_bcc - last.bad_bcc
                << ' ' << current.bad_tail - last.bad_tail << std::endl;
    }
    last = current;
  }
  if (!port.shutdown()) {
    std::cerr << "serial link lost, stop unconfirmed\n";
    return 2;
  }
  std::cout << "valid=" << port.counters().valid << " bad_bcc="
            << port.counters().bad_bcc << " bad_tail=" << port.counters().bad_tail
            << " discarded=" << port.counters().discarded << " auxiliary="
            << port.counters().auxiliary << " batched=" << port.batched << std::endl;
  return 0;
}
}  // namespace

int main(int argc, char **argv) {
  wake_fd = eventfd(0, EFD_NONBLOCK | EFD_CLOEXEC);
  if (wake_fd < 0) return 1;
  struct sigaction action{};
  action.sa_handler = request_stop;
  sigemptyset(&action.sa_mask);
  if (sigaction(SIGINT, &action, nullptr) || sigaction(SIGTERM, &action, nullptr) ||
      sigaction(SIGHUP, &action, nullptr)) return 1;
  int result = 1;
  try {
    rclcpp::init(argc, argv, rclcpp::InitOptions{}, rclcpp::SignalHandlerOptions::None);
    result = run(wake_fd);
  } catch (const std::exception &e) {
    std::cerr << e.what() << std::endl;
  }
  if (rclcpp::ok()) rclcpp::shutdown();
  close(wake_fd);
  return result;
}
