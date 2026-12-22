# 工作室自检工具说明

依据 `docs/reusable-checklist.md`。`precheck_project.py` 与 `run_regression.py` 只用 Python 3 标准库；`studio_qa.py` 另需 numpy、Pillow 以及系统命令 `ffmpeg` / `ffprobe`。所有工具不调用生成模型，不联网。所有工具只读项目文件，输出写到指定目录。

## 文件

- `tools/studio_qa.py`：成片自动自检（规格、静音/气口、逐帧 MAD、片尾、跳变、抽帧拼图）
- `tools/precheck_project.py`：剧本/分镜开拍前项目目录预检
- `tools/run_regression.py`：按回归清单对已有成片和项目目录一键回归，生成 `regression-out/SUMMARY.md`
- `tools/regression-manifest.example.json`：回归清单示例（样本路径相对工作室根目录）
- `templates/precheck-template.md`：开拍前一页式人工核对模板

## 路径约定

工作室根目录默认为仓库根目录（`tools/` 的上一级），可用环境变量 `STUDIO_ROOT` 或 `--studio-root` 覆盖。`run_regression.py` 的输出默认写到 `<工作室根目录>/tools/regression-out/`，可用 `--out-dir` 覆盖。

## 用法

    python3 tools/studio_qa.py --video <成片.mp4> --out-dir <输出目录> [--planned-cuts 180] [--expected-duration 15.0] [--silence-db -40] [--max-intra-gap 0.40]
    python3 tools/precheck_project.py --project-dir ./studio/projects/<slug> [--out <报告.json>]
    python3 tools/run_regression.py --manifest tools/regression-manifest.example.json [--studio-root <工作室根目录>] [--out-dir <输出目录>]

studio_qa 输出：report.json、report.md、frames.csv（逐对 MAD 与 Y/RGB 均值及差值）、qa-opening-mouth.jpg、qa-post-dialogue.jpg、qa-top-seams.jpg。
退出码：PASS / PASS_WITH_WARN = 0，FAIL = 1，运行错误 = 2。

run_regression 的回归清单为 JSON，字段：

- `samples`：视频样本列表，每项含 `name`、`video`（相对工作室根目录或绝对路径）、`planned_cuts`、`expected`（PASS 或 FAIL）、`description`，可选 `target_duration`、`dry_audio`。
- `prechecks`：项目目录预检列表，每项含 `project`（相对 `projects/` 的目录名）与 `expected`。
- `guard_dirs`、`guard_files`：回归前后做 MD5 比对的目录与文件，用于确认工具只读、没有改动既有项目。

未给 `--manifest` 时退出码为 2 并提示用法。退出码：全部符合预期 = 0，存在不符合 = 1，参数或清单错误 = 2。

## 判定口径（去字幕区 = y < 860，RGB 三通道平均绝对差，原生分辨率逐帧解码）

| 检查 | FAIL | WARN |
|---|---|---|
| 规格 | 非 1920×1080、非 30fps、时长偏差 >0.05s、帧数 ≠450、缺音/视频轨 | — |
| 句内气口 | 同句内（语音段间隔 <1.0s）气口 >0.40s | — |
| 对白句数 | 语音句（间隔 ≥1.0s 分句）> 2 | 句间换气窗 >2.0s |
| 极近停 | 去字幕 MAD<0.15 连续 ≥4 对，或累计 ≥8 对 | — |
| 轻近停 | — | MAD<0.25 连续 ≥4 对（未构成极近停时） |
| 切前/句尾前 0.5s | 连续 ≥4 对极近停 | 连续 ≥8 对轻近停 |
| 开场实声前微动 | 中位 <0.20 | 中位 <0.40，或 >30% 邻帧对 <0.25 |
| 非计划切跳变 | MAD >3.5 或 \|ΔY\| >3.0 | 孤立轻步进：MAD 2.5–3.5 且 ≥1.8×局部中位；或 MAD ≥2.0 且 ≥3×局部中位 |
| 计划切 | 从跳变门豁免 | 句尾到切点留白不在 0.4–0.8s；\|ΔY\| 或任一 \|ΔRGB\| >3 |
| 片尾末两对 | MAD <0.05（clone）或 >3.0（外推跳变） | — |

口型（开场禁无声张嘴、听者闭唇、说完收嘴）、道具倾角与窗棂形制不能由数值判定，工具只按帧号 select=eq(n\,N) 打包拼图，须人工/审片复核。自动自检不替代审片六项打分，PASS 不等于 PASSED。

## 口径说明

- 帧号一律 1-based（f1 = 第 0 帧）；pair “f361→f362” 指第 361 帧到第 362 帧。审片日志里的 0-based 帧号与 1-based 帧号相差 1。
- 自动工具的 RGB MAD 与人工审片日志数值在大幅跳变处基本一致，但在低运动区可能系统性偏低。因此 0.15/0.25 近停计数与人工日志不能直接互换；本工具以“连续 ≥4 对 <0.15 或累计 ≥8 对”判 FAIL，零散单对的轻近停不触发。
