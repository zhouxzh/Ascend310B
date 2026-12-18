#pragma once
#include "ascend_r550_driver/serial_port.hpp"
#include <rclcpp/rclcpp.hpp>

namespace r550 {
void attach_publishers(rclcpp::Node &node, SerialPort &port);
std::function<void()> attach_control(rclcpp::Node::SharedPtr node, SerialPort &port);
}  // namespace r550
