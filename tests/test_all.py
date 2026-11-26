"""SketchForge 全量单元测试.

运行: python3 -m unittest discover -s tests -v
覆盖: 正确性、假阳性率、估计误差、序列化往返、合并律、CLI、跨进程确定性.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sketchforge import (
    BloomFilter,
    CountMinSketch,
    CountMinSketchConservative,
    CountingBloomFilter,
    HyperLogLog,
    MinHash,
    SimHash,
    hash64,
    optimal_bloom_params,
)
from sketchforge.cli import main as cli_main


class TestCore(unittest.TestCase):
    def test_hash_deterministic(self):
        self.assertEqual(hash64("hello"), hash64("hello"))
        self.assertNotEqual(hash64("hello"), hash64("world"))

    def test_hash_type_stability(self):
        # 1 与 True 应产生不同表示, 但同类输入始终一致
        self.assertEqual(hash64(42), hash64(42))
        self.assertEqual(hash64(3.14), hash64(3.14))
        self.assertNotEqual(hash64(1), hash64(True))

    def test_optimal_params(self):
        m, k = optimal_bloom_params(1000, 0.01)
        self.assertGreater(m, 0)
        self.assertGreater(k, 0)
        with self.assertRaises(ValueError):
            optimal_bloom_params(0, 0.01)
        with self.assertRaises(ValueError):
            optimal_bloom_params(100, 1.5)


class TestBloom(unittest.TestCase):
    def test_no_false_negative(self):
        bf = BloomFilter(capacity=1000, error_rate=0.01)
        items = [f"item-{i}" for i in range(500)]
        bf.update(items)
        for it in items:
            self.assertIn(it, bf)

    def test_false_positive_rate_bounded(self):
        bf = BloomFilter(capacity=1000, error_rate=0.01)
        bf.update(f"in-{i}" for i in range(1000))
        fp = sum(1 for i in range(5000) if f"out-{i}" in bf) / 5000
        self.assertLess(fp, 0.03, f"假阳性率过高: {fp}")

    def test_serialize_roundtrip_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "bf.skf")
            bf = BloomFilter(capacity=500)
            bf.update(["a", "b", "c"])
            bf.save(p)
            bf2 = BloomFilter.load(p)
            for it in ["a", "b", "c"]:
                self.assertIn(it, bf2)
            self.assertEqual(bf.m, bf2.m)
            self.assertEqual(bf.k, bf2.k)

    def test_corrupt_data_rejected(self):
        with self.assertRaises(ValueError):
            BloomFilter.from_bytes(b"BAD\x00\x01garbage")

    def test_union(self):
        a = BloomFilter(capacity=500)
        a.update(["a", "b"])
        b = BloomFilter(capacity=500)
        b.update(["c", "d"])
        u = a | b
        for it in ["a", "b", "c", "d"]:
            self.assertIn(it, u)

    def test_dimension_mismatch(self):
        a = BloomFilter(capacity=100)
        b = BloomFilter(capacity=200)
        with self.assertRaises(ValueError):
            a.union(b)


class TestCountingBloom(unittest.TestCase):
    def test_add_remove_contains(self):
        cbf = CountingBloomFilter(capacity=500)
        cbf.add("x")
        self.assertIn("x", cbf)
        cbf.remove("x")
        self.assertNotIn("x", cbf)

    def test_serialize_roundtrip(self):
        cbf = CountingBloomFilter(capacity=500)
        cbf.update(["a", "b"])
        cbf2 = CountingBloomFilter.from_bytes(cbf.to_bytes())
        self.assertIn("a", cbf2)
        self.assertIn("b", cbf2)


class TestCountMin(unittest.TestCase):
    def test_no_underestimate(self):
        cms = CountMinSketch(epsilon=0.01, delta=0.01)
        for i in range(1000):
            cms.add("hot", 1)
        self.assertGreaterEqual(cms.estimate("hot"), 1000)

    def test_frequency_accuracy(self):
        cms = CountMinSketch(epsilon=0.005, delta=0.01)
        counts = {f"k{i}": (i % 10) + 1 for i in range(100)}
        for k, v in counts.items():
            cms.add(k, v)
        for k, v in counts.items():
            est = cms.estimate(k)
            self.assertGreaterEqual(est, v)
            self.assertLessEqual(est - v, 200, f"高估过多: {k} {v}->{est}")

    def test_merge(self):
        a = CountMinSketch(epsilon=0.01)
        b = CountMinSketch(epsilon=0.01)
        a.add("x", 5)
        b.add("x", 7)
        m = a.merge(b)
        self.assertGreaterEqual(m.estimate("x"), 12)

    def test_conservative(self):
        cms = CountMinSketchConservative(epsilon=0.01)
        cms.add("a", 3)
        self.assertGreaterEqual(cms.estimate("a"), 3)

    def test_serialize_roundtrip(self):
        cms = CountMinSketch(epsilon=0.01)
        cms.add("x", 9)
        cms2 = CountMinSketch.from_bytes(cms.to_bytes())
        self.assertEqual(cms2.estimate("x"), 9)


class TestHyperLogLog(unittest.TestCase):
    def test_empty(self):
        hll = HyperLogLog(p=12)
        self.assertEqual(len(hll), 0)

    def test_accuracy(self):
        n = 50000
        hll = HyperLogLog(p=14)
        hll.update(f"item-{i}" for i in range(n))
        est = len(hll)
        rel = abs(est - n) / n
        self.assertLess(rel, 0.05, f"基数误差过大: {est} vs {n} ({rel:.2%})")

    def test_dedup(self):
        hll = HyperLogLog(p=12)
        hll.update(["a"] * 1000 + ["b"] * 1000)
        self.assertLess(abs(len(hll) - 2), 3)

    def test_merge(self):
        a = HyperLogLog(p=12)
        b = HyperLogLog(p=12)
        a.update(f"a{i}" for i in range(1000))
        b.update(f"b{i}" for i in range(1000))
        m = a.merge(b)
        self.assertLess(abs(len(m) - 2000), 200)

    def test_p_mismatch(self):
        with self.assertRaises(ValueError):
            HyperLogLog(p=10).merge(HyperLogLog(p=12))

    def test_serialize_roundtrip(self):
        hll = HyperLogLog(p=12)
        hll.update(["a", "b", "c"])
        hll2 = HyperLogLog.from_bytes(hll.to_bytes())
        self.assertEqual(len(hll2), len(hll))


class TestMinHash(unittest.TestCase):
    def test_identical(self):
        a = MinHash(128)
        a.update(["x", "y", "z"])
        b = MinHash(128)
        b.update(["x", "y", "z"])
        self.assertAlmostEqual(a.jaccard(b), 1.0, places=6)

    def test_disjoint(self):
        a = MinHash(128)
        a.update(["a", "b"])
        b = MinHash(128)
        b.update(["x", "y"])
        self.assertLess(a.jaccard(b), 0.05)

    def test_jaccard_accuracy(self):
        a = MinHash(256)
        a.update(range(100))
        b = MinHash(256)
        b.update(range(50, 150))
        j = a.jaccard(b)  # 理论 50/150 ≈ 0.333
        self.assertLess(abs(j - 0.3333), 0.08, f"Jaccard 偏差: {j}")

    def test_merge(self):
        a = MinHash(128)
        a.update([1, 2])
        b = MinHash(128)
        b.update([3, 4])
        m = a.merge(b)
        u = MinHash(128)
        u.update([1, 2, 3, 4])
        self.assertGreater(m.jaccard(u), 0.9)

    def test_serialize_roundtrip(self):
        m = MinHash(64)
        m.update(["a", "b"])
        m2 = MinHash.from_bytes(m.to_bytes())
        self.assertAlmostEqual(m.jaccard(m2), 1.0)


class TestSimHash(unittest.TestCase):
    def test_identical_text(self):
        text = "SketchForge 是一个零依赖的概率数据结构工具箱"
        self.assertEqual(SimHash.of(text).hamming_distance(SimHash.of(text)), 0)

    def test_similar_text(self):
        a = SimHash.of("the quick brown fox jumps over the lazy dog")
        b = SimHash.of("the quick brown fox jumps over the lazy dog today")
        self.assertTrue(a.is_near_duplicate(b))
        self.assertGreater(a.similarity(b), 0.8)

    def test_different_text(self):
        a = SimHash.of("apple banana cherry")
        b = SimHash.of("completely unrelated content here")
        self.assertLess(a.similarity(b), 0.7)

    def test_hex_format(self):
        h = SimHash.of("test", bits=64)
        self.assertEqual(len(h.hex()), 16)
        int(h.hex(), 16)

    def test_serialize_roundtrip(self):
        h = SimHash.of("test text")
        h2 = SimHash.from_bytes(h.to_bytes())
        self.assertEqual(h.value, h2.value)


class TestCLI(unittest.TestCase):
    def test_info(self):
        r = subprocess.run(
            [sys.executable, "-m", "sketchforge.cli", "info"],
            capture_output=True, text=True,
            cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        )
        self.assertEqual(r.returncode, 0)
        data = json.loads(r.stdout.strip().splitlines()[-1])
        self.assertEqual(data["name"], "SketchForge")

    def test_hash_cli(self):
        r = subprocess.run(
            [sys.executable, "-m", "sketchforge.cli", "hash", "hello"],
            capture_output=True, text=True,
            cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        )
        self.assertEqual(r.returncode, 0)
        data = json.loads(r.stdout.strip())
        self.assertEqual(data["hello"], str(hash64("hello")))

    def test_cli_save_load(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "bf.skf")
            cwd = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            subprocess.run([sys.executable, "-m", "sketchforge.cli", "bloom", "a", "b",
                            "--add", "--save", p], capture_output=True, cwd=cwd, check=True)
            r = subprocess.run([sys.executable, "-m", "sketchforge.cli", "bloom", "a", "z",
                                "--check", "--file", p], capture_output=True, text=True, cwd=cwd)
            data = json.loads(r.stdout.strip())
            self.assertTrue(data["a"])
            self.assertFalse(data["z"])


class TestCrossProcessDeterminism(unittest.TestCase):
    def test_hash_stable_across_processes(self):
        code = "from sketchforge import hash64; print(hash64('deterministic'))"
        cwd = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        outs = set()
        for _ in range(3):
            r = subprocess.run([sys.executable, "-c", code], capture_output=True,
                               text=True, cwd=cwd, check=True)
            outs.add(r.stdout.strip())
        self.assertEqual(len(outs), 1, "不同进程哈希不一致!")


if __name__ == "__main__":
    unittest.main(verbosity=2)
