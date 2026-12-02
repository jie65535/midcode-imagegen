# MidCode 图片生成与编辑

通过 [MidCode](https://midcode.cc) 的图像 API 生成图片、编辑图片或使用多张参考图。包含一个兼容 Agent Skills 的 [SKILL.md](SKILL.md) 和一份可独立运行的 Python 脚本。默认使用 Sunburst。

## 安装和配置

1. 将整个 `midcode-imagegen` 目录放入客户端支持的技能目录，保留 `SKILL.md` 和 `scripts/` 的相对位置。也可以直接运行脚本。
2. 准备 Python 3.10 或更新版本。脚本只使用 Python 标准库。
3. 在运行技能的环境中设置环境变量 `MIDCODE_API_KEY`，值为你自己的 MidCode API Key。以下命令将变量设置在当前终端会话中，可在同一终端直接运行脚本或启动客户端。

**PowerShell**

```powershell
$env:MIDCODE_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host 'MidCode API Key' -AsSecureString)).Password
```

**Bash**

```bash
read -rsp 'MidCode API Key: ' MIDCODE_API_KEY
printf '\n'
export MIDCODE_API_KEY
```

## 使用

在客户端可以说「用 MidCode 生成一张竖版熊猫插画，顶部留白」。在终端运行以下命令时，先进入仓库根目录。如果系统提供的是 `python3`，用它替换 `python`。

```sh
python scripts/generate.py generate --prompt "陶瓷熊猫坐在竹林里，顶部留白" --size 1024x1536 --out output/imagegen/panda.png
python scripts/generate.py edit --image input.png --prompt "把背景改为浅灰色，保留主体和光线" --out output/imagegen/panda-edit.png
python scripts/generate.py generate --prompt "从零生成一段蓝球在固定背景上上下弹跳的循环动图" --output-format gif --out output/imagegen/bouncing-ball.gif
```

默认输出到当前目录下的 `output/imagegen/output.png`。使用 `--out-dir output/imagegen` 时，文件名为 `image_1.png`、`image_2.png` 等。用 `--out` 和 `--n 2` 时，在文件名后加 `-1`、`-2`。如需 JPEG、WebP 或 GIF，使用对应的 `--output-format` 和文件扩展名。目标文件已存在时命令会停止，确认需要替换时加 `--force`。

GIF 可以用 `--frame-count` 指定 2–16 帧，用 `--frame-duration-ms` 指定每帧毫秒数。选项省略时使用供应商默认值。遇到 GIF 和静态图混合返回时，脚本按文件内容提取所请求数量的 GIF。

已有动图可用 `edit --image input.gif --output-format gif` 编辑。脚本上传原始 GIF，输出的构图和动作可能由 MidCode 重新生成。

脚本将提示词和编辑所选的图片发往 `https://midcode.cc/v1`，使用 MidCode 账户额度。请求记录只保留参数、状态、可用的请求 ID 和输出文件名。用 `--dry-run` 离线检查参数、本地图片和输出路径，或用 `--help` 查看模型、透明背景和遮罩等选项。

## 许可证

本项目采用 [MIT 许可证](LICENSE)。
