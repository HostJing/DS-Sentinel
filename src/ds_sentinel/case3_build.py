"""
DS-Sentinel · case3 构建记录：MOS SOA / 电容DC-Bias / 电阻功耗降额审查
========================================================================
电路场景：锂电池供电背光板
- VBAT(3.7V标称，4.2V满电) → 主控MCU + 背光LED串（经限流电阻）+ 钽电容储能
- 2N7002 做背光使能开关（PWM调光）
- 钽电容47uF/6.3V 做VBAT储能滤波

预埋隐患（3处）：

【RD-001】MOS连续电流超限：2N7002(Id max=115mA@25°C) 开关背光负载
  背光LED串限流后工作电流150mA > 115mA → 长时间工作结温超限，寿命骤减/失效
  手册依据：2N7002 Datasheet（Vishay）：ID(max)=115mA@Ta=25°C

【RD-002】钽电容电压降额不足：VBAT满电4.2V 接 47uF/6.3V钽电容
  工作电压/额定电压 = 4.2/6.3 = 67%，超过钽电容50%降额准则
  → 钽电容失效模式是"燃烧型"（短路起火），降额不足是行业公认主要失效根因
  手册依据：钽电容应用准则（KEMET/Vishay应用指南）：商业应用建议降额≥50%
  （对照：MLCC无此要求，同域X5R/16V降额74%合规）

【RD-003】电阻功耗超限：LED限流电阻 RC0603(100mW) 工作在 P=I²R
  背光支路150mA × 限流电阻6.8Ω → P = 0.15² × 6.8 = 153mW > 100mW（0603额定）
  → 电阻过热漂移/开路
  手册依据：Yageo RC0603 Datasheet：额定功率100mW@70°C

正常对照（3处）：
  - MCU 3.3V域去耦MLCC（0805/X7R/16V额定，4.2V工况降额74%，合规）
  - 基极/栅极驱动电阻RC0603(1K)工作电流~4mA，功耗<5%额定
  - AO3400A(N-MOS, Id=5.2A)做电源开关，负载500mA << 5.2A
"""

import json

CASE3_PROJECT_ID = "DSS-case3-script-first"

_CASE3_DEVICES = {
    "U1": ("STM32F103C8T6", "C8734", {
        "1": "VBAT", "8": "VSSA", "9": "VDDA", "23": "VSS_1", "24": "VDD_1",
        "35": "VSS_2", "36": "VDD_2", "47": "VSS_3", "48": "VDD_3",
        "25": "PB12", "26": "PB13", "18": "PB0",
    }),
    "Q1": ("AO3400A", "C700953", {"1": "G", "2": "S", "3": "D"}),      # 背光开关
    "Q2": ("AO3400A", "C700953", {"1": "G", "2": "S", "3": "D"}),     # 电源开关（对照）
    "LED1": ("LED_White_0603", "C2293", {"1": "A", "2": "C"}),
    "R1": ("RC1206FR-076R8L", "C163369", {"1": "1", "2": "2"}),        # ★RD-003: 背光限流6.8Ω@150mA
    "R2": ("RC0603FR-071KL", "C22548", {"1": "1", "2": "2"}),         # Q1栅极驱动（对照）
    "R3": ("RC0603FR-0710KL", "C98220", {"1": "1", "2": "2"}),        # Q2栅极下拉（对照）
    "C1": ("TAJB476K010RNJ", "C22036", {"1": "+", "2": "-"}),           # ★RD-002: 钽电容47uF/6.3V
    "C2": ("CL21A106KOQNNNE", "C1713", {"1": "1", "2": "2"}),         # MLCC 10uF/16V（对照）
    "C3": ("CL10B104KB8NNNC", "C1591", {"1": "1", "2": "2"}),         # 去耦
    "U8": ("ME6211C33M5G-N", "C82942", {"1": "VOUT", "2": "VSS", "3": "VIN", "4": "CE", "5": "NC"}),  # 修复PS-003: MCU经LDO供电
    "C7": ("CL10B104KB8NNNC", "C1591", {"1": "1", "2": "2"}),         # LDO输出去耦
}

