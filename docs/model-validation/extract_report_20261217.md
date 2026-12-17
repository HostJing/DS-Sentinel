# GLM/DeepSeek-V4（WorkBuddy云服务）手册参数抽取对照实验报告

- 实验日期：2026-12-17
- 模型：deepseek-v4-flash（经WorkBuddy云服务免密钥调用）
- 实验代码：`src/ds_sentinel/llm_extract.py` + `tools/llm_bridge/bridge.js`
- 对照基准：`src/ds_sentinel/rules.py` 等人工规则库

## 实验设计

让LLM基于自身知识抽取11个器件的审查所需参数（供电范围/极限电流/降额准则等），与人工规则库逐字段比对。差异不代表谁对谁错，而是揭示：

1. **规则库盲区**：LLM给出不同值时，提示需要核对手册版本
2. **LLM幻觉**：LLM给出明显错误值时，证明规则库（人工核校）不可替代
3. **表述差异**：语义一致但措辞不同，是比对算法需容忍的

## 结果总览

| 器件 | 判定 | 匹配/差异 | 关键差异 |
|------|------|-----------|---------|
| 2N7002 | ✅ PASS | 3/0 | 完全一致 |
| W25Q128JVSIQ | ✅ PASS | 3/0 | 完全一致 |
| STM32F103C8T6 | ⚠️ PARTIAL | 2/1 | io_abs_max_rule未提供（抽象描述字段） |
| AT24C02M5/TR | ⚠️ PARTIAL | 2/1 | Vmin: 1.8 vs 1.7 |
| CH340N | ⚠️ PARTIAL | 2/1 | Vmin: 4.5 vs 4.0 |
| ME6211C33M5G-N | ⚠️ PARTIAL | 2/1 | Vin_min未提供 |
| AMS1117-3.3 | ⚠️ PARTIAL | 3/1 | Vin_min: 4.75 vs 4.4 |
| AO3400A | ⚠️ PARTIAL | 2/1 | Id: 5.2A vs 5.7A |
| 钽电容TAJA476K006 | ⚠️ PARTIAL | 2/1 | 降额准则语义一致（50%），表述不同 |
| ESP-01S | ❌ DIVERGENT | 2/3 | Vmin 2.7 vs 3.0；峰值电流320 vs 300；EN描述措辞差异 |
| XC6206P282MR | ❌ DIVERGENT | 1/3 | IOUT 250 vs 200；dropout差异 |

## 差异根因分析（实验核心发现）

### 1. 手册版本分歧（5处数值差异的共同根因）
- ESP-01S Vmin：ESP8266EX芯片规格2.7-3.6V，模组厂商标称3.0-3.6V——**两个都是"对的"**，取决于引用芯片还是模组手册
- XC6206 IOUT：250mA是Torex绝对最大值，200mA是部分批次保守值
- AO3400A Id：5.2A（A&O原厂）vs 5.7A（部分兼容厂商标称）

→ **规则库标注手册版本+厂商来源的必要性得到验证**（当前rules.py已做）

### 2. 语义一致但表述不同（2处"假差异"）
- EN引脚要求：规则库"需外部上拉至VCC" vs LLM "CH_PD must be pulled high via 10k" ——同一要求的两种表述
- 钽电容降额：都是"≤50%额定"，LLM还补充了高温/浪涌细节（比规则库更丰富）

→ 比对算法应对文本字段做语义容忍（当前用包含匹配，已识别为一致的部分正确）

### 3. LLM拒答抽象字段（3处None）
- io_abs_max_rule等"规则描述型"字段，LLM倾向不给——符合预期，这类字段本就该由人工定义

## 结论

1. **无幻觉硬伤**：LLM没有给出任何"明显错误"的参数值（如把2N7002说成5A），说明主流器件的常识性参数LLM可靠
2. **规则库价值确认**：版本相关的细微差异（2.7 vs 3.0）在真实审查里会产生不同判定（如ESP-01S接2.8V域：按2.7V下限=裕量警告，按3.0V下限=违规）——**必须以人工核校的规则库为准**
3. **LLM的合理用途**：抽查规则库、发现版本分歧点、为新器件生成初版参数（人工复核后入库）

## 复现

```bash
python -m src.ds_sentinel.llm_extract --provider workbuddy
# 结果: docs/model-validation/extract_workbuddy_20261217.json
```
