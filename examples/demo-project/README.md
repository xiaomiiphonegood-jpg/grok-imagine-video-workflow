# demo-project：开拍前预检最小示例

这是一个原创的通用虚构短片项目，用来演示开拍前自动预检需要哪些文件、文本里要写明哪些声明。项目只有纯文本，没有视频和真实图片。

- 片名：雨夜修表匠
- 片长：15 秒，画幅 16:9
- 人物：修表匠「老周」和来取表的顾客「小满」
- 场景：雨夜街角的修表铺，暖黄台灯

## 文件说明

| 文件 | 作用 |
|---|---|
| `brief.md` | 项目简介：题材、片长、画幅、人物、场景、光线与服装锁定、配乐与资源规则 |
| `script-preprocess.md` | 剧本预处理：AI 难度五问与「人物少、场景少、情节简单」自检 |
| `script.md` | 完整剧本与对白 |
| `shotlist.md` | 分镜表（固定列） |
| `prompt-lock.md` | 提示词锁定：人物、场景、光线、口型硬门 |
| `ASSEMBLE` | 拼接说明：画幅、片段顺序、声轨、交 READY 前的自检硬门 |
| `coordination.md` | 岗位交接与熔断、守卫声明 |
| `开拍状态` | 导演创建的开拍状态文件 |
| `APPROVED` | 人工确认剧本与分镜的记录 |
| `refs/PLACEHOLDER.md` | 参考图目录说明 |
| `refs/scene-lock.png` | 参考图占位文件（纯文本，只为满足「refs/ 内有图片扩展名文件」的检查） |
| `fonts/PLACEHOLDER.md` | 字体目录说明 |
| `fonts/GeistMono-placeholder.ttf` | 字体占位文件（纯文本，不是真实字体，只为满足「fonts/ 内有字体扩展名文件」的检查） |

## 试跑

在仓库根目录运行：

    python3 -B tools/precheck_project.py --project-dir examples/demo-project

预期输出第一行为 `PASS  examples/demo-project  (FAIL 0, WARN 0)`，退出码 0。预检只读项目目录，不带 `--out` 时不写任何文件。

占位文件不能用于真实生成。制作真实项目时，把 `refs/` 换成锁定的人物与场景参考图，把 `fonts/` 换成真实的本地字体文件。