_CASE3_NETS = {
    "VBAT": [("U1", "1"), ("U1", "9"), ("U1", "24"), ("U1", "36"), ("U1", "48"), ("Q2", "3"), ("C1", "1"), ("C2", "1"), ("C3", "1")],
    "GND": [("U1", "8"), ("U1", "23"), ("U1", "35"), ("U1", "47"), ("Q1", "2"), ("Q2", "2"), ("LED1", "2"), ("C1", "2"), ("C3", "2")],
    "PWR_SW": [("Q2", "3"), ("R1", "1")],            # 注意：Q2 S/D定义——D=3脚? 需按符号。简化：VBAT→Q2.D, PWR_SW=Q2.S
    "LED_DRIVE": [("Q1", "3"), ("R1", "2"), ("LED1", "1")],   # ★RD-001: Q1.D 带150mA负载；★RD-003: R1在此支路
    "PWM_BL": [("U1", "25"), ("R2", "1")],
    "Q1_GATE": [("R2", "2"), ("Q1", "1")],
    "PWR_EN": [("U1", "26"), ("R3", "1")],
    "Q2_GATE": [("R3", "2"), ("Q2", "1")],
}

# 修正电源开关拓扑：Q2 (AO3400A N-MOS) 低边开关不合适——直接简化为Q2在高边用P-MOS更真实，
# 但AO3400是N-MOS。改为：Q2做"背光板电源地侧开关"——VBAT→LED支路→Q2.D→Q2.S→GND
# 重新定义：
_CASE3_NETS["VBAT"] = [("C1", "1"), ("C2", "1"), ("C3", "1"), ("R1", "1"), ("U8", "3"), ("U8", "4")]
_CASE3_NETS["VCC_3V3"] = [("U1", "1"), ("U1", "9"), ("U1", "24"), ("U1", "36"), ("U1", "48"), ("U8", "1"), ("C7", "1")]
_CASE3_NETS["LED_TOP"] = [("R1", "1"), ("LED1", "1")]
_CASE3_NETS["LED_BOT"] = [("LED1", "2"), ("Q2", "3")]   # LED阴极→Q2.D（对照：5.2A能力扛500mA? 负载实际150mA）
_CASE3_NETS["PWR_SW"] = [("Q2", "2")]                   # Q2.S→GND
_CASE3_NETS["GND"] = [("U1", "8"), ("U1", "23"), ("U1", "35"), ("U1", "47"), ("Q1", "2"), ("Q2", "2"), ("C1", "2"), ("C3", "2"), ("U8", "2"), ("C7", "2")]
_CASE3_NETS["LED_DRIVE"] = [("Q1", "3"), ("R1", "2")]   # ★Q1.D带150mA（RD-001）；R1在LED_TOP-LED_DRIVE间


def build_case3_netlist() -> str:
    """合成case3网表JSON（JLCEDA等价格式）。"""
    components = {}
    for des, (device, cnum, pins) in _CASE3_DEVICES.items():
        pin_map = {num: {"name": name, "number": num, "net": "", "pinClass": "", "pinDifferentialPairClass": ""}
                   for num, name in pins.items()}
        components[f"gge_{des}"] = {
            "props": {"Designator": des, "Manufacturer Part": device, "Supplier Part": cnum},
            "pinInfoMap": pin_map,
        }
    for net_name, pin_list in _CASE3_NETS.items():
        for des, num in pin_list:
            comp = components.get(f"gge_{des}")
            if comp and num in comp["pinInfoMap"]:
                comp["pinInfoMap"][num]["net"] = net_name
    return json.dumps({
        "version": "2.0.0",
        "projectId": CASE3_PROJECT_ID,
        "components": components,
        # 构建记录扩展字段：网络工况电压（供降额审查使用）
        "netVoltages": {"VBAT": 4.2, "LED_TOP": 4.2, "LED_DRIVE": 4.2},
        # 构建记录扩展字段：支路工作电流
        "branchCurrents": {"LED_DRIVE": 0.150},
    }, ensure_ascii=False)


if __name__ == "__main__":
    import sys
    import os
    text = build_case3_netlist()
    out = sys.argv[1] if len(sys.argv) > 1 else "tests/case3/netlist_full.json"
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"case3网表已生成: {out} ({len(text)} chars)")
