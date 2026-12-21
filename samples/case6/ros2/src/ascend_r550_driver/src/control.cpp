#include "ascend_r550_driver/driver_node.hpp"
#include <geometry_msgs/msg/twist.hpp>
#include <sensor_msgs/msg/laser_scan.hpp>
#include <std_srvs/srv/set_bool.hpp>
#include <std_srvs/srv/trigger.hpp>
#include <std_msgs/msg/bool.hpp>
#include <std_msgs/msg/string.hpp>
#include <iostream>
#include <cmath>
#include <vector>

namespace r550 {
using namespace std::chrono_literals;
using Twist = geometry_msgs::msg::Twist;
using Enable = std_srvs::srv::SetBool;
using Clear = std_srvs::srv::Trigger;

// The M10P profile requires a full turn. Drivers may repeat the end beam.
static bool full_laser_sweep(const sensor_msgs::msg::LaserScan &scan) {
  constexpr double turn = 6.283185307179586;
  const double step = std::abs(static_cast<double>(scan.angle_increment));
  return std::isfinite(scan.angle_min) && std::isfinite(step) && step > 0 &&
         std::abs(step * scan.ranges.size() - turn) <= 1.5 * step;
}

struct Control {
  SerialPort &port;
  rclcpp::Subscription<Twist>::SharedPtr sub;
  rclcpp::Service<Enable>::SharedPtr enable, align_heading;
  rclcpp::Service<Clear>::SharedPtr clear;
  rclcpp::Service<Clear>::SharedPtr recover, hold;
  rclcpp::executors::SingleThreadedExecutor executor;
  rclcpp::Node::SharedPtr node;
  const Time warm = Clock::now() + 2s;
  Time armed{};
  bool primed{};
  rmw_gid_t source{};
  std::string axis;
  bool depth_only;
  bool recovery_spin_enabled;
  std::vector<rclcpp::Service<Clear>::SharedPtr> selectors;
  bool selected = false;
  bool neutral = false;
  bool manual_stop = false;
  bool depth_observation = false;
  bool heading_alignment = false;
  NavigationGyroGuard navigation_gyro;
  int direction = 0;
  Reason previous = Reason::waiting;
  Time report_at{};
  rclcpp::Publisher<std_msgs::msg::Bool>::SharedPtr enabled_pub;
  rclcpp::Publisher<std_msgs::msg::String>::SharedPtr reason_pub;
  rclcpp::Subscription<sensor_msgs::msg::LaserScan>::SharedPtr scan;
  Time scan_at{};
  Time depth_returns_at{};
  rclcpp::Subscription<std_msgs::msg::Bool>::SharedPtr known_clear;
  Time known_clear_at{};

  auto scan_timeout() const { return depth_only ? 550ms : 350ms; }

  bool fresh_scan(Time t) const {
    return !scan || (scan->get_publisher_count() == 1 && t - scan_at < scan_timeout());
  }

  bool allowed(Velocity v) const {
    if (axis == "navigation") {
      if (heading_alignment) return !v.vx && std::abs(v.wz) <= .221;
      if (recovery_spin_enabled && !v.vx) return std::abs(v.wz) <= .221;
      return depth_only ? depth_navigation_allowed(v) : navigation_allowed(v);
    }
    if (axis == "reverse_track")
      return v.vx <= 0 && v.vx >= -.05 && std::abs(v.wz) <= .091 &&
             std::abs(v.wz) * .32 <= -v.vx + 1e-9;
    if (axis == "track")
      return v.vx >= 0 && v.vx <= .10 && std::abs(v.wz) <= .40;
    if (v.vx && v.wz) return false;
    if (axis.empty()) return true;
    if (axis == "forward") return !v.wz && v.vx >= 0 && v.vx <= .10;
    return !v.vx && std::abs(v.wz) <= .40 && (axis == "left" ? v.wz >= 0 : v.wz <= 0);
  }

  bool one() const {
    return sub->get_publisher_count() == 1 && node->count_publishers(sub->get_topic_name()) == 1;
  }

