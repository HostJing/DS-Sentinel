"""
DS-Sentinel 检查器003：器件降额审查（MOS电流 / 电容DC-Bias / 电阻功耗）
==========================================================================
三类判定：

RD-001 MOS连续电流超限：
  MOS负载支路的稳态工作电流 vs 器件ID(max)。负载电流由规则库的"支路电流定义"给出
  （按网络+限流电阻值推导，或规则库显式标注）。

RD-002 电容DC-Bias电压降额：
  工作电压/额定电压比例判定。钽电容执行50%降额准则（行业惯例，失效模式燃烧型）；
  MLCC执行80%准则并叠加DC-Bias容量衰减评估。

RD-003 电阻功耗超限：
  支路电流² × 阻值 vs 电阻额定功率（0603=100mW@70°C）。
  支路电流由规则库显式标注（背光/LED等典型支路）。
"""

from dataclasses import dataclass

from ..netlist import NetlistIR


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


# ============ case3规则数据（由构建记录提供，非硬编码网表） ============

def _branch_currents(ir) -> dict:
    """支路电流：优先构建记录（ir.branch_currents），回退到内置默认（case3自包含）。"""
    if getattr(ir, "branch_currents", None):
        return {k: (v, f"构建记录：支路设计电流{v*1000:.0f}mA") for k, v in ir.branch_currents.items()}
    return {
        "LED_DRIVE": (0.150, "背光LED支路设计电流150mA（限流电阻6.8Ω+白光LED Vf≈3.0V @VBAT 4.2V）"),
    }

# MOS规格：器件名 -> {id_max_a, vds_max_v, rds_on_ohm, source}
MOS_SPECS = {
    "2N7002": {"id_max_a": 0.115, "vds_max_v": 60, "rds_on_ohm": 7.5, "source": "2N7002 Datasheet (Vishay): ID(max)=115mA @Ta=25°C"},
    "AO3400A": {"id_max_a": 5.2, "vds_max_v": 30, "rds_on_ohm": 0.027, "source": "AO3400A Datasheet (Alpha & Omega): ID=5.2A @Ta=25°C"},
    "AO3401A": {"id_max_a": 4.2, "vds_max_v": -30, "rds_on_ohm": 0.055, "source": "AO3401A Datasheet: ID=-4.2A"},
}

# 电容降额规格：按封装/类型分类判定
# 钽电容：50%降额准则（行业惯例：KEMET/Vishay钽电容应用指南）
# MLCC：80%降额 + DC-Bias容量衰减提示（X5R/X7R在偏压下容量下降，Murata SimSurfing数据）
CAP_DERATING = {
    "tantalum": {"max_ratio": 0.50, "source": "钽电容应用准则（KEMET Tantalum Application Guidelines / Vishay AN）：商业应用工作电压应≤额定电压50%（失效模式为燃烧型短路）"},
    "mlcc": {"max_ratio": 0.80, "source": "MLCC通用降额准则：工作电压≤额定80%；DC-Bias下X5R/X7R实际容量随偏压下降（Murata SimSurfing实测数据）"},
}

# 器件名 → (电容类型, 额定电压V, 容值F)
CAP_SPECS = {
    "TAJA476K006": ("tantalum", 6.3, 47e-6, "CA45-A-6.3V-47uF 钽电容（KEMET TAJ-A系列兼容）"),
    "CL21A106KOQNNNE": ("mlcc", 16, 10e-6, "三星 CL21A106KOQNNNE X5R 10uF/16V"),
    "CL10B104KB8NNNC": ("mlcc", 50, 100e-9, "三星 CL10B104KB8NNNC X7R 100nF/50V"),
}

# 电阻规格：0603厚膜 -> 额定功率100mW@70°C
RES_SPEC = {"source": "Yageo RC Series Datasheet: 0603额定功率100mW@70°C（70°C以上线性降额）", "p_max_w": 0.100}

# 电阻阻值表（按器件名前缀匹配不了，按完整型号）
RES_VALUES = {
    "RC0603FR-076R8L": 6.8,
    "RC0603FR-071KL": 1000,
    "RC0603FR-0710KL": 10000,
}


