"""
DS-Sentinel 网表解析器
======================
解析嘉立创EDA的 JLCEDA JSON 网表，输出标准化的中间表示（IR）：
- components: 器件清单（位号、器件名、属性）
- nets: 网络清单（网络名 → 引脚列表 [DES.pinnum]）
- pin_index: 位号.引脚号 → 引脚名（用于语义分析）
"""

import json
from dataclasses import dataclass, field


@dataclass
class Component:
    designator: str
    device: str          # Manufacturer Part
    supplier_part: str   # C编号
    properties: dict = field(default_factory=dict)
    pins: dict = field(default_factory=dict)   # pinNumber -> pinName


@dataclass
class NetlistIR:
    components: dict = field(default_factory=dict)   # designator -> Component
    nets: dict = field(default_factory=dict)         # netName -> [(des, pinNum, pinName)]
    unconnected: list = field(default_factory=list)  # [(des, pinNum, pinName)]
    net_voltages: dict = field(default_factory=dict) # 构建记录扩展：网络工况电压
    branch_currents: dict = field(default_factory=dict)  # 构建记录扩展：支路工作电流

    def pin_name(self, des: str, pin_num: str) -> str:
        comp = self.components.get(des)
        if comp and pin_num in comp.pins:
            return comp.pins[pin_num]
        return ""

    def pin_device(self, des: str) -> str:
        comp = self.components.get(des)
        return comp.device if comp else ""


def parse_jlceda_netlist(json_text: str) -> NetlistIR:
    """解析 sch_Netlist.getNetlist('JLCEDA') 返回的JSON文本。"""
    raw = json.loads(json_text)
    ir = NetlistIR()

    for comp in (raw.get("components") or {}).values():
        props = comp.get("props") or {}
        des = props.get("Designator", "")
        if not des:
            continue
        pins = {}
        for pin in (comp.get("pinInfoMap") or {}).values():
            num = str(pin.get("number", ""))
            name = pin.get("name", "")
            pins[num] = name
            net = (pin.get("net") or "").strip()
            if net:
                ir.nets.setdefault(net, []).append((des, num, name))
            else:
                ir.unconnected.append((des, num, name))
        ir.components[des] = Component(
            designator=des,
            device=props.get("Manufacturer Part", props.get("Device", "")),
            supplier_part=props.get("Supplier Part", ""),
            properties=props,
            pins=pins,
        )
    # 构建记录扩展字段（EDA导出的网表无此字段，脚本构建模式才有）
    ir.net_voltages = raw.get("netVoltages") or {}
    ir.branch_currents = raw.get("branchCurrents") or {}
    return ir
