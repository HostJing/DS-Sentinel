"""
DS-Sentinel · 修复闭环（Fix Loop）
====================================
审查发现 → 自动生成修复动作 → 应用到构建记录 → 重新生成网表 → 重跑审查复验

修复动作类型：
- swap_device: 替换器件（位号 → 新器件/C编号），构建记录模式=改器件表
- rewire: 改接线（预留：网络重定义）
- manual_advice: 人工建议（不自动执行，写进修复方案）

设计原则：
- 修复动作由规则ID驱动（rule_id → fix strategy），每条建议都是"可执行"的
- 应用修复前保存原网表（可回滚）
- 修复后自动复验：重跑全部检查器，验证原发现消除且无新增
"""

import json
import os
import sys

import sys as _sys
import os as _os
_pkg_root = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), ".."))
if _pkg_root not in _sys.path:
    _sys.path.insert(0, _pkg_root)

from ds_sentinel.netlist import parse_jlceda_netlist
from ds_sentinel.checks.voltage_domain import check_voltage_domain
from ds_sentinel.checks.power_tree import check_power_tree
from ds_sentinel.checks.derating import check_derating
from ds_sentinel.report import build_report, to_markdown

# 替换器件库（经立创库核实真实C编号）
SWAP_LIBRARY = {
    # RD-001: 2N7002电流不足 → AO3400A（5.2A，同SOT-23封装）
    ("2N7002", "RD-001"): {"new_device": "AO3400A", "c": "C700953", "reason": "Id=5.2A >> 负载150mA，同封装SOT-23"},
    # RD-002: 钽电容6.3V降额不足 → TAJB系列10V
    ("TAJA476K006", "RD-002"): {"new_device": "TAJB476K010RNJ", "c": "C22036", "reason": "10V额定，4.2/10=42% ≤ 50%准则"},
    # RD-003: 0603功耗超限 → 1206（250mW）
    ("RC0603FR-076R8L", "RD-003"): {"new_device": "RC1206FR-076R8L", "c": "C163369", "reason": "1206封装250mW，153mW合规，阻值不变"},
    # PS-001: XC6206电流不足 → ME6211-3.3（450mA，同时升压到3.3V）
    # net_renames: 换3.3V LDO后，输出网络域联动改名（VCC_2V8 → VCC_3V3）
    ("XC6206P282MR", "PS-001"): {
        "new_device": "ME6211C33M5G-N", "c": "C82942",
        "reason": "500mA>>320mA，输出3.3V满足ESP推荐电压",
        "net_renames": {"VCC_2V8": "VCC_3V3"},
    },
    # RD-003通用：0603 1K → 1206 1K（预留）
    ("RC0603FR-071KL", "RD-003"): {"new_device": "RC1206FR-071KL", "c": "C163390", "reason": "1206封装250mW"},
}

# 加器件策略库（PS-002等"缺上拉/缺去耦"类）：规则ID -> 加器件定义
ADD_LIBRARY = {
    "PS-002": {
        "designator": "R100",
        "device": "RC0603FR-0710KL", "c": "C98220",
        "connect": [["1", "EN_WIFI"], ["2", "VCC_3V3"]],   # 10K上拉EN到3.3V
        "reason": "EN经10K上拉至VCC，上电使能状态确定（ESP-01S规格书要求）",
    },
}

# 网络改接策略库（VD-001等"接线错误"类）：(规则ID) -> 修复定义
# 含义：把指定网络上的指定器件引脚，改接到目标网络
REWIRE_LIBRARY = {
    # VD-001: 上拉电阻跨电压域——电阻电源侧引脚从USB_5V改接VCC_3V3
    "VD-001": {
        "type": "pullup_to_domain",
        "from_net": "USB_5V",
        "to_net": "VCC_3V3",
        "reason": "上拉电阻电源侧改接3.3V域，消除跨域",
    },
}


