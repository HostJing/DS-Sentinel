"""
DS-Sentinel · LLM 手册参数抽取对照实验
==========================================
目的（对应赛事加分项：多厂商模型实测）：
  验证"LLM读数据手册抽取审查参数"与"人工规则库"的一致性。
  一致 → 规则库可信；不一致 → 审查发现规则库盲区或LLM幻觉，两者都有价值。

实验设计：
- 输入：器件名 + 数据手册关键页文本（或器件关键参数描述）
- 输出：结构化参数JSON（按审查引擎所需schema）
- 对照：与 src/ds_sentinel/rules.py 等规则库中的参数逐项比对
- 判定：参数值一致=PASS；不一致=标记差异原因（手册版本/单位/理解偏差）

覆盖器件（case1/2/3用到的全部关键器件）：
  STM32F103C8T6 / AT24C02M5 / CH340N / ESP-01S / XC6206 / ME6211 /
  AMS1117 / 2N7002 / AO3400A / W25Q128 / 钽电容 / 0603电阻

运行方式：
  python llm_extract.py --provider glm --key YOUR_KEY
  python llm_extract.py --provider deepseek --key YOUR_KEY
  python llm_extract.py --dry-run   # 只展示prompt不调用API
"""

import json
import os
import sys

# ============ 抽取Schema（审查引擎实际需要的参数） ============

EXTRACT_SCHEMA = {
    "MCU类": ["supply_voltage_min_V", "supply_voltage_max_V", "five_v_tolerant_pins_list", "io_abs_max_rule"],
    "LDO类": ["output_voltage_V", "iout_max_mA", "dropout_V", "input_voltage_min_V"],
    "MOS类": ["id_max_A_at_25C", "vds_max_V", "rds_on_ohm"],
    "EEPROM/Flash": ["supply_voltage_min_V", "supply_voltage_max_V", "interface"],
    "USB器件": ["supply_voltage_min_V", "supply_voltage_max_V", "txd_level_at_5V"],
    "射频模块": ["supply_voltage_nominal_V", "supply_voltage_min_V", "supply_voltage_max_V", "peak_current_tx_mA", "en_pin_requirement"],
    "钽电容": ["rated_voltage_V", "capacitance_uF", "derating_guideline"],
}

# 人工规则库基准（来自 rules.py / power_tree.py / derating.py——审查实际使用的值）
GROUND_TRUTH = {
    "STM32F103C8T6": {
        "type": "MCU类",
        "expected": {"supply_voltage_min_V": 2.0, "supply_voltage_max_V": 3.6, "io_abs_max_rule": "VDD+0.3V（非FT脚）；FT脚5V容忍"},
        "rule_source": "rules.py DEVICE_RULES / ST DS5319 Rev17",
    },
    "AT24C02M5/TR": {
        "type": "EEPROM/Flash",
        "expected": {"supply_voltage_min_V": 1.8, "supply_voltage_max_V": 5.5, "interface": "I2C"},
        "rule_source": "rules.py / AT24C02 Datasheet",
    },
    "CH340N": {
        "type": "USB器件",
        "expected": {"supply_voltage_min_V": 4.5, "supply_voltage_max_V": 5.5, "txd_level_at_5V": "5V CMOS"},
        "rule_source": "rules.py / 沁恒CH340N Datasheet",
    },
    "ESP-01S": {
        "type": "射频模块",
        "expected": {"supply_voltage_nominal_V": 3.3, "supply_voltage_min_V": 2.7, "supply_voltage_max_V": 3.6, "peak_current_tx_mA": 320, "en_pin_requirement": "需外部上拉至VCC"},
        "rule_source": "power_tree.py OPERATING_VOLTAGE / LOAD_CURRENT_SPECS",
    },
    "XC6206P282MR": {
        "type": "LDO类",
        "expected": {"output_voltage_V": 2.8, "iout_max_mA": 250, "dropout_V": 0.16, "input_voltage_min_V": 2.5},
        "rule_source": "power_tree.py REGULATOR_SPECS / Torex XC6206 Datasheet",
    },
    "ME6211C33M5G-N": {
        "type": "LDO类",
        "expected": {"output_voltage_V": 3.3, "iout_max_mA": 500, "input_voltage_min_V": 1.7},
        "rule_source": "power_tree.py REGULATOR_SPECS / 微盟 ME6211 Datasheet",
    },
    "AMS1117-3.3": {
        "type": "LDO类",
        "expected": {"output_voltage_V": 3.3, "iout_max_mA": 1000, "dropout_V": 1.1, "input_voltage_min_V": 4.75},
        "rule_source": "power_tree.py REGULATOR_SPECS / AMS1117 Datasheet",
    },
    "2N7002": {
        "type": "MOS类",
        "expected": {"id_max_A_at_25C": 0.115, "vds_max_V": 60, "rds_on_ohm": 7.5},
        "rule_source": "derating.py MOS_SPECS / Vishay 2N7002 Datasheet",
    },
    "AO3400A": {
        "type": "MOS类",
        "expected": {"id_max_A_at_25C": 5.2, "vds_max_V": 30, "rds_on_ohm": 0.027},
        "rule_source": "derating.py MOS_SPECS / A&O AO3400A Datasheet",
    },
    "W25Q128JVSIQ": {
        "type": "EEPROM/Flash",
        "expected": {"supply_voltage_min_V": 2.7, "supply_voltage_max_V": 3.6, "interface": "SPI"},
        "rule_source": "power_tree.py / Winbond W25Q128JV Datasheet",
    },
    "TAJA476K006(钽电容)": {
        "type": "钽电容",
        "expected": {"rated_voltage_V": 6.3, "capacitance_uF": 47, "derating_guideline": "工作电压≤额定50%"},
        "rule_source": "derating.py CAP_SPECS/CAP_DERATING / KEMET TAJ系列",
    },
}


