"""sketchforge.cli — 统一命令行入口.

子命令: bloom / cbf / cms / hll / minhash / simhash / hash / info.

设计遵循 Unix 哲学: 每行一条 JSON 结果, 便于管道与 Agent/CI 集成; 所有
输出走 stdout, 错误走 stderr 并返回非零退出码.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from . import (
    BloomFilter,
    CountMinSketch,
    CountingBloomFilter,
    HyperLogLog,
    MinHash,
    SimHash,
    __version__,
    hash64,
)


def _out(obj: Any) -> None:
    if isinstance(obj, (dict, list)):
        print(json.dumps(obj, ensure_ascii=False))
    else:
        print(obj)


def _read_items(args) -> list[str]:
    """从位置参数或 stdin 读取元素列表."""
    items = list(getattr(args, "items", None) or [])
    if not items and not sys.stdin.isatty():
        items = [line.rstrip("\n") for line in sys.stdin if line.strip()]
    return items


def _load(path: str, cls):
    try:
        return cls.load(path)
    except Exception as exc:  # noqa: BLE001 - CLI 边界统一转为用户友好错误
        print(f"错误: 无法加载 {path}: {exc}", file=sys.stderr)
        sys.exit(2)


# ---------------- Bloom ----------------
def cmd_bloom(args) -> None:
    bf = _load(args.file, BloomFilter) if args.file else BloomFilter(
        capacity=args.capacity, error_rate=args.error_rate
    )
    if args.create:
        bf.save(args.create)
        _out({"created": args.create, "m": bf.m, "k": bf.k})
        return
    items = _read_items(args)
    if args.add:
        bf.update(items)
        if args.save:
            bf.save(args.save)
        _out({"added": len(items), "stats": bf.stats()})
    elif args.check:
        _out({item: (item in bf) for item in items})
    elif args.stats:
        _out({"m": bf.m, "k": bf.k, "inserted": bf._count,
              "fpr": round(bf.false_positive_rate(), 6),
              "estimated_count": bf.estimated_count()})
    else:
        _out({"error": "需指定 --add/--check/--stats/--create 之一"})


# ---------------- Counting Bloom ----------------
def cmd_cbf(args) -> None:
    cbf = _load(args.file, CountingBloomFilter) if args.file else CountingBloomFilter(
        capacity=args.capacity, error_rate=args.error_rate
    )
    items = _read_items(args)
    if args.add:
        cbf.update(items)
        if args.save:
            cbf.save(args.save)
        _out({"added": len(items), "stats": cbf.stats()})
    elif args.remove:
        for item in items:
            cbf.remove(item)
        if args.save:
            cbf.save(args.save)
        _out({"removed": len(items), "stats": cbf.stats()})
    elif args.check:
        _out({item: (item in cbf) for item in items})
    else:
        _out({"error": "需指定 --add/--remove/--check 之一"})


# ---------------- Count-Min ----------------
def cmd_cms(args) -> None:
    cms = _load(args.file, CountMinSketch) if args.file else CountMinSketch(
        epsilon=args.epsilon, delta=args.delta
    )
    items = _read_items(args)
    if args.add:
        for item in items:
            cms.add(item, args.count)
        if args.save:
            cms.save(args.save)
        _out({"added": len(items), "count": args.count, "stats": cms.stats()})
    elif args.query:
        _out({item: cms.estimate(item) for item in items})
    elif args.stats:
        _out({"w": cms.w, "d": cms.d, "epsilon": round(cms.epsilon, 6),
              "delta": round(cms.delta, 6), "total": cms.total,
              "error_bound": round(cms.error_bound(), 4)})
    else:
        _out({"error": "需指定 --add/--query/--stats 之一"})


# ---------------- HyperLogLog ----------------
def cmd_hll(args) -> None:
    hll = _load(args.file, HyperLogLog) if args.file else HyperLogLog(p=args.p)
    items = _read_items(args)
    if args.add:
        hll.update(items)
        if args.save:
            hll.save(args.save)
        _out({"added": len(items), "estimate": len(hll), "stats": hll.stats()})
    elif args.count:
        _out({"estimate": len(hll), "error_rate": round(hll.error_rate(), 5)})
    else:
        _out({"error": "需指定 --add/--count 之一"})


# ---------------- MinHash ----------------
def cmd_minhash(args) -> None:
    mh = _load(args.file, MinHash) if args.file else MinHash(
        num_perm=args.num_perm, seed=args.seed
    )
    items = _read_items(args)
    if args.add:
        mh.update(items)
        if args.save:
            mh.save(args.save)
        _out({"added": len(items), "stats": mh.stats()})
    elif args.compare:
        other = _load(args.compare, MinHash)
        _out({"jaccard": round(mh.jaccard(other), 6),
              "containment": round(mh.contains_estimate(other), 6)})
    elif args.signature:
        _out({"signature": mh.signature})
    else:
        _out({"error": "需指定 --add/--compare/--signature 之一"})


# ---------------- SimHash ----------------
def cmd_simhash(args) -> None:
    if args.compare is not None:
        a = SimHash.of(args.text, bits=args.bits, ngram=args.ngram)
        b = SimHash.of(args.compare, bits=args.bits, ngram=args.ngram)
        _out({"hash_a": a.hex(), "hash_b": b.hex(),
              "hamming": a.hamming_distance(b),
              "similarity": round(a.similarity(b), 6),
              "near_duplicate": a.is_near_duplicate(b, args.threshold)})
        return
    sh = SimHash.of(args.text, bits=args.bits, ngram=args.ngram)
    _out({"hex": sh.hex(), "bits": sh.bits, "ngram": sh.ngram})


# ---------------- hash / info ----------------
def cmd_hash(args) -> None:
    items = _read_items(args)
    _out({item: str(hash64(item, seed=args.seed)) for item in items})


def cmd_info(_args) -> None:
    _out({
        "name": "SketchForge",
        "version": __version__,
        "description": "零依赖 · 确定性的概率数据结构工具箱",
        "structures": ["BloomFilter", "CountingBloomFilter", "CountMinSketch",
                       "HyperLogLog", "MinHash", "SimHash"],
        "python": sys.version.split()[0],
    })


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="sketchforge", description="SketchForge CLI — 概率数据结构工具箱"
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    def common(sp, *, with_error_rate=True, capacity=1000):
        sp.add_argument("--file", help="加载已有结构文件")
        sp.add_argument("--save", help="操作后保存到文件")
        if with_error_rate:
            sp.add_argument("--capacity", type=int, default=capacity)
            sp.add_argument("--error-rate", type=float, default=0.01)

    # bloom
    b = sub.add_parser("bloom", help="布隆过滤器")
    common(b)
    b.add_argument("items", nargs="*")
    b.add_argument("--create", help="创建空结构并保存")
    b.add_argument("--add", action="store_true")
    b.add_argument("--check", action="store_true")
    b.add_argument("--stats", action="store_true")
    b.set_defaults(func=cmd_bloom)

    # cbf
    c = sub.add_parser("cbf", help="可计数布隆过滤器")
    common(c)
    c.add_argument("items", nargs="*")
    c.add_argument("--add", action="store_true")
    c.add_argument("--remove", action="store_true")
    c.add_argument("--check", action="store_true")
    c.set_defaults(func=cmd_cbf)

    # cms
    m = sub.add_parser("cms", help="Count-Min Sketch")
    m.add_argument("--file")
    m.add_argument("--save")
    m.add_argument("--epsilon", type=float, default=0.001)
    m.add_argument("--delta", type=float, default=0.01)
    m.add_argument("--count", type=int, default=1)
    m.add_argument("items", nargs="*")
    m.add_argument("--add", action="store_true")
    m.add_argument("--query", action="store_true")
    m.add_argument("--stats", action="store_true")
    m.set_defaults(func=cmd_cms)

    # hll
    h = sub.add_parser("hll", help="HyperLogLog 基数估计")
    h.add_argument("--file")
    h.add_argument("--save")
    h.add_argument("-p", type=int, default=12)
    h.add_argument("items", nargs="*")
    h.add_argument("--add", action="store_true")
    h.add_argument("--count", action="store_true")
    h.set_defaults(func=cmd_hll)

    # minhash
    mh = sub.add_parser("minhash", help="MinHash 相似度")
    mh.add_argument("--file")
    mh.add_argument("--save")
    mh.add_argument("--num-perm", type=int, default=128)
    mh.add_argument("--seed", type=int, default=0)
    mh.add_argument("--compare", help="与另一签名文件比较")
    mh.add_argument("--signature", action="store_true")
    mh.add_argument("items", nargs="*")
    mh.add_argument("--add", action="store_true")
    mh.set_defaults(func=cmd_minhash)

    # simhash
    s = sub.add_parser("simhash", help="SimHash 近重复检测")
    s.add_argument("text", help="待指纹化的文本")
    s.add_argument("--bits", type=int, default=64)
    s.add_argument("--ngram", type=int, default=2)
    s.add_argument("--compare", help="与另一文本比较")
    s.add_argument("--threshold", type=int, default=None)
    s.set_defaults(func=cmd_simhash)

    # hash
    hs = sub.add_parser("hash", help="查看元素的确定性 64 位哈希")
    hs.add_argument("--seed", type=int, default=0)
    hs.add_argument("items", nargs="*")
    hs.set_defaults(func=cmd_hash)

    # info
    i = sub.add_parser("info", help="显示版本与能力信息")
    i.set_defaults(func=cmd_info)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        args.func(args)
    except BrokenPipeError:
        return 0
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