  explicit Control(rclcpp::Node::SharedPtr n, SerialPort &p)
      : port(p), node(n), axis(n->get_parameter("calibration_axis").as_string()),
        depth_only(n->declare_parameter<bool>("depth_only", false)),
        recovery_spin_enabled(n->declare_parameter<bool>("recovery_spin_enabled", false)) {
    executor.add_node(node);
    if (axis == "room") {
      // One executor serializes selection, enable and velocity callbacks.
      // A selection grants one enable only. No serial or odometry reset.
      enabled_pub = node->create_publisher<std_msgs::msg::Bool>("~/enabled", 1);
      reason_pub = node->create_publisher<std_msgs::msg::String>("~/stop_reason", 1);
      for (std::string name : {"forward", "left", "right", "track", "reverse_track", "navigation"}) {
        selectors.push_back(n->create_service<Clear>("~/select_" + name,
          [this,name](Clear::Request::SharedPtr, Clear::Response::SharedPtr res) {
            const auto state = port.guard().reason();
            res->success = (state == Reason::waiting || state == Reason::stopped)
                           && one() && fresh_scan(Clock::now());
            if (res->success) {
              axis = name;
              selected = true;
              std::cout << "selected " << axis << std::endl;
            }
          }));
      }
    }
    if (!axis.empty()) {
      scan = n->create_subscription<sensor_msgs::msg::LaserScan>("scan",
        rclcpp::SensorDataQoS().keep_last(1), [this](const sensor_msgs::msg::LaserScan &m) {
          const double age = (node->now() - rclcpp::Time(m.header.stamp)).seconds();
          const auto valid = std::count_if(m.ranges.begin(), m.ranges.end(), [](float r) {
            return std::isfinite(r) && r > .15f && r < 20.f;
          });
          if (age >= -.05 && age < std::chrono::duration<double>(scan_timeout()).count() &&
              m.header.frame_id == (depth_only ? "depth_scan" : "laser") &&
              (depth_only ? m.ranges.size() == 81 : valid >= 100 && full_laser_sweep(m))) {
            // Age the scan from its own timestamp in every axis mode. Charging
            // the receive-time window on top of an already old stamp would
            // admit nearly two freshness periods.
            scan_at = Clock::now() - std::chrono::duration_cast<Clock::duration>(
                std::chrono::duration<double>(std::max(0.,age)));
            if (depth_only && valid >= 6) depth_returns_at = scan_at;
          }
        });
    }
    if (depth_only) {
      known_clear = n->create_subscription<std_msgs::msg::Bool>("/room/depth_known_clear", 1,
        [this](const std_msgs::msg::Bool &message) {
          known_clear_at = message.data ? Clock::now() : Time{};
        });
    }
    sub = n->create_subscription<Twist>("cmd_vel", rclcpp::QoS(1).reliable(),
      [this](const Twist &v, const rclcpp::MessageInfo &info) {
        auto &g = port.guard();
        if (g.reason() != Reason::enabled) return;
        const auto now = Clock::now();
        const auto &id = info.get_rmw_message_info().publisher_gid;
        if (!one()) return g.stop(Reason::sources, now);
        Velocity cmd{v.linear.x, v.angular.z, v.linear.y, v.linear.z, v.angular.x, v.angular.y};
        // A fresh neutral command is required after each enable.
        if (!primed) {
          if (!allowed(cmd) || !encode(cmd)) return g.stop(Reason::invalid, now);
          if (cmd.vx || cmd.wz) {
            if (axis != "navigation") return g.stop(Reason::invalid, now);
            // A queued valid command may precede the neutral recovery handshake.
            // Keep the motor at zero and wait for a neutral command from the
            // sole publisher; the queued command is never executed.
            g.command({}, 1, now);
            return;
          }
          source = id;
          primed = true;
        }
        if (!std::equal(std::begin(id.data), std::end(id.data), std::begin(source.data)))
          return g.stop(Reason::sources, now);
        // The smoother can finish linear deceleration before yaw deceleration.
        // Never turn in place or send a sub-mm/s arc as a pure yaw command.
        if (axis == "navigation" && !depth_only && !heading_alignment &&
            (!recovery_spin_enabled || cmd.vx != 0) && std::abs(cmd.vx) < .001 &&
            std::abs(cmd.wz) <= navigation_yaw_limit && encode(cmd)) cmd = {};
        if (!allowed(cmd) || !encode(cmd) || !fresh_scan(now)) {
          g.stop(!allowed(cmd) || !encode(cmd) ? Reason::invalid : Reason::stale_scan, now);
          std::cerr << "invalid command vx=" << cmd.vx << " wz=" << cmd.wz
                    << " fresh_scan=" << fresh_scan(now) << '\n';
          return;
        }
        if (axis == "navigation") {
          // An empty but fresh depth frame can occur during an observation
          // turn. Only translation requires measured finite depth returns.
          if (depth_only && cmd.vx > 0 && now - depth_returns_at >= scan_timeout()) {
            if (known_clear && known_clear->get_publisher_count() == 1 &&
                now - known_clear_at < 400ms && cmd.vx <= .05 && std::abs(cmd.wz) <= .12) {
              cmd.vx = std::min(cmd.vx, .04);
            } else {
              cmd = {};
            }
          }
          int sign = (cmd.vx > 0) - (cmd.vx < 0);
          // Do not queue a reversal while the wheels are still coasting.
          if (sign && direction && sign != direction && !g.ready(now)) cmd = {};
          else if (sign) direction = sign;
          neutral = !cmd.vx && !cmd.wz;
          if (!neutral) depth_observation = (depth_only || heading_alignment || recovery_spin_enabled) &&
                                            !cmd.vx && cmd.wz != 0;
        }
        g.command(cmd, 1, now);
      });
    enable = n->create_service<Enable>("~/enable",
      [this](Enable::Request::SharedPtr req, Enable::Response::SharedPtr res) {
        auto &g = port.guard();
        auto now = Clock::now();
        if (!req->data) {
          manual_stop = true;
          heading_alignment = false;
          selected = false;
          if (g.reason() == Reason::enabled) g.stop(Reason::stopped, now);
          res->success = true;
          res->message = "disabled";
          return;
        }
        res->success = (selectors.empty() || selected) && now >= warm && one() && fresh_scan(now) &&
          (g.reason() == Reason::waiting || g.reason() == Reason::stopped) &&
          port.latest && port.latest->volts > 10.8 && port.latest->volts < 12.7 &&
          std::abs(port.latest->gyro[2]) < .07 && g.enable(1, now);
        if (res->success) {
          manual_stop = false;
          heading_alignment = false;
          navigation_gyro.reset();
          depth_observation = false;
          selected = false;
          armed = now;
          primed = false;
          neutral = false;
          direction = 0;
        }
        res->message = res->success ? "send neutral first" : "not ready or fault latched";
      });
    align_heading = n->create_service<Enable>("~/align_heading",
      [this](Enable::Request::SharedPtr req, Enable::Response::SharedPtr res) {
        auto &g = port.guard();
        auto now = Clock::now();
        res->success = !req->data || (axis == "navigation" && g.reason() == Reason::enabled &&
                       one() && fresh_scan(now) && neutral);
        if (res->success) {
          heading_alignment = req->data;
          depth_observation = false;
          g.command({}, 1, now);
        }
        res->message = res->success ? "heading alignment updated" : "navigation must be neutral";
      });
    clear = n->create_service<Clear>("~/clear_fault",
      [this](Clear::Request::SharedPtr, Clear::Response::SharedPtr res) {
        res->success = one() && port.guard().clear_fault(Clock::now());
      });
    hold = n->create_service<Clear>("~/hold_navigation",
      [this](Clear::Request::SharedPtr, Clear::Response::SharedPtr res) {
        auto &g = port.guard();
        res->success = axis == "navigation" && !manual_stop &&
                       (g.reason() == Reason::enabled || recoverable_navigation_fault(g.reason()));
        if (res->success && g.reason() == Reason::enabled) g.stop(Reason::sensor_hold, Clock::now());
      });
    recover = n->create_service<Clear>("~/recover_navigation",
      [this](Clear::Request::SharedPtr, Clear::Response::SharedPtr res) {
        auto &g = port.guard();
        auto now = Clock::now();
        res->success = axis == "navigation" && !manual_stop &&
          recoverable_navigation_fault(g.reason()) && one() && fresh_scan(now) &&
          port.latest && port.latest->volts > 10.8 && port.latest->volts < 12.7 &&
          std::abs(port.latest->gyro[2]) < .07 && g.ready(now) && g.enable(1, now);
        if (res->success) {
          navigation_gyro.reset();
          depth_observation = false;
          primed = false;
          neutral = false;
          direction = 0;
          armed = now;
        }
      });
    port.on_write = [](const CommandFrame &f, Time t) {
      std::cout << "tx " << std::chrono::duration_cast<std::chrono::nanoseconds>(
        t.time_since_epoch()).count() << ' ' << (f[3]*256+f[4]) << ' '
        << (f[7]*256+f[8]) << '\n';
    };
  }

