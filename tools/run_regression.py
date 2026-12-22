#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
run_regression.py — 按回归清单，用已有成片回归验证 studio_qa.py 与 precheck_project.py。

用法：
  python3 tools/run_regression.py --manifest tools/regression-manifest.example.json \
      [--studio-root <工作室根目录>] [--out-dir <输出目录>]

工作室根目录：--studio-root > 环境变量 STUDIO_ROOT > 本脚本所在 tools/ 的上一级目录。
输出：<输出目录>/<sample>/ 与 SUMMARY.md；默认输出目录为 <工作室根目录>/tools/regression-out/。
只读清单中列出的项目与守卫文件；所有输出写入输出目录。
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime

TOOLS = os.path.dirname(os.path.abspath(__file__))
BT = chr(96)


def studio_root(cli_value):
    if cli_value:
        return os.path.abspath(cli_value)
    env = os.environ.get("STUDIO_ROOT")
    if env:
        return os.path.abspath(env)
    return os.path.dirname(TOOLS)


def q(s):
    return BT + str(s) + BT


def md5(p):
    h = hashlib.md5()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def resolve(root, p):
    return p if os.path.isabs(p) else os.path.join(root, p)


def guard_snapshot(guard_dirs, guard_files):
    snap = {}
    for d in guard_dirs:
        for root, _, files in os.walk(d):
            for fn in files:
                p = os.path.join(root, fn)
                snap[p] = md5(p)
    for p in guard_files:
        if os.path.isfile(p):
            snap[p] = md5(p)
    return snap


def ok_expected(expected, verdict):
    if expected == "PASS":
        return verdict in ("PASS", "PASS_WITH_WARN")
    return verdict == expected


def load_manifest(path):
    with open(path, encoding="utf-8") as f:
        m = json.load(f)
    if not isinstance(m, dict):
        raise ValueError("回归清单顶层必须是 JSON 对象")
    for key in ("samples", "prechecks", "guard_dirs", "guard_files"):
        m.setdefault(key, [])
    return m


