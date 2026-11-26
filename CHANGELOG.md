# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-11-26

### Added
- `BloomFilter`：最优参数自动推导、并集合并、假阳性率估计、二进制持久化。
- `CountingBloomFilter`：4 位计数器，支持删除与溢出钳制。
- `CountMinSketch` / `CountMinSketchConservative`：频率估计，epsilon/delta 自动定尺寸，可合并。
- `HyperLogLog`：三段式基数修正（线性计数/调和平均/大范围），可合并。
- `MinHash`：64 位麦森素数仿射置换，Jaccard 与包含度估计，可合并。
- `SimHash`：Unicode 感知分词，汉明距离与近重复判定。
- 确定性哈希基础设施（blake2b + Kirsch–Mitzenmacher 双散列）。
- 统一二进制封装 `Frame`（魔数 + 版本 + 载荷）与原子文件保存。
- `sketchforge` CLI：8 个子命令，JSON 行输出。
- 36 项单元测试，覆盖正确性、误差界、持久化、合并律、跨进程确定性。
