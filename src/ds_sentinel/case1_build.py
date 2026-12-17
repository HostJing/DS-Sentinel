"""
DS-Sentinel · 工程构建记录（Script-First 网表）
================================================
理念：电路由脚本构建时，构建脚本本身就是网表的"真值来源"。
本文件记录case1测试工程的完整电气描述，与EDA工程 Source 层数据一一对应。

用途：
1. 作为审查引擎的输入（netlist_full.json 的替代，绕开画布层加载限制）
2. 隐患预埋清单的机器可读形式
3. 评审复现依据（EDA工程UUID + 构建脚本 + 本记录 三方可交叉验证）

格式与嘉立创EDA `sch_Netlist.getNetlist('JLCEDA')` 导出的网表等价：
components[].pinInfoMap[number].net 即引脚网络归属。
"""

import json

CASE1_PROJECT_ID = "135936b5823741aea024a3221e99cf47"

# 器件清单：位号 -> (器件名, C编号, 引脚名映射)
_CASE1_DEVICES = {
    "U1": ("AMS1117-3.3", "C2891839", {"1": "ADJ", "2": "VOUT", "3": "VIN", "4": "VOUT"}),
    "U2": ("STM32F103C8T6", "C8734", {
        "1": "VBAT", "2": "PC13-TAMPER-RTC", "3": "PC14-OSC32_IN", "4": "PC15-OSC32_OUT",
        "5": "PD0-OSC_IN", "6": "PD1-OSC_OUT", "7": "NRST", "8": "VSSA", "9": "VDDA",
        "10": "PA0-WKUP", "11": "PA1", "12": "PA2", "13": "PA3", "14": "PA4",
        "15": "PA5", "16": "PA6", "17": "PA7", "18": "PB0", "19": "PB1", "20": "PB2",
        "21": "PB10", "22": "PB11", "23": "VSS_1", "24": "VDD_1",
        "25": "PB12", "26": "PB13", "27": "PB14", "28": "PB15",
        "29": "PA8", "30": "PA9", "31": "PA10", "32": "PA11", "33": "PA12", "34": "PA13",
        "35": "VSS_2", "36": "VDD_2", "37": "PA14", "38": "PA15", "39": "PB3", "40": "PB4",
        "41": "PB5", "42": "PB6", "43": "PB7", "44": "BOOT0", "45": "PB8", "46": "PB9",
        "47": "VSS_3", "48": "VDD_3",
    }),
    "U3": ("AT24C02M5/TR", "C565361", {"1": "SCL", "2": "GND", "3": "SDA", "4": "VCC", "5": "WP"}),
    "U4": ("CH340N", "C2977777", {"1": "UD+", "2": "UD-", "3": "GND", "4": "RTS#", "5": "VCC", "6": "TXD", "7": "RXD", "8": "V3"}),
    "J1": ("TYPE-C-6P-10CM", "C9900094498", {"A5": "CC1", "A9": "VBUS", "A12": "GND", "B12": "GND", "B9": "VBUS", "B5": "CC2"}),
    "R1": ("RC0603FR-075K1L", "C105580", {"1": "1", "2": "2"}),
    "R3": ("RC0603FR-0710KL", "C98220", {"1": "1", "2": "2"}),
    "R4": ("RC0603FR-0710KL", "C98220", {"1": "1", "2": "2"}),
    "R5": ("RC0603FR-0710KL", "C98220", {"1": "1", "2": "2"}),
    "R6": ("RC0603FR-071KL", "C22548", {"1": "1", "2": "2"}),
    "R7": ("RC0603FR-0710KL", "C98220", {"1": "1", "2": "2"}),
    "C1": ("CL10B104KB8NNNC", "C1591", {"1": "1", "2": "2"}),
    "C2": ("CL21A106KOQNNNE", "C1713", {"1": "1", "2": "2"}),
    "C3": ("CL21A106KOQNNNE", "C1713", {"1": "1", "2": "2"}),
    "C4": ("CL10B104KB8NNNC", "C1591", {"1": "1", "2": "2"}),
}

# 网络定义：网络名 -> [(位号, 引脚号)]（与EDA工程中的导线+网络标签一致）
_CASE1_NETS = {
    "USB_5V": [("J1", "A9"), ("J1", "B9"), ("U1", "3"), ("U4", "5"), ("C1", "1"), ("C4", "1")],
    "VCC_3V3": [("U1", "2"), ("U1", "4"), ("U2", "9"), ("U2", "24"), ("U2", "36"), ("U2", "48"), ("U3", "4"), ("R3", "1"), ("R4", "1"), ("C1", "2"), ("C2", "1"), ("C3", "1"), ("R5", "1"), ("R6", "1"), ("R7", "1")],
    "GND": [("U1", "1"), ("U2", "8"), ("U2", "23"), ("U2", "35"), ("U2", "47"), ("U3", "2"), ("U3", "5"), ("U4", "3"), ("J1", "A12"), ("J1", "B12"), ("R1", "1"), ("C2", "2"), ("C3", "2"), ("C4", "2")],
    "CC1": [("J1", "A5"), ("R1", "2")],
    "CC2": [("J1", "B5")],
    "I2C_SCL": [("U2", "42"), ("U3", "1"), ("R3", "2"), ("R5", "2")],
    "I2C_SDA": [("U2", "43"), ("U3", "3"), ("R4", "2")],
    "GPIO_SIG_5V": [("U2", "18"), ("R6", "2")],
    "GPIO_SIG2_5V": [("U2", "2"), ("R7", "2")],
    "UART_TXD_5V": [("U4", "6"), ("U2", "31")],
    "UART_RXD_5V": [("U4", "7"), ("U2", "30")],
    "V3_CAP": [("U4", "8")],
}


def build_case1_netlist() -> str:
    """合成与EDA CLI导出格式兼容的JLCEDA网表JSON文本。"""
    components = {}
    for des, (device, cnum, pins) in _CASE1_DEVICES.items():
        pin_map = {}
        for num, name in pins.items():
            pin_map[num] = {"name": name, "number": num, "net": "", "pinClass": "", "pinDifferentialPairClass": ""}
        components[f"gge_{des}"] = {
            "props": {
                "Designator": des,
                "Manufacturer Part": device,
                "Supplier Part": cnum,
            },
            "pinInfoMap": pin_map,
        }
    # 填网络
    for net_name, pin_list in _CASE1_NETS.items():
        for des, num in pin_list:
            comp = components.get(f"gge_{des}")
            if comp and num in comp["pinInfoMap"]:
                comp["pinInfoMap"][num]["net"] = net_name
    return json.dumps({
        "version": "2.0.0",
        "projectId": CASE1_PROJECT_ID,
        "components": components,
    }, ensure_ascii=False)


# 未连接引脚（NC标记）：MCU未用IO + CH340简化引脚
def unconnected_pins() -> list:
    nc = []
    used_u2 = {"1", "8", "9", "23", "24", "29", "30", "31", "35", "36", "42", "43", "47", "48"}
    for num in _CASE1_DEVICES["U2"][2]:
        if num not in used_u2:
            nc.append(("U2", num))
    for num in ("1", "2", "4"):
        nc.append(("U4", num))
    return nc


if __name__ == "__main__":
    import sys
    text = build_case1_netlist()
    out = sys.argv[1] if len(sys.argv) > 1 else "tests/case1/netlist_full.json"
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"case1网表已生成: {out} ({len(text)} chars)")
