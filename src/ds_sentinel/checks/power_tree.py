"""
DS-Sentinel 检查器002：电源树与上电时序审查
==============================================
三类判定：

PS-001 电流预算超限：
  电源树自上而下做电流汇总——每个LDO/稳压器的"下游负载峰值电流之和"不得超过其输出能力。
  负载电流来自规则库（器件级典型/峰值电流），LDO能力来自规则库（IOUT max）。

PS-002 使能/控制引脚悬空：
  EN/CE/SHDN/RST类控制引脚，若其网络只有该引脚一个连接点（无上拉/下拉/驱动），
  判定为悬空——上电状态不确定。

PS-003 供电电压偏离推荐范围：
  器件的实际供电域电压 vs 器件推荐工作电压范围。
  低于推荐下限（可能不启动/射频掉线）或高于推荐上限（损坏）均报。
"""

from dataclasses import dataclass

from ..netlist import NetlistIR
from ..rules import DEVICE_RULES, NET_DOMAINS, THRESHOLDS


@dataclass
class Finding:
    rule_id: str
    severity: str
    title: str
    description: str
    components: list
    pins: list
    nets: list
    evidence: str
    suggestion: str


# ============ 规则库扩展数据（电源树专用） ============

# 稳压器能力：器件名 -> {output_voltage_nominal, iout_max_ma, dropout_v, input_min_v}
REGULATOR_SPECS = {
    "AMS1117-3.3": {"output_nominal": 3.3, "iout_max_ma": 1000, "dropout_v": 1.1, "input_min_v": 4.75},
    "XC6206P282MR": {"output_nominal": 2.8, "iout_max_ma": 250, "dropout_v": 0.16, "input_min_v": 2.5},
    "ME6211C28M5G-N": {"output_nominal": 2.8, "iout_max_ma": 450, "dropout_v": 0.1, "input_min_v": 1.7},
}

# 器件峰值电流：器件名 -> {typical_ma, peak_ma, note}
LOAD_CURRENT_SPECS = {
    "ESP-01S": {"typical_ma": 80, "peak_ma": 320, "note": "802.11b TX突发峰值电流约320mA（ESP-01S规格书）"},
    "STM32F103C8T6": {"typical_ma": 50, "peak_ma": 60, "note": "72MHz全速运行约50mA（DS5319 Table 16）"},
    "AT24C02M5/TR": {"typical_ma": 3, "peak_ma": 5, "note": "写操作最大3mA"},
    "W25Q128JVSIQ": {"typical_ma": 15, "peak_ma": 25, "note": "页编程/擦除峰值25mA"},
    "CH340N": {"typical_ma": 25, "peak_ma": 30, "note": "USB通信时约25mA"},
}

# 器件推荐工作电压：器件名 -> (vmin, vmax, nominal)
OPERATING_VOLTAGE = {
    "ESP-01S": (2.7, 3.6, 3.3),      # 实际ESP8266EX规格：2.7-3.6V，推荐3.3V
    "STM32F103C8T6": (2.0, 3.6, 3.3),
    "AT24C02M5/TR": (1.8, 5.5, 3.3),
    "W25Q128JVSIQ": (2.7, 3.6, 3.3),
    "CH340N": (4.5, 5.5, 5.0),
}

# 控制类引脚名（悬空判定对象）
CONTROL_PIN_NAMES = {"EN", "CE", "SHDN", "SHUTDOWN", "EN#", "CE#", "RST", "RST#", "RESET", "RESET#", "PD", "PD#", "CS#", "CS"}

# 引脚名 → 手册引用（悬空判定的证据）
_EN_EVIDENCE = {
    "ESP-01S": "ESP-01S 规格书：EN（芯片使能）需外部上拉至VCC，悬空时模块使能状态不确定",
    "default": "器件数据手册：使能/控制类引脚不可悬空，需明确电平定义",
}


