---
name: iterate-workflow
description: >-
  Use when improving an AI video workflow: learning from external practices,
  turning lessons into checklist or tool rules, running small controlled experiments
  with scored reviews, and writing results back into rules and a regression set.
---
# iterate-workflow

把「学习外部实践 → 提炼硬规则 → 小步试验并量化打分 → 复盘回写 → 控耗熔断」整理成可重复执行的迭代流程。适用于维护 `docs/reusable-checklist.md`、`docs/PIPELINE-HANDBOOK.md` 和 `tools/` 下的质检脚本。

## 触发条件

- 审片连续出现同类问题，现有清单没有对应规则。
- 读到外部教程或实践，其中有可迁移的做法。
- 修改了 `tools/precheck_project.py` 或 `tools/studio_qa.py`，需要回归确认。
- 准备调整验收标准或流程步骤。

## 输入

- 当前版本的 `docs/reusable-checklist.md`、`docs/STATES.md`、`docs/PIPELINE-HANDBOOK.md`。
- 最近几轮的 `review_log.md`、自动自检报告（`report.md` / `report.json`）。
- 外部学习材料（只提炼通用做法，不照搬平台专属或商业内容）。
- 迭代记录文件（建议 `./studio/iteration-log.md`）。

## 输出

- 更新后的检查清单条目（写明编号、规则、判定方式、来源类型）。
- 必要时更新的质检脚本，以及回归清单 `tools/regression-manifest.json` 中新增的样本。
- 一轮迭代记录：改了什么、试验项目、评分、结论、下一步。

## 步骤

1. **收集**：汇总近期打回原因和外部做法。每条外部做法先判断是否可迁移、是否已验证；未验证的标为「待验证」，不写成规则。
2. **提炼规则**：把问题写成可检查的硬规则，说明适用场景、判定标准（阈值、帧号、文件）和违反时的处理。能由脚本判断的，列出对应的工具检查项。
3. **小步试验**：新建一个试验项目（如 `./studio/projects/demo-project-001/`），一次只验证少量改动。按 `skills/direct-film`、`skills/build-film`、`skills/render-film` 走完生成与拼接。
4. **量化检查**：开拍前运行 `python3 tools/precheck_project.py --project-dir <项目目录>`；交审前运行 `python3 tools/studio_qa.py --video <项目>/out/final.mp4 --out-dir <项目>/out/qa-auto`，记录退出码和报告。
5. **评分**：按 `skills/critique-pass` 的六项打分，六项均 ≥ 8 才算通过。一次列全所有问题，便于下一轮一起改。
6. **复盘回写**：通过的做法固化为清单条目；失败的写明原因。把有代表性的通过、打回和边界成片加入回归清单，作为以后的正负样本。
7. **回归**：修改过工具后运行 `python3 tools/run_regression.py --manifest tools/regression-manifest.json`，确认全部样本符合预期、守卫文件 MD5 无变化。
8. **记录**：在迭代记录中写本轮内容、结果和下一步；规则版本号随清单更新。

## 熔断条件

出现以下任一情况，停止当前迭代，保存现场并写交接：

- 同一项目单轮返工自检连续 2–3 次未通过。
- 同一项目连续 3 轮审片仍未达标（标记 `STUCK`）。
- 连续多轮迭代评分没有提升，需要重新审视规则或验收标准本身。
- 可用算力接近上限；停在可恢复点，不擅自使用额外资源。
- 改动涉及验收标准、对外发布或付费资源：交由项目负责人确认后再继续。

## 约束

- 不把未运行、未看到结果的检查写成通过。
- 不对外发布成片，不新建发布渠道。
- 规则只增补或修正，不删除仍有效的硬门。
