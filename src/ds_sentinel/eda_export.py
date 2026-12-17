"""
DS-Sentinel · EDA CLI 网表导出器
================================
通过嘉立创EDA CLI（lceda-pro / easyeda-pro）自动导出工程网表。

流程：
1. 打开无头会话
2. openProject 目标工程（按工程UUID或友好名模糊匹配）
3. 激活 Schematic1 的第一页（网表读取需要文档激活）
4. sch_Netlist.getNetlist('JLCEDA') 导出
5. 关闭会话

调用方式：
    from ds_sentinel.eda_export import export_netlist
    text = export_netlist("135936b5823741aea024a3221e99cf47")
"""

import json
import os
import shutil
import subprocess
import tempfile
import uuid as uuid_mod

# 检测CLI可执行文件
_CLI_CANDIDATES = ["lceda-pro", "easyeda-pro"]


def find_cli() -> str:
    """找到可用的EDA CLI可执行文件路径。"""
    for name in _CLI_CANDIDATES:
        path = shutil.which(name)
        if path:
            return path
    # Windows 常见安装目录兜底
    for pf in ("C:/Program Files", "D:/Program Files", "C:/Program Files (x86)"):
        for name in _CLI_CANDIDATES:
            candidate = f"{pf}/{name}/{name}.exe"
            if os.path.exists(candidate):
                return candidate
    raise RuntimeError(
        "未找到嘉立创EDA CLI（lceda-pro/easyeda-pro）。"
        "请安装桌面客户端 v4.1.70+，或将CLI目录加入PATH。"
    )


_EXPORT_JS = """
const projectId = __PROJECT_ID__;
// 新headless会话的云端上下文需要几秒预热，openProject过早会静默返回false
await new Promise(res => eda.sys_Timer.setTimeoutTimer('wwarmup', 5000, res));
// openProject带重试（实测首次调用可能静默false）
let schs = [];
for (let attempt = 0; attempt < 4; attempt++) {
  let opened = null;
  try { opened = await eda.dmt_Project.openProject(projectId); } catch (e) { opened = false; }
  await eda.dmt_Project.waitForReady(projectId, 30000);
  await new Promise(res => eda.sys_Timer.setTimeoutTimer('wopen' + attempt, 2000, res));
  schs = await eda.dmt_Schematic.getAllSchematicsInfo();
  if (schs && schs.length) break;
}
if (!schs || !schs.length) throw new Error('openProject多次尝试后仍无原理图（工程: ' + projectId.slice(0, 8) + '）');
// Source API成功调用有"唤醒"效果：实测能改善后续画布文档加载成功率
// （失败的Source调用无唤醒效果，因此轮询多个常见位号直到成功）
try {
  const wakeSch = schs.find(s => s.name === 'Schematic1') || schs[0];
  let woke = false;
  for (const des of ['U1', 'U2', 'U3', 'U4', 'U5', 'U6', 'R1', 'C1']) {
    try {
      const r = await eda.sch_SourcePrimitiveComponent.get({
        projectId, schematicName: wakeSch.name, pageName: wakeSch.page[0].name,
        designator: des
      });
      if (r && r.ok) { woke = true; break; }
    } catch (e) {}
  }
} catch (e) {}
// 优先 Schematic1（我们创建工程时的主原理图），否则取第一个
let sch = schs.find(s => s.name === 'Schematic1') || schs[0];
// 逐页尝试加载：页面加载受云端同步影响，需要"打开→等待→重试"多轮
let t1 = null, page = null, ready = false;
for (let round = 0; round < 3 && !ready; round++) {
  for (const p of sch.page) {
    let t = null;
    try { t = await eda.dmt_EditorControl.openDocument(p.uuid); } catch (e) { continue; }
    if (!t) continue;
    const r = await eda.dmt_EditorControl.waitForDocumentReady(t, 15000);
    if (r) { t1 = t; page = p; ready = true; break; }
    try { await eda.dmt_EditorControl.closeDocument(p.uuid); } catch (e) {}
  }
  if (!ready) await new Promise(res => eda.sys_Timer.setTimeoutTimer('wpage' + round, 5000, res));
}
if (!ready) throw new Error('Schematic1 所有页面都无法加载');
await eda.dmt_EditorControl.activateDocument(t1);
await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 60000 });
await new Promise(res => eda.sys_Timer.setTimeoutTimer('wexp', 1500, res));
// 网表可能异步延迟生成，重试读取
let nl = '';
for (let i = 0; i < 6; i++) {
  nl = await eda.sch_Netlist.getNetlist('JLCEDA');
  if (nl && nl.length) break;
  await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 60000 });
  await new Promise(res => eda.sys_Timer.setTimeoutTimer('wnl' + i, 2000, res));
}
if (!nl || !nl.length) throw new Error('网表为空');
return { text: nl, schName: sch.name, pageName: page.name };
"""


