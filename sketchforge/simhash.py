"""sketchforge.simhash — SimHash 近重复检测指纹.

与 MinHash 面向集合不同, SimHash 面向「文档/文本」: 把文档映射为 ``bits``
位二进制指纹, 两文档指纹的汉明距离越小内容越相似. 工业界广泛用于
网页去重、爬虫去重、评论聚类.

实现:

* 对文本先做 Unicode 感知的分词（词/字符 n-gram 可配置）, 每个 token
  用确定性 blake2b 映射为 ``bits`` 位向量;
* 对所有 token 向量逐位求和（权重可自定义）, 大于 0 置 1, 否则置 0;
* 提供汉明距离、相似度、近重复判定与指纹的十进制/十六进制表示.
"""

from __future__ import annotations

import re
import struct
import unicodedata
from collections import Counter
from typing import Iterable

from ._core import Sketch, hash_bytes

__all__ = ["SimHash"]

_TOKEN_RE = re.compile(r"[\w\u4e00-\u9fff]+", re.UNICODE)


def _tokenize(text: str, ngram: int) -> list[str]:
    """Unicode 感知分词: 提取连续「字母或汉字」片段, 再按需要生成字符 n-gram."""
    tokens: list[str] = []
    for match in _TOKEN_RE.finditer(unicodedata.normalize("NFKC", text)):
        word = match.group(0).lower()
        if ngram <= 1 or len(word) <= ngram:
            tokens.append(word)
        else:
            for i in range(len(word) - ngram + 1):
                tokens.append(word[i : i + ngram])
    return tokens


class SimHash(Sketch):
    """SimHash 指纹.

    :param bits: 指纹位数（常用 64, 必须能被 8 整除便于序列化）.
    :param ngram: 中文分词时字符 n-gram 大小（1 表示按整词）.
    """

    MAGIC = b"SMH\x00"
    VERSION = 1

    def __init__(self, bits: int = 64, *, ngram: int = 2) -> None:
        if bits <= 0 or bits % 8 != 0:
            raise ValueError("bits 必须为正且能被 8 整除")
        if ngram < 1:
            raise ValueError("ngram 必须 >= 1")
        self.bits = int(bits)
        self.ngram = int(ngram)
        self._value = 0  # 指纹整数表示

    @staticmethod
    def _token_vector(token: str, bits: int) -> list[int]:
        raw = hash_bytes(token.encode("utf-8"), person=b"skf-simhash", digest_size=bits // 8)
        value = int.from_bytes(raw, "big")
        return [1 if (value >> i) & 1 else -1 for i in range(bits)]

    def from_text(self, text: str, *, weights: dict[str, int] | None = None) -> "SimHash":
        """由文本计算指纹（原地设置并返回 self）."""
        tokens = _tokenize(text, self.ngram)
        return self.from_tokens(tokens, weights=weights)

    def from_tokens(
        self, tokens: Iterable[str], *, weights: dict[str, int] | None = None
    ) -> "SimHash":
        """由 token 序列计算指纹.

        ``weights`` 可为部分 token 指定权重（词频加权）, 未指定者为 1.
        """
        counts = Counter(tokens)
        vector = [0] * self.bits
        for token, freq in counts.items():
            w = weights.get(token, freq) if weights else freq
            vec = self._token_vector(token, self.bits)
            for i, bit in enumerate(vec):
                vector[i] += bit * w
        value = 0
        for i, total in enumerate(vector):
            if total > 0:
                value |= 1 << i
        self._value = value
        return self

    # 便于直接构造: SimHash.from_text("...", bits=64) 的类方法风格封装
    @classmethod
    def of(cls, text: str, bits: int = 64, *, ngram: int = 2) -> "SimHash":
        """工厂方法: 一步从文本生成 SimHash 指纹."""
        return cls(bits=bits, ngram=ngram).from_text(text)

    @property
    def value(self) -> int:
        return self._value

    def hamming_distance(self, other: "SimHash") -> int:
        """计算与另一指纹的汉明距离."""
        self._assert_compatible(other)
        return (self._value ^ other._value).bit_count()

    def similarity(self, other: "SimHash") -> float:
        """返回 [0,1] 的相似度: ``1 - 汉明距离 / bits``."""
        self._assert_compatible(other)
        return 1.0 - self.hamming_distance(other) / self.bits

    def is_near_duplicate(self, other: "SimHash", threshold: int | None = None) -> bool:
        """判定是否为近重复.

        ``threshold`` 为允许的最大汉明距离; 未指定时取 ``bits * 0.125``
        （即相似度 >= 87.5%）, 这是常用经验阈值.
        """
        if threshold is None:
            threshold = max(1, self.bits // 8)
        return self.hamming_distance(other) <= threshold

    def hex(self) -> str:
        return format(self._value, f"0{self.bits // 4}x")

    def _assert_compatible(self, other: "SimHash") -> None:
        if not isinstance(other, SimHash):
            raise TypeError("只能与 SimHash 比较")
        if self.bits != other.bits or self.ngram != other.ngram:
            raise ValueError("bits 或 ngram 不一致, 指纹不可比较")

    def stats(self) -> str:
        return f"bits={self.bits} ngram={self.ngram} hex={self.hex()}"

    def _serialize_payload(self) -> bytes:
        return struct.pack(">BBQ", self.bits // 8, self.ngram, self._value)

    @classmethod
    def _load_payload(cls, payload: bytes) -> "SimHash":
        if len(payload) < 10:
            raise ValueError("SimHash 载荷过短")
        byte_len, ngram, value = struct.unpack(">BBQ", payload[:10])
        obj = cls(bits=byte_len * 8, ngram=ngram)
        obj._value = value
        return obj
