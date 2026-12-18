#include "ascend_r550_driver/driver_node.hpp"
#include "ascend_r550_driver/odometry.hpp"
#include <nav_msgs/msg/odometry.hpp>
#include <sensor_msgs/msg/imu.hpp>
#include <sensor_msgs/msg/battery_state.hpp>
#include <std_msgs/msg/float32.hpp>
#include <cmath>
#include <iostream>

namespace r550 {
void attach_publishers(rclcpp::Node &node, SerialPort &port) {
  using Odom = nav_msgs::msg::Odometry;
  using Imu = sensor_msgs::msg::Imu;
  using Battery = sensor_msgs::msg::BatteryState;
  using Voltage = std_msgs::msg::Float32;
  auto odom = node.create_publisher<Odom>("odom", 10);
  auto imu = node.create_publisher<Imu>("imu/data_raw", rclcpp::SensorDataQoS());
  auto battery = node.create_publisher<Battery>("battery_state", 5);
  auto voltage = node.create_publisher<Voltage>("PowerVoltage", 5);
  auto clock = node.get_clock();
  auto trace = node.declare_parameter("trace_samples", false);
  auto scale = [&](const char *key) {
    double k = node.declare_parameter(key, 1.);
    if (!std::isfinite(k) || k <= 0) throw std::invalid_argument(key);
    return k;
  };
  Odometry state;
  state.linear_scale = scale("linear_scale");
  state.left_scale = scale("left_scale");
  state.right_scale = scale("right_scale");
  Odom o;
  Imu m;
  o.header.frame_id = node.declare_parameter<std::string>("odom_frame", "odom");
  o.child_frame_id = node.declare_parameter<std::string>("base_frame", "base_footprint");
  m.header.frame_id = node.declare_parameter<std::string>("imu_frame", "gyro_link");
  m.orientation_covariance[0] = -1;
  // Provisional variances. Planar position and body velocity are distinct.
  for (int i = 0; i < 6; ++i) {
    o.pose.covariance[7*i] = (i < 2 ? .01 : i == 5 ? .04 : 1e6);
    o.twist.covariance[7*i] = (i == 0 ? .0025 : i == 5 ? .01 : 1e6);
  }
  port.on_sample = [=, next_v = Time{}, next_b = Time{}](const Status &s, Time t) mutable {
    const auto stamp = clock->now();
    state.update(s, t);
    o.header.stamp = m.header.stamp = stamp;
    o.pose.pose.position.x = state.x;
    o.pose.pose.position.y = state.y;
    o.pose.pose.orientation.z = std::sin(state.yaw / 2);
    o.pose.pose.orientation.w = std::cos(state.yaw / 2);
    o.twist.twist.linear.x = state.vx;
    o.twist.twist.angular.z = state.wz;
    m.angular_velocity.x = s.gyro[0];
    m.angular_velocity.y = s.gyro[1];
    m.angular_velocity.z = s.gyro[2];
    m.linear_acceleration.x = s.accel[0];
    m.linear_acceleration.y = s.accel[1];
    m.linear_acceleration.z = s.accel[2];
    odom->publish(o);
    imu->publish(m);
    if (t >= next_v) {
      Voltage v;
      v.data = s.volts;
      voltage->publish(v);
      next_v = t + std::chrono::milliseconds(600);
    }
    if (t >= next_b) {
      Battery b;
      b.header.stamp = stamp;
      b.voltage = s.volts;
      b.present = true;
      b.temperature = b.current = b.charge = b.capacity = b.design_capacity = b.percentage = NAN;
      battery->publish(b);
      next_b = t + std::chrono::seconds(1);
    }
    if (trace) {
      std::cout << "sample " << stamp.nanoseconds() << ' '
                << std::chrono::duration_cast<std::chrono::nanoseconds>(t.time_since_epoch()).count()
                << ' ' << int(s.stop_flag) << ' ' << s.volts << ' ' << s.vy << '\n';
    }
  };
}
}  // namespace r550
