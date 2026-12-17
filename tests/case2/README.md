# 测试案例2：电源树与上电时序审查

## 电路场景（构建记录模式，纯脚本定义）

- 工程标识：`DSS-case2-script-first`（`src/ds_sentinel/case2_build.py`）
- 电源树：
  - `USB_5V`（Type-C输入）→ AMS1117-3.3 → `VCC_3V3`：STM32F103 + AT24C02 + W25Q128
  - `USB_5V` → XC6206P282MR(2.8V/250mA) → `VCC_2V8`：ESP-01S WiFi模块
- 网表快照：`netlist_full.json`（由构建记录生成，格式与EDA CLI导出等价）

## 预埋隐患清单（答案）

| # | 位置 | 隐患内容 | 手册依据 | 预期检出 |
|---|------|---------|---------|---------|
| 1 | `VCC_2V8`：U5(XC6206) → U6(ESP-01S) | 电流预算超限：ESP-01S峰值发射电流320mA > XC6206最大输出250mA，发射工况下过流限幅/电压跌落 | XC6206 Datasheet IOUT(max)=250mA；ESP-01S规格书（802.11b TX峰值~320mA） | ✅ PS-001 (error) |
| 2 | `EN_WIFI`：U6.6(EN) 单引脚网络 | 使能引脚悬空：无上拉/下拉/驱动源，上电使能状态随机，时序失控 | ESP-01S规格书：EN需外部上拉至VCC | ✅ PS-002 (error) |
| 3 | `VCC_2V8`：U6.8(VCC) | 供电裕量不足：ESP-01S推荐3.3V（下限2.7V），实际2.8V裕量仅0.1V；射频发射瞬态跌落≥300mV将跌破下限 | ESP-01S规格书：推荐3.3V（2.7-3.6V） | ✅ PS-003 (warning) |

## 正常对照设计（不应误报）

| # | 设计 | 为什么正常 |
|---|------|-----------|
| 1 | AMS1117-3.3 → MCU+EEPROM+Flash | 下游峰值合计约90mA << 1000mA能力；压差1.7V > dropout 1.1V |
| 2 | I2C上拉R2/R3接VCC_3V3 | 与IO同域，标准设计 |
| 3 | MCU/EEPROM/Flash同为3.3V域互连 | IO电平同域兼容 |

## 审查结果（2026-12-17）

```
检出率：3/3（100%）✅（PS-001 error / PS-002 error / PS-003 warning）
误报数：0 ✅（对照设计均未出现在报告）
报告：audit_report.json / audit_report.md
```

## 复现步骤

```bash
# 从构建记录生成网表并审查
python -m src.ds_sentinel.case2_build tests/case2/netlist_full.json
python run_audit.py tests/case2/netlist_full.json --project "case2-电源树时序" -o tests/case2/

# 查看报告
cat tests/case2/audit_report.md
```

## 修复闭环（已打通）

```bash
# 修复前快照复现（3发现）
python run_audit.py tests/case2/netlist_before_fix.json --project "case2-修复前" -o tests/case2/before_replay/

# 一键闭环：swap(U5→ME6211C33M5G-N) + net_renames(VCC_2V8→VCC_3V3) + add_pullup(R100)
python -m src.ds_sentinel.fix_loop --case case2
# 复验：0发现 PASS
```

三类自动修复齐活：器件替换（联动网络改名）、加上拉电阻。见 fix_loop_report.json。

## PS-003的设计说明

初版PS-003只判"超范围"（低于下限/高于上限）。实际调参发现：ESP8266 VCC范围2.7-3.6V，2.8V在范围内——若只判超范围会漏掉真实产品里最常见的"裕量不足"故障（发射瞬态跌落300-400mV后跌破下限）。因此PS-003扩展为两级：**裕量<0.5V报warning，超范围报error**。
