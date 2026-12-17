"""
DS-Sentinel 审查报告生成器
==========================
输出：JSON（机器可读，供写回闭环消费）+ Markdown（人可读）
"""

import json
from datetime import datetime, timezone, timedelta

from .checks.voltage_domain import Finding


def build_report(findings: list[Finding], meta: dict) -> dict:
    return {
        "report_id": f"DSSENT-{datetime.now(timezone(timedelta(hours=8))).strftime('%Y%m%d-%H%M%S')}",
        "generated_at": datetime.now(timezone(timedelta(hours=8))).isoformat(),
        "project": meta.get("project", ""),
        "netlist_file": meta.get("netlist_file", ""),
        "checker_versions": meta.get("checker_versions", {}),
        "summary": {
            "total_findings": len(findings),
            "errors": sum(1 for f in findings if f.severity == "error"),
            "warnings": sum(1 for f in findings if f.severity == "warning"),
        },
        "findings": [
            {
                "rule_id": f.rule_id,
                "severity": f.severity,
                "title": f.title,
                "description": f.description,
                "components": f.components,
                "pins": f.pins,
                "nets": f.nets,
                "evidence": f.evidence,
                "suggestion": f.suggestion,
            }
            for f in findings
        ],
    }


def to_markdown(report: dict) -> str:
    lines = []
    lines.append(f"# DS-Sentinel 审查报告 {report['report_id']}")
    lines.append("")
    lines.append(f"- 生成时间：{report['generated_at']}")
    lines.append(f"- 目标工程：{report['project']}")
    lines.append(
        f"- 结论：**{report['summary']['total_findings']} 个发现**"
        f"（错误 {report['summary']['errors']} / 警告 {report['summary']['warnings']}）"
    )
    lines.append("")
    for i, f in enumerate(report["findings"], 1):
        sev = "🔴 错误" if f["severity"] == "error" else "🟡 警告"
        lines.append(f"## {i}. {sev} [{f['rule_id']}] {f['title']}")
        lines.append("")
        lines.append(f"**描述**：{f['description']}")
        lines.append("")
        lines.append(f"**涉事器件**：{', '.join(f['components'])}")
        lines.append(f"**涉事引脚**：{', '.join(f['pins'])}")
        lines.append(f"**涉事网络**：{', '.join(f['nets'])}")
        lines.append("")
        lines.append(f"**手册依据**：{f['evidence']}")
        lines.append("")
        lines.append(f"**修复建议**：{f['suggestion']}")
        lines.append("")
    return "\n".join(lines)
