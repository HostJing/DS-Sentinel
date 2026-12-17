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
    ("XC6206P282MR", "PS-001"): {"new_device": "ME6211C33M5G-N", "c": "C82942", "reason": "500mA>>320mA，输出3.3V满足ESP推荐电压"},
    # RD-003通用：0603 1K → 1206 1K（预留）
    ("RC0603FR-071KL", "RD-003"): {"new_device": "RC1206FR-071KL", "c": "C163390", "reason": "1206封装250mW"},
}


def plan_fixes(findings: list[dict], ir) -> list[dict]:
    """根据审查发现生成修复动作清单。"""
    actions = []
    for f in findings:
        rid = f["rule_id"]
        for des in f.get("components", []):
            comp = ir.components.get(des)
            if not comp:
                continue
            key = (comp.device, rid)
            swap = SWAP_LIBRARY.get(key)
            if swap:
                actions.append({
                    "type": "swap_device",
                    "rule_id": rid,
                    "designator": des,
                    "old_device": comp.device,
                    "new_device": swap["new_device"],
                    "new_c": swap["c"],
                    "reason": swap["reason"],
                    "auto": True,
                })
                break  # 一个发现只需修复一个器件
        else:
            # 无自动修复策略 → 人工建议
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

    # 写回源文件
    with open(module_file, "w", encoding="utf-8") as f:
        f.write(source)
    # 重新加载模块（使新器件表生效）并重新生成网表
    importlib.reload(build_module)
    builder = getattr(build_module, "build_case3_netlist", None) or getattr(build_module, "build_case2_netlist", None) or getattr(build_module, "build_case1_netlist", None)
    text = builder()
    with open(netlist_path, "w", encoding="utf-8") as f:
        f.write(text)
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