def plan_fixes(findings: list[dict], ir) -> list[dict]:
    """根据审查发现生成修复动作清单。优先swap_device，其次rewire，最后manual_advice。"""
    actions = []
    for f in findings:
        rid = f["rule_id"]
        # 尝试1：器件替换策略
        swapped = False
        for des in f.get("components", []):
            comp = ir.components.get(des)
            if not comp:
                continue
            key = (comp.device, rid)
            swap = SWAP_LIBRARY.get(key)
            if swap:
                action = {
                    "type": "swap_device",
                    "rule_id": rid,
                    "designator": des,
                    "old_device": comp.device,
                    "new_device": swap["new_device"],
                    "new_c": swap["c"],
                    "reason": swap["reason"],
                    "auto": True,
                }
                if "net_renames" in swap:
                    action["net_renames"] = swap["net_renames"]
                actions.append(action)
                swapped = True
                break  # 一个发现只需修复一个器件
        if swapped:
            continue
        # 尝试2：网络改接策略（VD-001等接线错误）
        rewire = REWIRE_LIBRARY.get(rid)
        if rewire:
            # 找到"上拉电阻的电源侧引脚"：涉及网络中，电阻器件的引脚，其所在另一网络是from_net
            rewire_targets = []
            for net_name in f.get("nets", []):
                if net_name == rewire["to_net"]:
                    continue
                for des, num, pname in ir.nets.get(net_name, []):
                    device = ir.pin_device(des)
                    if not device.startswith("RC0603"):
                        continue
                    # 该电阻的另一引脚接from_net → 此引脚就是要改接的
                    comp = ir.components[des]
                    for other_num in comp.pins:
                        if other_num == num:
                            continue
                        for pnet, plist in ir.nets.items():
                            if pnet == rewire["from_net"] and any(d == des and n == other_num for d, n, _ in plist):
                                # 修正：改接的是电源侧引脚other_num（从from_net挪到to_net），
                                # 不是信号侧引脚num
                                rewire_targets.append({
                                    "designator": des,
                                    "pin": other_num,
                                    "old_net": rewire["from_net"],
                                    "to_net": rewire["to_net"],
                                })
            if rewire_targets:
                actions.append({
                    "type": "rewire",
                    "rule_id": rid,
                    "strategy": rewire["type"],
                    "from_net": rewire["from_net"],
                    "to_net": rewire["to_net"],
                    "reason": rewire["reason"],
                    "targets": rewire_targets,
                    "auto": True,
                })
                continue
        # 尝试3：加器件策略（上拉/去耦缺失）
        add_spec = ADD_LIBRARY.get(rid)
        if add_spec:
            # 检查设计者位号是否已被占用
            if add_spec["designator"] not in ir.components:
                actions.append({
                    "type": "add_component",
                    "rule_id": rid,
                    "designator": add_spec["designator"],
                    "device": add_spec["device"],
                    "c": add_spec["c"],
                    "connect": add_spec["connect"],
                    "reason": add_spec["reason"],
                    "auto": True,
                })
                continue
        # 兜底：人工建议
        actions.append({
            "type": "manual_advice",
            "rule_id": rid,
            "title": f["title"],
            "advice": f["suggestion"],
            "auto": False,
        })
    return actions


