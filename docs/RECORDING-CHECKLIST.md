# 录制前提交清单（CHECKLIST）

> 用途：录制演示视频前后的核验清单。每项打勾后才进入下一步。
> 生成时间：2026-12-18（基于当日仓库状态 7d8a1f3）

## 一、录制前环境检查（一次性）

- [ ] **终端配置**：字号≥18pt、深色背景、宽度≥120列、行数缓冲≥500行
- [ ] **OBS/录屏工具**：分辨率1920×1080、帧率30fps、音频测试通过
- [ ] **嘉立创EDA客户端已登录**（case1工程要打开展示）
- [ ] **关闭通知**：微信/QQ/邮件弹窗全关（录制中断最常见原因）
- [ ] **代理确认**：git/网络正常（如需在视频里展示push操作）

## 二、素材就绪度（已验证 ✅）

- [x] case1 修复前快照 `tests/case1/netlist_before_fix.json`（审查=3发现）
- [x] case2 修复前快照 `tests/case2/netlist_before_fix.json`（审查=3发现）
- [x] case3 修复前快照 `tests/case3/netlist_before_fix.json`（审查=4发现）
- [x] 三案例闭环报告 `tests/caseN/fix_loop_report.md`
- [x] LLM对照实验报告 `docs/model-validation/extract_report_20261217.md`（DeepSeek）+ `extract_report_glm_20261217.md`（GLM）
- [x] 视频脚本 `docs/VIDEO-SCRIPT.md`（五段分镜+逐字旁白）

## 三、录制命令速查（按脚本顺序，复制粘贴用）

> **⚠️ 已彩排修正**：case1/case2 的 netlist_full.json 当前是**修复后**状态（闭环演示跑过），
> 审查会出"0发现"。录制"审查出3发现"的画面**必须用 before 快照**：

```bash
cd D:/workbuddy_SPACE/2026-12-17-11-57-27/DS-Sentinel

# ── 第二段：案例1 ──
# 构建过程展示（生成的是修复后网表，仅演示构建能力）：
python -m src.ds_sentinel.case1_build tests/case1/netlist_full.json
# 审查"3发现"画面【用before快照】：
python run_audit.py tests/case1/netlist_before_fix.json --project "case1-跨压直连" -o tests/case1/before_replay/

# ── 第三段：案例2 ──
# 审查"3发现"画面【用before快照】：
python run_audit.py tests/case2/netlist_before_fix.json --project "case2-电源树时序" -o tests/case2/before_replay/

# ── 第四段：修复闭环（顺序不可逆！）──
python run_audit.py tests/case3/netlist_before_fix.json --project "case3-修复前" -o tests/case3/before_replay/
python -m src.ds_sentinel.fix_loop --case case3 --label "case3-器件降额"
python run_audit.py tests/case3/netlist_fixed.json --project "case3-修复后" -o tests/case3/after_replay/

# ── 第五段：LLM对照 ──
python -m src.ds_sentinel.llm_extract --provider workbuddy
# 或展示已有报告: docs/model-validation/extract_report_20261217.md

# ── 结尾：全量回归（展示全部干净）──
for c in 1 2 3; do python run_audit.py tests/case$c/netlist_full.json --project "case$c" -o tests/case$c/; done
```

**⚠️ 顺序红线**：`fix_loop` 会把修复写进 `caseN_build.py` 源码（case1/2/3同理）。跑过之后该案例就回不到"修复前"状态——只能靠 before 快照补录。所以每个案例的"发现画面"都要用 before 快照录，fix_loop 实况只在 case3 段完整展示一次。

## 四、录完后检查

- [ ] 时长≤5分钟（脚本设计4:50）
- [ ] 画面里所有终端输出可读（放大抽查1-2帧）
- [ ] 旁白与画面同步（重点：第四段 PASS 出现时停顿2-3秒）
- [ ] 片头片尾字幕含 `#嘉立创EDA AI生态热身赛`
- [ ] 文件名带话题：`DS-Sentinel-演示视频-#嘉立创EDA AI生态热身赛.mp4`
- [ ] 上传平台（B站/视频号）简介同样带话题
- [ ] 视频链接回填到赛事提交表单

## 五、配套提交物状态（非视频类）

| 提交项 | 状态 | 备注 |
|--------|------|------|
| GitHub公开仓库 | ✅ | github.com/HostJing/DS-Sentinel，17+ commits连续记录 |
| ≥3个可运行测试案例 | ✅ | case1/2/3，每个带预埋清单+复现命令+before快照 |
| 中文README | ✅ | 含功能表（全部✅）+ 多模型表（2家完成） |
| 目标验收表 | ✅ | docs/ACCEPTANCE.md，1.4为🟨（EDA画布写回待接入） |
| 多厂商模型实测 | 🟨 | DeepSeek✅ + GLM✅，Qwen框架就绪待key（可选加分） |
| 演示视频 | ⬜ | 本清单的目的 |
| README/视频话题标签 | ✅/⬜ | README已带；视频录制时加 |

## 六、录制当天的三个"千万不要"

1. **千万不要先跑fix_loop再录修复前画面** —— 顺序不可逆（见上方红线）
2. **千万不要在录制中现场改代码** —— 所有命令已彩排，照抄即可
3. **千万不要忘了结尾的仓库地址定格** —— 评审要靠它找到仓库
