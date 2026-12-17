"""
DS-Sentinel · case2 构建记录：电源树与上电时序审查
====================================================
电路场景：双域电源系统
- USB 5V → AMS1117-3.3 → VCC_3V3（MCU + EEPROM + Flash）
- USB 5V → XC6206P282MR(2.8V) → VCC_2V8（WiFi模块 ESP-01S 供电）

预埋隐患（3处）：

【PS-001】电流预算超限：ESP-01S峰值发射电流约320mA，上游XC6206最大输出仅250mA
  → 发射瞬间LDO过流保护/电压跌落，WiFi连接随机断开（真实产品常见故障）
  手册依据：ESP-01S规格书（802.11b TX峰值~320mA）；XC6206 Datasheet IOUT max=250mA

【PS-002】使能引脚悬空：ESP-01S的EN(pin6)单引脚网络，无上拉/下拉/驱动源
  → 模块使能状态不确定，上电时序失控
  手册依据：ESP-01S规格书 EN脚需外部上拉至VCC使能

【PS-003】供电电压低于推荐值：ESP-01S标称3.3V(VCC 2.7-3.6V)但接2.8V域
  → 射频发射时电流大，压降叠加后低于最低工作电压；flash写入电压窗口不足
  手册依据：ESP-01S规格书推荐3.3V±10%；XC6206-2.8输出2.8V

正常对照（3处，不应误报）：
  - AMS1117-3.3给MCU+EEPROM+Flash：电流预算充足（<500mA远小于1A）、同域
  - I2C上拉R2/R3接VCC_3V3同域
  - MCU与EEPROM同域直连
"""

import json

CASE2_PROJECT_ID = "DSS-case2-script-first"  # 构建记录模式：纯脚本定义

_CASE2_DEVICES = {
    "U1": ("AMS1117-3.3", "C2891839", {"1": "ADJ", "2": "VOUT", "3": "VIN", "4": "VOUT"}),
    "U2": ("STM32F103C8T6", "C8734", {
        "1": "VBAT", "8": "VSSA", "9": "VDDA", "23": "VSS_1", "24": "VDD_1",
        "35": "VSS_2", "36": "VDD_2", "47": "VSS_3", "48": "VDD_3",
        "42": "PB6", "43": "PB7", "30": "PA9", "31": "PA10",
        "25": "PB12", "26": "PB13", "27": "PB14", "28": "PB15",
    }),
    "U3": ("AT24C02M5/TR", "C565361", {"1": "SCL", "2": "GND", "3": "SDA", "4": "VCC", "5": "WP"}),
    "U4": ("W25Q128JVSIQ", "C97521", {"1": "CS#", "2": "DO", "3": "WP#", "4": "GND", "5": "DI", "6": "CLK", "7": "HOLD#", "8": "VCC"}),
    "U5": ("ME6211C33M5G-N", "C82942", {"1": "VOUT", "2": "VSS", "3": "VIN"}),
    "U6": ("ESP-01S", "C82893", {"1": "GND", "2": "IO2", "3": "IO0", "4": "RXD", "5": "TXD", "6": "EN", "7": "RST", "8": "VCC"}),
    "U7": ("CH340N", "C2977777", {"3": "GND", "5": "VCC", "6": "TXD", "7": "RXD"}),
    "J1": ("TYPE-C-6P-10CM", "C9900094498", {"A5": "CC1", "A9": "VBUS", "A12": "GND", "B12": "GND", "B9": "VBUS", "B5": "CC2"}),
    "R1": ("RC0603FR-075K1L", "C105580", {"1": "1", "2": "2"}),
    "R2": ("RC0603FR-0710KL", "C98220", {"1": "1", "2": "2"}),
    "R3": ("RC0603FR-0710KL", "C98220", {"1": "1", "2": "2"}),
    "C1": ("CL21A106KOQNNNE", "C1713", {"1": "1", "2": "2"}),
    "C2": ("CL10B104KB8NNNC", "C1591", {"1": "1", "2": "2"}),
    "C3": ("CL21A106KOQNNNE", "C1713", {"1": "1", "2": "2"}),
    "C4": ("CL21A106KOQNNNE", "C1713", {"1": "1", "2": "2"}),
    "C5": ("CL10B104KB8NNNC", "C1591", {"1": "1", "2": "2"}),
    "C6": ("CL10B104KB8NNNC", "C1591", {"1": "1", "2": "2"}),
    "R100": ("RC0603FR-0710KL", "C98220", {"1": "1", "2": "2"}),
}

_CASE2_NETS = {
    "USB_5V": [("J1", "A9"), ("J1", "B9"), ("U1", "3"), ("U7", "5"), ("U5", "3"), ("C1", "1"), ("C4", "1")],
    "VCC_3V3": [("U1", "2"), ("U1", "4"), ("U2", "9"), ("U2", "24"), ("U3", "4"), ("U4", "8"), ("C2", "1"), ("C3", "1"), ("R100", "2"), ("U5", "1"), ("U6", "8"), ("C5", "1")],
        "EN_WIFI": [("U6", "6"), ("R100", "1")],                              # ★PS-002: EN单引脚悬空
    "GND": [("U1", "1"), ("U2", "8"), ("U3", "2"), ("U4", "4"), ("U5", "2"), ("U6", "1"), ("U7", "3"), ("J1", "A12"), ("J1", "B12"), ("C1", "2"), ("C2", "2"), ("C3", "2"), ("C4", "2"), ("C5", "2"), ("C6", "2")],
    "CC1": [("J1", "A5"), ("R1", "2")],
    "SPI_CLK": [("U2", "25"), ("U4", "6")],
    "SPI_MOSI": [("U2", "26"), ("U4", "5")],
    "SPI_MISO": [("U2", "27"), ("U4", "2")],
    "SPI_CS": [("U2", "28"), ("U4", "1")],
    "I2C_SCL": [("U2", "42"), ("U3", "1"), ("R2", "2")],
    "I2C_SDA": [("U2", "43"), ("U3", "3"), ("R3", "2")],
    "UART_TXD": [("U7", "6"), ("U2", "30")],
    "UART_RXD": [("U7", "7"), ("U2", "31")],
    "WIFI_TXD": [("U6", "5"), ("U2", "18")],   # PB0
    "WIFI_RXD": [("U6", "4"), ("U2", "20")],   # PB2
}

# NC引脚（MCU未用）
_CASE2_NC = []


def build_case2_netlist() -> str:
    """合成case2网表JSON（JLCEDA等价格式）。"""
    components = {}
    for des, (device, cnum, pins) in _CASE2_DEVICES.items():
        pin_map = {num: {"name": name, "number": num, "net": "", "pinClass": "", "pinDifferentialPairClass": ""}
                   for num, name in pins.items()}
        components[f"gge_{des}"] = {
            "props": {"Designator": des, "Manufacturer Part": device, "Supplier Part": cnum},
            "pinInfoMap": pin_map,
        }
    for net_name, pin_list in _CASE2_NETS.items():
        for des, num in pin_list:
            comp = components.get(f"gge_{des}")
            if comp and num in comp["pinInfoMap"]:
                comp["pinInfoMap"][num]["net"] = net_name
    return json.dumps({
        "version": "2.0.0",
        "projectId": CASE2_PROJECT_ID,
        "components": components,
    }, ensure_ascii=False)


if __name__ == "__main__":
    import sys
    import os
    text = build_case2_netlist()
    out = sys.argv[1] if len(sys.argv) > 1 else "tests/case2/netlist_full.json"
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"case2网表已生成: {out} ({len(text)} chars)")