def apply_swaps(build_module, actions: list[dict], netlist_path: str, case_name: str = None) -> dict:
    """
    应用swap_device修复：持久化到构建模块源码（器件表替换）→ 重新生成网表。
    关键设计：修复必须写回源文件，否则下次重新生成时修复会丢失。
    """
    import importlib
    import re as _re
    import re as _re2
    devs_key = None
    for k in ("_CASE3_DEVICES", "_CASE2_DEVICES", "_CASE1_DEVICES"):
        if hasattr(build_module, k):
            devs_key = k
            break
    if not devs_key:
        return {"applied": 0, "error": "构建模块无器件表"}
    devs = getattr(build_module, devs_key)
    applied = []
    # 找到构建模块源文件路径
    module_file = build_module.__file__
    with open(module_file, encoding="utf-8") as f:
        source = f.read()

    for a in actions:
        if a["type"] != "swap_device":
            continue
        des = a["designator"]
        if des not in devs:
            continue
        old_dev, cnum, pins = devs[des]
        # 源码级替换：器件表行中的旧器件名→新器件名（带C编号）
        pattern = '("' + des + '": \\(")' + _re.escape(old_dev) + '", "' + _re.escape(cnum) + '"'
        replacement = f'"{des}": ("{a["new_device"]}", "{a["new_c"]}"'
        new_source, n = _re.subn(pattern, replacement, source)
        if n == 0:
            continue
        source = new_source
        devs[des] = (a["new_device"], a["new_c"], pins)
        applied.append({"designator": des, "from": old_dev, "to": a["new_device"]})

    # ---- rewire类修复：源码级网络改接 ----
    rewired = []
    for a in actions:
        if a["type"] != "rewire":
            continue
        nets_key = None
        for k in ("_CASE3_NETS", "_CASE2_NETS", "_CASE1_NETS"):
            if hasattr(build_module, k):
                nets_key = k
                break
        if not nets_key:
            continue
        nets = getattr(build_module, nets_key)
        # 从旧网络列表移除目标引脚，加入新网络列表
        changed = False
        for t in a["targets"]:
            des, pin = t["designator"], t["pin"]
            old_net, new_net = t["old_net"], t["to_net"]
            if old_net in nets:
                before = len(nets[old_net])
                nets[old_net] = [(d, n) for d, n in nets[old_net] if not (d == des and n == pin)]
                if len(nets[old_net]) != before:
                    nets.setdefault(new_net, []).append((des, pin))
                    changed = True
                    rewired.append({"designator": des, "pin": pin, "old_net": old_net, "to_net": new_net})
        if changed:
            # 源码级持久化：改构建模块源文件里对应网络的列表行
            # 定位 _CASEX_NETS 段中 old_net 的行，替换其中的 (des, pin) 为移除后的形态，
            # 并把 (des, pin) 追加到 new_net 行
            for t in rewired:
                # 旧网络行：移除 ("des", "pin")
                src_pat = _re2.compile(
                    r'("' + _re2.escape(t["old_net"]) + r'": \[)([^\]]*)(\])'
                )
                m = src_pat.search(source)
                if m:
                    body = m.group(2)
                    # 删除元组 ("des", "pin")（容忍空格）
                    for pat in [f'("{t["designator"]}", "{t["pin"]}")',
                                f'("{t["designador"]}", "{t["pin"]}")' if False else f'("{t["designator"]}", "{t["pin"]}")']:
                        body = body.replace(pat, "")
                        body = body.replace(pat.replace('"', "'"), "")
                    # 清理可能产生的多余逗号（", ," 或尾部悬挂）
                    body = _re2.sub(r',\s*,', ',', body)
                    body = _re2.sub(r'\[\s*,', '[', body)
                    body = _re2.sub(r',\s*\]', ']', body)
                    source = source[:m.start()] + m.group(1) + body + m.group(3) + source[m.end():]
                # 新网络行：追加元组
                dst_pat = _re2.compile(
                    r'("' + _re2.escape(t["to_net"]) + r'": \[)([^\]]*)(\])'
                )
                m2 = dst_pat.search(source)
                if m2:
                    body = m2.group(2).rstrip()
                    if body and not body.endswith("["):
                        add = ", " + f'("{t["designator"]}", "{t["pin"]}")'
                    else:
                        add = f'("{t["designator"]}", "{t["pin"]}")'
                    # 去重保护：同元组已存在则不追加
                    tuple_txt = f'("{t["designator"]}", "{t["pin"]}")'
                    if tuple_txt not in body:
                        source = source[:m2.start()] + m2.group(1) + body + add + m2.group(3) + source[m2.end():]

    # ---- add_component类修复：源码级加器件+网络追加 ----
    added = []
    for a in actions:
        if a["type"] != "add_component":
            continue
        des = a["designator"]
        if des in devs:
            continue  # 位号占用，跳过
        # 获取网络表（与rewire段相同的解析逻辑）
        nets_key = None
        for k in ("_CASE3_NETS", "_CASE2_NETS", "_CASE1_NETS"):
            if hasattr(build_module, k):
                nets_key = k
                break
        if not nets_key:
            continue
        nets = getattr(build_module, nets_key)
        # 器件表源码追加：插到器件表最后一个条目之后（找器件表的C编号行作为锚）
        # 用已知最后一个器件的键定位（遍历devs的最后一个键）
        last_des = list(devs.keys())[-1]
        last_line_pat = _re2.compile(r'^(\s*"' + _re2.escape(last_des) + r'": \([^\n]*\),?)\s*$', _re2.M)
        lm = last_line_pat.search(source)
        if not lm:
            continue  # 定位失败跳过
        insert_line = f'    "{des}": ("{a["device"]}", "{a["c"]}", {{"1": "1", "2": "2"}}),'
        source = source[:lm.end()] + "\n" + insert_line + source[lm.end():]
        devs[des] = (a["device"], a["c"], {"1": "1", "2": "2"})
        # 网络表源码追加：每个connect网络追加 (des, pin)
        for pin, net_name in a["connect"]:
            if net_name not in nets:
                continue  # 网络不存在（如net_renames后旧名），跳过
            nets[net_name].append((des, pin))
            net_pat = _re2.compile(r'("' + _re2.escape(net_name) + r'": \[[^\]]*\])')
            mn = net_pat.search(source)
            if mn:
                body = mn.group(1)
                insert = body[:-1] + f', ("{des}", "{pin}")]' if body.endswith("]") else body
                source = source[:mn.start()] + insert + source[mn.end():]
        added.append({"designator": des, "device": a["device"], "connects": [f"{p}->{n}" for p, n in a["connect"]]})

    # ---- net_renames联动：LDO输出电压变化时，下游网络名与域归属联动 ----
    renames_done = []
    for a in actions:
        if a["type"] != "swap_device" or "net_renames" not in a:
            continue
        for old_nname, new_nname in a["net_renames"].items():
            nets_key2 = None
            for k in ("_CASE3_NETS", "_CASE2_NETS", "_CASE1_NETS"):
                if hasattr(build_module, k):
                    nets_key2 = k
                    break
            if not nets_key2:
                continue
            nets = getattr(build_module, nets_key2)
            if old_nname in nets:
                # 合并到新网络（目标已存在则并入引脚，否则直接改名）
                merged = nets.pop(old_nname)
                if new_nname in nets:
                    for pair in merged:
                        if pair not in nets[new_nname]:
                            nets[new_nname].append(pair)
                else:
                    nets[new_nname] = merged
                renames_done.append({"from": old_nname, "to": new_nname,
                                     "pins_moved": len(merged)})
                # 源码级持久化：旧网络行删除，新网络行并入
                import re as _re3
                # 取旧网络引脚列表文本
                old_pat = _re3.compile(r'"' + _re3.escape(old_nname) + r'": \[[^\]]*\][^\n]*')
                mo = old_pat.search(source)
                if mo:
                    inner = _re3.search(r'\[([^\]]*)\]', mo.group(0))
                    moved = inner.group(1).strip() if inner else ""
                    # 删除整行（含注释），保持后续行对齐
                    source = source[:mo.start()] + source[mo.end():].lstrip("\n") if source[mo.end():].startswith("\n") else source[:mo.start()] + source[mo.end():]
                    # 新网络行追加
                    new_pat = _re3.compile(r'("' + _re3.escape(new_nname) + r'": \[)([^\]]*)(\])')
                    mn = new_pat.search(source)
                    if mn and moved:
                        body = mn.group(2).rstrip()
                        moved_clean = moved.strip().rstrip(',')
                        add = (", " + moved_clean) if body and not body.endswith("[") else moved_clean
                        source = source[:mn.start()] + mn.group(1) + body + add + mn.group(3) + source[mn.end():]

    # 写回源文件
    with open(module_file, "w", encoding="utf-8") as f:
        f.write(source)
    # 重新加载模块（使新器件表生效）并重新生成网表
    importlib.reload(build_module)
    builder = getattr(build_module, "build_case3_netlist", None) or getattr(build_module, "build_case2_netlist", None) or getattr(build_module, "build_case1_netlist", None)
    text = builder()
    with open(netlist_path, "w", encoding="utf-8") as f:
        f.write(text)
    applied.extend(rewired)
    applied.extend(renames_done)
    applied.extend(added)
    return {"applied": applied, "count": len(applied)}


