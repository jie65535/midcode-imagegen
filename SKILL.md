---
name: midcode-imagegen
description: 用户指定 MidCode 或调用 midcode-imagegen 时，通过 MidCode 的 OpenAI 兼容 API 生成或编辑位图。适用于照片、插画、产品图、透明素材、参考图变体和 GIF 动图。
license: MIT
---

# MidCode 图片生成与编辑

## 判断任务

- 新建图片时，根据用途确定构图、风格和交付尺寸。有参考图时，检查每张图并标明它提供的风格、构图或主体。
- 编辑现有图片时，先查看原图，再明确要改的部分和要保留的主体、位置、光线或构图。多轮编辑时重申关键保留项。
- 项目已有可编辑的 SVG 或代码图形时，沿用对应源文件和工具。需要生成位图素材时使用 MidCode。

## 编写提示词

按需写清用途、主体、场景、风格、构图、光线和限制。内容具体时保留用户的创意选择。图片内文案用引号标出原文，并说明位置。多张输入图按传入顺序编号，说明哪张是编辑目标、参考图或待合成的素材。

## 调用 MidCode

使用本技能目录下的 [scripts/generate.py](scripts/generate.py)。脚本从环境变量 `MIDCODE_API_KEY` 读取密钥，配置步骤见 [README.md](README.md)。无输入图时运行 `generate`。编辑和参考图创作都通过 MidCode 的编辑端点提交，使用 `edit` 并按顺序重复 `--image`。长提示词可存为 UTF-8 文件，用 `--prompt-file` 传入。

以下示例从技能目录运行。项目内使用时，从项目目录调用脚本的实际路径。

```sh
python scripts/generate.py generate --prompt "竹林里的陶瓷熊猫，竖版插画，上方留白" --size 1024x1536 --out output/imagegen/panda.png
python scripts/generate.py edit --image input.png --prompt "把背景改为浅灰色，保留主体的姿态、位置和细节" --out output/imagegen/panda-edit.png
python scripts/generate.py generate --prompt "从零生成一段蓝球在固定背景上上下弹跳的循环动图" --output-format gif --out output/imagegen/bouncing-ball.gif
```

默认生成一张 PNG，模型为 `gpt-image-2.6-sunburst`。用 `--model` 选择其他模型，Flare 的 ID 为 `gpt-image-2.6-flare`。尺寸可用 `auto` 或 `WIDTHxHEIGHT`。透明背景使用 `--background transparent` 和 PNG 或 WebP。遮罩使用与首张参考图同尺寸、带 alpha 的 PNG，透明部分为编辑区域。使用 `--dry-run` 离线查看参数和目标文件，使用 `--help` 查看其他选项。

生成 GIF 时，提示词写清楚动作和循环要求。可用 `--frame-count` 和 `--frame-duration-ms` 指定帧数和每帧时长。MidCode 有时会附带静态图，脚本按实际文件格式提取 GIF。

使用已有 GIF 作参考时，以 `edit --image input.gif --output-format gif` 提交原始动图。MidCode 可能重新生成画幅、动作和时序。用户要求保留原有动作时，检查输出与输入的对应帧和播放时长。

## 保存与检查

- 用户指定位置时，使用 `--out` 写入该路径。项目素材存入项目目录并取一个具体的文件名。CLI 默认路径为 `output/imagegen/output.png`，`--out-dir` 下使用 `image_1.png`、`image_2.png` 等名称。
- 编辑结果优先用独立文件名，如 `panda-edit.png`。需要替换已有文件时使用 `--force`。
- 打开输出检查画面和实际像素，按任务核对文案、透明度、张数和编辑保留项。交付动图前核对实际帧数和播放效果。交付可点击的最终路径，并说明影响使用的偏差。

## 请求异常

请求可能运行数分钟。执行会话仍在运行时继续等待。超时或断连后，先用 `request-*.json` 中的状态和可用的请求 ID 核对站点记录，再决定是否重发，因为原请求可能已经生成并计费。
