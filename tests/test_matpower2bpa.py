"""
Test MATPOWER to BPA conversion.

Tests the conversion pipeline using IEEE standard test cases.
"""

import sys
import os

# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from matpower2bpa import convert_file, savebpa


def test_conversion(mpc_file: str, output_file: str = None):
    """测试转换

    Args:
        mpc_file: MATPOWER case文件路径
        output_file: 输出文件路径（可选）
    """
    print(f"\n{'='*60}")
    print(f"Testing: {os.path.basename(mpc_file)}")
    print('='*60)

    # 转换
    try:
        case = convert_file(mpc_file)
    except Exception as e:
        print(f"ERROR: Failed to convert: {e}")
        return False

    # 打印摘要
    print(case.summary())

    # 保存
    if output_file:
        savebpa(case, output_file)
        print(f"\nOutput saved to: {output_file}")

        # 显示文件前几行
        print("\nFirst 30 lines of output:")
        with open(output_file, 'r') as f:
            for i, line in enumerate(f):
                if i >= 30:
                    break
                print(f"  {line.rstrip()}")

    return True


def main():
    """主测试入口"""
    # 测试数据路径
    matpower_path = 'C:/Users/admin/Downloads/matpower8.1/matpower8.1/data'
    output_dir = 'G:/大规模电网潮流算例项目/data'

    test_cases = [
        ('case30.m', 'ieee30_from_mpc.dat'),
        ('case118.m', 'ieee118_from_mpc.dat'),
        ('case300.m', 'ieee300_from_mpc.dat'),
    ]

    results = []
    for mpc_name, output_name in test_cases:
        mpc_file = os.path.join(matpower_path, mpc_name)
        output_file = os.path.join(output_dir, output_name)

        if not os.path.exists(mpc_file):
            print(f"\nSkipping {mpc_name}: file not found")
            results.append((mpc_name, None))
            continue

        success = test_conversion(mpc_file, output_file)
        results.append((mpc_name, success))

    # 总结
    print("\n" + "="*60)
    print("Test Summary")
    print("="*60)
    for name, success in results:
        if success is None:
            status = "SKIPPED"
        elif success:
            status = "PASSED"
        else:
            status = "FAILED"
        print(f"  {name}: {status}")

    # 返回状态
    failed = sum(1 for _, s in results if s is False)
    return failed == 0


if __name__ == '__main__':
    success = main()
    sys.exit(0 if success else 1)