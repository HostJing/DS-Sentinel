# case2 修复闭环报告（电源树时序）

## 闭环流程
audit(3发现) → swap(U5→ME6211C33M5G-N)+net_renames(VCC_2V8→VCC_3V3) + add_pullup(R100) → 复验(0发现)

## 修复前发现（3个）
- PS-001: 电流预算超限(ESP 320mA > XC6206 250mA)
- PS-002: EN引脚悬空
- PS-003: ESP供电裕量不足(2.8V距下限0.1V)

## 自动执行的修复

| 类型 | 内容 |
|------|------|
| swap_device | {"des": "U5", "from": "XC6206P282MR", "to": "ME6211C33M5G-N(C82942)", "联动": "VCC_2V8→VCC_3V3(3引脚迁移)"} |
| add_component | {"des": "R100", "device": "RC0603FR-0710KL(C98220)", "connects": "EN_WIFI↔VCC_3V3"} |

## 复验结果

- 修复前：3 发现
- 修复后：0 发现
- 判定：✅ PASS
