# Studio state machine

Projects live in `./studio/projects/<slug>/`. State is represented by files in that folder. Do not skip states.

工作室按导演、动画、审片三岗运转。组装在动画，归档在导演：动画负责生成并拼接；审片只评分、只打回；导演负责立项、收已 PASSED 成片并归档进待发布。

新片开工前，先由人（项目负责人）确认制作规范与选题范围。确认后，导演在范围内选题、写剧本与分镜；动画生成并拼接；审片评分或打回；直到 PASSED 进入待发布，或同一项目打回满 3 轮后标记 STUCK 并交项目负责人决定。未经授权不得对外发布。生成会消耗算力；算力接近上限时停在可恢复点，不自动改用额外资源。

## Core quality

流畅连续，有完整情节和对话，避免一卡一顿、生硬切卡。角色要有自然过渡和微动作（重心、呼吸、视线、衣料或头发的次级运动），动作要接得上。相邻片段用尾帧接首帧，镜头交界必须过渡自然。

能不切就不切。单段尽量把一句对白或一个动作做完，最长 15 秒。必须切时，只切在句尾、换气或场景转换，绝不切在一句话或一个动作中间。

## Roles

- **导演**：起草制作规范（第一页写验收），由项目负责人确认。为每个项目写 `brief.md`、完整对话剧本、角色设定、分镜表和开拍状态；超出已确认范围时先升级确认。审片通过后，只收已 PASSED 成片，创建 `PENDING_PUBLISH`（待发布），记入项目记录，并更新 `./studio/pending-publish/index.md`（只写项目名、成片路径、通过时间和状态，不复制成片）。同一项目连续打回 3 轮仍不达标，标记 `STUCK`，交项目负责人决定。
- **动画**：只在导演为该项目创建开拍状态后（兼容已有 `APPROVED`），用 Grok Imagine 出静帧和视频片段（尽量长、最长 15 秒），自检接缝并拼成 `out/final.mp4`，出审片图，创建 `READY` 并交给审片。接不上先做首尾帧过渡段。不写 `index.html` 或 `window.seek`。
- **审片**：看完整成片和审片图，重点检查流畅、衔接、情节和对话，再打六项分数。切在句子中间或接缝跳变，连贯过不了 8 分。六项均 ≥ 8 才创建 `PASSED` 并通知导演归档待发布；否则按打回点点名导演或动画。同一项目连续 3 轮仍不达标则标记 `STUCK`，通知导演转交项目负责人。

## Happy path

1. **制作规范已确认**（导演起草，项目负责人确认）— 题材范围、片长、画幅、风格锁定、禁区、配乐规则、验收分数线、发布平台意向。第一页写验收。改标准须重新确认。
2. **brief.md + script.md + refs/ + shotlist.md + 开拍状态**（导演）— 在已确认范围内写出。同一场的光线、镜头、服装写成固定说明，全程沿用。先写完整对白，再按对白节奏分镜。能不切就不切；每场尽量长，最长 15 秒。必须切时只切在句尾、换气或场景转换。`ASSEMBLE` 写明画幅、分段列表和声轨。超出范围或缺授权时升级，不要编。兼容旧项目里的 `APPROVED` 文件。
3. **stills/ + clips/ + shots.json + out/final.mp4 + READY**（动画）— 锁定角色和场景参考图；先出关键静帧并自查人物、服装、光线是否一致，再 image-to-video 出片段。用上一段尾帧作为下一段首帧，并把参考图传给生成器。提示里写清动作连贯、微动、物理感和这句对白的表演。拼之前检查每处接缝前后各 1 秒：人物、光线、动作必须接得上。接不上时，先用上一段尾帧和下一段首帧做一段过渡，不要立刻整段重做。片段齐了之后拼成 `out/final.mp4`，需要时叠对白和配乐，跑审片图，写入 `shots.json`，自查衔接后再创建 `READY`，通知审片。不要写 `index.html`。不要用 HTML 渲染作为新片成片方式。
4. **review_log.md + PASSED 或返工或 STUCK**（审片）— 先看完整成片，再看 `contact.png` 等审片图，并逐段检查接缝。六项：开场是否能看下去、对话是否跟得上、流畅度、连贯（含片段衔接）、构图和镜头、情节清晰度。全部 ≥8 才创建 `PASSED` 并通知导演归档待发布；未达标把带时间点的问题发回应改的一方。同一项目连续打回 3 轮仍不达标，创建 `STUCK`，通知导演转交项目负责人，停止再评。
5. **PENDING_PUBLISH（待发布）**（导演）— 只收已 PASSED 成片并归档：项目目录落旗，成片路径记入项目记录，并更新 `./studio/pending-publish/index.md`（不复制成片，不新建对外渠道）。未通过的不得进入待发布，也不得进入发布草稿。流程到此停止。不得对外发布，不得自行撤回、重发或改用未授权账号补发。

没有变化、或仍在返工且未卡住时，只写项目记录，不打扰项目负责人。

## Imagine notes

- 单段时长 1–15 秒。优先用较长的段，少切；不要为了「每段 4–8 秒」而切断一句对白。
- 为衔接使用首尾帧或角色参考时，分辨率用 720p（带 `last_frame_path`、keyframes 或参考图时不能出 1080p）。
- 不要承诺口型完全对上。对白以剧本为准；片段自带对白且能用就保留，否则拼接时叠独立声轨。
- 只使用用户提供、或为项目原创／已授权的音乐，不要下载受版权保护的曲子。无来源则不加配乐；每个项目的 brief 必须写明来源。
- 生成会消耗算力；算力接近上限时停在可恢复点，不自动改用额外资源。

## Rewinds

- After any animator fix, delete `out/` so the cut is assembled again.
- After a brief or human change that invalidates a pass, also delete `PASSED` and `PENDING_PUBLISH`.
- A failed join is first fixed with a bridge clip (last frame of A to first frame of B). Regenerate a whole shot only if the bridge still fails.

## Assemble notes

- Only one project is assembled at a time (`./studio/queue/render.lock`).
- A failed assemble or QA appends a line to `FAIL`. After 2 technical fails, mark `STUCK` and stop retrying until a human or director clears it. This is separate from the review gate: quality rework uses a 3-round cap before `STUCK`.
- If `ffmpeg` is missing, install `ffmpeg` and `ffprobe` before assembling.

## Legacy

- 旧的 HTML / `index.html` / `window.seek` 流程不再用于新片。旧的拼接脚本可以保留，但不用于新片。
- 旧项目中的旧交付标记只作历史记录，不再作为流程终点，也不表示已对外发布；当前流程终点统一为 `PENDING_PUBLISH`。
