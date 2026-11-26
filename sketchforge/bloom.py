"""sketchforge.bloom — 布隆过滤器与可计数布隆过滤器.

* :class:`BloomFilter`: 标准布隆过滤器, 支持最优参数自动推导、批量装载、
  ``|`` 并集合并、假阳性率实测与理论估计、二进制持久化.
* :class:`CountingBloomFilter`: 每个槽为 4 位计数器, 支持删除操作, 带
  计数溢出保护与下溢钳制.
"""

from __future__ import annotations

import math
import struct
from typing import Iterable

from ._core import Sketch, double_hash, optimal_bloom_params

__all__ = ["BloomFilter", "CountingBloomFilter"]


class BloomFilter(Sketch):
    """标准布隆过滤器.

    参数可以二选一指定:

    * ``capacity`` + ``error_rate``: 自动推导最优位数与哈希个数（推荐）;
    * ``m`` + ``k``: 直接指定位数与哈希函数个数.

    False Negative（假阴性）永不出现; False Positive（假阳性）概率由
    ``error_rate`` 控制.
    """

    MAGIC = b"BLM\x00"
    VERSION = 1

    def __init__(
        self,
        capacity: int | None = 1000,
        error_rate: float = 0.01,
        *,
        m: int | None = None,
        k: int | None = None,
    ) -> None:
        if m is None or k is None:
            if capacity is None:
                raise ValueError("需指定 capacity+error_rate 或同时指定 m+k")
            m, k = optimal_bloom_params(capacity, error_rate)
        self.m = int(m)
        self.k = int(k)
        if self.m <= 0 or self.k <= 0:
            raise ValueError("m 与 k 必须为正整数")
        # 位数向上取整到字节边界, 用 bytearray 紧凑存储
        self._bits = bytearray((self.m + 7) // 8)
        self._count = 0  # 已插入元素计数（供估算实际假阳性率）

    # ---------- 核心操作 ----------
    def _indexes(self, item) -> Iterable[int]:
        h1, h2 = double_hash(item)
        # Kirsch–Mitzenmacher: h_i = h1 + i*h2 (mod m)
        for i in range(self.k):
            yield (h1 + i * h2) % self.m

    def add(self, item) -> "BloomFilter":
        """插入单个元素, 返回 self 以便链式调用."""
        bits = self._bits
        for idx in self._indexes(item):
            bits[idx >> 3] |= 1 << (idx & 7)
        self._count += 1
        return self

    def update(self, items: Iterable) -> "BloomFilter":
        """批量插入."""
        for item in items:
            self.add(item)
        return self

    def __contains__(self, item) -> bool:
        bits = self._bits
        for idx in self._indexes(item):
            if not (bits[idx >> 3] >> (idx & 7)) & 1:
                return False
        return True

    def contains(self, item) -> bool:
        """``item in self`` 的显式方法形式."""
        return item in self

    # ---------- 集合运算 ----------
    def union(self, other: "BloomFilter") -> "BloomFilter":
        """与原结构做并集, 返回新结构. 两者维度必须一致."""
        self._assert_compatible(other)
        out = BloomFilter(m=self.m, k=self.k)
        out._bits = bytearray(a | b for a, b in zip(self._bits, other._bits))
        out._count = self._count + other._count
        return out

    __or__ = union

    def __ior__(self, other: "BloomFilter") -> "BloomFilter":
        self._assert_compatible(other)
        for i, b in enumerate(other._bits):
            self._bits[i] |= b
        self._count += other._count
        return self

    def _assert_compatible(self, other: "BloomFilter") -> None:
        if not isinstance(other, BloomFilter):
            raise TypeError("只能与 BloomFilter 合并")
        if self.m != other.m or self.k != other.k:
            raise ValueError("两个布隆过滤器维度(m/k)不一致, 无法合并")

    # ---------- 估计与统计 ----------
    def _set_bit_ratio(self) -> float:
        return sum(bin(byte).count("1") for byte in self._bits) / self.m

    def false_positive_rate(self) -> float:
        """基于当前置位比例, 估计实际假阳性率 ``r^k``."""
        return self._set_bit_ratio() ** self.k

    def estimated_count(self) -> int:
        """根据置位比例反推已插入元素数: ``-m/k * ln(1-r)``."""
        r = self._set_bit_ratio()
        if r >= 1.0:
            return self._count
        return max(0, round(-(self.m / self.k) * math.log(1 - r)))

    def stats(self) -> str:
        return (
            f"m={self.m} k={self.k} "
            f"inserted={self._count} fpr≈{self.false_positive_rate():.4g}"
        )

    # ---------- 序列化 ----------
    def _serialize_payload(self) -> bytes:
        return struct.pack(">IIQ", self.m, self.k, self._count) + bytes(self._bits)

    @classmethod
    def _load_payload(cls, payload: bytes) -> "BloomFilter":
        if len(payload) < 16:
            raise ValueError("BloomFilter 载荷过短")
        m, k, count = struct.unpack(">IIQ", payload[:16])
        obj = cls(m=m, k=k)
        obj._bits = bytearray(payload[16:])
        expected = (m + 7) // 8
        if len(obj._bits) != expected:
            raise ValueError(f"位数组长度不符: 期望 {expected}, 实际 {len(obj._bits)}")
        obj._count = count
        return obj


class CountingBloomFilter(Sketch):
    """4 位计数的布隆过滤器, 支持元素删除.

    每个槽为半字节(nibble), 两个槽共享一个字节, 内存为标准布隆的 4 倍,
    但换来可逆删除能力. 计数达到上限 15 时饱和, 后续自增会被钳制以避免
    静默溢出导致的错误删除.
    """

    MAGIC = b"CBL\x00"
    VERSION = 1
    MAX = 15

    def __init__(
        self,
        capacity: int | None = 1000,
        error_rate: float = 0.01,
        *,
        m: int | None = None,
        k: int | None = None,
    ) -> None:
        if m is None or k is None:
            if capacity is None:
                raise ValueError("需指定 capacity+error_rate 或同时指定 m+k")
            m, k = optimal_bloom_params(capacity, error_rate)
        self.m = int(m)
        self.k = int(k)
        self._slots = bytearray((self.m + 1) // 2)  # 每字节 2 个 nibble
        self._count = 0

    def _get(self, idx: int) -> int:
        byte = self._slots[idx >> 1]
        return (byte >> 4) & 0x0F if idx & 1 == 0 else byte & 0x0F

    def _set(self, idx: int, val: int) -> None:
        byte_idx = idx >> 1
        if idx & 1 == 0:
            self._slots[byte_idx] = (self._slots[byte_idx] & 0x0F) | ((val & 0x0F) << 4)
        else:
            self._slots[byte_idx] = (self._slots[byte_idx] & 0xF0) | (val & 0x0F)

    def _indexes(self, item) -> Iterable[int]:
        h1, h2 = double_hash(item)
        for i in range(self.k):
            yield (h1 + i * h2) % self.m

    def add(self, item) -> "CountingBloomFilter":
        """插入元素（计数加一, 上限钳制为 15）."""
        for idx in self._indexes(item):
            cur = self._get(idx)
            if cur < self.MAX:
                self._set(idx, cur + 1)
        self._count += 1
        return self

    def update(self, items: Iterable) -> "CountingBloomFilter":
        """批量插入."""
        for item in items:
            self.add(item)
        return self

    def remove(self, item) -> "CountingBloomFilter":
        """删除元素（计数减一, 下限钳制为 0）.

        若元素从未插入, 可能对无关元素产生误删; 这是计数布隆过滤器的
        已知语义, 调用方需保证删除的元素确实存在.
        """
        for idx in self._indexes(item):
            cur = self._get(idx)
            if cur > 0:
                self._set(idx, cur - 1)
        self._count = max(0, self._count - 1)
        return self

    def __contains__(self, item) -> bool:
        return all(self._get(idx) > 0 for idx in self._indexes(item))

    def contains(self, item) -> bool:
        return item in self

    def stats(self) -> str:
        return f"m={self.m} k={self.k} inserted={self._count} slots={len(self._slots)}"

    def _serialize_payload(self) -> bytes:
        return struct.pack(">IIQ", self.m, self.k, self._count) + bytes(self._slots)

    @classmethod
    def _load_payload(cls, payload: bytes) -> "CountingBloomFilter":
        if len(payload) < 16:
            raise ValueError("CountingBloomFilter 载荷过短")
        m, k, count = struct.unpack(">IIQ", payload[:16])
        obj = cls(m=m, k=k)
        obj._slots = bytearray(payload[16:])
        expected = (m + 1) // 2
        if len(obj._slots) != expected:
            raise ValueError(f"槽数组长度不符: 期望 {expected}, 实际 {len(obj._slots)}")
        obj._count = count
        return obj
