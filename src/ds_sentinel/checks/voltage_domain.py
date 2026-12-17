"""
DS-Sentinel 检查器001：跨电压域直连审查
==========================================
检查逻辑（LLM辅助前的纯规则版，作为MVP）：

1. 识别电源域：按网络名（NET_DOMAINS规则库）+ LDO/MCU引脚语义推断
2. 对每个"信号网络"（非电源非地），分析其连接的引脚：
   - 引脚所属器件的供电域（pin_domains规则）
   - 引脚是否FT（5V容忍）
3. 判定违规：一个信号网络同时连接"5V域输出引脚"与"3.3V域非FT输入引脚"

最小版先处理两类经典模式：
A. 上拉电阻错接高压域（上拉一端接5V域电源，另一端接3.3V器件IO）
B. 5V信号直推3.3V非FT输入（信号源引脚在5V域器件，接收引脚在3.3V域非FT）

报告输出：JSON + Markdown，每条含：位号、引脚、网络、手册依据、修复建议。
"""

from dataclasses import dataclass, field

from ..netlist import NetlistIR
from ..rules import DEVICE_RULES, NET_DOMAINS, THRESHOLDS


@dataclass
class Finding:
    rule_id: str
    severity: str          # error / warning
    title: str
    description: str
    components: list       # 涉事位号
    pins: list             # 涉事引脚 DES.pinnum
    nets: list             # 涉事网络
    evidence: str          # 手册依据
    suggestion: str        # 修复建议


def _resolve_pin_domain(ir: NetlistIR, des: str, pin_num: str) -> str | None:
    """解析引脚的供电域归属：先看器件规则库pin_domains，再按引脚名启发式。"""
    device = ir.pin_device(des)
    rule = DEVICE_RULES.get(device, {})
    pin_name = ir.pin_name(des, pin_num)

    # 1. 规则库精确匹配
    domains = rule.get("pin_domains", {})
    if pin_name in domains:
        return domains[pin_name]

    # 2. 启发式：电源类引脚名
    pn = pin_name.upper()
    if pn in ("VCC", "VDD", "V+", "VIN"):
        return _device_supply_domain(device)
    if pn.startswith(("GND", "VSS", "V-")):
        return "GND"
    # 3. 信号引脚兜底：继承器件的供电域（IO电平以器件VCC为参考）
    return _device_supply_domain(device)


def _device_supply_domain(device: str) -> str | None:
    """器件的默认供电域（按规则库supply_voltage推断）。"""
    rule = DEVICE_RULES.get(device, {})
    sv = rule.get("supply_voltage", {})
    nom = sv.get("nominal")
    if nom is None:
        return None
    if nom >= 4.5:
        return "USB_5V"
    if 3.0 <= nom <= 3.6:
        return "VCC_3V3"
    return None


def _is_ft_pin(ir: NetlistIR, des: str, pin_num: str) -> bool:
    """判断引脚是否5V容忍（FT）。"""
    device = ir.pin_device(des)
    rule = DEVICE_RULES.get(device, {})
    ft_pins = rule.get("five_v_tolerant_pins", [])
    pin_name = ir.pin_name(des, pin_num)
    return pin_name in ft_pins


def check_voltage_domain(ir: NetlistIR) -> list[Finding]:
    findings = []

    # 候选电源网络
    power_nets = {n: meta for n, meta in NET_DOMAINS.items() if n in ir.nets}

    for net_name, pins in ir.nets.items():
        if net_name in NET_DOMAINS:
            continue  # 跳过电源/地网络本身

        # 收集该网络上各引脚的域归属
        pin_domains = []   # [(des, pinnum, domain, is_power_pin)]
        for des, num, pname in pins:
            dom = _resolve_pin_domain(ir, des, num)
            if dom:
                pin_domains.append((des, num, dom, pname))

        if len(pin_domains) < 1:
            continue

        # 模式A：上拉电阻错接高压域
        # 结构：信号网络上挂电阻，电阻另一端接高压电源，而网络上有低压域器件引脚
        # 注意：信号网络上的器件引脚通常全部是低压域——跨域发生在电阻的另一端
        finding = _check_pullup_violation(ir, net_name, pins, pin_domains, power_nets)
        if finding:
            findings.append(finding)

        # 模式B：5V器件输出直推3.3V非FT输入
        finding_b = _check_output_to_input(ir, net_name, pins)
        if finding_b:
            findings.append(finding_b)

    return findings