def build_prompt(device_name: str, dtype: str, datasheet_snippet: str = "") -> str:
    fields = ", ".join(EXTRACT_SCHEMA.get(dtype, []))
    return f"""你是硬件工程师。请从下面的数据手册信息中抽取"{device_name}"（{dtype}）的以下参数，只输出JSON，不要解释：

需要的字段：{fields}

数据手册信息：
{datasheet_snippet or f"请基于你对{device_name}这一常见器件的知识回答。若某字段不确定，填null。"}

输出格式（严格JSON）：
{{"device": "{device_name}", "field1": value1, ...}}"""


def compare_with_groundtruth(device_name: str, llm_result: dict) -> dict:
    """LLM抽取结果 vs 人工规则库逐字段比对。"""
    gt = GROUND_TRUTH.get(device_name)
    if not gt:
        return {"error": "no ground truth"}
    expected = gt["expected"]
    diffs, matches = [], []
    for k, v_expected in expected.items():
        v_llm = llm_result.get(k)
        if v_llm is None:
            diffs.append({"field": k, "expected": v_expected, "llm": None, "note": "LLM未提供"})
            continue
        # 数值容差比对
        if isinstance(v_expected, (int, float)) and isinstance(v_llm, (int, float)):
            if abs(float(v_llm) - float(v_expected)) <= max(0.05 * abs(float(v_expected)), 0.01):
                matches.append(k)
            else:
                diffs.append({"field": k, "expected": v_expected, "llm": v_llm, "note": "数值不一致"})
        else:
            # 文本包含式比对
            e, l = str(v_expected).lower(), str(v_llm).lower()
            if e in l or l in e or (k == "five_v_tolerant_pins_list" and "PA8" in str(v_llm)):
                matches.append(k)
            else:
                diffs.append({"field": k, "expected": v_expected, "llm": v_llm, "note": "描述不一致"})
    return {
        "device": device_name,
        "match_count": len(matches),
        "diff_count": len(diffs),
        "diffs": diffs,
        "verdict": "PASS" if not diffs else ("DIVERGENT" if len(diffs) > len(matches) else "PARTIAL"),
    }


# ============ Provider适配层 ============

