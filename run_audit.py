#!/usr/bin/env python3
"""
DS-Sentinel 审查入口
====================
用法：
  python run_audit.py <netlist.json> [-o output_dir]

输入：tests/case1/netlist.json（由EDA CLI导出的JLCEDA网表摘要）
输出：audit_report.json + audit_report.md
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from ds_sentinel.netlist import parse_jlceda_netlist
from ds_sentinel.checks.voltage_domain import check_voltage_domain
from ds_sentinel.report import build_report, to_markdown


def main():
    ap = argparse.ArgumentParser(description="DS-Sentinel 跨手册电气审查")
    ap.add_argument("netlist", help="网表文件路径（JSON）")
    ap.add_argument("-o", "--output", default=".", help="输出目录")
    ap.add_argument("--project", default="", help="工程名（用于报告标注）")
    args = ap.parse_args()

    with open(args.netlist, encoding="utf-8") as f:
        raw = json.load(f)

    # netlist.json 可能是摘要格式 {nets, empty} 或完整JLCEDA格式
    if "components" in raw:
        json_text = json.dumps(raw)
    else:
        json_text = json.dumps(raw)

    ir = parse_jlceda_netlist(json_text)
    if not ir.components:
        # 摘要格式没有器件信息 → 需要完整网表
        print("错误：网表缺少器件信息（components）。请用EDA CLI导出完整JLCEDA网表。", file=sys.stderr)
        sys.exit(2)

    findings = check_voltage_domain(ir)

    report = build_report(findings, meta={
        "project": args.project or os.path.basename(args.netlist),
        "netlist_file": args.netlist,
        "checker_versions": {"voltage_domain": "0.1.0-rules"},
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
