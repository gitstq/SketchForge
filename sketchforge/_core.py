"""sketchforge._core — 确定性哈希与序列化基础设施.

设计要点（区别于直接调用内置 ``hash()`` 的实现）:

* 内置 ``hash()`` 受 ``PYTHONHASHSEED`` 随机化影响, 同一元素在不同进程
  得到不同位置, 无法持久化/跨平台合并. 本库统一使用 ``blake2b`` 作为
  确定性哈希源, 保证任意进程、任意机器上结果完全一致.
* Kirsch–Mitzenmacher 双散列: 用两个 64 位哈希 h1/h2 派生第 i 个哈希值
  ``h_i = (h1 + i*h2) mod m``. 数学效果等同 k 个独立哈希, 但只需 2 次摘要
  计算, 大幅降低元素数较大时的开销.
* 所有结构共享统一的二进制封装格式: ``magic(4) | version(1) | payload``,
  便于版本校验与损坏检测.

零第三方依赖, 仅用 Python 标准库.
"""

from __future__ import annotations

import hashlib
import math
import struct
from typing import Any, Iterator, Union

__all__ = [
    "hash64",
    "double_hash",
    "hash_bytes",
    "Frame",
    "Sketch",
    "optimal_bloom_params",
    "ceil_pow2",
    "BytesLike",
]

BytesLike = Union[str, bytes, bytearray, memoryview, int, float]


