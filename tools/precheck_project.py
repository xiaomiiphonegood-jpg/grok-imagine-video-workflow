#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
precheck_project.py — 剧本/分镜开拍前自动预检（依据 reusable-checklist.md v1.5）

用法：
  python3 tools/precheck_project.py --project-dir ./studio/projects/<slug> [--out <report.json>]

只读项目目录；若给 --out 则把 JSON 报告写到该路径（建议放在项目目录内或 tools/regression-out/ 下）。
退出码：PASS -> 0；FAIL -> 1；参数错误 -> 2
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime

REQUIRED = ["brief.md", "script.md", "shotlist.md", "prompt-lock.md", "ASSEMBLE", "开拍状态",
            "refs/", "fonts/"]
# 预检扫描的文本（不含 notes/review_log 等历史记录，避免把复盘引述误判为指令）
SCAN = ["brief.md", "script.md", "shotlist.md", "prompt-lock.md", "ASSEMBLE", "开拍状态",
        "coordination.md", "script-preprocess.md", "APPROVED"]
BANNED = ["window.seek", "index.html", "正要开口", "将开口", "封闭内廊"]
# 否定/否决语境：禁用词前若处于这些语境中，视为禁令或复盘引述，不算违规
NEG_RE = re.compile(r"(禁止|不得|严禁|禁用|不写|不要|勿|杜绝|不允许|不许|不可|避免|不接受|否决|未封|未|停止|禁区|禁项|禁：|do not|don't|no\s)", re.I)

DECL = {
    "熔断声明（2–3 次自检重试上限）": [r"2\s*[–\-—~至]\s*3\s*次[^。\n]{0,12}自检", r"自检[^。\n]{0,12}2\s*[–\-—~至]\s*3\s*次", r"熔断"],
    "守卫声明（额外/按需\u989d\u5ea6或\u989d\u5ea6上限）": [r"额外" + "\u989d\u5ea6", r"按需" + "\u989d\u5ea6", "\u989d\u5ea6" + r"用尽", "\u989d\u5ea6" + r"[^。\n]{0,6}上限"],
    "禁假修声明（唇带挤压/贴图/软混/微推镜）": [r"唇带", r"贴图", r"软混", r"假修", r"微推镜", r"微裁切"],
    "本地字体声明（Geist）": [r"Geist"],
    "无配乐声明": [r"配乐", r"无音乐", r"不加音乐"],
    "口型硬门声明（闭唇/静息唇缝）": [r"静息唇缝", r"双唇闭合", r"闭唇", r"闭合或"],
}
CLAUSE_SPLIT = re.compile(r"[。！？!?]")
SPEAKER_RE = re.compile(r"^\s*(?:\*\*)?([\u4e00-\u9fa5A-Za-z]{1,6})(?:\*\*)?\s*(?:（[^）]*）|\([^)]*\))?\s*(?:\*\*)?\s*[：:]\s*(.+)$")
NON_SPEAKER = {"时长", "制作", "场景", "时间", "依据", "来源", "版本", "画幅", "pipeline", "project", "status", "quota", "note", "备注"}


def read(p):
    try:
        with open(p, encoding="utf-8") as f:
            return f.read()
    except Exception:
        return ""


