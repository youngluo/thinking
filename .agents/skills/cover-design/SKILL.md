---
name: cover-design
description: 为技术文章或开源项目设计、生成和调整封面图、头图、Banner、微信公众号二合一封面、3:4 贴图封面及 OG 分享卡片（含「给文章配图」「做封面」等需求），交付可编辑 SVG 和高清 PNG；也可将已有 SVG 按指定平台或尺寸导出。不用于正文插图、D2 架构图或网页 UI。
---

# Cover Design

## 先选构图和画幅

阅读目标文章或项目介绍，提炼读者在缩略图上应当看懂的一句话。优先遵循用户指定的文案、构图代号、风格、尺寸和输出目录。已有 SVG 只需重新导出时，直接进入渲染步骤。

| 代号 | 适用内容 | 构图结构 | 实现方式 |
| --- | --- | --- | --- |
| `pipeline` | 执行链路、渲染机制、流水线 | 左侧标题与概念芯片，右侧分层示意图 | JSON 生成器（`build_pipeline.py`） |

不适合内置模板的题材直接按内容关系自定义 SVG 构图。默认博客头图用 `16x9`，公众号用 `wechat`（默认同时输出 `2.35:1`+`1:1` 二合一封面和独立 `3:4` 贴图封面，可用 `--no-portrait` 仅输出二合一），独立 `3:4` 贴图/竖版封面用 `3x4`，分享卡片用 `og`。方图用 `square`，独立超宽图用 `2.35x1`。指定其他尺寸时按目标比例绘制 SVG，用 `custom`。尺寸与裁剪方式见[平台规范](references/platforms.md)。

## 准备素材

- **`pipeline` 分层构图**。参考[可运行配置](examples/frontend-build.json)与[设计规范](references/design-spec.md)。按主题选择配色和标志，使用简短双行标题、3–4 个概念芯片和 3–5 个真实阶段。每层画出有语义的微缩图，省略素材生成的虚线占位框仅供排版预览。配置中的文件路径相对 JSON 所在目录。
- **自定义 SVG 构图**。须先遵守[设计规范](references/design-spec.md)中的通用视觉禁令（禁止顶部装饰色条、背景装饰圆圈/径向光斑、无意义分割线）。保留清晰的文字层级和对比度，按画幅独立排版。微信需要横版和方版两份源文件，如需配套 `3:4` 贴图另备一份竖版源文件。使用自包含的 SVG，明确 `viewBox`，内嵌所需图像与样式。渲染器将各 SVG 作为独立图片加载，避免依赖外部文件、脚本或跨图引用。

## 生成与验收

在 macOS 使用 Google Chrome、Python 3.9+、ffmpeg 和 sips。以仓库根目录为起点，在本次任务的独立临时目录中工作。以下命令演示公众号封面，实际使用时换成当前文章的配置。

```bash
skill=.agents/skills/cover-design
work=$(rtk mktemp -d)
rtk python3 -B "$skill/scripts/render_cover.py" --preset wechat \
  --spec "$skill/examples/frontend-build.json" --work-dir "$work" \
  --out-dir "$work/out" --inspect-dir "$work/qa"
```

`--spec` 自动按预设构图并交付 SVG。手写单图改用 `--svg 文件 --copy-svgs`，微信改用 `--top 横版文件 --square 方版文件 --copy-svgs`（需配套贴图时追加 `--portrait 竖版文件`）。同一篇文章导出多个比例时保持相同的 `--slug`，每个比例独立渲染。若 Chrome 受限，用同一 `--work-dir` 分三步执行并仅对 `chrome` 步骤申请所需权限：`--step prepare`（带输入与 `--preset`）→ `--step chrome` → `--step finalize --out-dir "$work/out" --inspect-dir "$work/qa"`（改输入或尺寸后需重跑 `prepare`）。

1. 检查命令警告、成品尺寸和全图，确认标题、图形、阴影完整，缩略图下可读，且未引入禁用装饰（顶部装饰色条、背景装饰圆圈或径向光斑）。出现文字越界时缩短文案或调整字号再生成。
2. 用当前环境的图片查看工具检查 `detail-crop.png`。若有锐化白边，用同一工作目录重跑 `finalize` 并加 `--unsharp 0`。改动设计或尺寸后重新执行整套渲染。
3. 微信另查 `seam-crop.png`，上下图各自的边缘应延伸到缓冲带内。两图底色可以不同。确认没有额外白缝、拉伸或断层。若同时生成了 `3:4` 贴图（`<slug>-3x4.png`），一并检查全图与 `portrait-detail-crop.png`，确认上下结构均衡、无裁切和锐化白边。
4. 验收后将本次生成的 SVG 和 PNG 复制到用户指定目录，默认 `~/Documents/covers/`。确认文件完整后只清理本次创建的临时目录。交付文件链接、尺寸与体积。微信附上传说明：图文封面上传 `<slug>-wechat.png`（保持全宽，横版选框拉到最顶，方版选框拉到最底），贴图/竖版封面直接上传 `<slug>-3x4.png`。
