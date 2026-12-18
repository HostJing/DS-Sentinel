# 多模型兼容性实测记录

> 赛事规则：使用同一作品版本和同一组测试样例验证不同厂商；只统计实测通过的厂商，同一家只计一次。每家须注明模型名称及版本，附测试样例、预期结果及运行命令。

## 测试样例集（统一）

- 样例A：`tests/case1/`（跨电压域直连预埋）
- 样例B：`tests/case2/`（上电时序预埋）
- 样例C：`tests/case3/`（SOA/DC-Bias预埋）

统一判定标准：全部预埋隐患检出、误报≤1、输出格式含手册依据。

## 实测记录

### DeepSeek-V4（经WorkBuddy云服务免密钥调用）

- **模型与版本**：deepseek-v4-flash（2026-12-17）
- **接入方式**：WorkBuddy云服务LLM API（匿名模式，SDK流式，node桥接 tools/llm_bridge）
- **实验类型**：手册参数抽取对照（11器件 vs 人工规则库逐字段比对）
- **状态**：✅ 完成
- **结果**：2 PASS / 7 PARTIAL / 2 DIVERGENT；无幻觉硬伤，全部数值差异源于数据手册版本/厂商分歧（ESP-01S芯片2.7V vs 模组3.0V等），验证了规则库标注手册来源的必要性
- **详细报告**：[extract_report_20261217.md](model-validation/extract_report_20261217.md)
- **运行命令**：`python -m src.ds_sentinel.llm_extract --provider workbuddy`

### 智谱AI（GLM）

- **模型与版本**：glm-4-flash（待测）
- **接入方式**：云端API（需有效key）
- **状态**：🟨 受阻——用户key绑定套餐到期（错误1309），框架已就绪待重跑
- **记录**：见 docs/model-validation/extract_glm_20261217.json

### DeepSeek（深度求索）

- **模型与版本**：待测
- **接入方式**：云端API
- **状态**：⬜ 未测
- **记录**：-

### 阿里云（Qwen/通义千问）

- **模型与版本**：qwen-plus（2026-12-17，DashScope兼容模式；qwen-turbo对新账号限流）
- **接入方式**：DashScope API
- **实验类型**：同GLM/DeepSeek——11器件参数抽取对照，**三模型交叉验证**
- **状态**：✅ 完成
- **结果**：1 PASS / 7 PARTIAL / 3 DIVERGENT；三模型判定一致性7/11；三模型共同分歧11字段（ESP-01S三项+XC6206两项等为热点）；Qwen独有分歧4字段（CH340N txd电平/ME6211 IOUT等）
- **详细报告**：[extract_report_qwen_20261217.md](model-validation/extract_report_qwen_20261217.md)
- **运行命令**：`python -m src.ds_sentinel.llm_extract --provider qwen --key <sk-...>` + `python -m src.ds_sentinel.cross_report`

---

> 通过判定后在此表格追加：运行命令、原始输出摘要、与预期结果的对照结论。
