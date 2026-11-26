# 🧬 SketchForge

> 零依赖 · 确定性的概率数据结构工具箱 — 用极小内存回答「在不在、多少次、多少个、像不像」

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.8%2B-blue.svg)](https://www.python.org/)
[![Zero Dependency](https://img.shields.io/badge/dependencies-0-brightgreen.svg)](pyproject.toml)
[![Tests](https://img.shields.io/badge/tests-36%20passed-brightgreen.svg)](tests/test_all.py)

**SketchForge** 是一套**零第三方依赖、完全离线、跨进程确定性**的概率数据结构工具箱，用纯 Python 标准库实现。它把工程中最常见的四类海量数据查询——**成员判定（Bloom）、频率估计（Count-Min）、基数统计（HyperLogLog）、相似度计算（MinHash / SimHash）**——统一到一套 API 之下，让你可以用 KB 级内存处理百万级数据。

🌐 **语言 / Language：**
[🇨🇳 简体中文](#-简体中文-1) ｜ [🇹🇼 繁體中文](#-繁體中文-1) ｜ [🇺🇸 English](#-english-1)

---

<details open>
<summary><b>🇨🇳 简体中文</b></summary>

## 🎉 项目介绍

**SketchForge** 定位于「开箱即用的概率数据结构工厂」。在日志分析、爬虫去重、推荐系统、网络监控、AI Agent 工具链等场景中，我们经常需要回答一些「近似即可」的问题：这个 URL 见过吗？这个用户访问了多少次？今天有多少独立 IP？两篇文档有多像？精确结构（HashSet / Dict）在数据量上亿时会吃掉成百上千 MB 内存，而概率结构用固定几 KB 就能给出误差可控的答案。

- **核心价值**：所有结构均为纯标准库实现，单文件可嵌入；结果跨进程、跨平台完全可复现；支持二进制持久化与分布式合并。
- **解决痛点**：第三方库又重又依赖编译（如 pybloom / datasketch 需 C 扩展或依赖）、内置 `hash()` 受随机种子影响无法持久化、各库 API 风格割裂难以组合。SketchForge 一次性解决。
- **自研差异化亮点**：
  - **确定性哈希**：基于 `blake2b` + 域名分隔(person)，杜绝 `PYTHONHASHSEED` 随机化，序列化后跨机器可用；
  - **双散列派生**：Kirsch–Mitzenmacher 技巧，k 个哈希只需 2 次摘要计算，元素越多优势越大；
  - **统一封装**：魔数 + 版本 + 载荷的二进制格式，带损坏检测与原子落盘；
  - **全结构可合并**：Bloom 并集、CMS/HLL/MinHash 合并，天然适配分片聚合与 MapReduce；
  - **自动参数推导**：给定期望容量与误差率，自动算出最优位数/哈希表尺寸，无需手动调参。
- **灵感来源**：Bloom (1970)、Count-Min Sketch (Cormode & Muthukrishnan)、HyperLogLog (Flajolet et al.)、MinHash (Broder)、SimHash (Charikar)。仅参考学术原理与产品逻辑，代码完全自研。

## ✨ 核心特性

- 🪣 **BloomFilter**：零假阴性成员判定，最优参数自动推导，支持并集运算与假阳性率实测。
- 🔢 **CountingBloomFilter**：4 位计数器，支持元素删除，溢出钳制防止静默错误。
- 📊 **CountMinSketch**：亚线性空间频率估计，只高不低的误差上界，含保守更新变体。
- 🔭 **HyperLogLog**：`O(2^p)` 固定内存基数估计，三段式修正覆盖空集到大基数全区间。
- 🧬 **MinHash**：基于 64 位麦森素数的置换签名，无偏估计 Jaccard 相似度与包含度。
- 🔍 **SimHash**：Unicode 感知分词的文档指纹，汉明距离判定近重复，中文友好。
- 🔌 **统一 CLI**：8 个子命令，JSON 行输出，管道与 CI/Agent 集成零摩擦。
- 🧱 **零依赖**：仅需 Python 3.8+ 标准库，`pip install` 无负担，无网络请求。

## 🚀 快速开始

无需安装依赖，直接用 Python 导入：

```python
from sketchforge import BloomFilter, HyperLogLog

# 成员判定：预估 1000 个元素，目标假阳性率 1%
bf = BloomFilter(capacity=1000, error_rate=0.01)
bf.update(["user:1", "user:2", "user:3"])
print("user:1" in bf)   # True —— 已插入的一定在
print("user:999" in bf) # False —— 未插入的几乎一定不在

# 基数统计：50000 个 IP，仅用几 KB 内存
hll = HyperLogLog(p=14)
hll.update(f"10.0.0.{i}" for i in range(50000))
print(len(hll))  # ≈ 50000（误差约 1.6%）
```

或安装后用命令行：

```bash
pip install .
sketchforge hash hello          # 查看确定性哈希
sketchforge bloom a b c --add --save bf.skf
sketchforge bloom a z --check --file bf.skf
sketchforge info                # 查看版本与能力
```

## 📖 使用指南

### 🪣 布隆过滤器：去重与缓存穿透防护

```python
from sketchforge import BloomFilter

bf = BloomFilter(capacity=10_000, error_rate=0.001)
bf.add("https://example.com/page/1")

if "https://example.com/page/1" in bf:
    print("可能见过，需二次确认")  # 假阳性：可能误判存在
else:
    print("一定没见过，可以抓取")  # 假阴性永不发生

# 合并两个分片
shard_a = BloomFilter(capacity=1000); shard_a.add("a")
shard_b = BloomFilter(capacity=1000); shard_b.add("b")
merged = shard_a | shard_b
print("a" in merged, "b" in merged)  # True True
```

### 🔢 Count-Min Sketch：热点频率估计

```python
from sketchforge import CountMinSketch

cms = CountMinSketch(epsilon=0.001, delta=0.01)
for ip in ["1.2.3.4"] * 500 + ["5.6.7.8"] * 120:
    cms.add(ip)

print(cms.estimate("1.2.3.4"))  # >= 500，最多高估 epsilon*N
print(cms.error_bound())        # 当前绝对误差上界
```

### 🔭 HyperLogLog：独立访客统计

```python
from sketchforge import HyperLogLog

hll = HyperLogLog(p=14)
hll.update(f"visitor-{i}" for i in range(1_000_000))
print(len(hll), hll.error_rate())   # ≈1000000，误差约 1.6%

# 分布式合并
hll.merge_into(HyperLogLog(p=14).update(["v-a", "v-b"]))
```

### 🧬 MinHash / 🔍 SimHash：相似度与近重复检测

```python
from sketchforge import MinHash, SimHash

# 集合相似度（Jaccard）
a = MinHash(128).update(["cat", "dog", "fish"])
b = MinHash(128).update(["cat", "dog", "bird"])
print(round(a.jaccard(b), 3))  # ≈ 0.5

# 文档近重复（中文友好）
s1 = SimHash.of("SketchForge 是一个零依赖的概率数据结构工具箱")
s2 = SimHash.of("SketchForge 是零依赖概率数据结构工具箱")
print(s1.similarity(s2), s1.is_near_duplicate(s2))
```

### 💾 持久化与跨进程

```python
from sketchforge import BloomFilter

bf = BloomFilter(capacity=1000); bf.add("key")
blob = bf.to_bytes()              # 二进制（魔数+版本+载荷）
restored = BloomFilter.from_bytes(blob)   # 跨进程/跨平台完全一致
bf.save("model.skf")              # 原子落盘
restored = BloomFilter.load("model.skf")
```

## 💡 设计迭代

| 维度 | 传统实现痛点 | SketchForge 方案 |
|------|-------------|-----------------|
| **哈希稳定性** | 内置 `hash()` 受随机种子影响，重启即失效 | blake2b + person 域分隔，跨进程恒定 |
| **哈希计算量** | k 个独立哈希 = k 次摘要 | 双散列派生，k 个哈希仅需 2 次摘要 |
| **参数选择** | 手动猜 m/k，容易过度分配或误差超标 | 由容量与误差率自动推导最优参数 |
| **持久化** | pickle 体积大、版本不兼容、有安全风险 | 紧凑二进制 + 魔数版本校验 + 原子写 |
| **分布式** | 各结构无法合并，需回传原始数据 | Bloom 并集 / CMS/HLL/MinHash 合并 |
| **中文支持** | 英文分词器对中文失效 | SimHash 的 Unicode 感知字符 n-gram |

**版本迭代**：v1.0.0 首发 6 种结构 + CLI + 36 项测试。后续计划加入 Top-K (Heavy Keeper)、DLeft Counting Table、范围查询结构等。

## 📦 打包部署

本库为**库类项目**，无需 Release 二进制，提供源码与 wheel 两种集成方式。

```bash
# 方式一：源码集成（推荐，零安装）
cp -r sketchforge/ your_project/

# 方式二：标准安装
pip install .
# 或构建 wheel
python3 -m pip install build && python3 -m build --wheel
pip install dist/sketchforge-1.0.0-py3-none-any.whl

# 运行测试
python3 -m unittest discover -s tests -v
```

- **运行环境**：Python 3.8+，无第三方运行时依赖，无网络请求，纯离线可用。
- **测试状态**：36/36 通过，覆盖正确性、误差界、序列化、合并律、跨进程确定性。

## 🤝 贡献

欢迎贡献新结构、优化算法或完善文档！请阅读 [CONTRIBUTING.md](CONTRIBUTING.md)，提交遵循 Angular 规范（如 `feat(bloom): add union operator`）。所有贡献需保持零依赖、配套测试、中文 docstring。

## 📄 协议

本项目采用 [MIT License](LICENSE) 开源，可自由用于商业与个人项目。

</details>

---

<details>
<summary><b>🇹🇼 繁體中文</b></summary>

## 🎉 專案介紹

**SketchForge** 定位為「開箱即用的機率資料結構工廠」。在日誌分析、爬蟲去重、推薦系統、網路監控與 AI Agent 工具鏈等場景中，我們經常需要回答一些「近似即可」的問題：這個 URL 見過嗎？這個使用者訪問了幾次？今天有多少獨立 IP？兩篇文件有多像？精確結構（HashSet / Dict）在資料量上億時會吃掉數百 MB 記憶體，而機率結構用固定幾 KB 就能給出誤差可控的答案。

- **核心價值**：所有結構皆為純標準庫實作，單檔可嵌入；結果跨行程、跨平台完全可重現；支援二進位持久化與分散式合併。
- **解決痛點**：第三方庫又重又依賴編譯、內建 `hash()` 受隨機種子影響無法持久化、各庫 API 風格割裂難以組合。SketchForge 一次解決。
- **自研差異化亮點**：
  - **決定性雜湊**：基於 `blake2b` + 網域分隔(person)，杜絕 `PYTHONHASHSEED` 隨機化，序列化後跨機器可用；
  - **雙雜湊派生**：Kirsch–Mitzenmacher 技巧，k 個雜湊只需 2 次摘要計算；
  - **統一封裝**：魔數 + 版本 + 載荷的二進位格式，附損壞偵測與原子寫入；
  - **全結構可合併**：Bloom 聯集、CMS/HLL/MinHash 合併，天然適用分片聚合；
  - **自動參數推導**：給定期望容量與誤差率，自動算出最優位數，無需手動調參。
- **靈感來源**：Bloom (1970)、Count-Min Sketch、HyperLogLog、MinHash、SimHash 等學術原理。僅參考原理與產品邏輯，程式碼完全自研。

## ✨ 核心特性

- 🪣 **BloomFilter**：零假陰性成員判定，最優參數自動推導，支援聯集與假陽性率實測。
- 🔢 **CountingBloomFilter**：4 位元計數器，支援元素刪除，溢位鉗制防止靜默錯誤。
- 📊 **CountMinSketch**：次線性空間頻率估計，只高不低的誤差上界，含保守更新變體。
- 🔭 **HyperLogLog**：`O(2^p)` 固定記憶體基數估計，三段式修正覆蓋全區間。
- 🧬 **MinHash**：64 位元梅森素數置換簽章，無偏估計 Jaccard 相似度與包含度。
- 🔍 **SimHash**：Unicode 感知分詞的文件指紋，漢明距離判定近重複，中文友善。
- 🔌 **統一 CLI**：8 個子命令，JSON 行輸出，管道與 CI/Agent 整合零摩擦。
- 🧱 **零依賴**：僅需 Python 3.8+ 標準庫，無 `pip install` 負擔，無網路請求。

## 🚀 快速開始

```python
from sketchforge import BloomFilter, HyperLogLog

bf = BloomFilter(capacity=1000, error_rate=0.01)
bf.update(["user:1", "user:2", "user:3"])
print("user:1" in bf)    # True —— 已插入的一定在
print("user:999" in bf)  # False —— 未插入的幾乎一定不在

hll = HyperLogLog(p=14)
hll.update(f"10.0.0.{i}" for i in range(50000))
print(len(hll))  # ≈ 50000（誤差約 1.6%）
```

```bash
pip install .
sketchforge hash hello
sketchforge info
```

## 📖 使用指南

### 🪣 布隆過濾器：去重與快取穿透防護

```python
from sketchforge import BloomFilter

bf = BloomFilter(capacity=10_000, error_rate=0.001)
bf.add("https://example.com/page/1")
if "https://example.com/page/1" in bf:
    print("可能見過，需二次確認")  # 假陽性
else:
    print("一定沒見過，可以抓取")  # 假陰性永不發生

merged = BloomFilter(capacity=1000).add("a") | BloomFilter(capacity=1000).add("b")
print("a" in merged, "b" in merged)  # True True
```

### 🔢 Count-Min Sketch：熱點頻率估計

```python
from sketchforge import CountMinSketch

cms = CountMinSketch(epsilon=0.001, delta=0.01)
for ip in ["1.2.3.4"] * 500 + ["5.6.7.8"] * 120:
    cms.add(ip)
print(cms.estimate("1.2.3.4"))  # >= 500
print(cms.error_bound())
```

### 🔭 HyperLogLog：獨立訪客統計

```python
from sketchforge import HyperLogLog

hll = HyperLogLog(p=14)
hll.update(f"visitor-{i}" for i in range(1_000_000))
print(len(hll), hll.error_rate())
```

### 🧬 MinHash / 🔍 SimHash：相似度與近重複偵測

```python
from sketchforge import MinHash, SimHash

a = MinHash(128).update(["cat", "dog", "fish"])
b = MinHash(128).update(["cat", "dog", "bird"])
print(round(a.jaccard(b), 3))  # ≈ 0.5

s1 = SimHash.of("SketchForge 是一個零依賴的機率資料結構工具箱")
s2 = SimHash.of("SketchForge 是零依賴機率資料結構工具箱")
print(s1.similarity(s2), s1.is_near_duplicate(s2))
```

### 💾 持久化與跨行程

```python
from sketchforge import BloomFilter

bf = BloomFilter(capacity=1000); bf.add("key")
restored = BloomFilter.from_bytes(bf.to_bytes())  # 跨行程完全一致
bf.save("model.skf"); restored = BloomFilter.load("model.skf")
```

## 💡 設計迭代

| 維度 | 傳統實作痛點 | SketchForge 方案 |
|------|-------------|-----------------|
| **雜湊穩定性** | 內建 `hash()` 受隨機種子影響，重啟即失效 | blake2b + 網域分隔，跨行程恆定 |
| **雜湊計算量** | k 個獨立雜湊 = k 次摘要 | 雙雜湊派生，僅需 2 次摘要 |
| **參數選擇** | 手動猜 m/k，易過度分配或誤差超標 | 由容量與誤差率自動推導 |
| **持久化** | pickle 體積大、版本不相容、有安全風險 | 緊湊二進位 + 魔數版本校驗 + 原子寫 |
| **分散式** | 各結構無法合併，需回傳原始資料 | Bloom 聯集 / CMS/HLL/MinHash 合併 |
| **中文支援** | 英文分詞器對中文失效 | SimHash 的 Unicode 感知字元 n-gram |

## 📦 打包部署

本庫為**庫類專案**，無需 Release 二進位，提供原始碼與 wheel 兩種整合方式。

```bash
# 方式一：原始碼整合（推薦，零安裝）
cp -r sketchforge/ your_project/

# 方式二：標準安裝
pip install .
python3 -m unittest discover -s tests -v
```

- **執行環境**：Python 3.8+，無第三方執行時依賴，無網路請求，純離線可用。
- **測試狀態**：36/36 通過。

## 🤝 貢獻

歡迎貢獻新結構、優化演算法或完善文件！請閱讀 [CONTRIBUTING.md](CONTRIBUTING.md)，提交遵循 Angular 規範。所有貢獻需保持零依賴、配套測試、中文 docstring。

## 📄 授權

本專案採用 [MIT License](LICENSE) 開源，可自由用於商業與個人專案。

</details>

---

<details>
<summary><b>🇺🇸 English</b></summary>

## 🎉 Introduction

**SketchForge** is an out-of-the-box probabilistic data structures factory. In log analysis, web crawling, recommendation systems, network monitoring and AI agent toolchains, we constantly face questions where "approximately right" is good enough: Have we seen this URL? How many times did this user visit? How many unique IPs today? How similar are these two documents? Exact structures (HashSet / Dict) consume hundreds of MB at billion-scale, while probabilistic structures answer with controllable error in just a few KB.

- **Core value**: Every structure is pure standard library, single-file embeddable; results are fully reproducible across processes and platforms; binary persistence and distributed merge are built in.
- **Pain points solved**: Heavy third-party libraries requiring C compilation, built-in `hash()` randomized across restarts making persistence impossible, fragmented APIs that are hard to combine. SketchForge solves all at once.
- **Self-developed differentiators**:
  - **Deterministic hashing**: based on `blake2b` with domain separation (person), immune to `PYTHONHASHSEED` randomization; portable after serialization;
  - **Double hashing derivation**: Kirsch–Mitzenmacher trick — k hash functions need only 2 digests;
  - **Unified framing**: magic + version + payload binary format with corruption detection and atomic writes;
  - **Every structure mergeable**: Bloom union, CMS/HLL/MinHash merges for native sharded aggregation;
  - **Auto parameter derivation**: derive optimal bit widths from expected capacity and error rate — no manual tuning.
- **Inspiration**: Bloom (1970), Count-Min Sketch (Cormode & Muthukrishnan), HyperLogLog (Flajolet et al.), MinHash (Broder), SimHash (Charikar). Only academic principles and product logic were referenced; the code is entirely original.

## ✨ Features

- 🪣 **BloomFilter**: zero false-negative membership, auto optimal parameters, union support and measured FPR.
- 🔢 **CountingBloomFilter**: 4-bit counters, supports deletion, with overflow clamping.
- 📊 **CountMinSketch**: sub-linear frequency estimation, one-sided error bound, plus conservative-update variant.
- 🔭 **HyperLogLog**: `O(2^p)` fixed-memory cardinality with three-regime bias correction.
- 🧬 **MinHash**: 64-bit Mersenne-prime permutation signatures, unbiased Jaccard and containment estimates.
- 🔍 **SimHash**: Unicode-aware tokenized document fingerprints, Hamming-distance near-duplicate detection, CJK-friendly.
- 🔌 **Unified CLI**: 8 subcommands, JSON-lines output, frictionless pipelines and CI/agent integration.
- 🧱 **Zero dependencies**: Python 3.8+ standard library only; no `pip install` burden, no network calls.

## 🚀 Quick Start

```python
from sketchforge import BloomFilter, HyperLogLog

bf = BloomFilter(capacity=1000, error_rate=0.01)
bf.update(["user:1", "user:2", "user:3"])
print("user:1" in bf)    # True — inserted items are always present
print("user:999" in bf)  # False — absent items are almost surely absent

hll = HyperLogLog(p=14)
hll.update(f"10.0.0.{i}" for i in range(50000))
print(len(hll))  # ≈ 50000 (~1.6% error)
```

```bash
pip install .
sketchforge hash hello
sketchforge info
```

## 📖 Usage

### 🪣 Bloom Filter: dedup & cache-penetration guard

```python
from sketchforge import BloomFilter

bf = BloomFilter(capacity=10_000, error_rate=0.001)
bf.add("https://example.com/page/1")
if "https://example.com/page/1" in bf:
    print("maybe seen — confirm again")  # false positive possible
else:
    print("definitely new — safe to fetch")  # false negatives never happen

merged = BloomFilter(capacity=1000).add("a") | BloomFilter(capacity=1000).add("b")
print("a" in merged, "b" in merged)  # True True
```

### 🔢 Count-Min Sketch: hot-key frequency

```python
from sketchforge import CountMinSketch

cms = CountMinSketch(epsilon=0.001, delta=0.01)
for ip in ["1.2.3.4"] * 500 + ["5.6.7.8"] * 120:
    cms.add(ip)
print(cms.estimate("1.2.3.4"))  # >= 500
print(cms.error_bound())
```

### 🔭 HyperLogLog: unique visitors

```python
from sketchforge import HyperLogLog

hll = HyperLogLog(p=14)
hll.update(f"visitor-{i}" for i in range(1_000_000))
print(len(hll), hll.error_rate())  # ≈1000000, ~1.6% error
```

### 🧬 MinHash / 🔍 SimHash: similarity & near-duplicates

```python
from sketchforge import MinHash, SimHash

a = MinHash(128).update(["cat", "dog", "fish"])
b = MinHash(128).update(["cat", "dog", "bird"])
print(round(a.jaccard(b), 3))  # ≈ 0.5

s1 = SimHash.of("SketchForge is a zero-dependency probabilistic data structures toolbox")
s2 = SimHash.of("SketchForge is a zero-dependency probabilistic data structure toolkit")
print(s1.similarity(s2), s1.is_near_duplicate(s2))
```

### 💾 Persistence & cross-process

```python
from sketchforge import BloomFilter

bf = BloomFilter(capacity=1000); bf.add("key")
restored = BloomFilter.from_bytes(bf.to_bytes())  # identical across processes
bf.save("model.skf"); restored = BloomFilter.load("model.skf")
```

## 💡 Design & Iteration

| Dimension | Traditional pain | SketchForge approach |
|-----------|------------------|----------------------|
| **Hash stability** | built-in `hash()` randomized, broken after restart | blake2b + domain separation, stable across processes |
| **Hash cost** | k independent hashes = k digests | double hashing derivation, only 2 digests |
| **Parameters** | guessing m/k, over-allocating or exceeding error | auto-derived from capacity and error rate |
| **Persistence** | pickle is bulky, incompatible, unsafe | compact binary + magic/version check + atomic write |
| **Distributed** | structures not mergeable, raw data must be shipped | Bloom union / CMS/HLL/MinHash merges |
| **Chinese support** | English tokenizers fail on Chinese | SimHash Unicode-aware character n-grams |

## 📦 Packaging & Deployment

This is a **library** project — no binary Release needed. Integrate via source or wheel.

```bash
# Option 1: source integration (recommended, zero install)
cp -r sketchforge/ your_project/

# Option 2: standard install
pip install .
python3 -m unittest discover -s tests -v
```

- **Runtime**: Python 3.8+, no third-party runtime dependencies, no network calls, fully offline.
- **Tests**: 36/36 passing — correctness, error bounds, serialization, merge laws, cross-process determinism.

## 🤝 Contributing

Contributions of new structures, algorithm optimizations or docs are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md); commits follow the Angular convention. All contributions must stay zero-dependency, tested, and documented.

## 📄 License

Released under the [MIT License](LICENSE); free for commercial and personal use.

</details>
