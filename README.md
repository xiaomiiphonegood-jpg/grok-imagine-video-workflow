# Grok Imagine 视频工作流

[![CI](https://github.com/xiaomiiphonegood-jpg/grok-imagine-video-workflow/actions/workflows/ci.yml/badge.svg)](https://github.com/xiaomiiphonegood-jpg/grok-imagine-video-workflow/actions/workflows/ci.yml)

一套用 Grok Imagine 制作连续叙事短片的工作流：导演写剧本和分镜，动画生成并拼接片段，审片按统一标准打分，配合开拍前预检和交审前自动自检两道硬门。仓库包含 6 个 Skill、流程文档、方法论总纲、预检模板和质检脚本。

## 项目定位

- 目标：产出流畅连续、有完整情节和对话的短片，避免一卡一顿的卡片式画面。
- 做法：按岗位拆分流程，用项目目录中的状态文件交接；生成片段尽量长（单段最长 15 秒），相邻片段用尾帧接首帧。
- 边界：流程终点是成片进入「待发布」，对外发布必须由人确认。自动检查只做辅助，不替代审片打分。

## 整体闭环

```mermaid
flowchart LR
    A[导演：brief / 剧本 / 分镜] --> B{开拍前预检<br/>precheck_project.py}
    B -- 不通过 --> A
    B -- 通过，APPROVED --> C[动画：静帧 → 片段 → 接缝检查 → 拼接]
    C --> D{交审前自检<br/>studio_qa.py}
    D -- 不通过 --> C
    D -- 通过，READY --> E[审片：六项打分]
    E -- 任一 < 8，打回 --> A
    E -- 全部 ≥ 8，PASSED --> F[导演：归档待发布<br/>PENDING_PUBLISH]
    G[iterate-workflow：学习 → 规则 → 试验 → 回归] -.更新规则与工具.-> B
    G -.-> D
```

状态顺序：开拍状态 / `APPROVED` → `READY` → `PASSED` → `PENDING_PUBLISH`。同一项目连续 3 轮审片不达标标记 `STUCK`。详见 [docs/STATES.md](docs/STATES.md)。

## 目录结构

```
.
├── README.md
├── LICENSE
├── requirements.txt
├── .gitignore
├── .github/
│   └── workflows/ci.yml
├── examples/
│   └── demo-project/        # 开拍前预检最小示例（纯文本）
├── skills/
│   ├── house-style/SKILL.md
│   ├── direct-film/SKILL.md
│   ├── build-film/SKILL.md
│   ├── render-film/SKILL.md
│   ├── critique-pass/SKILL.md
│   └── iterate-workflow/SKILL.md
├── docs/
│   ├── STATES.md
│   ├── PIPELINE-HANDBOOK.md
│   ├── reusable-checklist.md
│   └── AI-VIDEO-METHODOLOGY.md
├── templates/
│   └── precheck-template.md
└── tools/
    ├── README.md
    ├── precheck_project.py
    ├── studio_qa.py
    ├── run_regression.py
    └── regression-manifest.example.json
```

运行时的项目放在 `./studio/projects/<slug>/`（可自行调整，脚本通过参数指定路径）。项目视频、`projects/`、`pending-publish/`、`regression-out/` 等运行产物不纳入仓库，已写入 `.gitignore`。

## 6 个 Skill 的职责

| Skill | 职责 |
|---|---|
| [house-style](skills/house-style/SKILL.md) | 所有短片共同遵守的画面、衔接、动作和声音规则，以及禁用清单。 |
| [direct-film](skills/direct-film/SKILL.md) | 导演：建立项目，写 brief、完整对话剧本、参考图和分镜，等人确认后再交给动画；成片通过后归档。 |
| [build-film](skills/build-film/SKILL.md) | 动画：在已批准的项目中生成定装静帧和连续片段，做首尾帧衔接和接缝检查。 |
| [render-film](skills/render-film/SKILL.md) | 动画：用 ffmpeg 按顺序拼接片段、混音，生成审片用的联系表和接缝图，创建 `READY`。 |
| [critique-pass](skills/critique-pass/SKILL.md) | 审片：看完整成片和审片图，六项打分；全部 ≥ 8 创建 `PASSED`，否则带时间点打回。 |
| [iterate-workflow](skills/iterate-workflow/SKILL.md) | 迭代：学习外部实践，提炼规则写进清单或脚本，小步试验并量化打分，复盘回写规则与回归集，并设熔断条件。 |

## 文档

- [docs/STATES.md](docs/STATES.md)：状态机、岗位职责和正常流程。
- [docs/PIPELINE-HANDBOOK.md](docs/PIPELINE-HANDBOOK.md)：四段式闭环、硬门命令、熔断规则。
- [docs/reusable-checklist.md](docs/reusable-checklist.md)：30 条可复用检查规则。
- [docs/AI-VIDEO-METHODOLOGY.md](docs/AI-VIDEO-METHODOLOGY.md)：方法论总纲（拆岗与熔断、立项五问与景别分工、光向锁死与接缝避波峰、干轨先检再混底噪、SOP 与质检）。
- [templates/precheck-template.md](templates/precheck-template.md)：开拍前一页式人工核对模板。

## 自动化硬门

| 工具 | 作用 | 通过标准 |
|---|---|---|
| `tools/precheck_project.py` | 开拍前检查项目目录：必需文件、禁用写法、必要声明、对白句数等 | 退出码 0 且 `PASS`；新项目要求 0 FAIL、0 WARN |
| `tools/studio_qa.py` | 交审前检查成片：规格、气口、句数、近停、跳变、片尾，并输出拼图 | 退出码 0（`PASS` / `PASS_WITH_WARN`），且人工复核拼图合格 |
| `tools/run_regression.py` | 修改工具后，按回归清单用已知结论的样本回归，并核对守卫文件 MD5 | 退出码 0，全部样本符合预期 |

```bash
python3 tools/precheck_project.py --project-dir ./studio/projects/<slug>
python3 tools/studio_qa.py --video ./studio/projects/<slug>/out/final.mp4 --out-dir ./studio/projects/<slug>/out/qa-auto [--planned-cuts 180]
python3 tools/run_regression.py --manifest tools/regression-manifest.example.json
```

工具的判定口径和退出码见 [tools/README.md](tools/README.md)。`run_regression.py` 的样本由清单 JSON 指定，路径相对工作室根目录；工作室根目录默认是仓库根目录，可用环境变量 `STUDIO_ROOT` 或 `--studio-root` 指定。

## 快速开始

1. 安装依赖：

   ```bash
   python3 --version          # 需要 Python 3
   ffmpeg -version && ffprobe -version   # studio_qa.py 需要
   pip install -r requirements.txt       # numpy、Pillow
   ```

2. 确认脚本可用：

   ```bash
   python3 tools/precheck_project.py --help
   python3 tools/studio_qa.py --help
   python3 tools/run_regression.py --help
   ```

3. 按 [skills/direct-film](skills/direct-film/SKILL.md) 在 `./studio/projects/<slug>/` 建立项目，填写 [templates/precheck-template.md](templates/precheck-template.md)，运行开拍前预检。
4. 人确认剧本和分镜后，按 build-film 生成片段，按 render-film 拼接。
5. 运行交审前自检并复核拼图，通过后按 critique-pass 审片。
6. 审片通过的成片由导演归档到待发布；是否对外发布由人决定。

不用自己建项目，也可以先用示例项目试跑开拍前预检：

```bash
python3 -B tools/precheck_project.py --project-dir examples/demo-project
```

预期输出 `PASS  examples/demo-project  (FAIL 0, WARN 0)`，退出码 0。示例内容见 [examples/demo-project/README.md](examples/demo-project/README.md)。

## 成片持久归档

**成片持久归档**：审片通过（`PASSED`）并验收通过的成片，应从 `out/final.mp4` 同步复制归档到项目目录下的持久目录 `deliverables/final.mp4`，并核对两者 MD5 一致。`out/`、`build/`、`dist/` 等构建目录在容器或环境更新时常常会被清理，成片只留在这些目录里可能丢失。

## 许可证

MIT，见 [LICENSE](LICENSE)。
