# GLM-5.3-flash 手册参数抽取对照实验报告

- 实验日期：2026-12-17
- 模型：glm-5.3-flash（智谱开放平台直连API，thinking关闭）
- 对照基准：与DeepSeek-V4实验完全相同的规则库基准（可交叉验证）

## 结果总览

| 器件 | GLM | DeepSeek-V4 | 判定一致性 |
|------|-----|-------------|-----------|
| STM32F103C8T6 | PARTIAL | PARTIAL | ✓ |
| AT24C02M5/TR | PARTIAL | PARTIAL | ✓ |
| CH340N | PARTIAL | PARTIAL | ✓ |
| ESP-01S | DIVERGENT | DIVERGENT | ✓ |
| XC6206P282MR | DIVERGENT | DIVERGENT | ✓ |
| ME6211C33M5G-N | PARTIAL | PARTIAL | ✓ |
| AMS1117-3.3 | PARTIAL | PARTIAL | ✓ |
| **2N7002** | **PARTIAL** | **PASS** | **✗** |
| AO3400A | PARTIAL | PARTIAL | ✓ |
| W25Q128JVSIQ | PASS | PASS | ✓ |
| 钽电容TAJA476K006 | PARTIAL | PARTIAL | ✓ |

**判定一致性：10/11**——两家模型对同一规则库的偏离模式高度一致，说明分歧确实来自"数据手册版本"而非某家模型的随机性。

## 双模型共同分歧字段（规则库复核清单）

这些字段两家LLM都与规则库不一致——多源确认的版本分歧点，规则库维护时优先复核：

| 器件 | 共同分歧字段 |
|------|-------------|
| ESP-01S | supply_voltage_min_V / peak_current_tx_mA / en_pin_requirement |
| XC6206P282MR | iout_max_mA / dropout_V / input_voltage_min_V |
| AMS1117-3.3 | input_voltage_min_V |
| AT24C02M5/TR | supply_voltage_min_V |
| CH340N | supply_voltage_min_V |
| STM32F103C8T6 | io_abs_max_rule（抽象描述型，LLM不提供属预期） |
| AO3400A | id_max_A_at_25C |
| 钽电容 | derating_guideline（语义一致，表述差异） |
| ME6211C33M5G-N | input_voltage_min_V |

## 独有发现：GLM的器件变种混淆（2N7002）

GLM把2N7002的RDS(on)答为1.2Ω（规则库/Vishay标准：7.5Ω@Vgs=10V）。
分析：1.2Ω对应2N7002的其它厂商变种（如2N7002AKM QYL版为2.2Ω）或不同测试条件（Vgs=4.5V vs 10V的RDS(on)差异）。
**这是唯一可归为"模型知识混淆"的案例**——同型号不同厂商变种的参数混涌。DeepSeek则正确给出7.5Ω。

→ 对审查引擎的启示：RDS(on)类"多变种"参数由规则库锁定厂商来源（已实现），LLM抽取结果仅作参考。

## 结论

1. **跨模型验证了实验结论**：LLM抽取与规则库的分歧模式跨模型一致（10/11），证实分歧源于手册版本而非模型随机性
2. **规则库复核清单生成**：9个器件的共同分歧字段可直接作为规则库下一轮人工复核清单
3. **GLM出现1例变种混淆**（2N7002 RDS(on)）——LLM不能直接作为判定真值，规则库+人工核校不可替代

## 复现

```bash
python -m src.ds_sentinel.llm_extract --provider glm --key <你的key>
# 结果: docs/model-validation/extract_glm_20261217.json
```

技术备注：glm-5.3-flash为思考型模型，需传`thinking: {"type": "disabled"}`关闭思考链，否则结构化抽取会超时；glm-4-flash型号已下线。