def call_llm(provider: str, key: str, prompt: str) -> str:
    """调用LLM API（OpenAI兼容接口）。GLM/DeepSeek/Qwen均兼容。"""
    import urllib.request

    endpoints = {
        "glm": "https://open.bigmodel.cn/api/paas/v4/chat/completions",
        "deepseek": "https://api.deepseek.com/chat/completions",
        "qwen": "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
    }
    models = {
        "glm": "glm-5.3-flash",     # 智谱2026-12在售（glm-4-flash已下线）
        "deepseek": "deepseek-chat",
        "qwen": "qwen-plus",        # DashScope兼容模式（实测qwen-turbo对新账号限流，qwen-plus可用）
    }
    if provider == "workbuddy":
        return call_workbuddy_llm(prompt)
    if provider not in endpoints:
        raise ValueError(f"未知provider: {provider}（支持: workbuddy/glm/deepseek/qwen）")

    payload = {
        "model": models[provider],
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1,
    }
    if provider == "glm":
        payload["thinking"] = {"type": "disabled"}   # 关闭思考链，加速结构化抽取
    body = json.dumps(payload).encode()

    # 国内API直连（open.bigmodel.cn无需代理），429时指数退避重试
    import time as _time
    req = urllib.request.Request(endpoints[provider], data=body, headers={
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    })
    for attempt in range(4):
        try:
            resp = urllib.request.urlopen(req, timeout=180)
            data = json.loads(resp.read())
            return data["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 3:
                wait = 5 * (2 ** attempt)
                _time.sleep(wait)
                # urllib的Request对象复用可能有问题，重建
                req = urllib.request.Request(endpoints[provider], data=body, headers={
                    "Authorization": f"Bearer {key}",
                    "Content-Type": "application/json",
                })
                continue
            raise


def call_workbuddy_llm(prompt: str, model: str = "deepseek-v4-flash") -> str:
    """调用WorkBuddy云服务LLM——经node桥接（SDK流式聚合，匿名模式免key）。"""
    import subprocess
    bridge = os.path.join(os.path.dirname(__file__), "..", "..", "tools", "llm_bridge", "bridge.js")
    bridge = os.path.abspath(bridge)
    payload = json.dumps({"prompt": prompt, "model": model})
    result = subprocess.run(
        ["node", bridge],
        input=payload, capture_output=True, text=True, timeout=180, encoding="utf-8",
    )
    out = result.stdout.strip()
    if not out:
        raise RuntimeError(f"bridge无输出: {result.stderr[:300]}")
    data = json.loads(out)
    if "error" in data:
        raise RuntimeError(f"bridge错误: {data['error']}")
    return data["content"]


def main():
    import argparse
    ap = argparse.ArgumentParser(description="LLM手册参数抽取对照实验")
    ap.add_argument("--provider", default="glm", choices=["workbuddy", "glm", "deepseek", "qwen"])
    ap.add_argument("--key", default=os.environ.get("LLM_API_KEY", ""))
    ap.add_argument("--dry-run", action="store_true", help="只展示prompt不调用")
    ap.add_argument("--out", default="docs/model-validation")
    args = ap.parse_args()

    results = []
    for device_name, gt in GROUND_TRUTH.items():
        prompt = build_prompt(device_name, gt["type"])
        if args.dry_run:
            print(f"=== {device_name} ===")
            print(prompt[:300] + "...")
            results.append({"device": device_name, "status": "dry-run"})
            continue
        raw = call_llm(args.provider, args.key, prompt)
        # 解析LLM返回的JSON（容错：剥```json包裹/剥前置说明文字）
        text = raw.strip()
        if text.startswith("```"):
            text = text.split("```")[1].lstrip("json").strip()
        try:
            llm_result = json.loads(text)
        except json.JSONDecodeError:
            # 兜底：找第一个{到最后一个}的内容（qwen-turbo偶发带前后缀说明）
            start, end = text.find("{"), text.rfind("}")
            if start < 0 or end <= start:
                raise
            llm_result = json.loads(text[start:end+1])
        cmp = compare_with_groundtruth(device_name, llm_result)
        cmp["llm_raw"] = llm_result
        results.append(cmp)

    os.makedirs(args.out, exist_ok=True)
    out_file = os.path.join(args.out, f"extract_{args.provider}_{__import__('time').strftime('%Y%m%d')}.json")
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump({"provider": args.provider, "results": results}, f, ensure_ascii=False, indent=1)
    print(f"实验完成: {out_file}")
    for r in results:
        if "verdict" in r:
            print(f"  {r['device']}: {r['verdict']} (匹配{r['match_count']}, 差异{r['diff_count']})")


if __name__ == "__main__":
    main()
