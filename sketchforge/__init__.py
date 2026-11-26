"""SketchForge — 零依赖 · 确定性的概率数据结构工具箱.

纯 Python 标准库实现, 无第三方依赖, 完全离线可用. 所有结构都具备:

* **确定性**: 基于 blake2b 而非内置 ``hash()``, 跨进程/跨平台结果一致;
* **可持久化**: 统一的二进制封装（魔数 + 版本 + 载荷）, ``to_bytes`` /
  ``from_bytes`` / ``save`` / ``load``;
* **可合并**: Bloom 并集、CMS/HLL/MinHash 合并, 适合分布式聚合;
* **可观测**: ``stats()`` 提供参数与实时估计.

快速开始::

    from sketchforge import BloomFilter, HyperLogLog, MinHash, SimHash

    bf = BloomFilter(capacity=1000, error_rate=0.01)
    bf.add("user:42")
    assert "user:42" in bf

    hll = HyperLogLog(p=12)
    hll.update(f"ip-{i}" for i in range(100_000))
    print(len(hll))  # ≈ 100000
"""

from ._core import (
    Frame,
    Sketch,
    double_hash,
    hash64,
    hash_bytes,
    optimal_bloom_params,
)
from .bloom import BloomFilter, CountingBloomFilter
from .countmin import CountMinSketch, CountMinSketchConservative
from .hyperloglog import HyperLogLog
from .minhash import MinHash
from .simhash import SimHash

__version__ = "1.0.0"

__all__ = [
    "__version__",
    "BloomFilter",
    "CountingBloomFilter",
    "CountMinSketch",
    "CountMinSketchConservative",
    "HyperLogLog",
    "MinHash",
    "SimHash",
    "Sketch",
    "Frame",
    "hash64",
    "hash_bytes",
    "double_hash",
    "optimal_bloom_params",
]
