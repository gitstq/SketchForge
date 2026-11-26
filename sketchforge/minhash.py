"""sketchforge.minhash — MinHash 集合相似度估计.

用 ``k`` 个哈希置换的最小哈希值签名, 在固定内存下无偏估计两集合的
Jaccard 相似度: ``|A∩B| / |A∪B| ≈ 签名相等位置比例``.

实现细节:

* 置换由 blake2b 派生的 ``(a, b)`` 对构成, 在 64 位麦森素数
  ``2^61 - 1`` 上做仿射变换, 避免浮点误差与哈希碰撞;
* 支持增量 ``add``、批量 ``update``、签名 ``merge``（逐位置取 min）;
* 提供 ``jaccard`` 与 ``contains``(子集包含度) 估计.
"""

from __future__ import annotations

import struct
from typing import Iterable

from ._core import Sketch, double_hash, hash64

__all__ = ["MinHash"]

_PRIME = (1 << 61) - 1


class MinHash(Sketch):
    """MinHash 签名.

    :param num_perm: 置换数量, 越大估计方差越小（常用 64/128/256）.
    :param seed: 置换种子, 相同 seed 的签名才可比较.
    """

    MAGIC = b"MNH\x00"
    VERSION = 1

    def __init__(self, num_perm: int = 128, *, seed: int = 0) -> None:
        if num_perm <= 0:
            raise ValueError("num_perm 必须为正整数")
        if num_perm > 65535:
            raise ValueError("num_perm 上限为 65535")
        self.num_perm = int(num_perm)
        self.seed = int(seed)
        # 用双哈希为每个置换派生 (a, b) 仿射参数, a != 0
        self._a: list[int] = []
        self._b: list[int] = []
        for i in range(self.num_perm):
            h1, h2 = double_hash(f"skf-minhash:{self.seed}:{i}")
            self._a.append((h1 % (_PRIME - 1)) + 1)
            self._b.append(h2 % _PRIME)
        self._sig = [_PRIME] * self.num_perm  # 全为最大值表示空集

    def _hashes(self, item) -> Iterable[int]:
        x = hash64(item) % _PRIME
        for a, b in zip(self._a, self._b):
            yield (a * x + b) % _PRIME

    def add(self, item) -> "MinHash":
        """向集合加入一个元素."""
        for i, h in enumerate(self._hashes(item)):
            if h < self._sig[i]:
                self._sig[i] = h
        return self

    def update(self, items: Iterable) -> "MinHash":
        for item in items:
            self.add(item)
        return self

    @property
    def signature(self) -> list[int]:
        """返回签名副本."""
        return list(self._sig)

    def is_empty(self) -> bool:
        return all(v == _PRIME for v in self._sig)

    def jaccard(self, other: "MinHash") -> float:
        """估计与 ``other`` 的 Jaccard 相似度, 返回 [0,1]."""
        self._assert_compatible(other)
        if self.is_empty() or other.is_empty():
            return 0.0
        matches = sum(1 for a, b in zip(self._sig, other._sig) if a == b)
        return matches / self.num_perm

    def contains_estimate(self, other: "MinHash") -> float:
        """估计 ``other`` 被 self 包含的比例 (|A∩B|/|B|).

        通过统计 ``other`` 的签名值有多少在 self 中同样出现来近似.
        """
        self._assert_compatible(other)
        if other.is_empty():
            return 0.0
        set_a = set(self._sig)
        matches = sum(1 for v in other._sig if v in set_a)
        return matches / self.num_perm

    def merge(self, other: "MinHash") -> "MinHash":
        """集合并（逐位置取 min）, 返回新签名. 近似 ``self ∪ other``."""
        self._assert_compatible(other)
        out = MinHash(num_perm=self.num_perm, seed=self.seed)
        out._sig = [min(a, b) for a, b in zip(self._sig, other._sig)]
        return out

    def merge_into(self, other: "MinHash") -> "MinHash":
        self._assert_compatible(other)
        for i, val in enumerate(other._sig):
            if val < self._sig[i]:
                self._sig[i] = val
        return self

    def _assert_compatible(self, other: "MinHash") -> None:
        if not isinstance(other, MinHash):
            raise TypeError("只能与 MinHash 比较")
        if self.num_perm != other.num_perm or self.seed != other.seed:
            raise ValueError("置换数量或 seed 不一致, 签名不可比较")

    def stats(self) -> str:
        filled = sum(1 for v in self._sig if v != _PRIME)
        return f"k={self.num_perm} filled={filled}/{self.num_perm} seed={self.seed}"

    def _serialize_payload(self) -> bytes:
        head = struct.pack(">HI", self.num_perm, self.seed)
        return head + struct.pack(f">{self.num_perm}Q", *self._sig)

    @classmethod
    def _load_payload(cls, payload: bytes) -> "MinHash":
        if len(payload) < 6:
            raise ValueError("MinHash 载荷过短")
        num_perm, seed = struct.unpack(">HI", payload[:6])
        obj = cls(num_perm=num_perm, seed=seed)
        sig = struct.unpack(f">{num_perm}Q", payload[6 : 6 + num_perm * 8])
        obj._sig = list(sig)
        return obj
