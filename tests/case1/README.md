# 测试案例1：跨电压域直连审查

## 工程信息

- 嘉立创EDA工程名：`DS-Sentinel_case1_跨压直连`（云端工程，UUID `135936b5823741aea024a3221e99cf47`）
- 电路组成：USB Type-C 输入(5V) → AMS1117-3.3 LDO(3.3V域) → STM32F103C8T6 + AT24C02(I2C EEPROM) + CH340N(USB转串口)
- 网表快照：`netlist_full.json`（JLCEDA格式，由EDA CLI导出）

## 电压域结构

| 域 | 网络名 | 电压 | 来源 |
|----|--------|------|------|
| 5V | `USB_5V` | 5.0V | USB VBUS |
| 3.3V | `VCC_3V3` | 3.3V | AMS1117-3.3 VOUT |
| 地 | `GND` | 0V | 系统地 |

## 预埋隐患清单（答案）

| # | 网络与器件 | 隐患内容 | 手册依据 | 预期检出 |
|---|-----------|---------|---------|---------|
| 1 | `GPIO_SIG_5V`：R6(1K) 上拉5V → U2.PB0 | PB0为普通IO（非FT），上拉5V使该网络电平达5V，超 VDD+0.3V 上限 | STM32F103 DS5319 Table 5（PB0非FT）/ Absolute Maximum Ratings | ✅ VD-001 |
| 2 | `I2C_SCL`：R5(10K) 上拉5V → U2.PB6 + U3.SCL | I2C总线被上拉到5V；STM32 PB6非FT；AT24C02虽宽压(1.8-5.5V)供电但本案例VCC=3.3V，IO上限=VCC+0.3V | 同上 + AT24C02 Datasheet（IO上限随VCC） | ✅ VD-001 |
| 3 | `GPIO_SIG2_5V`：R7(10K) 上拉5V → U2.PC13 | PC13-TAMPER-RTC为TTa标准IO（非FT，且为RTC域引脚电流受限），5V超限 | STM32F103 DS5319 Table 5（PC13为TTa） | ✅ VD-001 |

## 正常对照设计（不应误报）

| # | 设计 | 为什么正常 |
|---|------|-----------|
| 1 | `I2C_SCL`/`I2C_SDA` 经 R3/R4 上拉到 `VCC_3V3` | 上拉与IO同域（3.3V），标准I2C设计 |
| 2 | CH340N TXD/RXD(5V电平) ↔ U2.PA9/PA10 | PA9/PA10为FT（5V容忍）引脚，5V直连合规 |
| 3 | AMS1117: VIN(5V) → VOUT(3.3V) | LDO本身就是跨域桥，输出域由器件定义 |

## 审查结果（2026-12-17 首次运行）

```
检出率：3/3（100%）✅
误报数：0 ✅
报告：audit_report.json / audit_report.md
```

## 复现步骤

```bash
# 方式A（推荐，离线可复现）：从构建记录生成网表并审查
python -m src.ds_sentinel.case1_build tests/case1/netlist_full.json
python run_audit.py tests/case1/netlist_full.json --project "case1-跨压直连" -o tests/case1/

# 方式B（直连EDA工程）：一键闭环模式（工程UUID见上）
python run_audit.py --project-id 135936b5823741aea024a3221e99cf47 -o tests/case1/

# 查看报告
cat tests/case1/audit_report.md
```

## 修复闭环（已打通）

```bash
# 修复前快照复现（3发现）
python run_audit.py tests/case1/netlist_before_fix.json --project "case1-修复前" -o tests/case1/before_replay/

# 一键闭环：rewire×3（R5/R6/R7上拉改接VCC_3V3，源码级持久化）
python -m src.ds_sentinel.fix_loop --case case1
# 复验：0发现 PASS
```

修复策略：上拉电阻电源侧引脚 USB_5V→VCC_3V3（VD-001专用rewire策略），见 fix_loop_report.json。

## 已知限制与决策记录

- **EDA画布层页面加载限制**：本案例的原P1页面曾出现"文档持续notLoaded"（画布渲染层故障，Source数据层完好）。已通过"构建记录模式"（`src/ds_sentinel/case1_build.py`）兜底：电路由脚本构建时，构建脚本即网表真值来源——生成的网表与EDA CLI导出的网表审查结果完全一致（3检出/0误报交叉验证通过）。
- 修复写回后的"重跑ERC复验"环节将复用同样的双路径策略。


> 说明：当前MVP的规则引擎直接消费EDA CLI导出的网表快照。
> 后续迭代将把"导出网表"步骤接入CLI自动化（`lceda-pro invoke`），实现一键审查闭环。
