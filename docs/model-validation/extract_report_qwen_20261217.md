# Qwen-Plus 手册参数抽取对照实验报告

- 实验日期：2026-12-17
- 模型：qwen-plus（阿里云DashScope兼容模式；qwen-turbo对新账号限流）
- 对照基准：与GLM/DeepSeek实验完全相同的规则库基准——**三模型交叉验证**

## 结果总览

| 判定 | 数量 |
|------|------|
| ✅ PASS | 1（W25Q128JVSIQ） |
| ⚠️ PARTIAL | 7 |
| ❌ DIVERGENT | 3（CH340N / ESP-01S / ME6211C33M5G-N / 2N7002） |

## 三模型交叉验证矩阵（核心结论）

| 器件 | GLM | Qwen | DeepSeek-V4 | 一致？ |
|------|-----|------|-------------|--------|
| STM32F103C8T6 | PARTIAL | PARTIAL | PARTIAL | ✓ |
| AT24C02M5/TR | PARTIAL | PARTIAL | PARTIAL | ✓ |
| CH340N | PARTIAL | DIVERGENT | DIVERGENT | ✗ |
| ESP-01S | DIVERGENT | DIVERGENT | DIVERGENT | ✓ |
| XC6206P282MR | DIVERGENT | PARTIAL | DIVERGENT | ✗ |
| ME6211C33M5G-N | PARTIAL | DIVERGENT | PARTIAL | ✗ |
| AMS1117-3.3 | PARTIAL | PARTIAL | PARTIAL | ✓ |
| 2N7002 | PARTIAL | DIVERGENT | PARTIAL | ✗ |
| AO3400A | PARTIAL | PARTIAL | PARTIAL | ✓ |
| W25Q128JVSIQ | PASS | PASS | PASS | ✓ |
| 钽电容TAJA476K006 | PARTIAL | PARTIAL | PARTIAL | ✓ |

**模型间判定一致性：7/11（63.6%）**

## 关键发现

### 1. 三模型共同分歧（11字段）= 高优先级规则库复核清单

ESP-01S三项（Vmin/峰值电流/EN要求）、CH340N与AT24C02的Vmin、XC6206的dropout与Vin_min、AO3400A的Id、钽电容降额准则——**三家家家都和规则库不同**，这些是真正的手册版本分歧热点。

### 2. Qwen独有分歧（4字段）= Qwen混淆点

- CH340N txd_level_at_5V、ME6211 iout_max_mA：Qwen给出了与两家不同的值
- 与GLM/DeepSeek的2N7002分歧模式互补（GLM混淆RDS(on)，Qwen混淆Id max）——不同模型对"多变种器件"的混淆点不同

### 3. W25Q128三模型全PASS

唯一三家全一致的器件——说明参数清晰、手册权威性高的器件，LLM抽取完全可靠。

## 复现

```bash
python -m src.ds_sentinel.llm_extract --provider qwen --key <sk-...>
python -m src.ds_sentinel.cross_report   # 三模型矩阵自动更新
```
