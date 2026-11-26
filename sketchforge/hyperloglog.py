"""sketchforge.hyperloglog — HyperLogLog 基数估计器.

以 ``O(2^p)`` 字节的固定内存估计海量数据流中不同元素的数量（基数）,
标准误差约 ``1.04 / sqrt(2^p)``. 实现了工程上必需的三段式修正:

* 小范围修正 (Linear Counting): 基数为 0 与小基数场景;
* 中范围: 原始 HLL 调和平均;
* 大范围修正: 消除 2^32 附近的哈希冲突偏差.

哈希使用确定性 blake2b（32 位摘要）, 跨进程可复现, 可持久化、可合并.
"""

from __future__ import annotations

import math
import struct
from typing import Iterable

from ._core import Sketch, hash_bytes

__all__ = ["HyperLogLog"]


class HyperLogLog(Sketch):
    """HyperLogLog 基数估计.

    :param p: 精度参数, 取值 4..16, 寄存器数 ``m = 2^p``. p 越大越精确但
              占用内存越多.
    """

    MAGIC = b"HLL\x00"
    VERSION = 1
    # 大范围修正阈值: 2^32 / 30
    LARGE_RANGE_CORRECTION = (1 << 32) / 30.0

    def __init__(self, p: int = 12) -> None:
        if not (4 <= p <= 16):
            raise ValueError("p 必须在 [4, 16] 区间")
        self.p = int(p)
        self.m = 1 << self.p
        self._reg = bytearray(self.m)  # 每项存前导零计数 +1（0 表示空）
        self._alpha = self._alpha_m(self.m)

    @staticmethod
    def _alpha_m(m: int) -> float:
        if m == 16:
            return 0.673
        if m == 32:
            return 0.697
        if m == 64:
            return 0.709
        return 0.7213 / (1.0 + 1.079 / m)

    @staticmethod
    def _rho(word: int, p: int) -> int:
        """计算 ``word`` 二进制最高位之后连续 0 的个数 + 1."""
        # word 为 (32-p) 位有效值; rho ∈ [1, 32-p+1]
        bits = 32 - p
        if word == 0:
            return bits + 1
        # 找到最高 1 位的位置, 其下方连续 0 的个数 + 1
        return bits - word.bit_length() + 1

    def add(self, item) -> "HyperLogLog":
        """加入一个元素."""
        if isinstance(item, str):
            data = item.encode("utf-8")
        elif isinstance(item, (bytes, bytearray, memoryview)):
            data = bytes(item)
        else:
            from ._core import _to_bytes

            data = _to_bytes(item)
        digest = hash_bytes(data, person=b"skf-hll", digest_size=4)
        x = int.from_bytes(digest, "big")  # 32 位
        idx = x >> (32 - self.p)  # 高 p 位作为寄存器索引
        w = x & ((1 << (32 - self.p)) - 1)  # 剩余低位
        rho = self._rho(w, self.p)
        if rho > self._reg[idx]:
            self._reg[idx] = rho
        return self

    def update(self, items: Iterable) -> "HyperLogLog":
        for item in items:
            self.add(item)
        return self

    def count(self) -> int:
        """返回基数的点估计（已四舍五入取整）."""
        m = self.m
        # 调和平均
        z = sum(2.0 ** -r for r in self._reg)
        raw = self._alpha * m * m / z

        # 小范围修正: Linear Counting
        if raw <= 2.5 * m:
            zeros = sum(1 for r in self._reg if r == 0)
            if zeros > 0:
                estimate = m * math.log(m / zeros)
                return int(round(estimate))
            return int(round(raw))

        # 大范围修正: 消除哈希空间冲突偏差
        if raw > self.LARGE_RANGE_CORRECTION:
            estimate = -(1 << 32) * math.log(1.0 - raw / (1 << 32))
            return int(round(estimate))

        return int(round(raw))

    def __len__(self) -> int:
        return self.count()

    def error_rate(self) -> float:
        """返回理论相对标准误差."""
        return 1.04 / math.sqrt(self.m)

    def merge(self, other: "HyperLogLog") -> "HyperLogLog":
        """逐寄存器取 max, 返回新结构（p 须一致）."""
        self._assert_compatible(other)
        out = HyperLogLog(p=self.p)
        out._reg = bytearray(max(a, b) for a, b in zip(self._reg, other._reg))
        return out

    def merge_into(self, other: "HyperLogLog") -> "HyperLogLog":
        self._assert_compatible(other)
        for i, val in enumerate(other._reg):
            if val > self._reg[i]:
                self._reg[i] = val
        return self

    def _assert_compatible(self, other: "HyperLogLog") -> None:
        if not isinstance(other, HyperLogLog):
            raise TypeError("只能与 HyperLogLog 合并")
        if self.p != other.p:
            raise ValueError(f"p 不一致: {self.p} vs {other.p}")

    def stats(self) -> str:
        return f"p={self.p} m={self.m} est≈{self.count()} err≈{self.error_rate():.3%}"

    def _serialize_payload(self) -> bytes:
        return bytes([self.p]) + bytes(self._reg)

    @classmethod
    def _load_payload(cls, payload: bytes) -> "HyperLogLog":
        if len(payload) < 1:
            raise ValueError("HyperLogLog 载荷过短")
        p = payload[0]
        obj = cls(p=p)
        reg = payload[1:]
        if len(reg) != obj.m:
            raise ValueError(f"寄存器数不符: 期望 {obj.m}, 实际 {len(reg)}")
        obj._reg = bytearray(reg)
        return obj
