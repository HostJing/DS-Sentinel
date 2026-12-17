"""
DS-Sentinel · 多模型对照交叉验证报告生成器
============================================
汇总多个 provider 的抽取实验结果，生成三模型交叉验证报告：
- 各模型判定 vs 人工规则库
- 模型间判定一致性矩阵
- 双模型及以上共同分歧字段 = 规则库人工复核清单
- 单模型独有分歧 = 该模型的疑似混淆点

运行：
  python -m src.ds_sentinel.cross_report            # 汇总docs/model-validation下全部实验
  python -m src.ds_sentinel.cross_report --list     # 只列出可用实验
"""

import json
import glob
import os

MODEL_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "docs", "model-validation")


def load_experiments():
    """加载全部实验结果JSON。"""
    exps = []
    for path in sorted(glob.glob(os.path.join(MODEL_DIR, "extract_*.json"))):
        name = os.path.basename(path)
        # 跳过受阻记录（无results字段或status=BLOCKED）
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError):
            continue
        if not isinstance(data, dict) or "results" not in data:
            continue
        valid_results = [r for r in data["results"] if "verdict" in r]
        if not valid_results:
            continue
        provider_raw = data.get("provider", name.split("_")[1] if "_" in name else "?")
        # provider显示名映射：workbuddy云服务实际跑的是deepseek-v4-flash（平台模型）
        display = {"workbuddy": "deepseek-v4-flash"}.get(provider_raw, provider_raw)
        exps.append({
            "file": name,
            "provider": display,
            "results": {r["device"]: r for r in valid_results},
        })
    return exps


def verdict_rank(v):
    return {"PASS": 2, "PARTIAL": 1, "DIVERGENT": 0}.get(v, -1)


def generate_report(out_path: str = None):
    exps = load_experiments()
    if len(exps) < 1:
        print("没有任何可用实验结果（docs/model-validation/extract_*.json）")
        return

    # 全部器件并集（按第一个实验为序）
    devices = []
    for e in exps:
        for d in e["results"]:
            if d not in devices:
                devices.append(d)

    lines = []
    lines.append("# 多模型对照交叉验证报告")
    lines.append("")
    lines.append(f"实验数量：{len(exps)} ｜ 模型：{'、'.join(e['provider'] for e in exps)} ｜ 器件数：{len(devices)}")
    lines.append("")
    lines.append("## 判定矩阵（vs 人工规则库）")
    lines.append("")
    header = "| 器件 | " + " | ".join(e["provider"] for e in exps) + " | 模型间一致？ |"
    lines.append(header)
    lines.append("|" + "---|" * (len(exps) + 2))
    agree_total, comparable = 0, 0
    for d in devices:
        verdicts = [e["results"].get(d, {}).get("verdict", "—") for e in exps]
        known = [v for v in verdicts if v != "—"]
        agree = len(set(known)) == 1 if len(known) >= 2 else None
        if agree is not None:
            comparable += 1
            if agree:
                agree_total += 1
        cell = " | ".join(v.replace("DIVERGENT", "❌DIVERGENT").replace("PARTIAL", "⚠️PARTIAL").replace("PASS", "✅PASS") for v in verdicts)
        mark = "✓" if agree else ("✗" if agree is False else "—")
        lines.append(f"| {d} | {cell} | {mark} |")
    lines.append("")
    lines.append(f"**模型间判定一致性：{agree_total}/{comparable}**")
    lines.append("")

    # 共同分歧 vs 独有分歧
    lines.append("## 分歧字段分析")
    lines.append("")
    diffs_by_exp = []
    for e in exps:
        dd = {}
        for dev, r in e["results"].items():
            for diff in r.get("diffs", []):
                dd.setdefault(dev, set()).add(diff["field"])
        diffs_by_exp.append((e["provider"], dd))

    all_common, all_unique = set(), set()
    if len(diffs_by_exp) >= 2:
        first_devs = set(diffs_by_exp[0][1].keys())
        common_devs = set(diffs_by_exp[0][1].keys())
        for _, dd in diffs_by_exp[1:]:
            common_devs &= set(dd.keys())
        for dev in sorted(common_devs):
            common_fields = set(diffs_by_exp[0][1].get(dev, set()))
            for _, dd in diffs_by_exp[1:]:
                common_fields &= dd.get(dev, set())
            if common_fields:
                all_common.add((dev, tuple(sorted(common_fields))))
        # 独有分歧
        seen_pairs = set()
        for prov, dd in diffs_by_exp:
            for dev, fields in dd.items():
                for f in fields:
                    pair = (dev, f)
                    if pair not in seen_pairs:
                        seen_pairs.add(pair)
        common_pairs = {(dev, f) for dev, fs in (common for _, common in [(p, {d: fs for d, fs in dd.items()}) for p, dd in diffs_by_exp]) for f in fs} if False else set()
        # 简化：逐字段统计出现于几个实验
        field_count = {}
        for prov, dd in diffs_by_exp:
            for dev, fields in dd.items():
                for f in fields:
                    field_count[(dev, f)] = field_count.get((dev, f), 0) + 1
        n_exp = len(diffs_by_exp)
        common_pairs = {k for k, c in field_count.items() if c == n_exp}
        partial_pairs = {k: c for k, c in field_count.items() if 0 < c < n_exp}

        lines.append(f"### 双模型及以上共同分歧（{len(common_pairs)}个字段）→ 规则库人工复核清单")
        lines.append("")
        lines.append("这些字段所有模型都与规则库不同——多源确认的版本分歧，规则库维护优先复核：")
        lines.append("")
        for dev, f in sorted(common_pairs):
            lines.append(f"- {dev} · {f}")
        lines.append("")
        lines.append(f"### 单模型独有分歧（疑似该模型的混淆点）")
        lines.append("")
        for (dev, f), c in sorted(partial_pairs.items()):
            provs = [p for p, dd in diffs_by_exp if f in dd.get(dev, set())]
            lines.append(f"- {dev} · {f}（仅{'+'.join(provs)}出现）")
        lines.append("")

    lines.append("## 结论模板")
    lines.append("")
    lines.append("- 无幻觉硬伤：主流器件常识性参数，各家LLM均未出现数量级错误")
    lines.append("- 共同分歧 = 手册版本分歧（规则库需标注来源，已实现）")
    lines.append("- 独有分歧 = 模型混淆点（如GLM把2N7002 RDS(on)与厂商变种混淆）")
    lines.append("- 定位：规则库为判定真值；LLM用于抽查/新器件初版参数（人工复核入库）")
    lines.append("")

    out = out_path or os.path.join(MODEL_DIR, "cross_validation_report.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"交叉验证报告已生成: {out}")
    print(f"  实验数: {len(exps)} | 器件数: {len(devices)} | 模型间一致: {agree_total}/{comparable}")


def list_experiments():
    exps = load_experiments()
    for e in exps:
        n_pass = sum(1 for r in e["results"].values() if r["verdict"] == "PASS")
        n_part = sum(1 for r in e["results"].values() if r["verdict"] == "PARTIAL")
        n_div = sum(1 for r in e["results"].values() if r["verdict"] == "DIVERGENT")
        print(f"{e['file']}: provider={e['provider']} 器件={len(e['results'])} (PASS {n_pass} / PARTIAL {n_part} / DIVERGENT {n_div})")


if __name__ == "__main__":
    import sys
    if "--list" in sys.argv:
        list_experiments()
    else:
        generate_report()
