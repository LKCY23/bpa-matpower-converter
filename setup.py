# -*- coding: utf-8 -*-
"""
BPA ↔ MATPOWER 双向转换器

提供以下功能：
1. BPA → MATPOWER: 将中国PSD-BPA格式的潮流算例转换为MATPOWER case格式
2. MATPOWER → BPA: 将MATPOWER case格式转换为BPA格式
"""

import os
from setuptools import setup, find_packages

# 读取README
with open("README.md", encoding="utf-8") as f:
    long_description = f.read()

setup(
    name="power-converter",
    version="1.0.0",
    author="Power System Research",
    description="Bidirectional converter between PSD-BPA and MATPOWER formats",
    long_description=long_description,
    long_description_content_type="text/markdown",
    packages=find_packages(where="src"),
    package_dir={"": "src"},
    python_requires=">=3.8",
    install_requires=[
        "numpy>=1.20.0",
    ],
    extras_require={
        "dev": [
            "pytest>=7.0.0",
            "pytest-cov>=4.0.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "bpa2mpc=bpa2matpower.cli:bpa2mpc_main",
            "mpc2bpa=matpower2bpa.convert:main",
        ],
    },
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Science/Research",
        "Topic :: Scientific/Engineering",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "License :: OSI Approved :: MIT License",
    ],
    keywords="power-system BPA MATPOWER converter潮流计算",
)