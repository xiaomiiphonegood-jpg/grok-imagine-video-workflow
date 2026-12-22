#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
studio_qa.py — 短视频工作室成片自动自检（依据 docs/reusable-checklist.md）

只读待检视频，只写 --out-dir。不调用任何生成模型，不联网。

用法：
  python3 studio_qa.py --video <path.mp4> --out-dir <dir> [--planned-cuts 180] \
      [--expected-duration 15.0] [--silence-db -40] [--max-intra-gap 0.40]

输出：<out-dir>/report.json、report.md、frames.csv、
      qa-opening-mouth.jpg、qa-post-dialogue.jpg、qa-top-seams.jpg
退出码：PASS / PASS_WITH_WARN -> 0；FAIL -> 1；参数/运行错误 -> 2
"""
import argparse
import csv
import hashlib
import json
import math
import os
import re
import subprocess
import sys
from datetime import datetime

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FPS = 30.0
SUB_Y_1080 = 860  # 去字幕区：y < 860（1080 高），其他高度按比例

# ---- 门限（全部来自 reusable-checklist.md v1.5 与 review_log 的物理/视觉标准，不依赖文件名）----
TH = {
    "spec_w": 1920, "spec_h": 1080, "spec_fps": 30.0, "dur_tol": 0.05,
    "near_extreme": 0.15,        # 极近停：去字幕 MAD < 0.15（清单第 10 条）
    "near_light": 0.25,          # 轻近停：去字幕 MAD < 0.25
    "extreme_run_fail": 4,       # 连续 ≥4 对极近停（≈0.13s 画面近乎冻结）→ FAIL
    "extreme_total_fail": 8,     # 极近停累计 ≥8 对 → FAIL
    "light_run_warn": 4,         # 连续 ≥4 对轻近停 → WARN
    "tail_clone": 0.05,          # 末帧 clone：末对 MAD < 0.05（清单第 9 条；末帧被复制时实测约 0.03–0.05）
    "tail_jump": 3.0,            # 末两对猛烈外推跳变：MAD > 3.0（猛烈外推时实测可达 3.7 以上）
    "jump_fail_mad": 3.5,        # 非计划切硬跳：MAD > 3.5
    "jump_fail_dy": 3.0,         # 或 |ΔY| > 3.0
    "jump_warn_mad": 2.5,        # 轻步进 WARN：MAD 2.5–3.5
    "jump_warn_ratio": 1.8,       # 轻步进须同时 >=1.8x 局部中位（孤立），否则视为连续快速动作只记 INFO
    "jump_ratio_warn": 3.0,      # 或 MAD ≥ 2.0 且 ≥ 3×局部中位（接缝处实测可达前后邻帧的约 4 倍）
    "jump_ratio_min_mad": 2.0,
    "open_median_fail": 0.20,    # 开场实声前微动密度：中位 < 0.20 → FAIL
    "open_median_warn": 0.40,    # 中位 < 0.40 → WARN
    "open_low_frac_warn": 0.30,  # 开场 >30% 邻帧对 < 0.25 → WARN
    "breath_gap_min": 1.0,       # 语音段间隔 ≥1.0s 视为句间换气窗，<1.0s 视为句内气口
    "max_sentences": 2,          # 清单第 1 条：对白不超过两句
    "breath_long_warn": 2.0,     # 句间换气窗 > 2.0s → WARN（节奏偏松）
    "cut_tail_lo": 0.4, "cut_tail_hi": 0.8,  # 清单第 18 条：句尾到切点留白约 0.4–0.8s
    "planned_dy_warn": 3.0, "planned_drgb_warn": 3.0,
    "seam_drgb_warn": 1.0,       # 轻步进伴随色偏：任一通道 |Δ| > 1.0 → 附注
    "tail_silence_long_warn": 6.5,  # 清单第 26 条：末段无对白收束留白宜控 3.5–5.5s，>6.5s → WARN
}


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, **kw)


def md5_of(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ffprobe(path):
    r = run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path], text=True)
    if r.returncode != 0:
        raise RuntimeError("ffprobe 失败: " + r.stderr)
    return json.loads(r.stdout)


def frac(s):
    try:
        x, y = s.split("/")
        return float(x) / float(y) if float(y) else 0.0
    except Exception:
        return 0.0


def count_frames(path):
    r = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
             "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", path], text=True)
    try:
        return int(r.stdout.strip())
    except Exception:
        return None


def decode_metrics(path, w, h):
    """流式逐帧解码为 RGB，逐对计算指标，不落盘。"""
    sub_y = int(round(SUB_Y_1080 * h / 1080.0))
    proc = subprocess.Popen(["ffmpeg", "-v", "error", "-i", path, "-map", "0:v:0",
                             "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    fsz = w * h * 3
    prev = None
    full, nos, means = [], [], []
    while True:
        buf = proc.stdout.read(fsz)
        if len(buf) < fsz:
            break
        fr = np.frombuffer(buf, np.uint8).reshape(h, w, 3)
        means.append(fr.reshape(-1, 3).astype(np.float64).mean(axis=0))
        if prev is not None:
            d = np.abs(fr.astype(np.int16) - prev.astype(np.int16))
            full.append(float(d.mean()))
            nos.append(float(d[:sub_y].mean()))
        prev = fr.copy()
    proc.stdout.close()
    proc.wait()
    m = np.array(means) if means else np.zeros((0, 3))
    Y = 0.299 * m[:, 0] + 0.587 * m[:, 1] + 0.114 * m[:, 2] if len(m) else np.zeros(0)
    return np.array(full), np.array(nos), m, Y, sub_y


def silencedetect(path, db):
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-map", "0:a:0",
             "-af", "silencedetect=noise=%sdB:d=0.08" % db, "-f", "null", "-"], text=True)
    txt = r.stderr
    starts = [float(x) for x in re.findall(r"silence_start: (-?[0-9.]+)", txt)]
    ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", txt)]
    sil = []
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else None
        sil.append([max(s, 0.0), e])
    return sil


def speech_timeline(sil, duration):
    spans = sorted((s, duration if e is None else e) for s, e in sil)
    speech = []
    cur = 0.0
    for s, e in spans:
        if s > cur + 1e-3:
            speech.append((cur, s))
        cur = max(cur, e)
    if cur < duration - 0.05:
        speech.append((cur, duration))
    return [(x, y) for x, y in speech if y - x >= 0.05]


def group_sentences(speech, gap_min):
    groups = []
    for seg in speech:
        if groups and seg[0] - groups[-1]["end"] < gap_min:
            groups[-1]["segments"].append(seg)
            groups[-1]["end"] = seg[1]
        else:
            groups.append({"start": seg[0], "end": seg[1], "segments": [seg]})
    return groups


def runs_of(mask):
    runs = []
    s = None
    mask = list(mask)
    for i, v in enumerate(mask):
        if v and s is None:
            s = i
        elif not v and s is not None:
            runs.append((s, i - 1))
            s = None
    if s is not None:
        runs.append((s, len(mask) - 1))
    return runs


def t_of_pair(i):
    return (i + 1) / FPS


def pair_label(i):
    return "f%d→f%d" % (i + 1, i + 2)


def grab_frame(path, n0):
    """按 0-based 帧号精确抽帧（select=eq(n,N)），返回 PIL Image。"""
    import io
    r = run(["ffmpeg", "-v", "error", "-i", path, "-map", "0:v:0",
             "-vf", "select=eq(n\\,%d)" % n0, "-frames:v", "1",
             "-f", "image2pipe", "-vcodec", "png", "-"])
    if not r.stdout:
        return None
    return Image.open(io.BytesIO(r.stdout)).convert("RGB")


def font(size):
    for p in ["/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def sheet(path, items, out_path, cols, title, tile_w=480):
    tiles = []
    for n0, cap in items:
        img = grab_frame(path, n0) if n0 is not None else None
        if img is None:
            img = Image.new("RGB", (1920, 1080), (40, 40, 40))
        tw = tile_w
        th = int(round(img.height * tw / img.width))
        tiles.append((img.resize((tw, th), Image.LANCZOS), cap))
    if not tiles:
        tiles = [(Image.new("RGB", (tile_w, int(tile_w * 9 / 16)), (40, 40, 40)), "无可抽帧")]
    tw, th = tiles[0][0].size
    cols = max(1, min(cols, len(tiles)))
    rows = math.ceil(len(tiles) / cols)
    cap_h = 46
    head = 40
    canvas = Image.new("RGB", (cols * tw, head + rows * (th + cap_h)), (18, 18, 18))
    dr = ImageDraw.Draw(canvas)
    dr.text((10, 8), title, fill=(255, 255, 255), font=font(22))
    fnt = font(17)
    for k, (im, cap) in enumerate(tiles):
        r_, c_ = divmod(k, cols)
        x = c_ * tw
        y = head + r_ * (th + cap_h)
        canvas.paste(im, (x, y))
        for li, ln in enumerate(cap.split("\n")[:2]):
            dr.text((x + 6, y + th + 2 + li * 20), ln, fill=(255, 230, 120), font=fnt)
    canvas.save(out_path, quality=90)


def main():
    ap = argparse.ArgumentParser(description="短视频工作室成片自动自检")
    ap.add_argument("--video", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--planned-cuts", default="", help="逗号分隔的 1-based 计划景别切帧号，如 180 表示 f180→f181")
    ap.add_argument("--expected-duration", "--target-duration", dest="expected_duration", type=float, default=15.0)
    ap.add_argument("--max-sentences", type=int, default=0, help="0 表示按片长自动：<=20s 为 2 句，>20s 为 4 句")
    ap.add_argument("--dry-audio", default="", help="混有环境底噪时，指定纯人声干轨路径做 silencedetect")
    ap.add_argument("--silence-db", type=float, default=-40.0)
    ap.add_argument("--max-intra-gap", type=float, default=0.40)
    a = ap.parse_args()

    os.makedirs(a.out_dir, exist_ok=True)
    planned = sorted({int(x) for x in re.split(r"[,\s]+", a.planned_cuts.strip()) if x})
    findings = []

    def add(level, rule, msg):
        findings.append({"level": level, "rule": rule, "msg": msg})

    report = {"tool": "studio_qa.py", "checklist": "reusable-checklist.md v1.5",
              "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S Asia/Shanghai"),
              "video": os.path.abspath(a.video), "planned_cuts_1based": planned,
              "params": {"expected_duration": a.expected_duration, "silence_db": a.silence_db,
                         "max_intra_gap": a.max_intra_gap},
              "thresholds": TH}

    if not os.path.isfile(a.video):
        add("FAIL", "输入", "视频文件不存在：%s" % a.video)
        return finish(report, findings, a.out_dir)

    report["md5"] = md5_of(a.video)
    info = ffprobe(a.video)
    vs = [s for s in info.get("streams", []) if s.get("codec_type") == "video"]
    as_ = [s for s in info.get("streams", []) if s.get("codec_type") == "audio"]
    fmt_dur = float(info.get("format", {}).get("duration", 0) or 0)

    # ---------- 1. 规格硬门 ----------
    if not vs:
        add("FAIL", "规格硬门", "无视频轨")
        return finish(report, findings, a.out_dir)
    v = vs[0]
    w, h = int(v["width"]), int(v["height"])
    rfps = frac(v.get("r_frame_rate"))
    nframes = count_frames(a.video)
    vdur = float(v.get("duration") or fmt_dur)
    exp_frames = int(round(a.expected_duration * TH["spec_fps"]))
    spec = {"width": w, "height": h, "r_frame_rate": rfps, "frames": nframes, "video_duration": vdur,
            "format_duration": fmt_dur, "expected_frames": exp_frames, "video_stream": True,
            "audio_stream": bool(as_), "video_codec": v.get("codec_name"),
            "audio_codec": as_[0].get("codec_name") if as_ else None}
    if (w, h) != (TH["spec_w"], TH["spec_h"]):
        add("FAIL", "规格硬门", "分辨率 %d×%d，要求 1920×1080" % (w, h))
    if abs(rfps - 30.0) > 0.01:
        add("FAIL", "规格硬门", "帧率 %.3f，要求 30fps" % rfps)
    if abs(vdur - a.expected_duration) > TH["dur_tol"] + 1e-6:
        add("FAIL", "规格硬门", "视频时长 %.3fs，要求 %.3f±%.2fs" % (vdur, a.expected_duration, TH["dur_tol"]))
    if nframes != exp_frames:
        add("FAIL", "规格硬门", "总帧数 %s，要求 %d" % (nframes, exp_frames))
    if not as_:
        add("FAIL", "规格硬门", "无音频轨（对白须有声播出）")
    report["spec"] = spec

    # ---------- 2. 静音与句内气口 ----------
    audio = {"has_audio": bool(as_)}
    sentences = []
    l1_start = None
    if as_:
        sil_src = a.dry_audio if (a.dry_audio and os.path.isfile(a.dry_audio)) else a.video
        audio["silencedetect_source"] = sil_src
        if a.dry_audio and not os.path.isfile(a.dry_audio):
            add("WARN", "人声干轨", "指定的 --dry-audio 不存在，已退回检测成片音轨：" + a.dry_audio)
        sil = silencedetect(sil_src, a.silence_db)
        adur = float(as_[0].get("duration") or fmt_dur)
        speech = speech_timeline(sil, max(adur, fmt_dur))
        groups = group_sentences(speech, TH["breath_gap_min"])
        audio["silence_intervals"] = [[round(s, 3), None if e is None else round(e, 3)] for s, e in sil]
        audio["speech_segments"] = [[round(s, 3), round(e, 3)] for s, e in speech]
        sent_out = []
        for gi, g in enumerate(groups):
            gaps = []
            for k in range(len(g["segments"]) - 1):
                gs, gap_end = g["segments"][k][1], g["segments"][k + 1][0]
                gaps.append({"start": round(gs, 3), "end": round(gap_end, 3), "dur": round(gap_end - gs, 3)})
                if gap_end - gs > a.max_intra_gap + 1e-6:
                    add("FAIL", "句内气口", "第 %d 句句内气口 %.3f–%.3fs = %.3fs > %.2fs" %
                        (gi + 1, gs, gap_end, gap_end - gs, a.max_intra_gap))
            sent_out.append({"index": gi + 1, "start": round(g["start"], 3), "end": round(g["end"], 3),
                             "segments": [[round(s, 3), round(e, 3)] for s, e in g["segments"]],
                             "intra_gaps": gaps})
        audio["sentences"] = sent_out
        sentences = groups
        if groups:
            l1_start = groups[0]["start"]
            audio["opening_silence_end_L1_start"] = round(l1_start, 3)
        else:
            add("FAIL", "对白", "未检出任何语音段")
        breaths = []
        for gi in range(len(groups) - 1):
            gs, gap_end = groups[gi]["end"], groups[gi + 1]["start"]
            breaths.append({"after_sentence": gi + 1, "start": round(gs, 3), "end": round(gap_end, 3), "dur": round(gap_end - gs, 3)})
            if gap_end - gs > TH["breath_long_warn"]:
                add("WARN", "换气窗节奏", "第 %d→%d 句间无声 %.3fs > %.1fs，节奏偏松" % (gi + 1, gi + 2, gap_end - gs, TH["breath_long_warn"]))
        audio["breath_windows"] = breaths
        max_s = a.max_sentences if a.max_sentences > 0 else (2 if a.expected_duration <= 20.0 else 4)
        audio["max_sentences_allowed"] = max_s
        if len(groups) > max_s:
            add("FAIL", "对白句数", "检出 %d 句对白 > %d 句（目标 %.1fs 单元上限）" % (len(groups), max_s, a.expected_duration))
        if groups:
            tail_sil = round(max(adur, fmt_dur) - groups[-1]["end"], 3)
            audio["tail_silence_after_last"] = tail_sil
            if tail_sil > TH["tail_silence_long_warn"]:
                add("WARN", "末段留白节奏", "末句结束后静音 %.3fs > %.1fs，节奏略长（清单第 26 条：宜控 3.5–5.5s）" % (tail_sil, TH["tail_silence_long_warn"]))
    report["audio"] = audio

    # ---------- 3. 逐帧邻帧 MAD ----------
    full, nos, means, Y, sub_y = decode_metrics(a.video, w, h)
    n = len(means)
    npair = len(nos)
    report["decode"] = {"frames_decoded": n, "subtitle_cut_y": sub_y, "native_size": [w, h]}
    if npair < 12:
        add("FAIL", "解码", "解码帧数不足")
        return finish(report, findings, a.out_dir)
    dY = np.diff(Y)
    dRGB = np.diff(means, axis=0)
    planned_pairs = {c - 1 for c in planned if 1 <= c < n}
    for c in planned:
        if not (1 <= c < n):
            add("WARN", "计划切", "计划切帧号 %d 超出范围" % c)

    with open(os.path.join(a.out_dir, "frames.csv"), "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["pair", "from_frame_1based", "to_frame_1based", "t_to", "mad_full", "mad_nosub",
                     "Y", "R", "G", "B", "dY", "dR", "dG", "dB", "planned_cut"])
        for i in range(npair):
            wr.writerow([pair_label(i), i + 1, i + 2, round((i + 1) / FPS, 3), round(full[i], 4), round(nos[i], 4),
                         round(Y[i + 1], 3), *[round(x, 3) for x in means[i + 1]], round(dY[i], 3),
                         *[round(x, 3) for x in dRGB[i]], int(i in planned_pairs)])

    stats = {
        "mad_full": {"min": float(full.min()), "median": float(np.median(full)), "max": float(full.max())},
        "mad_nosub": {"min": float(nos.min()), "median": float(np.median(nos)), "max": float(nos.max())},
    }

    # 3a 极近停 / 轻近停
    ext = nos < TH["near_extreme"]
    lig = nos < TH["near_light"]
    ext_runs = runs_of(ext)
    lig_runs = runs_of(lig)
    longest_ext = max([e - s + 1 for s, e in ext_runs], default=0)
    stats["extreme_near_stop"] = {"count": int(ext.sum()), "longest_run": int(longest_ext),
                                  "runs": [{"pairs": "%s..f%d" % (pair_label(s), e + 2), "len": e - s + 1,
                                            "t": [round(s / FPS, 3), round((e + 1) / FPS, 3)]} for s, e in ext_runs]}
    stats["light_near_stop"] = {"count": int(lig.sum()),
                                "longest_run": int(max([e - s + 1 for s, e in lig_runs], default=0)),
                                "runs": [{"pairs": "%s..f%d" % (pair_label(s), e + 2), "len": e - s + 1,
                                          "t": [round(s / FPS, 3), round((e + 1) / FPS, 3)]} for s, e in lig_runs if e - s + 1 >= 2]}
    if longest_ext >= TH["extreme_run_fail"]:
        worst = max(ext_runs, key=lambda r: r[1] - r[0])
        add("FAIL", "极近停", "连续 %d 对去字幕 MAD<%.2f（最长 t=%.3f–%.3f，%s..f%d），画面近乎冻结" %
            (longest_ext, TH["near_extreme"], worst[0] / FPS, (worst[1] + 1) / FPS, pair_label(worst[0]), worst[1] + 2))
    if int(ext.sum()) >= TH["extreme_total_fail"]:
        add("FAIL", "极近停", "全片极近停（去字幕 MAD<%.2f）共 %d 对 ≥ %d 对" % (TH["near_extreme"], int(ext.sum()), TH["extreme_total_fail"]))
    long_light = [r for r in lig_runs if r[1] - r[0] + 1 >= TH["light_run_warn"]]
    if long_light and longest_ext < TH["extreme_run_fail"]:
        add("WARN", "轻近停", "连续 ≥%d 对轻近停（MAD<%.2f）%d 处，最长 %d 对" %
            (TH["light_run_warn"], TH["near_light"], len(long_light), max(r[1] - r[0] + 1 for r in long_light)))

    # 3b 开场 L1 实声前微动密度
    if l1_start is not None and l1_start > 0.2:
        last_pair = int(math.floor(l1_start * FPS)) - 1
        last_pair = max(0, min(last_pair, npair - 1))
        op = nos[: last_pair + 1]
    else:
        op = nos[: int(3 * FPS)]
    op_med, op_min = float(np.median(op)), float(op.min())
    op_low = float((op < TH["near_light"]).mean())
    stats["opening_motion"] = {"pairs": int(len(op)), "median_nosub": op_med, "min_nosub": op_min,
                               "frac_below_0.25": op_low}
    if op_med < TH["open_median_fail"]:
        add("FAIL", "开场微动密度", "开场实声前去字幕 MAD 中位 %.3f < %.2f，开场接近静态" % (op_med, TH["open_median_fail"]))
    elif op_med < TH["open_median_warn"]:
        add("WARN", "开场微动密度", "开场实声前去字幕 MAD 中位 %.3f < %.2f，微动密度偏轻（清单第 13 条）" % (op_med, TH["open_median_warn"]))
    if op_low > TH["open_low_frac_warn"] and op_med >= TH["open_median_fail"]:
        add("WARN", "开场微动密度", "开场 %.0f%% 邻帧对去字幕 MAD<%.2f" % (op_low * 100, TH["near_light"]))

    # 3c 切前 / 句尾前 0.5s 连续近停
    anchors = []
    for gi, g in enumerate(sentences):
        anchors.append(("第%d句句尾" % (gi + 1), g["end"]))
    for c in planned:
        if 1 <= c < n:
            anchors.append(("计划切 f%d" % c, c / FPS))
    pre = []
    for name, t in anchors:
        i_end = int(round(t * FPS)) - 1
        i_end = min(max(i_end, 0), npair - 1)
        i_start = max(0, i_end - int(round(0.5 * FPS)) + 1)
        rr = runs_of(ext[i_start:i_end + 1])
        lg = max([e - s + 1 for s, e in rr], default=0)
        rl = runs_of(lig[i_start:i_end + 1])
        lgl = max([e - s + 1 for s, e in rl], default=0)
        pre.append({"anchor": name, "t": round(t, 3), "pairs": "%s..%s" % (pair_label(i_start), pair_label(i_end)),
                    "longest_extreme_run": int(lg), "longest_light_run": int(lgl),
                    "min_nosub": float(nos[i_start:i_end + 1].min())})
        if lg >= TH["extreme_run_fail"]:
            add("FAIL", "切前/句尾前近停", "%s（t=%.3f）前 0.5s 内连续 %d 对极近停，切前/句尾持帧" % (name, t, lg))
        elif lgl >= 8:
            add("WARN", "切前/句尾前近停", "%s（t=%.3f）前 0.5s 内连续 %d 对轻近停" % (name, t, lgl))
    stats["pre_anchor_near_stop"] = pre

    # 3d 非计划切单帧跳变
    jumps = []
    for i in range(npair):
        if i in planned_pairs:
            continue
        lo, hi = max(0, i - 6), min(npair, i + 7)
        neigh = [nos[j] for j in range(lo, hi) if j != i and j not in planned_pairs]
        loc_med = float(np.median(neigh)) if neigh else float(np.median(nos))
        ratio = nos[i] / loc_med if loc_med > 1e-6 else float("inf")
        level = None
        why = []
        if nos[i] > TH["jump_fail_mad"] or abs(dY[i]) > TH["jump_fail_dy"]:
            level = "FAIL"
            if nos[i] > TH["jump_fail_mad"]:
                why.append("MAD %.3f>%.1f" % (nos[i], TH["jump_fail_mad"]))
            if abs(dY[i]) > TH["jump_fail_dy"]:
                why.append("|ΔY| %.2f>%.1f" % (abs(dY[i]), TH["jump_fail_dy"]))
        elif nos[i] >= TH["jump_warn_mad"] and ratio >= TH["jump_warn_ratio"]:
            level = "WARN"
            why.append("MAD %.3f 在 %.1f–%.1f 且为局部中位 %.3f 的 %.2f 倍（孤立轻步进）" %
                       (nos[i], TH["jump_warn_mad"], TH["jump_fail_mad"], loc_med, ratio))
        elif nos[i] >= TH["jump_warn_mad"]:
            level = "INFO"
            why.append("MAD %.3f 在 %.1f–%.1f，但与前后邻帧相当（%.2f×局部中位），属连续快速动作而非单帧步进" %
                       (nos[i], TH["jump_warn_mad"], TH["jump_fail_mad"], ratio))
        elif nos[i] >= TH["jump_ratio_min_mad"] and ratio >= TH["jump_ratio_warn"]:
            level = "WARN"
            why.append("MAD %.3f ≥ %.0f×局部中位 %.3f（接缝轻顿）" % (nos[i], TH["jump_ratio_warn"], loc_med))
        if level:
            jumps.append({"pair": pair_label(i), "pair_index": i, "t": round(t_of_pair(i), 3), "level": level,
                          "mad_full": float(full[i]), "mad_nosub": float(nos[i]), "dY": float(dY[i]),
                          "dRGB": [float(x) for x in dRGB[i]], "local_median": loc_med, "ratio": ratio,
                          "why": "; ".join(why)})
    stats["nonplanned_jumps"] = jumps
    for j in jumps:
        extra = ""
        if max(abs(x) for x in j["dRGB"]) > TH["seam_drgb_warn"]:
            extra = "；伴随色偏 ΔRGB=%s" % [round(x, 2) for x in j["dRGB"]]
        add(j["level"], "非计划切跳变", "%s（t=%.3f）%s%s" % (j["pair"], j["t"], j["why"], extra))

    # 3e 计划切点单独核查
    pcs = []
    for i in sorted(planned_pairs):
        c = i + 1
        rec = {"cut": "f%d→f%d" % (c, c + 1), "t": round(c / FPS, 3), "mad_full": float(full[i]),
               "mad_nosub": float(nos[i]), "dY": float(dY[i]), "dRGB": [float(x) for x in dRGB[i]]}
        prev_ends = [g["end"] for g in sentences if g["end"] <= c / FPS + 0.05]
        if prev_ends:
            gap = c / FPS - max(prev_ends)
            rec["prev_sentence_end"] = round(max(prev_ends), 3)
            rec["tail_to_cut"] = round(gap, 3)
            if gap > TH["cut_tail_hi"] + 1e-6:
                add("WARN", "句尾到切点留白", "上一句尾 %.3fs 到计划切 f%d（%.3fs）留白 %.3fs > %.1fs（清单第 18 条：约 %.1f–%.1fs）" %
                    (max(prev_ends), c, c / FPS, gap, TH["cut_tail_hi"], TH["cut_tail_lo"], TH["cut_tail_hi"]))
            elif gap < TH["cut_tail_lo"] - 1e-6:
                add("WARN", "句尾到切点留白", "上一句尾到计划切 f%d 留白 %.3fs < %.1fs，切点可能压在收嘴余势或句中" % (c, gap, TH["cut_tail_lo"]))
        if abs(dY[i]) > TH["planned_dy_warn"] or np.abs(dRGB[i]).max() > TH["planned_drgb_warn"]:
            add("WARN", "计划切光色步进", "计划切 f%d→f%d ΔY=%+.2f ΔRGB=%s 超过 %.1f" %
                (c, c + 1, dY[i], [round(float(x), 2) for x in dRGB[i]], TH["planned_dy_warn"]))
        add("INFO", "计划切人工核查", "计划切 f%d→f%d：180° 轴线、道具倾角、背景窗棂形制须人工对照 qa-top-seams.jpg（清单第 17 条）" % (c, c + 1))
        pcs.append(rec)
    stats["planned_cuts"] = pcs

    # 3f 末 10 帧与末两帧
    last2 = [npair - 2, npair - 1]
    tail = {"last10_nosub": [round(float(x), 4) for x in nos[-10:]],
            "last2": [{"pair": pair_label(i), "mad_full": float(full[i]), "mad_nosub": float(nos[i]), "dY": float(dY[i])} for i in last2]}
    for i in last2:
        if nos[i] < TH["tail_clone"] or full[i] < TH["tail_clone"]:
            add("FAIL", "片尾", "%s（t=%.3f）MAD %.4f < %.2f，末帧 clone/贴死（清单第 9 条）" %
                (pair_label(i), t_of_pair(i), min(nos[i], full[i]), TH["tail_clone"]))
        elif nos[i] > TH["tail_jump"]:
            add("FAIL", "片尾", "%s（t=%.3f）MAD %.3f > %.1f，末帧外推/猛烈跳变（清单第 9 条）" %
                (pair_label(i), t_of_pair(i), nos[i], TH["tail_jump"]))
    stats["tail"] = tail
    report["motion"] = stats

    # ---------- 4. 抽帧拼图 ----------
    sheets = {}
    if l1_start is not None:
        pre_n = int(math.ceil(l1_start * FPS - 1e-6)) - 1
    else:
        pre_n = int(3 * FPS) - 1
    pre_n = max(0, min(pre_n, n - 1))
    idx = sorted(set(int(round(x)) for x in np.linspace(0, pre_n, 6)))
    items = [(k, "f%d  t=%.3fs%s" % (k + 1, k / FPS, "  (实声前一帧)" if k == pre_n else "")) for k in idx]
    p1 = os.path.join(a.out_dir, "qa-opening-mouth.jpg")
    sheet(a.video, items, p1, 6, "开场口型硬门：f1 至 L1 实声前一帧 f%d（说话者须闭合/静息唇缝）" % (pre_n + 1), tile_w=320)
    sheets["opening_mouth"] = p1
    items = []
    for gi, g in enumerate(sentences):
        e0 = int(round(g["end"] * FPS)) - 1
        for off in (0, 3, 8, 15):
            k = min(max(e0 + off, 0), n - 1)
            items.append((k, "L%d 句尾+%d  f%d  t=%.3fs" % (gi + 1, off, k + 1, k / FPS)))
    p2 = os.path.join(a.out_dir, "qa-post-dialogue.jpg")
    sheet(a.video, items, p2, 4, "句尾收嘴核查：实声结束帧 +0/+3/+8/+15（说完即自然闭唇；听者保持闭合）", tile_w=400)
    sheets["post_dialogue"] = p2
    cand = [i for i in range(npair) if i not in planned_pairs]
    top = sorted(cand, key=lambda i: -nos[i])[:3]
    items = []
    for i in sorted(planned_pairs) + sorted(top):
        tag = "计划切" if i in planned_pairs else "非计划 Top"
        cap2 = "MAD %.3f/%.3f ΔY%+.2f ΔRGB %s" % (full[i], nos[i], dY[i], [round(float(x), 2) for x in dRGB[i]])
        items.append((i, "%s %s\n%s" % (tag, pair_label(i), cap2)))
        items.append((i + 1, "%s f%d（后帧）\n%s" % (tag, i + 2, cap2)))
    p3 = os.path.join(a.out_dir, "qa-top-seams.jpg")
    sheet(a.video, items, p3, 4, "接缝对照：计划切点 + 非计划切 Top-3 MAD（前帧 | 后帧；MAD 全帧/去字幕）", tile_w=440)
    sheets["top_seams"] = p3
    report["sheets"] = sheets
    add("INFO", "口型硬门", "口型（开场禁无声张嘴、听者闭唇、说完收嘴）不能由数值判定，须按 qa-opening-mouth.jpg / qa-post-dialogue.jpg 人工复核（清单第 4–6 条）")

    return finish(report, findings, a.out_dir)


def finish(report, findings, out_dir):
    fails = [f for f in findings if f["level"] == "FAIL"]
    warns = [f for f in findings if f["level"] == "WARN"]
    verdict = "FAIL" if fails else ("PASS_WITH_WARN" if warns else "PASS")
    report["verdict"] = verdict
    report["findings"] = findings
    report["counts"] = {"FAIL": len(fails), "WARN": len(warns)}
    with open(os.path.join(out_dir, "report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    L = []
    L.append("# studio_qa 自检报告")
    L.append("")
    L.append("- 结论：**%s**（FAIL %d 条，WARN %d 条）" % (verdict, len(fails), len(warns)))
    L.append("- 视频：" + str(report.get("video")))
    if "md5" in report:
        L.append("- MD5：" + report["md5"])
    L.append("- 生成：%s；依据 %s" % (report["generated_at"], report["checklist"]))
    L.append("- 计划切：%s" % (report["planned_cuts_1based"] or "无"))
    L.append("")
    if "spec" in report:
        s = report["spec"]
        L.append("## 规格")
        L.append("")
        L.append("| 宽×高 | 帧率 | 视频时长 | 帧数 | 视频轨 | 音频轨 |")
        L.append("|---|---|---|---|---|---|")
        L.append("| %s×%s | %.3f | %.3fs | %s | %s | %s |" % (s.get("width"), s.get("height"), s.get("r_frame_rate", 0),
                                                         s.get("video_duration", 0), s.get("frames"), s.get("video_codec"),
                                                         s.get("audio_codec") or "无"))
        L.append("")
    au = report.get("audio", {})
    if au.get("sentences") is not None:
        L.append("## 语音时间轴（silencedetect %s dB）" % report["params"]["silence_db"])
        L.append("")
        L.append("| 句 | 起 | 止 | 句内气口 |")
        L.append("|---|---|---|---|")
        for s in au["sentences"]:
            L.append("| L%d | %.3f | %.3f | %s |" % (s["index"], s["start"], s["end"],
                                                   ", ".join("%.3fs" % g["dur"] for g in s["intra_gaps"]) or "—"))
        for b in au.get("breath_windows", []):
            L.append("")
            L.append("- 第 %d 句后换气窗 %.3f–%.3fs（%.3fs）" % (b["after_sentence"], b["start"], b["end"], b["dur"]))
        L.append("")
    mo = report.get("motion")
    if mo:
        L.append("## 邻帧运动指标")
        L.append("")
        L.append("- 全帧 MAD：min %.4f / 中位 %.4f / max %.4f" % (mo["mad_full"]["min"], mo["mad_full"]["median"], mo["mad_full"]["max"]))
        L.append("- 去字幕 MAD：min %.4f / 中位 %.4f / max %.4f" % (mo["mad_nosub"]["min"], mo["mad_nosub"]["median"], mo["mad_nosub"]["max"]))
        e = mo["extreme_near_stop"]
        L.append("- 极近停（<%.2f）：%d 对，最长连续 %d 对" % (TH["near_extreme"], e["count"], e["longest_run"]))
        L.append("- 轻近停（<%.2f）：%d 对，最长连续 %d 对" % (TH["near_light"], mo["light_near_stop"]["count"], mo["light_near_stop"]["longest_run"]))
        o = mo["opening_motion"]
        L.append("- 开场实声前微动：中位 %.4f / 最低 %.4f / <0.25 占比 %.0f%%（%d 对）" % (o["median_nosub"], o["min_nosub"], o["frac_below_0.25"] * 100, o["pairs"]))
        L.append("- 末 10 对去字幕 MAD：%s" % mo["tail"]["last10_nosub"])
        for p in mo["pre_anchor_near_stop"]:
            L.append("- %s（t=%.3f）前 0.5s：最长极近停连续 %d 对，最长轻近停连续 %d 对，最低 %.4f" %
                     (p["anchor"], p["t"], p["longest_extreme_run"], p["longest_light_run"], p["min_nosub"]))
        for p in mo["planned_cuts"]:
            L.append("- 计划切 %s：MAD %.3f/%.3f，ΔY %+.2f，ΔRGB %s%s" % (p["cut"], p["mad_full"], p["mad_nosub"], p["dY"],
                     [round(x, 2) for x in p["dRGB"]], ("，句尾到切点 %.3fs" % p["tail_to_cut"]) if "tail_to_cut" in p else ""))
        L.append("")
    L.append("## 逐条命中")
    L.append("")
    for f in findings:
        L.append("- [%s] %s：%s" % (f["level"], f["rule"], f["msg"]))
    if not findings:
        L.append("- 无")
    L.append("")
    if report.get("sheets"):
        L.append("## 抽帧拼图（按帧号 select=eq(n,N)）")
        L.append("")
        for k, v in report["sheets"].items():
            L.append("- %s：%s" % (k, v))
        L.append("")
    L.append("> 自动自检只覆盖可量化项，不替代审片六项打分；PASS 不等于 PASSED。")
    with open(os.path.join(out_dir, "report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("%s  %s" % (verdict, report.get("video")))
    return 1 if verdict == "FAIL" else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        sys.stderr.write("studio_qa 运行错误: %r\n" % e)
        sys.exit(2)
