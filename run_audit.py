#!/usr/bin/env python3
"""
DS-Sentinel 审查入口
====================
用法（两种模式）：

  # 模式1：一键闭环（直接连EDA工程，自动导出网表→审查→报告）
  python run_audit.py --project-id <工程UUID> [-o output_dir]

  # 模式2：快照模式（用已导出的网表文件）
  python run_audit.py <netlist.json> [-o output_dir]

输出：audit_report.json + audit_report.md
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from ds_sentinel.netlist import parse_jlceda_netlist
from ds_sentinel.checks.voltage_domain import check_voltage_domain
from ds_sentinel.checks.power_tree import check_power_tree
from ds_sentinel.checks.derating import check_derating
from ds_sentinel.report import build_report, to_markdown


def main():
    ap = argparse.ArgumentParser(description="DS-Sentinel 跨手册电气审查")
    ap.add_argument("netlist", nargs="?", help="网表文件路径（快照模式）")
    ap.add_argument("--project-id", help="嘉立创EDA工程UUID（一键闭环模式）")
    ap.add_argument("-o", "--output", default=".", help="输出目录")
    ap.add_argument("--project", default="", help="工程名（用于报告标注）")
    ap.add_argument("--save-netlist", help="一键模式时保存网表快照到此路径")
    args = ap.parse_args()

    # 一键闭环模式
    if args.project_id:
        from ds_sentinel.eda_export import export_netlist
        print(f"[1/2] 连接嘉立创EDA，导出工程 {args.project_id} 的网表 ...")
        result = export_netlist(args.project_id)
        json_text = result["text"]
        print(f"      网表导出成功（{len(json_text)} chars）")
        if args.save_netlist:
            os.makedirs(os.path.dirname(args.save_netlist) or ".", exist_ok=True)
            with open(args.save_netlist, "w", encoding="utf-8") as f:
                f.write(json_text)
            print(f"      快照已保存: {args.save_netlist}")
    elif args.netlist:
        with open(args.netlist, encoding="utf-8") as f:
            json_text = f.read()
    else:
        ap.error("需要提供 netlist 文件路径或 --project-id")

    print("[2/2] 运行审查引擎 ...")
    ir = parse_jlceda_netlist(json_text)
    if not ir.components:
        print("错误：网表缺少器件信息（components）。", file=sys.stderr)
        sys.exit(2)

    findings = check_voltage_domain(ir) + check_power_tree(ir) + check_derating(ir)

    project_label = args.project or (
        f"EDA工程 {args.project_id[:8]}" if args.project_id else os.path.basename(args.netlist or "")
    )

    report = build_report(findings, meta={
        "project": project_label,
        "netlist_file": args.netlist or f"eda://{args.project_id}",
        "checker_versions": {"voltage_domain": "0.1.0-rules", "power_tree": "0.1.0-rules", "derating": "0.1.0-rules"},
    })

    os.makedirs(args.output, exist_ok=True)
    json_path = os.path.join(args.output, "audit_report.json")
    md_path = os.path.join(args.output, "audit_report.md")

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(to_markdown(report))

    print(f"审查完成：{report['summary']['total_findings']} 个发现"
          f"（错误 {report['summary']['errors']}，警告 {report['summary']['warnings']}）")
    print(f"  JSON: {json_path}")
    print(f"  Markdown: {md_path}")

    # 退出码=错误数（供CI/闭环使用）
    sys.exit(report["summary"]["errors"])


if __name__ == "__main__":
    main()
