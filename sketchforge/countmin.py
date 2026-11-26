"""sketchforge.countmin — Count-Min Sketch 频率估计器.

用 ``(w, d)`` 二维计数器矩阵在亚线性空间内估计元素出现频率:

* 查询值恒为真实频率的上界（只高不低）;
* 误差上界为 ``epsilon * N``（置信度 ``1 - delta``）;
* 支持 ``epsilon``/``delta`` 自动推导矩阵尺寸, 以及带保守更新的
  ``CountMinSketchConservative`` 变体以进一步降低高估误差.
"""

from __future__ import annotations

import math
import struct
from typing import Iterable

from ._core import Sketch, double_hash

__all__ = ["CountMinSketch", "CountMinSketchConservative"]


class CountMinSketch(Sketch):
    """Count-Min Sketch.

    两种构造方式:

    * ``epsilon`` + ``delta`` (默认): 自动推导 ``w=ceil(e/epsilon)``,
      ``d=ceil(ln(1/delta))``;
    * ``width`` + ``depth``: 直接指定.
    """

    MAGIC = b"CMS\x00"
    VERSION = 1

    def __init__(
        self,
        epsilon: float = 0.001,
        delta: float = 0.01,
        *,
        width: int | None = None,
        depth: int | None = None,
    ) -> None:
        if width is None or depth is None:
            if not (0 < epsilon < 1):
                raise ValueError("epsilon 必须位于 (0,1)")
            if not (0 < delta < 1):
                raise ValueError("delta 必须位于 (0,1)")
            width = math.ceil(math.e / epsilon)
            depth = max(1, math.ceil(math.log(1 / delta)))
        self.w = int(width)
        self.d = int(depth)
        if self.w <= 0 or self.d <= 0:
            raise ValueError("width 与 depth 必须为正整数")
        self._table = [[0] * self.w for _ in range(self.d)]
        self._total = 0  # 已累加的总计数 N

    def _row_indexes(self, item) -> Iterable[int]:
        h1, h2 = double_hash(item)
        for i in range(self.d):
            yield (h1 + i * h2) % self.w

    def add(self, item, count: int = 1) -> "CountMinSketch":
        """为元素增加计数 ``count``."""
        if count < 0:
            raise ValueError("count 不能为负")
        for i, idx in enumerate(self._row_indexes(item)):
            self._table[i][idx] += count
        self._total += count
        return self

    def update(self, items: Iterable, count: int = 1) -> "CountMinSketch":
        for item in items:
            self.add(item, count)
        return self

    def estimate(self, item) -> int:
        """估计元素频率（真实频率的上界）."""
        return min(self._table[i][idx] for i, idx in enumerate(self._row_indexes(item)))

    def __getitem__(self, item) -> int:
        return self.estimate(item)

    @property
    def epsilon(self) -> float:
        return math.e / self.w

    @property
    def delta(self) -> float:
        return math.exp(-self.d)

    @property
    def total(self) -> int:
        """累加的总计数 N, 用于计算绝对误差上界 ``epsilon * N``."""
        return self._total

    def error_bound(self) -> float:
        """返回当前绝对误差上界 ``epsilon * N``."""
        return self.epsilon * self._total

    def merge(self, other: "CountMinSketch") -> "CountMinSketch":
        """逐槽相加, 返回新结构（维度须一致）."""
        self._assert_compatible(other)
        out = CountMinSketch(width=self.w, depth=self.d)
        out._table = [
            [a + b for a, b in zip(r1, r2)]
            for r1, r2 in zip(self._table, other._table)
        ]
        out._total = self._total + other._total
        return out

    def merge_into(self, other: "CountMinSketch") -> "CountMinSketch":
        """原地合并 ``other`` 到 self."""
        self._assert_compatible(other)
        for i in range(self.d):
            row = self._table[i]
            for j, val in enumerate(other._table[i]):
                row[j] += val
        self._total += other._total
        return self

    def _assert_compatible(self, other: "CountMinSketch") -> None:
        if not isinstance(other, CountMinSketch):
            raise TypeError("只能与 CountMinSketch 合并")
        if self.w != other.w or self.d != other.d:
            raise ValueError("矩阵维度(w/d)不一致, 无法合并")

    def stats(self) -> str:
        return (
            f"w={self.w} d={self.d} ε={self.epsilon:.4g} "
            f"δ={self.delta:.3g} N={self._total}"
        )

    def _serialize_payload(self) -> bytes:
        head = struct.pack(">IIQ", self.w, self.d, self._total)
        flat = [v for row in self._table for v in row]
        return head + struct.pack(f">{len(flat)}Q", *flat)

    @classmethod
    def _load_payload(cls, payload: bytes) -> "CountMinSketch":
        if len(payload) < 16:
            raise ValueError("CountMinSketch 载荷过短")
        w, d, total = struct.unpack(">IIQ", payload[:16])
        obj = cls(width=w, depth=d)
        n = w * d
        vals = struct.unpack(f">{n}Q", payload[16 : 16 + n * 8])
        obj._table = [list(vals[i * w : (i + 1) * w]) for i in range(d)]
        obj._total = total
        return obj


class CountMinSketchConservative(CountMinSketch):
    """保守更新变体（Conservative Update）.

    更新时仅当某行的槽值等于当前最小值（即候选最小行）才递增. 该技巧由
    Cormode 等提出, 可显著降低高估误差, 尤其适合偏斜分布的数据流.

    .. note:: 保守更新不满足线性可合并性, 因此 ``merge`` 语义不再成立;
       本类继承主要用于复用存储与查询逻辑, 不应与标准 CMS 混合合并.
    """

    MAGIC = b"CMC\x00"

    def add(self, item, count: int = 1) -> "CountMinSketchConservative":
        if count < 0:
            raise ValueError("count 不能为负")
        positions = list(self._row_indexes(item))
        current = [self._table[i][idx] for i, idx in enumerate(positions)]
        minimum = min(current)
        for (row, idx), val in zip(enumerate(positions), current):
            if val == minimum:
                self._table[row][idx] += count
        self._total += count
        return self