def check_power_tree(ir: NetlistIR) -> list[Finding]:
    findings = []

    # ---- 构建电源树：LDO(输入网络→输出网络) ----
    regulators = []   # [{device, des, in_net, out_net, spec}]
    for des, comp in ir.components.items():
        spec = REGULATOR_SPECS.get(comp.device)
        if not spec:
            continue
        in_net, out_net = None, None
        for num, pname in comp.pins.items():
            # 找引脚所在网络
            for net_name, plist in ir.nets.items():
                if any(d == des and n == num for d, n, _ in plist):
                    if pname in ("VIN", "VCC", "IN"):
                        in_net = in_net or net_name
                    elif pname in ("VOUT", "OUT"):
                        out_net = out_net or net_name
        if in_net and out_net:
            regulators.append({
                "device": comp.device, "des": des,
                "in_net": in_net, "out_net": out_net, "spec": spec,
            })

    # ---- PS-001：每个稳压器的下游负载电流汇总 ----
    for reg in regulators:
        out_net = reg["out_net"]
        # 找接在输出网络上的负载器件（排除稳压器自身与电容）
        loads = []
        for des, num, pname in ir.nets.get(out_net, []):
            comp = ir.components.get(des)
            if not comp:
                continue
            if comp.device == reg["device"]:
                continue
            if comp.device.startswith("CL1"):  # 电容
                continue
            cur = LOAD_CURRENT_SPECS.get(comp.device)
            if cur:
                loads.append({"des": des, "device": comp.device, **cur})

        if not loads:
            continue
        total_peak = sum(l["peak_ma"] for l in loads)
        iout = reg["spec"]["iout_max_ma"]
        if total_peak > iout:
            load_str = ", ".join(f"{l['des']}({l['device']}:峰值{l['peak_ma']}mA)" for l in loads)
            findings.append(Finding(
                rule_id="PS-001",
                severity="error",
                title=f"电源树电流预算超限：{reg['des']}({reg['device']}) 最大输出{iout}mA，下游负载峰值合计{total_peak}mA",
                description=(
                    f"稳压器 {reg['des']}（{reg['device']}，IOUT max={iout}mA）的输出网络 {out_net} 上挂接：{load_str}。"
                    f"负载峰值电流合计 {total_peak}mA 超过稳压器能力 {iout}mA。"
                    f"发射/峰值工况下稳压器将过流限幅或电压跌落，负载工作异常。"
                ),
                components=[reg["des"]] + [l["des"] for l in loads],
                pins=[f"{l['des']}.VCC" for l in loads],
                nets=[out_net],
                evidence=(
                    f"{reg['device']} Datasheet: IOUT(max)={iout}mA；"
                    + "；".join(f"{l['device']}: {l['note']}" for l in loads)
                ),
                suggestion=(
                    f"方案①：更换更大电流稳压器（如ME6211-2.8输出450mA）；"
                    f"方案②：改用DC-DC降压（负载>300mA时效率更优）；"
                    f"方案③：在负载端加大容量储能电容平滑峰值电流（需评估发射占空比）。"
                ),
            ))

    # ---- PS-002：使能/控制引脚悬空（网络单引脚） ----
    for net_name, plist in ir.nets.items():
        if len(plist) != 1:
            continue
        des, num, pname = plist[0]
        # 引脚名判定：EN/CE/RST等控制类
        pn = (pname or "").upper()
        is_control = pn in CONTROL_PIN_NAMES or pn.rstrip("#") in {x.rstrip("#") for x in CONTROL_PIN_NAMES}
        if not is_control:
            continue
        device = ir.pin_device(des)
        evidence = _EN_EVIDENCE.get(device, _EN_EVIDENCE["default"])
        findings.append(Finding(
            rule_id="PS-002",
            severity="error",
            title=f"使能/控制引脚悬空：{des}.{num}({pname}) 的网络 {net_name} 无其他连接",
            description=(
                f"{device} 的控制引脚 {des}.{num}({pname}) 所在网络 {net_name} 只有这一个引脚，"
                f"无上拉/下拉电阻或驱动源。上电时该引脚电平不确定，"
                f"器件使能状态随机，违反可靠上电时序要求。"
            ),
            components=[des],
            pins=[f"{des}.{num}"],
            nets=[net_name],
            evidence=evidence,
            suggestion=(
                f"按手册要求为 {pname} 引脚配置明确电平：需要默认使能则经10K上拉至该器件VCC；"
                f"需要MCU控制则上拉+MCU GPIO推挽；同时可并联100nF到地做上电时序整形。"
            ),
        ))

    # ---- PS-003：供电电压偏离推荐范围（按器件+网络去重，避免多电源脚重复报告） ----
    # 网络电压 = 电源域电压（NET_DOMAINS定义）
    reported = set()
    for net_name, meta in NET_DOMAINS.items():
        if net_name not in ir.nets:
            continue
        net_v = meta.get("voltage", 0)
        if net_v == 0:
            continue  # GND
        for des, num, pname in ir.nets[net_name]:
            dedup_key = ("PS003", des, net_name)
            if dedup_key in reported:
                continue
            op = OPERATING_VOLTAGE.get(ir.pin_device(des))
            if not op:
                continue
            vmin, vmax, nominal = op
            # 裕量评估：低裕量告警（考虑瞬态跌落，如射频发射/flash写入）
            MARGIN_WARN_V = 0.5
            if net_v < vmin + MARGIN_WARN_V and net_v >= vmin:
                reported.add(dedup_key)
                findings.append(Finding(
                    rule_id="PS-003",
                    severity="warning",
                    title=f"供电裕量不足：{des}({ir.pin_device(des)}) 接 {net_v}V 域，推荐 {nominal}V（下限 {vmin}V，裕量仅 {round(net_v - vmin, 2)}V）",
                    description=(
                        f"{ir.pin_device(des)} 的供电网络 {net_name} 电压为 {net_v}V，"
                        f"距推荐工作电压下限 {vmin}V 仅 {round(net_v - vmin, 2)}V 裕量。"
                        f"大电流瞬态工况（射频发射/flash写入）引起的电源纹波与跌落"
                        f"可能使瞬时电压跌破下限，导致复位、通信失败或数据损坏。"
                        f"建议按标称电压 {nominal}V 供电。"
                    ),
                    components=[des],
                    pins=[f"{des}.{num}"],
                    nets=[net_name],
                    evidence=f"{ir.pin_device(des)} 规格书：推荐工作电压 {nominal}V（范围 {vmin}-{vmax}V）；瞬态压降按 ≥300mV 评估",
                    suggestion=(
                        f"将该器件移到 {nominal}V 域，或把上游稳压器输出调高至 {nominal}V；"
                        f"若维持现状，需在器件电源引脚就近增加储能电容并实测发射工况下的最小电压。"
                    ),
                ))
            elif net_v < vmin - 0.01:
                reported.add(dedup_key)
                findings.append(Finding(
                    rule_id="PS-003",
                    severity="error",
                    title=f"供电电压低于推荐范围：{des}({ir.pin_device(des)}) 接 {net_v}V 域，推荐 {nominal}V（{vmin}-{vmax}V）",
                    description=(
                        f"{ir.pin_device(des)} 的供电网络 {net_name} 电压为 {net_v}V，"
                        f"低于推荐工作电压下限 {vmin}V（标称 {nominal}V）。"
                        f"大电流工况（如射频发射、flash写入）下电压跌落叠加，"
                        f"器件可能复位、通信失败或数据损坏。"
                    ),
                    components=[des],
                    pins=[f"{des}.{num}"],
                    nets=[net_name],
                    evidence=f"{ir.pin_device(des)} 规格书：推荐工作电压 {nominal}V（范围 {vmin}-{vmax}V）",
                    suggestion=(
                        f"将该器件移到匹配电压域（{nominal}V），或更换稳压器输出电压；"
                        f"若必须共用，需确认器件在该电压下的极限参数并做降额评估。"
                    ),
                ))
            elif net_v > vmax + 0.01:
                reported.add(dedup_key)
                findings.append(Finding(
                    rule_id="PS-003",
                    severity="error",
                    title=f"供电电压超出推荐范围：{des}({ir.pin_device(des)}) 接 {net_v}V 域，上限 {vmax}V",
                    description=f"{ir.pin_device(des)} 供电 {net_v}V 超出推荐上限 {vmax}V，存在过压损坏风险。",
                    components=[des], pins=[f"{des}.{num}"], nets=[net_name],
                    evidence=f"{ir.pin_device(des)} 规格书：工作电压范围 {vmin}-{vmax}V",
                    suggestion="更换稳压器或增加降压级。",
                ))
    return findings