def _check_pullup_violation(ir, net_name, pins, pin_domains, power_nets):
    """上拉电阻跨域：电阻另一端接高压域电源，而网络上其他引脚属低压域。"""
    LOW = "VCC_3V3"
    HIGH = "USB_5V"

    low_pins = [(d, n, p) for d, n, dom, p in pin_domains if dom == LOW]
    if not low_pins:
        return None

    # 找网络上的电阻器件（遍历网络上全部引脚，电阻引脚自身无域归属）
    resistor_high = None
    for des, num, pname in pins:
        device = ir.pin_device(des)
        if not device.startswith("RC0603"):
            continue
        # 找电阻的另一引脚所在网络
        comp = ir.components[des]
        for other_num, other_name in comp.pins.items():
            if other_num == num:
                continue
            for pnet, plist in ir.nets.items():
                if any(d == des and n == other_num for d, n, _ in plist):
                    if pnet in power_nets and power_nets[pnet]["voltage"] >= 4.5:
                        resistor_high = (des, pnet)
    if not resistor_high:
        return None

    des_high, pnet_high = resistor_high
    low_str = ", ".join(f"{d}.{n}({p})" for d, n, p in low_pins)
    return Finding(
        rule_id="VD-001",
        severity="error",
        title=f"上拉电阻跨电压域：{net_name} 经 {des_high} 上拉到 {pnet_high}(5V)，但网络上存在3.3V域引脚",
        description=(
            f"网络 {net_name} 上连接着3.3V域引脚 {low_str}；"
            f"同网络经上拉电阻 {des_high} 的另一端接到 {pnet_high}（5V域）。"
            f"上拉到5V会使该网络电平达5V，超出3.3V器件IO上限（VCC+0.3V）。"
        ),
        components=[des_high] + [d for d, _, _ in low_pins],
        pins=[f"{d}.{n}" for d, n, _, _ in pin_domains],
        nets=[net_name, pnet_high],
        evidence=DEVICE_RULES.get(ir.pin_device(low_pins[0][0]), {}).get(
            "source", "器件数据手册 Absolute Maximum Ratings"
        ),
        suggestion=(
            f"将上拉电阻 {des_high} 改接 VCC_3V3（3.3V域）；"
            f"若必须开漏5V场景，改用电平转换或FT引脚。"
        ),
    )


def _check_output_to_input(ir, net_name, pins):
    """5V域器件输出/双向引脚 与 3.3V非FT输入引脚 直连同一网络。"""
    LOW = "VCC_3V3"
    HIGH = "USB_5V"

    # 找5V域器件的信号引脚（非电源）
    high_side = []
    low_side = []
    for des, num, pname in pins:
        dom = _resolve_pin_domain(ir, des, num)
        device = ir.pin_device(des)
        rule = DEVICE_RULES.get(device, {})
        # 只看信号引脚（不在pin_domains电源映射里的）
        if dom in (None,):
            # 器件供电域判断
            dev_dom = _device_supply_domain(device)
            if dev_dom == HIGH:
                high_side.append((des, num, pname, device))
            elif dev_dom == LOW:
                if not _is_ft_pin(ir, des, num):
                    low_side.append((des, num, pname, device))
    if high_side and low_side:
        h = high_side[0]
        l = low_side[0]
        return Finding(
            rule_id="VD-002",
            severity="error",
            title=f"5V信号直推3.3V非FT引脚：网络 {net_name}",
            description=(
                f"{h[3]}（5V供电）的 {h[0]}.{h[1]}({h[2]}) 输出5V电平信号，"
                f"与 {l[3]}（3.3V供电）的 {l[0]}.{l[1]}({l[2]}) 直连同一网络 {net_name}。"
                f"该接收引脚非5V容忍（非FT），5V输入超过其绝对最大额定值 VDD+0.3V。"
            ),
            components=[h[0], l[0]],
            pins=[f"{h[0]}.{h[1]}", f"{l[0]}.{l[1]}"],
            nets=[net_name],
            evidence=DEVICE_RULES.get(l[3], {}).get(
                "source", "接收器件数据手册 Absolute Maximum Ratings"
            ),
            suggestion=(
                f"方案①：改用 {l[3]} 的FT（5V容忍）引脚；"
                f"方案②：加电平转换（如BSS138 NMOS双向转换或TXS0108E）；"
                f"方案③：分压电阻（考虑信号速度）。"
            ),
        )
    return None
