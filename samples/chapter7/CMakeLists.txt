cmake_minimum_required(VERSION 3.16)
project(chapter7_ascendc LANGUAGES C CXX)

set(ASCEND_CANN_PACKAGE_PATH "/usr/local/Ascend/ascend-toolkit/latest" CACHE PATH "CANN Toolkit directory")
set(SOC_VERSION "" CACHE STRING "Target Ascend SoC")
if(NOT SOC_VERSION MATCHES "^Ascend310B[14]$")
    message(FATAL_ERROR "Set SOC_VERSION to the SoC reported by the board, Ascend310B1 or Ascend310B4")
endif()

set(kernel_cmake "${ASCEND_CANN_PACKAGE_PATH}/compiler/tikcpp/ascendc_kernel_cmake/ascendc.cmake")
if(NOT EXISTS "${kernel_cmake}")
    message(FATAL_ERROR "Ascend C kernel CMake support was not found at ${kernel_cmake}")
endif()
set(RUN_MODE npu)
set(ASCEND_KERNEL_LAUNCH_ONLY ON)
include("${kernel_cmake}")

ascendc_library(chapter7_kernels STATIC
    add_ascendc/add_custom.cpp
    mat_add_tiling/mat_add_custom.cpp
)
add_executable(chapter7_add add_host.cpp)
target_compile_features(chapter7_add PRIVATE cxx_std_17)
target_link_libraries(chapter7_add PRIVATE chapter7_kernels)
