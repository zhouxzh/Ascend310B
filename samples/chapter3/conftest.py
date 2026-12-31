"""Use reproducible inputs and inference context for the Chapter 3 comparisons."""

from functools import reduce

import pytest
import torch


def pytest_addoption(parser):
    parser.addoption("--keep-npu-dtype", action="store_true", help="Compile with the input dtype preserved by CANN.")
    parser.addoption("--native-avgpool", action="store_true", help="Use native NPU padding to diagnose AvgPool2d semantics.")
    parser.addoption("--native-maxpool", action="store_true", help="Use native NPU FP32 MaxPool2d to diagnose kernel support.")


def pytest_configure(config):
    if config.getoption("--keep-npu-dtype"):
        import torch_npu

        torch_npu.npu.set_option({"ACL_PRECISION_MODE": "must_keep_origin_dtype"})


@pytest.fixture(autouse=True)
def inference_mode():
    torch.random.default_generator.manual_seed(2026)
    with torch.no_grad():
        yield
    if torch.npu.is_available():
        torch.npu.empty_cache()


@pytest.fixture
def avgpool_on_npu(request):
    def forward(layer, tensor):
        if request.config.getoption("--native-avgpool") or not layer.padding or not layer.count_include_pad:
            return layer(tensor)

        # CANN 8 may exclude implicit padding from the divisor. Materialize the zeros.
        padding = (layer.padding,) * 4
        return torch.nn.functional.avg_pool2d(
            torch.nn.functional.pad(tensor, padding), layer.kernel_size, stride=layer.stride
        )

    return forward


def pool_output_size(size, kernel, stride, padding, ceil_mode):
    rounding = stride - 1 if ceil_mode else 0
    count = (size + 2 * padding - kernel + rounding) // stride + 1
    if ceil_mode and (count - 1) * stride >= size + padding:
        count -= 1
    return count


@pytest.fixture
def maxpool_fp32_on_npu(request):
    def forward(layer, tensor):
        if request.config.getoption("--native-maxpool"):
            return layer(tensor)

        # These forward cases use square kernels, dilation 1 and no indices.
        kernel, stride, padding = layer.kernel_size, layer.stride, layer.padding
        height, width = tensor.shape[-2:]
        out_h = pool_output_size(height, kernel, stride, padding, layer.ceil_mode)
        out_w = pool_output_size(width, kernel, stride, padding, layer.ceil_mode)
        bottom = max(padding, (out_h - 1) * stride + kernel - height - padding)
        right = max(padding, (out_w - 1) * stride + kernel - width - padding)
        if bottom or right or padding:
            tensor = torch.nn.functional.pad(tensor, (padding, right, padding, bottom), value=float("-inf"))
        windows = (
            tensor[..., row:row + out_h * stride:stride, col:col + out_w * stride:stride]
            for row in range(kernel)
            for col in range(kernel)
        )
        return reduce(torch.maximum, windows)

    return forward