  void tick() {
    executor.spin_some(1ms);
    auto &g = port.guard();
    auto now = Clock::now();
    const char *names[] = {"waiting","enabled","stopped","stale_feedback",
                             "stale_command","disabled","invalid","sources","disconnected",
                             "overspeed","stale_scan","sensor_hold"};
    if (previous == Reason::enabled && g.reason() != previous) {
      std::cerr << "disarmed reason=" << names[static_cast<unsigned>(g.reason())]
                << " scan_ok=" << fresh_scan(now);
      if (port.latest) std::cerr << " volts=" << port.latest->volts << " gyro=" << port.latest->gyro[2]
                                 << " vx=" << port.latest->vx << " wz=" << port.latest->wz;
      std::cerr << std::endl;
    }
    previous = g.reason();
    if (enabled_pub && now >= report_at) {
      std_msgs::msg::Bool status;
      status.data = g.reason() == Reason::enabled;
      enabled_pub->publish(status);
      std_msgs::msg::String reason;
      reason.data = names[static_cast<unsigned>(g.reason())];
      reason_pub->publish(reason);
      report_at = now + 100ms;
    }
    if (g.reason() != Reason::enabled) return;
    const bool navigation = axis == "navigation";
    if (!one()) g.stop(Reason::sources, now);
    else if (!fresh_scan(now)) g.stop(Reason::stale_scan, now);
    else if ((!navigation && now - armed >= (axis.empty() ? 62s : (axis == "forward" || axis == "track" || axis == "reverse_track") ? 9s : 16s)) ||
             !port.latest || port.latest->volts <= 10.8 ||
             port.latest->volts >= 12.7) g.stop(Reason::invalid, now);
    else if ((navigation ? navigation_gyro.exceeded(port.latest->gyro[2],now,depth_observation) :
               std::abs(port.latest->gyro[2]) >= (axis == "forward" ? .65 : 1.65)) ||
             (!axis.empty() && (std::abs(port.latest->vx) > ((axis == "forward" || axis == "track" || navigation) ? .20 : .09) ||
                                std::abs(port.latest->wz) > (axis == "forward" ? .80 : 1.8))))
      g.stop(Reason::overspeed, now);
    // Maintain zero while waiting for the initial neutral command or while
    // Nav2 is idle. Motion requires a neutral handshake, and
    // every moving command expires after 300 ms without a new message.
    else if (navigation && (!primed || neutral)) g.command({}, 1, now);
  }
};

std::function<void()> attach_control(rclcpp::Node::SharedPtr node, SerialPort &port) {
  return [control = std::make_shared<Control>(node, port)] { control->tick(); };
}
}  // namespace r550