def _run_cli(args: list[str], timeout: int = 120) -> str:
    """运行CLI命令并返回stdout。"""
    cli = find_cli()
    # Git Bash环境下CLI可能需要代理无关的直接执行
    result = subprocess.run(
        [cli] + args,
        capture_output=True,
        text=True,
        timeout=timeout,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0 and not result.stdout.strip():
        raise RuntimeError(f"CLI执行失败: {result.stderr[:500]}")
    return result.stdout


def _invoke(session_id: str, js_code: str, timeout: int = 300) -> dict:
    """在会话中执行JS并返回解析后的value。"""
    code_file = os.path.join(tempfile.gettempdir(), f"ds_sentinel_{uuid_mod.uuid4().hex[:8]}.js")
    with open(code_file, "w", encoding="utf-8") as f:
        f.write(js_code)
    try:
        stdout = _run_cli(
            ["invoke", "--session", session_id, "--code-file", code_file, "--timeout", str(timeout * 1000)],
            timeout=timeout + 30,
        )
        # 提取JSON信封
        start = stdout.index("{")
        envelope = json.loads(stdout[start:])
        if not envelope.get("ok"):
            err = envelope.get("error", {})
            raise RuntimeError(f"invoke失败: {err.get('code')}: {str(err.get('message'))[:300]}")
        return envelope.get("value")
    finally:
        try:
            os.remove(code_file)
        except OSError:
            pass


def export_netlist(project_id: str, keep_session: bool = False) -> dict:
    """
    导出工程的JLCEDA网表。

    Args:
        project_id: 工程UUID
        keep_session: 调试时保持会话不关闭

    Returns:
        {"text": 网表JSON文本, "session_id": 会话ID}
    """
    # 1. 开无头会话
    stdout = _run_cli(["open", "--headless", "true"])
    start = stdout.index("{")
    open_result = json.loads(stdout[start:])
    if not open_result.get("ok"):
        raise RuntimeError(f"打开会话失败: {open_result.get('error')}")
    session_id = open_result["value"]["sessionId"]

    try:
        # 2. 导出网表（openProject在JS内完成）
        value = _invoke(session_id, _EXPORT_JS.replace("__PROJECT_ID__", json.dumps(project_id)))
        return {"text": value["text"], "session_id": session_id}
    finally:
        if not keep_session:
            try:
                _run_cli(["session", "close", "--session", session_id, "--destroy"], timeout=30)
            except Exception:
                pass  # 关闭失败不影响导出结果


if __name__ == "__main__":
    import sys

    pid = sys.argv[1] if len(sys.argv) > 1 else "135936b5823741aea024a3221e99cf47"
    result = export_netlist(pid)
    out = os.path.join(tempfile.gettempdir(), f"netlist_{pid[:8]}.json")
    with open(out, "w", encoding="utf-8") as f:
        f.write(result["text"])
    print(f"网表已导出: {out} ({len(result['text'])} chars)")
