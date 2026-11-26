# 贡献指南 / Contributing

欢迎为 SketchForge 贡献！本项目坚持**零依赖、纯标准库、确定性**三条底线。

## 开发环境

```bash
git clone https://github.com/gitstq/SketchForge.git
cd SketchForge
python3 -m unittest discover -s tests -v
```

无需 `pip install` 任何运行时依赖；开发测试也仅需 Python 3.8+。

## 提交规范（Angular Convention）

提交信息遵循 Angular 规范：

```
<type>(<scope>): <subject>
```

- `feat`：新功能
- `fix`：缺陷修复
- `docs`：文档变更
- `refactor`：重构（不改变行为）
- `test`：测试相关
- `perf`：性能优化
- `chore`：构建/工具链

示例：`feat(bloom): add serialize roundtrip support`

## 代码约定

1. 所有新结构必须继承 `Sketch` 基类，实现 `_serialize_payload` / `_load_payload`。
2. 哈希必须使用 `sketchforge._core` 中的 blake2b 工具，**禁止**使用内置 `hash()`。
3. 每个新结构必须配套单元测试，覆盖：正确性、序列化往返、边界条件。
4. 每个公开方法需有中文 docstring 说明语义与复杂度。
5. 保持零第三方依赖。

## 变更流程

1. Fork 仓库并创建特性分支 `feat/xxx`。
2. 编写代码 + 测试，确保 `python3 -m unittest discover -s tests` 全绿。
3. 按规范提交 PR，说明动机与实现要点。
4. 维护者 review 后合并。

## 行为准则

- 尊重、包容、建设性沟通。
- 不提交任何需要联网或第三方依赖的代码。
- 不提交半成品或未测试的实现。
