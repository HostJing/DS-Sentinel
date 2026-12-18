# 多模型对照交叉验证报告

实验数量：3 ｜ 模型：glm、qwen、deepseek-v4-flash ｜ 器件数：11

## 判定矩阵（vs 人工规则库）

| 器件 | glm | qwen | deepseek-v4-flash | 模型间一致？ |
|---|---|---|---|---|
| STM32F103C8T6 | ⚠️PARTIAL | ⚠️PARTIAL | ⚠️PARTIAL | ✓ |
| AT24C02M5/TR | ⚠️PARTIAL | ⚠️PARTIAL | ⚠️PARTIAL | ✓ |
| CH340N | ⚠️PARTIAL | ❌DIVERGENT | ❌DIVERGENT | ✗ |
| ESP-01S | ❌DIVERGENT | ❌DIVERGENT | ❌DIVERGENT | ✓ |
| XC6206P282MR | ❌DIVERGENT | ⚠️PARTIAL | ❌DIVERGENT | ✗ |
| ME6211C33M5G-N | ⚠️PARTIAL | ❌DIVERGENT | ⚠️PARTIAL | ✗ |
| AMS1117-3.3 | ⚠️PARTIAL | ⚠️PARTIAL | ⚠️PARTIAL | ✓ |
| 2N7002 | ⚠️PARTIAL | ❌DIVERGENT | ⚠️PARTIAL | ✗ |
| AO3400A | ⚠️PARTIAL | ⚠️PARTIAL | ⚠️PARTIAL | ✓ |
| W25Q128JVSIQ | ✅PASS | ✅PASS | ✅PASS | ✓ |
| TAJA476K006(钽电容) | ⚠️PARTIAL | ⚠️PARTIAL | ⚠️PARTIAL | ✓ |

**模型间判定一致性：7/11**

## 分歧字段分析

### 双模型及以上共同分歧（11个字段）→ 规则库人工复核清单

这些字段所有模型都与规则库不同——多源确认的版本分歧，规则库维护优先复核：

- AO3400A · id_max_A_at_25C
- AT24C02M5/TR · supply_voltage_min_V
- CH340N · supply_voltage_min_V
- ESP-01S · en_pin_requirement
- ESP-01S · peak_current_tx_mA
- ESP-01S · supply_voltage_min_V
- ME6211C33M5G-N · input_voltage_min_V
- STM32F103C8T6 · io_abs_max_rule
- TAJA476K006(钽电容) · derating_guideline
- XC6206P282MR · dropout_V
- XC6206P282MR · input_voltage_min_V

### 单模型独有分歧（疑似该模型的混淆点）

- 2N7002 · id_max_A_at_25C（仅qwen+deepseek-v4-flash出现）
- 2N7002 · rds_on_ohm（仅glm+qwen出现）
- AMS1117-3.3 · dropout_V（仅qwen+deepseek-v4-flash出现）
- AMS1117-3.3 · input_voltage_min_V（仅glm+qwen出现）
- AMS1117-3.3 · iout_max_mA（仅deepseek-v4-flash出现）
- CH340N · supply_voltage_max_V（仅deepseek-v4-flash出现）
- CH340N · txd_level_at_5V（仅qwen出现）
- ME6211C33M5G-N · iout_max_mA（仅qwen出现）
- XC6206P282MR · iout_max_mA（仅glm+deepseek-v4-flash出现）

## 结论模板

- 无幻觉硬伤：主流器件常识性参数，各家LLM均未出现数量级错误
- 共同分歧 = 手册版本分歧（规则库需标注来源，已实现）
- 独有分歧 = 模型混淆点（如GLM把2N7002 RDS(on)与厂商变种混淆）
- 定位：规则库为判定真值；LLM用于抽查/新器件初版参数（人工复核入库）
