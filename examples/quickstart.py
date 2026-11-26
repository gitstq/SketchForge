"""SketchForge 快速上手示例 — 六大结构一次看懂."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sketchforge import (
    BloomFilter, CountingBloomFilter, CountMinSketch,
    HyperLogLog, MinHash, SimHash,
)

def main():
    # 1. 布隆过滤器：成员判定
    bf = BloomFilter(capacity=10_000, error_rate=0.001)
    for i in range(1000):
        bf.add(f"user:{i}")
    print("BloomFilter   :", "user:42" in bf, "user:9999" in bf, bf.stats())

    # 2. 计数布隆：可删除
    cbf = CountingBloomFilter(capacity=1000)
    cbf.add("cache:page1").add("cache:page2")
    cbf.remove("cache:page1")
    print("CountingBloom :", "cache:page1" in cbf, "cache:page2" in cbf)

    # 3. Count-Min：频率估计
    cms = CountMinSketch(epsilon=0.001)
    for _ in range(500):
        cms.add("hotkey")
    print("CountMinSketch:", cms.estimate("hotkey"), cms.error_bound())

    # 4. HyperLogLog：基数估计
    hll = HyperLogLog(p=14)
    hll.update(f"ip-{i}" for i in range(100_000))
    print("HyperLogLog   :", len(hll), f"err={hll.error_rate():.2%}")

    # 5. MinHash：集合相似度
    a = MinHash(128).update(["a", "b", "c"])
    b = MinHash(128).update(["a", "b", "d"])
    print("MinHash       :", f"jaccard={a.jaccard(b):.3f}")

    # 6. SimHash：文档近重复
    s1 = SimHash.of("SketchForge 是一个零依赖概率数据结构工具箱")
    s2 = SimHash.of("SketchForge 是零依赖的概率数据结构工具箱")
    print("SimHash       :", f"sim={s1.similarity(s2):.3f}", s1.is_near_duplicate(s2))

if __name__ == "__main__":
    main()