def _to_bytes(value: BytesLike) -> bytes:
    """把受支持的元素类型稳定地转换为字节串.

    ``str`` 用 UTF-8 编码; ``int``/``float`` 用固定端序打包, 避免 ``str(1)``
    与 ``str(1.0)`` 之类的歧义; 二进制类型原样返回.
    """
    if isinstance(value, str):
        return value.encode("utf-8")
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value)
    if isinstance(value, bool):  # bool 是 int 子类, 需先判断
        return b"\x01" if value else b"\x00"
    if isinstance(value, int):
        # 支持任意精度整数: 带符号、固定 8 字节倍数长度 + 长度前缀
        raw = value.to_bytes(max(1, (value.bit_length() + 8) // 8), "big", signed=True)
        return b"\x00" + struct.pack(">I", len(raw)) + raw
    if isinstance(value, float):
        return b"\x01" + struct.pack(">d", value)
    raise TypeError(
        f"不支持的元素类型 {type(value).__name__}; "
        "仅接受 str / bytes / int / float / bool"
    )


def hash64(value: BytesLike, *, seed: int = 0) -> int:
    """返回元素的确定性 64 位无符号哈希值.

    ``seed`` 允许同一数据派生彼此独立哈希流（用于 MinHash 置换等场景）.
    """
    data = _to_bytes(value)
    h = hashlib.blake2b(data, digest_size=8, person=b"sketchforge", key=int(seed).to_bytes(8, "big", signed=False) if seed else b"")
    return int.from_bytes(h.digest(), "big", signed=False)


def hash_bytes(data: bytes, *, person: bytes = b"sketchforge", digest_size: int = 8) -> bytes:
    """对原始字节做带域名分隔(person)的 blake2b 摘要."""
    return hashlib.blake2b(data, digest_size=digest_size, person=person).digest()


def double_hash(value: BytesLike, seed: int = 0) -> tuple[int, int]:
    """返回用于 Kirsch–Mitzenmacher 双散列的 ``(h1, h2)``.

    ``h2`` 保证为奇数（与 2 的幂取模时保证与模数互质）, 避免出现退化循环.
    """
    data = _to_bytes(value)
    if seed:
        key = int(seed).to_bytes(8, "big", signed=False)
        h1 = int.from_bytes(hashlib.blake2b(data, digest_size=8, person=b"skf-h1", key=key).digest(), "big")
        h2 = int.from_bytes(hashlib.blake2b(data, digest_size=8, person=b"skf-h2", key=key).digest(), "big")
    else:
        h1 = int.from_bytes(hashlib.blake2b(data, digest_size=8, person=b"skf-h1").digest(), "big")
        h2 = int.from_bytes(hashlib.blake2b(data, digest_size=8, person=b"skf-h2").digest(), "big")
    return h1, h2 | 1  # 强制奇数


def optimal_bloom_params(n: int, p: float) -> tuple[int, int]:
    """给定期望容量 ``n`` 与目标假阳性率 ``p``, 返回 ``(m, k)``.

    ``m`` 为位数, ``k`` 为哈希函数个数:

        m = -n * ln(p) / (ln2)^2
        k = (m / n) * ln2
    """
    if n <= 0:
        raise ValueError("n 必须为正整数")
    if not (0.0 < p < 1.0):
        raise ValueError("p 必须位于 (0, 1) 区间")
    m = math.ceil(-n * math.log(p) / (math.log(2) ** 2))
    k = max(1, round((m / n) * math.log(2)))
    return max(1, m), k


def ceil_pow2(n: int) -> int:
    """返回不小于 ``n`` 的最小 2 的幂（``n>=1``）."""
    if n <= 1:
        return 1
    return 1 << (n - 1).bit_length()


class Frame:
    """统一的二进制封装: ``magic(4) | version(1) | payload``.

    :class:`Sketch` 子类只需实现 ``_serialize_payload`` / ``_load_payload``,
    即可获得带魔数校验与版本自检的持久化能力.
    """

    MAGIC = b"SKF\x00"
    VERSION = 1
    HEADER = 5

    @classmethod
    def wrap(cls, payload: bytes, *, magic: bytes, version: int) -> bytes:
        return magic[:4].ljust(4, b"\x00") + bytes([version]) + payload

    @classmethod
    def unwrap(cls, blob: bytes, *, magic: bytes, version: int) -> bytes:
        if len(blob) < cls.HEADER:
            raise ValueError("数据过短, 不是合法的 SketchForge 序列化数据")
        if blob[:4] != magic[:4]:
            raise ValueError(f"魔数不匹配: 期望 {magic[:4]!r}, 实际 {blob[:4]!r}")
        if blob[4] != version:
            raise ValueError(f"版本不匹配: 期望 {version}, 实际 {blob[4]}")
        return blob[cls.HEADER :]


class Sketch:
    """所有概率数据结构的抽象基类.

    子类需定义类属性 ``MAGIC``(4 字节) 与 ``VERSION``, 并实现:

    * ``_serialize_payload(self) -> bytes``
    * ``_load_payload(cls, payload: bytes) -> Sketch``
    """

    MAGIC: bytes = b"SKF\x00"
    VERSION: int = 1

    def _serialize_payload(self) -> bytes:  # pragma: no cover - 抽象方法
        raise NotImplementedError

    @classmethod
    def _load_payload(cls, payload: bytes):  # pragma: no cover - 抽象方法
        raise NotImplementedError

    def to_bytes(self) -> bytes:
        """序列化为紧凑的二进制数据（可跨进程、跨平台持久化）."""
        return Frame.wrap(self._serialize_payload(), magic=self.MAGIC, version=self.VERSION)

    @classmethod
    def from_bytes(cls, blob: bytes):
        """从二进制数据恢复结构, 自动校验魔数与版本."""
        payload = Frame.unwrap(blob, magic=cls.MAGIC, version=cls.VERSION)
        return cls._load_payload(payload)

    def save(self, path: str) -> None:
        """写入文件（原子替换, 避免写入中途损坏原文件）."""
        import os
        import tempfile

        blob = self.to_bytes()
        directory = os.path.dirname(os.path.abspath(path)) or "."
        fd, tmp = tempfile.mkstemp(dir=directory, prefix=".skf-")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(blob)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    @classmethod
    def load(cls, path: str):
        """从文件恢复结构."""
        with open(path, "rb") as f:
            return cls.from_bytes(f.read())

    def __repr__(self) -> str:
        return f"<{type(self).__name__} {self.stats()}>"

    def stats(self) -> str:  # pragma: no cover - 子类可覆盖
        return "sketch"
