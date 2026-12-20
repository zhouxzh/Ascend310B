cmake_minimum_required(VERSION 3.16)
project(ascend_r550_driver LANGUAGES CXX)
option(R550_STANDALONE "Build Linux core without ROS" OFF)
include(CTest)
add_library(r550_core src/protocol.cpp src/command_guard.cpp src/serial_port.cpp src/odometry.cpp)
target_include_directories(r550_core PUBLIC include)
target_compile_features(r550_core PUBLIC cxx_std_17)
target_compile_options(r550_core PRIVATE -Wall -Wextra -Wpedantic)
if(BUILD_TESTING)
  foreach(suite protocol serial odometry)
    add_executable(test_${suite} test/test_${suite}.cpp)
    target_link_libraries(test_${suite} PRIVATE r550_core util)
    if(R550_STANDALONE)
      add_test(NAME ${suite} COMMAND test_${suite})
    endif()
  endforeach()
endif()
if(NOT R550_STANDALONE)
  find_package(ament_cmake REQUIRED)
  find_package(rclcpp REQUIRED)
  find_package(nav_msgs REQUIRED)
  find_package(sensor_msgs REQUIRED)
  find_package(std_msgs REQUIRED)
  find_package(geometry_msgs REQUIRED)
  find_package(std_srvs REQUIRED)
  add_executable(r550_driver src/main.cpp src/driver_node.cpp src/control.cpp)
  target_link_libraries(r550_driver r550_core)
  ament_target_dependencies(r550_driver rclcpp nav_msgs sensor_msgs std_msgs geometry_msgs std_srvs)
  install(DIRECTORY launch config DESTINATION share/${PROJECT_NAME})
  install(TARGETS r550_driver DESTINATION lib/${PROJECT_NAME})
  if(BUILD_TESTING)
    find_package(ament_cmake_test REQUIRED)
    find_package(Python3 REQUIRED COMPONENTS Interpreter)
    foreach(suite protocol serial odometry)
      ament_add_test(${suite} COMMAND "$<TARGET_FILE:test_${suite}>"
        GENERATE_RESULT_FOR_RETURN_CODE_ZERO TIMEOUT 20)
    endforeach()
    ament_add_test(room_axis COMMAND "${Python3_EXECUTABLE}"
      "${CMAKE_CURRENT_SOURCE_DIR}/test/test_control.py" "$<TARGET_FILE:r550_driver>" room
      GENERATE_RESULT_FOR_RETURN_CODE_ZERO TIMEOUT 40)
    ament_add_test(depth_axis COMMAND "${Python3_EXECUTABLE}"
      "${CMAKE_CURRENT_SOURCE_DIR}/test/test_control.py" "$<TARGET_FILE:r550_driver>" depth
      GENERATE_RESULT_FOR_RETURN_CODE_ZERO TIMEOUT 40)
    ament_add_test(fusion_axis COMMAND "${Python3_EXECUTABLE}"
      "${CMAKE_CURRENT_SOURCE_DIR}/test/test_control.py" "$<TARGET_FILE:r550_driver>" fusion
      GENERATE_RESULT_FOR_RETURN_CODE_ZERO TIMEOUT 40)
    ament_add_test(calibration COMMAND "${Python3_EXECUTABLE}"
      "${CMAKE_CURRENT_SOURCE_DIR}/test/test_control.py" "$<TARGET_FILE:r550_driver>" ground
      GENERATE_RESULT_FOR_RETURN_CODE_ZERO TIMEOUT 40)
    ament_add_test(control COMMAND "${Python3_EXECUTABLE}"
      "${CMAKE_CURRENT_SOURCE_DIR}/test/test_control.py" "$<TARGET_FILE:r550_driver>"
      GENERATE_RESULT_FOR_RETURN_CODE_ZERO TIMEOUT 40)
    ament_add_test(shutdown COMMAND "${Python3_EXECUTABLE}"
      "${CMAKE_CURRENT_SOURCE_DIR}/test/test_shutdown.py" "$<TARGET_FILE:r550_driver>"
      GENERATE_RESULT_FOR_RETURN_CODE_ZERO TIMEOUT 90)
  endif()
  ament_package()
endif()