def dialogue_lines(script):
    """统计 script.md 对白段中的说话行（## 对白 … 至下一个 ##）。"""
    lines = script.splitlines()
    out = []
    in_sec = False
    for ln in lines:
        if ln.startswith("## "):
            in_sec = "对白" in ln
            continue
        if not in_sec:
            continue
        m = SPEAKER_RE.match(ln.replace("**", ""))
        if m and m.group(1) not in NON_SPEAKER and not ln.lstrip().startswith(("- ", "#", "|")):
            out.append(ln.strip())
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project-dir", required=True)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    pd = a.project_dir
    checks = []

    def rec(ok, name, detail, level_fail="FAIL"):
        checks.append({"check": name, "result": "PASS" if ok else level_fail, "detail": detail})

    if not os.path.isdir(pd):
        rec(False, "项目目录", "不存在：%s" % pd)
        return finish(pd, checks, a.out)

    # 1 必需文件
    for r in REQUIRED:
        p = os.path.join(pd, r)
        if r == "fonts/":
            ok = os.path.isdir(p) and any(fn.lower().endswith((".ttf", ".otf", ".ttc")) for fn in os.listdir(p))
            rec(ok, "必需项 " + r, "目录存在且含字体文件" if ok else "缺失或目录内无字体文件")
        elif r == "refs/":
            ok = os.path.isdir(p) and any(fn.lower().endswith((".png", ".jpg", ".jpeg", ".webp")) for fn in os.listdir(p))
            rec(ok, "必需项 " + r, "目录存在且含参考图" if ok else "缺失或目录内无参考图")
        else:
            ok = os.path.isfile(p) and os.path.getsize(p) > 0
            rec(ok, "必需项 " + r, "存在" if ok else "缺失或为空")

    texts = {f: read(os.path.join(pd, f)) for f in SCAN if os.path.isfile(os.path.join(pd, f))}
    allt = "\n".join(texts.values())

    # 2 禁用词
    for w in BANNED:
        bad, okctx = [], 0
        for f, t in texts.items():
            for i, ln in enumerate(t.splitlines(), 1):
                start = 0
                while True:
                    k = ln.find(w, start)
                    if k < 0:
                        break
                    before = ln[:k]
                    seg = CLAUSE_SPLIT.split(before)[-1]
                    if NEG_RE.search(before) or NEG_RE.search(seg):
                        okctx += 1
                    else:
                        bad.append("%s:%d …%s" % (f, i, ln[max(0, k - 16):k + len(w) + 6].strip()))
                    start = k + len(w)
        rec(not bad, "禁用词 " + w,
            ("未出现" if okctx == 0 else "出现 %d 处，均处于禁止/否定语境" % okctx) if not bad
            else "非否定语境出现 %d 处：%s" % (len(bad), " | ".join(bad[:5])))

    # 3 声明
    for name, pats in DECL.items():
        hit = [p for p in pats if re.search(p, allt)]
        lvl = "FAIL" if name.startswith(("熔断", "守卫")) else "WARN"
        rec(bool(hit), name, ("命中：" + ", ".join(hit)) if hit else "未找到声明", lvl)

    # 4 对白句数（15s 单元 ≤2 句；30s 叙事单元 ≤4 句）
    is_30s = bool(re.search(r"30\.000\s*秒|片长[：:]\s*30|30\s*秒三镜|target-duration\s+30", allt))
    max_dl = 4 if is_30s else 2
    dl = dialogue_lines(texts.get("script.md", ""))
    if dl:
        rec(len(dl) <= max_dl, "对白句数 ≤ %d（%s）" % (max_dl, "30s单元" if is_30s else "15s单元"),
            "script.md 对白段说话行 %d 条：%s" % (len(dl), " / ".join(x[:30] for x in dl)))
    else:
        rec(False, "对白句数 ≤ %d" % max_dl, "未能在 script.md 对白段识别说话行，需人工核对", "WARN")

    # 5 句内气口
    rec(bool(re.search(r"0\.4\s*秒|≤\s*0\.4|0\.4s", allt)), "句内气口 ≤0.4 秒约束", "文本含 0.4 秒气口约束" if re.search(r"0\.4\s*秒|≤\s*0\.4|0\.4s", allt) else "未见 0.4 秒气口约束", "WARN")

    # 6 场景锁（开敞回廊或显式锁定的新场景）
    scene_ok = ("开敞回廊" in allt) or bool(re.search(r"新场景|场景锁|场景参考", allt))
    rec(scene_ok, "场景锁定声明", "已写明场景锁定（开敞回廊或新场景）" if scene_ok else "未写明场景锁定", "WARN")

    # 7 CDN
    cdn = [f for f, t in texts.items() if re.search(r"fonts\.googleapis|cdn\.|https?://[^\s]*\.(?:ttf|woff)", t, re.I)]
    rec(not cdn, "字体不走 CDN", "未见 CDN 字体引用" if not cdn else "疑似 CDN 字体：" + ", ".join(cdn))

    # 8 v1.3 补充项（对旧项目为 WARN，不破坏 002/003 回归；新项目应全部 PASS）
    sl = texts.get("shotlist.md", "")
    fixed_cols = ["镜号", "景别", "动作", "对白"]
    col_ok = all(c in sl for c in fixed_cols) and ("镜头运动" in sl or "画面生成提示词" in sl)
    rec(col_ok, "v1.3 分镜固定列（清单 23）",
        "shotlist.md 含固定核心列" if col_ok else "shotlist.md 缺少部分 v1.3 固定列（镜号/景别/镜头运动/动作/对白/画面生成提示词）", "WARN")

    obj_ok = bool(re.search(r"单镜头不切景别|单一景别|直观客观", allt))
    rec(obj_ok, "v1.3 单镜头不切景别与直观客观描述（清单 20）",
        "已写明单镜头单一景别与直观客观要求" if obj_ok else "未显式写明单镜头不切景别/直观客观描述", "WARN")

    shot_role_ok = bool(re.search(r"中近景", allt) and re.search(r"近景", allt))
    rec(shot_role_ok, "v1.3 中近景/近景景别注明（清单 21）",
        "已显式注明中近景与近景分工" if shot_role_ok else "未同时显式注明中近景与近景", "WARN")

    q5_ok = bool(re.search(r"难度五问|前\s*3\s*秒", texts.get("script-preprocess.md", "") + "\n" + allt))
    rec(q5_ok, "v1.3 AI 难度五问自检（清单 24）",
        "已做 AI 难度五问自检" if q5_ok else "未见 AI 难度五问自检记录", "WARN")

    qa_gate_ok = "studio_qa.py" in allt
    rec(qa_gate_ok, "v1.3 交 READY 前 studio_qa.py 硬门（清单 25）",
        "已写明交 READY 前运行 studio_qa.py" if qa_gate_ok else "未写明交 READY 前运行 studio_qa.py", "WARN")

    tail_ok = bool(re.search(r"3\.5[–\-~至]5\.5|末段.{0,8}留白|收束留白", allt))
    rec(tail_ok, "v1.4 末段情绪收束留白控制（清单 26）",
        "已写明末段留白控制（3.5–5.5s）" if tail_ok else "未写明末段留白控制（3.5–5.5s）", "WARN")

    rev_ok = bool(re.search(r"反角度|反打背景|镜像.{0,6}光|背光.{0,6}曝光", allt))
    rec(rev_ok, "v1.5 正反打反角度背景与光向对应（清单 27）",
        "已写明反角度背景与光向/曝光对应" if rev_ok else "未显式写明正反打反角度背景与光向对应", "WARN")

    if "底噪" in allt or "环境音" in allt:
        dry_ok = bool(re.search(r"dry-audio|干轨", allt))
        rec(dry_ok, "v1.5 人声干轨 silencedetect 核验",
            "已写明混音前对人声干轨跑 silencedetect / --dry-audio" if dry_ok else "含环境底噪但未写明对人声干轨先跑 silencedetect", "WARN")

    return finish(pd, checks, a.out)


def finish(pd, checks, out):
    fails = [c for c in checks if c["result"] == "FAIL"]
    warns = [c for c in checks if c["result"] == "WARN"]
    verdict = "FAIL" if fails else "PASS"
    rep = {"tool": "precheck_project.py", "project_dir": os.path.abspath(pd),
           "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S Asia/Shanghai"),
           "verdict": verdict, "counts": {"FAIL": len(fails), "WARN": len(warns)}, "checks": checks}
    if out:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=2)
    print("%s  %s  (FAIL %d, WARN %d)" % (verdict, pd, len(fails), len(warns)))
    for c in checks:
        if c["result"] != "PASS":
            print("  [%s] %s：%s" % (c["result"], c["check"], c["detail"]))
    return 1 if verdict == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
