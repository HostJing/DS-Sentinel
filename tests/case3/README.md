# 测试案例3：MOS SOA / 电容DC-Bias / 电阻功耗降额审查

## 电路场景（构建记录模式）

- 工程标识：`DSS-case3-script-first`（`src/ds_sentinel/case3_build.py`）
- 电路：锂电池VBAT供电背光板——STM32F103主控，2N7002做背光PWM开关，LED串经6.8Ω限流，钽电容47uF/6.3V储能
- 网表快照：`netlist_full.json`（构建记录生成，含扩展字段 netVoltages/branchCurrents）

## 预埋隐患清单（答案）

| # | 器件 | 隐患内容 | 手册依据 | 预期检出 |
|---|------|---------|---------|---------|
| 1 | Q1(2N7002) | 连续电流超限：背光支路150mA > ID(max) 115mA（Ta=25°C） | 2N7002 Datasheet (Vishay) | ✅ RD-001 |
| 2 | C1(钽电容47uF/6.3V) | 电压降额不足：4.2V满电/6.3V额定=67%，超钽电容50%降额准则（失效模式燃烧型短路） | KEMET/Vishay钽电容应用指南 | ✅ RD-002 |
| 3 | R1(0603 6.8Ω) | 功耗超限：P=0.15²×6.8=153mW > 0603额定100mW@70°C | Yageo RC Series Datasheet | ✅ RD-003 |

## 计划外真阳性（引擎价值证明）

构建本案例时，我在网表里把STM32F103的VDD直连了VBAT——**引擎自动抓到了这个构建错误**：
> [PS-003] STM32F103C8T6 接4.2V域，上限3.6V——锂电池满电直连VDD会损坏MCU

这验证了两件事：①锂电池域按满电4.2V（最恶劣工况）审查的必要性；②引擎能发现设计者"无意引入"的真实违规，不只是预埋答案。

**修正记录**：因VBAT按标称3.7V审查会漏掉此问题，`rules.py` 已将锂电池域电压调整为按满电4.2V（最恶劣工况）评估。

## 正常对照设计（不应误报）

| # | 设计 | 为什么正常 |
|---|------|-----------|
| 1 | Q2(AO3400A, Id=5.2A) 开关背光支路150mA | 150mA << 5.2A，裕量34倍 |
| 2 | C2(MLCC 10uF/16V) 在4.2V工况 | 降额74%<80%合规；26%偏压下连DC-Bias提示阈值都未触发 |
| 3 | R2(1K栅极电阻) | 栅极静态电流≈0，功耗可忽略 |

## 审查结果（2026-12-17）

```
预埋检出率：3/3（100%）✅（RD-001/RD-002/RD-003各1条）
计划外真阳性：1条（STM32 VDD直连锂电池超3.6V上限）
误报数：0 ✅
报告：audit_report.json / audit_report.md
```

## 复现步骤

```bash
python -m src.ds_sentinel.case3_build tests/case3/netlist_full.json
python run_audit.py tests/case3/netlist_full.json --project "case3-器件降额" -o tests/case3/
cat tests/case3/audit_report.md
```