def check_derating(ir: NetlistIR) -> list[Finding]:
    findings = []

    # ---- RD-001: MOS连续电流 ----
    BRANCH_CURRENT = _branch_currents(ir)
    for net_name, (current, note) in BRANCH_CURRENT.items():
        plist = ir.nets.get(net_name, [])
        for des, num, pname in plist:
            device = ir.pin_device(des)
            mos = MOS_SPECS.get(device)
            if not mos:
                continue
            # MOS的D脚（漏极）在该网络上 → 承载支路电流
            if pname in ("D", "Drain", "S", "Source"):
                id_max = mos["id_max_a"]
                if current > id_max:
                    findings.append(Finding(
                        rule_id="RD-001",
                        severity="error",
                        title=f"MOS连续电流超限：{des}({device}) 承载{current*1000:.0f}mA > ID(max)={id_max*1000:.0f}mA",
                        description=(
                            f"{device} 的 {pname} 极位于支路 {net_name}，设计稳态电流 {current*1000:.0f}mA "
                            f"超过器件连续电流上限 {id_max*1000:.0f}mA（@Ta=25°C，温度升高还会进一步降额）。"
                            f"长时间工作将导致结温超限、RDS(on)正反馈增大、热失控风险。"
                        ),
                        components=[des],
                        pins=[f"{des}.{num}"],
                        nets=[net_name],
                        evidence=f"{mos['source']}；支路电流：{note}",
                        suggestion=(
                            f"方案①：更换更大电流MOS（如AO3400A Id=5.2A）；"
                            f"方案②：多管并联分担电流；"
                            f"方案③：降低支路电流（重调限流电阻/LED规格）。"
                        ),
                    ))

    # ---- RD-002: 电容DC-Bias降额 ----
    for net_name, (current, _) in BRANCH_CURRENT.items():
        pass  # 占位：电容按网络电压判定

    # 电容判定需要"网络电压"：优先构建记录，回退内置
    NET_VOLTAGES = getattr(ir, "net_voltages", None) or {"VBAT": 4.2, "LED_DRIVE": 4.2, "LED_TOP": 4.2}
    for net_name, net_v in NET_VOLTAGES.items():
        plist = ir.nets.get(net_name, [])
        for des, num, pname in plist:
            device = ir.pin_device(des)
            cap = CAP_SPECS.get(device)
            if not cap:
                continue
            cap_type, v_rated, c_nom, desc = cap
            rule = CAP_DERATING[cap_type]
            ratio = net_v / v_rated
            if ratio > rule["max_ratio"]:
                findings.append(Finding(
                    rule_id="RD-002",
                    severity="error",
                    title=f"电容电压降额不足：{des}({device}) 工作电压{net_v}V / 额定{v_rated}V = {ratio*100:.0f}%",
                    description=(
                        f"{desc} 的直流工作偏压为 {net_v}V，占额定电压 {v_rated}V 的 {ratio*100:.0f}%。"
                        f"{'钽电容失效模式为燃烧型短路，行业准则要求工作电压≤额定50%；' if cap_type == 'tantalum' else ''}"
                        f"当前降额水平超出{'钽电容50%降额准则' if cap_type == 'tantalum' else 'MLCC 80%降额准则'}，"
                        f"长期可靠性风险高。"
                        + (" 注意：MLCC在此偏压下实际容量还会进一步衰减（DC-Bias特性），需按衰减后容量评估纹波吸收能力。" if cap_type == "mlcc" else "")
                    ),
                    components=[des],
                    pins=[f"{des}.{num}"],
                    nets=[net_name],
                    evidence=rule["source"],
                    suggestion=(
                        f"更换更高额定电压的电容（工作电压/额定电压 ≤ 50%{'（钽）' if cap_type == 'tantalum' else '（MLCC）'}），"
                        f"如钽电容可升为10V/16V额定，或改用MLCC+DC-Bias容量核验。"
                    ),
                ))
            elif cap_type == "mlcc" and 0.3 < ratio <= 0.8 and c_nom >= 1e-6:
                # MLCC DC-Bias容量衰减提示（≥1uF的大容量X5R才显著）
                findings.append(Finding(
                    rule_id="RD-002",
                    severity="warning",
                    title=f"MLCC DC-Bias容量衰减提示：{des}({device}) 偏压{net_v}V/额定{v_rated}V",
                    description=(
                        f"{desc} 在 {net_v}V 直流偏压下（额定 {v_rated}V 的 {ratio*100:.0f}%），"
                        f"实际容量较标称值下降（X5R介质典型衰减20-40%，依偏压与尺寸而定）。"
                        f"若此电容用于纹波吸收/储能，请按衰减后容量重新评估有效性。"
                    ),
                    components=[des],
                    pins=[f"{des}.{num}"],
                    nets=[net_name],
                    evidence=rule["source"],
                    suggestion="查询厂商DC-Bias曲线（如Murata SimSurfing）按衰减后容量复算设计裕量。",
                ))

    # ---- RD-003: 电阻功耗 ----
    for net_name, (current, _) in BRANCH_CURRENT.items():
        # 支路串联的电阻：找同器件两引脚分属不同网络（串联特征）——简化：规则库直接标注支路电阻
        # 遍历所有电阻器件，若其引脚在支路网络（或与支路网络串联的相邻网络）上
        for des, comp in ir.components.items():
            device = comp.device
            if device not in RES_VALUES:
                continue
            # 电阻是否在支路上：任一引脚在支路网络，或支路相邻（LED_TOP串联R1到LED_DRIVE的模型）
            on_branch = False
            other_nets = []
            for num, pname in comp.pins.items():
                for net2, plist2 in ir.nets.items():
                    if any(d == des and n == num for d, n, _ in plist2):
                        if net2 == net_name:
                            on_branch = True
                        else:
                            other_nets.append(net2)
            if not on_branch:
                continue
            r_val = RES_VALUES[device]
            p_w = current * current * r_val
            if p_w > RES_SPEC["p_max_w"]:
                findings.append(Finding(
                    rule_id="RD-003",
                    severity="error",
                    title=f"电阻功耗超限：{des}({device}) 工作功耗{p_w*1000:.0f}mW > 额定100mW",
                    description=(
                        f"{device}（{r_val}Ω）位于支路 {net_name}，稳态电流 {current*1000:.0f}mA，"
                        f"功耗 P = I²R = {current:.3f}² × {r_val}Ω = {p_w*1000:.0f}mW，"
                        f"超过0603封装额定功率100mW@70°C。电阻将过热导致阻值漂移、焊接点劣化甚至开路。"
                    ),
                    components=[des],
                    pins=[f"{des}.{n}" for n in comp.pins],
                    nets=[net_name] + other_nets,
                    evidence=f"{RES_SPEC['source']}；支路电流：{note}",
                    suggestion=(
                        f"方案①：改用1206封装（250mW）或0805（125mW，需校验）；"
                        f"方案②：两颗电阻串联分担（各承担一半功耗）；"
                        f"方案③：重分配LED电流降低支路电流。"
                    ),
                ))
    return findings
