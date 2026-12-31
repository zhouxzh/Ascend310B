#include <acl/acl.h>
#include "aclrtlaunch_add_custom.h"
#include "aclrtlaunch_mat_add_custom.h"
#include "add_tiling.h"

#include <cstdint>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

void Check(aclError result, const char *operation)
{
    if (result != ACL_SUCCESS) {
        throw std::runtime_error(std::string(operation) + " failed: " + std::to_string(result));
    }
}

struct Runtime {
    bool initialized = false;
    bool deviceSet = false;
    aclrtStream stream = nullptr;

    ~Runtime()
    {
        if (stream != nullptr) {
            aclrtDestroyStream(stream);
        }
        if (deviceSet) {
            aclrtResetDevice(0);
        }
        if (initialized) {
            aclFinalize();
        }
    }

    void Open()
    {
        Check(aclInit(nullptr), "aclInit");
        initialized = true;
        Check(aclrtSetDevice(0), "aclrtSetDevice");
        deviceSet = true;
        Check(aclrtCreateStream(&stream), "aclrtCreateStream");
    }
};

class DeviceBuffer {
public:
    explicit DeviceBuffer(size_t bytes) : bytes_(bytes)
    {
        Check(aclrtMalloc(&data_, bytes_, ACL_MEM_MALLOC_HUGE_FIRST), "aclrtMalloc");
    }

    ~DeviceBuffer()
    {
        aclrtFree(data_);
    }

    DeviceBuffer(const DeviceBuffer &) = delete;
    DeviceBuffer &operator=(const DeviceBuffer &) = delete;

    uint8_t *Data() const { return static_cast<uint8_t *>(data_); }

    void Upload(const void *source) const
    {
        Check(aclrtMemcpy(data_, bytes_, source, bytes_, ACL_MEMCPY_HOST_TO_DEVICE), "aclrtMemcpy H2D");
    }

    void Download(void *destination) const
    {
        Check(aclrtMemcpy(destination, bytes_, data_, bytes_, ACL_MEMCPY_DEVICE_TO_HOST), "aclrtMemcpy D2H");
    }

private:
    void *data_ = nullptr;
    size_t bytes_;
};

void VerifyAdd(aclrtStream stream, bool matrix)
{
    const uint32_t count = matrix ? 128 * 257 : 4093;
    const uint32_t blocks = matrix ? 2 : 1;
    const uint32_t tiles = matrix ? 16 : 1;
    // Each tile uses two queue slots and each DMA segment is 32-byte aligned.
    const uint32_t quantum = blocks * tiles * 2 * (32 / sizeof(float));
    const uint32_t padded = (count + quantum - 1) / quantum * quantum;
    const AddTiling tiling{padded, tiles};
    const size_t bytes = padded * sizeof(float);
    std::vector<float> x(padded, 0.0F), y(padded, 0.0F);
    std::vector<float> result(padded, std::numeric_limits<float>::quiet_NaN());
    for (uint32_t i = 0; i < count; ++i) {
        x[i] = static_cast<int>(i % 31) - 15;
        y[i] = static_cast<int>(i % 23) - 11;
    }

    DeviceBuffer devX(bytes), devY(bytes), devResult(bytes), devTiling(sizeof(tiling));
    devX.Upload(x.data());
    devY.Upload(y.data());
    devResult.Upload(result.data());
    devTiling.Upload(&tiling);
    if (matrix) {
        Check(ACLRT_LAUNCH_KERNEL(mat_add_custom)(blocks, stream, devX.Data(), devY.Data(), devResult.Data(),
                                                 devTiling.Data()), "launch mat_add_custom");
    } else {
        Check(ACLRT_LAUNCH_KERNEL(add_custom)(blocks, stream, devX.Data(), devY.Data(), devResult.Data(),
                                             devTiling.Data()), "launch add_custom");
    }
    Check(aclrtSynchronizeStream(stream), "aclrtSynchronizeStream");
    devResult.Download(result.data());

    for (uint32_t i = 0; i < padded; ++i) {
        if (result[i] != x[i] + y[i]) {
            throw std::runtime_error("NPU addition differs from the CPU reference at index " + std::to_string(i));
        }
    }
    std::cout << (matrix ? "matrix 128x257" : "vector") << " PASS: " << count << " elements, "
              << padded << " after padding, " << blocks << " blocks, " << tiles << " tiles per block\n";
}

}  // namespace

int main(int argc, char **argv)
{
    const std::string mode = argc == 2 ? argv[1] : "both";
    if (argc > 2 || (mode != "both" && mode != "vector" && mode != "matrix")) {
        std::cerr << "Usage: chapter7_add [both|vector|matrix]\n";
        return 2;
    }
    try {
        Runtime runtime;
        runtime.Open();
        if (mode != "matrix") {
            VerifyAdd(runtime.stream, false);
        }
        if (mode != "vector") {
            VerifyAdd(runtime.stream, true);
        }
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
    return 0;
}