def main():
    ap = argparse.ArgumentParser(description="按回归清单回归验证 studio_qa.py 与 precheck_project.py")
    ap.add_argument("--manifest", default="", help="回归清单 JSON 路径（格式见 tools/regression-manifest.example.json）")
    ap.add_argument("--studio-root", default="", help="工作室根目录；默认取环境变量 STUDIO_ROOT，再默认取仓库根目录")
    ap.add_argument("--out-dir", default="", help="输出目录；默认 <工作室根目录>/tools/regression-out")
    a = ap.parse_args()
    if not a.manifest:
        print("缺少 --manifest：请提供回归清单 JSON，例如 tools/regression-manifest.example.json", file=sys.stderr)
        return 2
    try:
        manifest = load_manifest(a.manifest)
    except Exception as e:
        print("无法读取回归清单 %s：%s" % (a.manifest, e), file=sys.stderr)
        return 2

    root = studio_root(a.studio_root)
    proj = os.path.join(root, "projects")
    out = os.path.abspath(a.out_dir) if a.out_dir else os.path.join(root, "tools", "regression-out")
    guard_dirs = [resolve(root, d) for d in manifest["guard_dirs"]]
    guard_files = [resolve(root, p) for p in manifest["guard_files"]]

    os.makedirs(out, exist_ok=True)
    before = guard_snapshot(guard_dirs, guard_files)
    rows = []
    for s in manifest["samples"]:
        name = s["name"]
        path = resolve(root, s["video"])
        cuts = str(s.get("planned_cuts", "") or "")
        exp = s["expected"]
        desc = s.get("description", "")
        od = os.path.join(out, name)
        os.makedirs(od, exist_ok=True)
        cmd = [sys.executable, os.path.join(TOOLS, "studio_qa.py"), "--video", path, "--out-dir", od]
        if cuts:
            cmd += ["--planned-cuts", cuts]
        if s.get("target_duration"):
            cmd += ["--target-duration", str(s["target_duration"])]
        if s.get("dry_audio"):
            cmd += ["--dry-audio", resolve(root, s["dry_audio"])]
        r = subprocess.run(cmd, capture_output=True, text=True)
        rj = os.path.join(od, "report.json")
        if os.path.isfile(rj):
            with open(rj, encoding="utf-8") as f:
                rep = json.load(f)
        else:
            rep = {"verdict": "ERROR", "findings": [{"level": "FAIL", "rule": "运行",
                   "msg": "未生成 report.json：" + (r.stderr or r.stdout).strip()[-300:]}]}
        rep.setdefault("findings", [])
        rows.append((name, path, cuts, exp, desc, rep, r.returncode))
    prows = []
    for p in manifest["prechecks"]:
        slug = p["project"]
        exp = p["expected"]
        oj = os.path.join(out, "precheck-%s.json" % slug)
        subprocess.run([sys.executable, os.path.join(TOOLS, "precheck_project.py"), "--project-dir",
                        os.path.join(proj, slug), "--out", oj], capture_output=True, text=True)
        if os.path.isfile(oj):
            with open(oj, encoding="utf-8") as f:
                rep = json.load(f)
        else:
            rep = {"verdict": "ERROR", "checks": []}
        rc = 1 if rep["verdict"] == "FAIL" else 0
        prows.append((slug, exp, rep, rc))
    after = guard_snapshot(guard_dirs, guard_files)
    changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))

    def rel(p):
        try:
            return os.path.relpath(p, root)
        except ValueError:
            return p

    L = []
    L.append("# 工作室自动自检工具回归汇总")
    L.append("")
    L.append("- 生成：%s" % datetime.now().strftime("%Y-%m-%d %H:%M:%S Asia/Shanghai"))
    L.append("- 工具：tools/studio_qa.py、tools/precheck_project.py；依据 docs/reusable-checklist.md v1.7")
    L.append("- 回归清单：%s" % (rel(os.path.abspath(a.manifest)) if os.path.abspath(a.manifest).startswith(root + os.sep) else os.path.basename(a.manifest)))
    L.append("- 未调用任何 Imagine / 生图 / 生视频工具，未联网。")
    L.append("")
    L.append("## 一、视频样本")
    L.append("")
    L.append("| 样本 | 预期 | 实测 | 退出码 | 是否符合 | 规格 | 句数 / 句内气口 | 极近停 对数/最长连续 | 轻近停对数 | 开场中位/最低 | 末两对去字幕 MAD | 非计划跳变 FAIL / WARN |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    allok = True
    for name, path, cuts, exp, desc, rep, rc in rows:
        v = rep["verdict"]
        ok = ok_expected(exp, v) and ((rc == 1) if v == "FAIL" else (rc == 0))
        allok &= ok
        s = rep.get("spec", {})
        au = rep.get("audio", {})
        mo = rep.get("motion")
        spec = ("%s×%s %s帧 %s" % (s.get("width", "-"), s.get("height", "-"), s.get("frames", "-"), "有声" if s.get("audio_stream") else "无声")) if s else "文件不存在"
        if au.get("sentences") is not None:
            gaps = []
            for st in au["sentences"]:
                gaps += ["%.3f" % g["dur"] for g in st["intra_gaps"]]
            aud = "%d 句 / %s" % (len(au["sentences"]), ", ".join(gaps) or "—")
        else:
            aud = "—"
        if mo:
            e = mo["extreme_near_stop"]
            ext = "%d / %d" % (e["count"], e["longest_run"])
            lig = str(mo["light_near_stop"]["count"])
            o = mo["opening_motion"]
            opn = "%.3f / %.3f" % (o["median_nosub"], o["min_nosub"])
            tl = " / ".join("%.3f" % x["mad_nosub"] for x in mo["tail"]["last2"])
            jf = [j["pair"] for j in mo["nonplanned_jumps"] if j["level"] == "FAIL"]
            jw = [j["pair"] for j in mo["nonplanned_jumps"] if j["level"] == "WARN"]
            jmp = "%s / %s" % (", ".join(jf) or "—", ", ".join(jw) or "—")
        else:
            ext = lig = opn = tl = jmp = "—"
        L.append("| %s | %s | %s | %d | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            name, "PASS / PASS_WITH_WARN" if exp == "PASS" else exp, v, rc, "符合" if ok else "不符", spec, aud, ext, lig, opn, tl, jmp))
    L.append("")
    for name, path, cuts, exp, desc, rep, rc in rows:
        L.append("### %s" % name)
        L.append("")
        L.append("- 说明：%s" % desc)
        L.append("- 路径：%s%s" % (q(rel(path)), ("（MD5 %s）" % q(rep["md5"])) if "md5" in rep else ""))
        if cuts:
            L.append("- 计划切：%s" % cuts)
        L.append("- 实测：**%s**" % rep["verdict"])
        for f in rep["findings"]:
            if f["level"] in ("FAIL", "WARN"):
                L.append("  - [%s] %s：%s" % (f["level"], f["rule"], f["msg"]))
        L.append("- 报告：%s/%s/ 下 report.md、report.json、frames.csv；拼图 qa-opening-mouth.jpg、qa-post-dialogue.jpg、qa-top-seams.jpg" % (rel(out), name))
        L.append("")
    L.append("## 二、项目目录预检")
    L.append("")
    L.append("| 项目 | 预期 | 实测 | 退出码 | 是否符合 | FAIL 项 | WARN 项 |")
    L.append("|---|---|---|---|---|---|---|")
    for slug, exp, rep, rc in prows:
        ok = rep["verdict"] == exp
        allok &= ok
        fl = [c["check"] for c in rep["checks"] if c["result"] == "FAIL"]
        wl = [c["check"] for c in rep["checks"] if c["result"] == "WARN"]
        L.append("| %s | %s | %s | %d | %s | %s | %s |" % (slug, exp, rep["verdict"], rc, "符合" if ok else "不符", "; ".join(fl) or "—", "; ".join(wl) or "—"))
    L.append("")
    L.append("## 三、守卫文件核对")
    L.append("")
    L.append("- 回归前后对清单中 %d 个守卫目录与 %d 个守卫文件、共 %d 个文件做 MD5 比对。" % (len(guard_dirs), len(guard_files), len(after)))
    L.append("- 变化文件：%s" % ("无" if not changed else ", ".join(rel(c) for c in changed)))
    L.append("")
    L.append("## 四、总结")
    L.append("")
    L.append("- 回归结果：%s" % ("全部符合预期" if allok else "存在不符合预期项"))
    with open(os.path.join(out, "SUMMARY.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    with open(os.path.join(out, "guard-check.json"), "w", encoding="utf-8") as f:
        json.dump({"file_count": len(before), "changed": [rel(c) for c in changed]}, f, ensure_ascii=False, indent=2)
    print("regression", "OK" if allok else "MISMATCH", "guard_changed", len(changed), "summary", os.path.join(out, "SUMMARY.md"))
    return 0 if allok and not changed else 1


if __name__ == "__main__":
    sys.exit(main())