def reaudit(netlist_path: str, project_label: str, out_dir: str) -> dict:
    """复验：重新审查修复后的网表。"""
    with open(netlist_path, encoding="utf-8") as f:
        json_text = f.read()
    ir = parse_jlceda_netlist(json_text)
    findings = check_voltage_domain(ir) + check_power_tree(ir) + check_derating(ir)
    report = build_report(findings, meta={
        "project": project_label + "（修复后复验）",
        "netlist_file": netlist_path,
        "checker_versions": {"voltage_domain": "0.1.0", "power_tree": "0.1.0", "derating": "0.1.0"},
    })
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "audit_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    with open(os.path.join(out_dir, "audit_report.md"), "w", encoding="utf-8") as f:
        f.write(to_markdown(report))
    return report


def run_fix_loop(build_module_name: str, case_dir: str, project_label: str):
    """
    完整修复闭环：
    1. 读修复前网表 → 审查 → 发现
    2. 生成修复动作清单 → 应用到构建记录 → 重新生成网表
    3. 复验：重跑审查 → 对比修复前后
    """
    import importlib
    build_module = importlib.import_module(f"ds_sentinel.{build_module_name}")
    netlist_path = os.path.join(case_dir, "netlist_full.json")
    fixed_path = os.path.join(case_dir, "netlist_fixed.json")

    # Step1: 修复前审查
    with open(netlist_path, encoding="utf-8") as f:
        ir_before = parse_jlceda_netlist(f.read())
    findings_before = check_voltage_domain(ir_before) + check_power_tree(ir_before) + check_derating(ir_before)
    before_ids = {(f.rule_id, tuple(f.components)) for f in findings_before}

    # Step2: 修复动作
    actions = plan_fixes([f.__dict__ if hasattr(f, '__dict__') else f for f in findings_before], ir_before)
    result = apply_swaps(build_module, actions, fixed_path, args.case if False else None)

    # Step3: 复验（对fixed网表）
    report_after = reaudit(fixed_path, project_label, case_dir)
    after_ids = {(f["rule_id"], tuple(f["components"])) for f in report_after["findings"]}

    resolved = before_ids - after_ids
    new_issues = after_ids - before_ids

    return {
        "before": {"total": len(findings_before), "ids": [list(x) for x in before_ids]},
        "actions": actions,
        "applied": result.get("applied", []),
        "after": {"total": report_after["summary"]["total_findings"]},
        "resolved": [list(x) for x in resolved],
        "new_issues": [list(x) for x in new_issues],
        "verdict": "PASS" if not new_issues and report_after["summary"]["errors"] == 0 else "REVIEW",
    }


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="DS-Sentinel 修复闭环")
    ap.add_argument("--case", required=True, choices=["case1", "case2", "case3"])
    ap.add_argument("--dir", default=None, help="案例目录（默认tests/<case>）")
    ap.add_argument("--label", default="", help="工程标签")
    args = ap.parse_args()
    case_dir = args.dir or f"tests/{args.case}"
    result = run_fix_loop(f"{args.case}_build", case_dir, args.label or args.case)
    print(json.dumps(result, ensure_ascii=False, indent=1))
