"""说明当前导航实验的数据来源。"""
import argparse


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--list', action='store_true')
    parser.add_argument('--check', action='store_true')
    parser.parse_args()
    print('当前导航实验使用实时 ROS 2 传感器数据，无固定课堂数据集。模型评价数据集及准备方法见 docs/15-r550-npu-multisensor-model-plan.md。')
