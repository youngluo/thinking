# Cover Design

用于为技术文章或开源项目设计、生成和导出封面的 Agent Skill，支持博客头图、公众号二合一封面、OG 分享卡片及自定义尺寸，同时交付**可编辑 SVG 源文件**和**高清无损 PNG**。

## 核心能力

- **按内容选构图**：内置 `pipeline` 分层示意图模板（通过 JSON 配置生成），不适合该模板的题材则按文章内容绘制自定义 SVG。
- **多平台画幅导出**：统一使用 macOS Headless Chrome 2× 超采样（保留原生 `SF Pro Display` + `PingFang SC` 字体渲染）+ `ffmpeg` Lanczos 降采样与轻度锐化，兼顾清晰度与体积。
- **微信公众号二合一专项优化**：将 `2.35:1` 头条封面与 `1:1` 转发 / 次条方图拼成 `2000 × 2883`（576.6 万像素，低于微信 600 万像素二次压缩阈值）长图，中间自动用真实边缘像素延伸出 `32px` 防白缝缓冲带；默认同时输出配套 `1200 × 1600` 独立 `3:4` 贴图封面。
- **默认输出目录**：`~/Documents/covers/`（单图输出 `<slug>-<画幅>.svg/.png`，公众号默认输出 `<slug>-2.35x1.svg`、`<slug>-1x1.svg`、`<slug>-3x4.svg`、`<slug>-wechat.png`、`<slug>-3x4.png`）。

## 支持的画幅与构图

### 平台预设

| 预设 | 输出尺寸 | 比例 | 常见用途 |
| --- | --- | --- | --- |
| `wechat` | `2000 × 2883` + `1200 × 1600` | `2.35:1` + `1:1` + 独立 `3:4` | 微信公众号图文二合一封面及配套 `3:4` 贴图封面（可用 `--no-portrait` 关闭竖图） |
| `16x9` | `1920 × 1080` | `16:9` | 博客头图、掘金、知乎、B 站、YouTube（默认） |
| `og` | `2400 × 1260` | `1.91:1` | Open Graph、X / Twitter、LinkedIn 分享卡片 |
| `2.35x1` | `2000 × 851` | `2.35:1` | 独立超宽横幅 |
| `square` | `1200 × 1200` | `1:1` | 方形分享卡片、小红书方图 |
| `3x4` | `1200 × 1600` | `3:4` | 微信公众号贴图（图片消息）/ 竖版封面、小红书竖图 |
| `custom` | 自定义 | 任意 | 通过 `--width` / `--height` 指定任意尺寸 |

详细像素与缓冲带说明见[平台规范](references/platforms.md)。

### 构图代号

| 代号 | 适用内容 | 实现方式 |
| --- | --- | --- |
| `pipeline` | 执行链路、渲染机制、流水线（左栏标题芯片 + 右栏等距分层图） | JSON 配置驱动（[build_pipeline.py](scripts/build_pipeline.py)） |

其它题材由 Agent 按内容关系绘制自定义 SVG。完整构图与视觉工艺见[设计规范](references/design-spec.md)。

## 在对话中使用

直接给出文章路径（或主题文案）和目标平台即可，也可补充构图代号、配色或输出路径：

- **生成公众号封面**：「给 `apps/docs/xxx.md` 生成一张公众号封面」（默认含 `2.35:1`+`1:1` 二合一与 `3:4` 贴图封面）
- **单独生成 3:4 贴图**：「给这篇文章单独做一张 `3x4` 贴图封面」
- **指定构图代号**：「用 `pipeline` 构图给这篇文章做一张 `16x9` 博客头图」
- **指定配色与目录**：「给这篇文章做一张 OG 分享图，整体偏青绿色，保存到 `./covers/`」
- **已有 SVG 重新导出**：「把 `foo.svg` 导出成 `1600×900` 的高清 PNG」

### 公众号后台上传方法

- **图文封面**：上传生成的 `<slug>-wechat.png` 后，**不要缩放选框，保持全宽**：
  1. **头条封面（`2.35:1`）**：将选框拖到**最顶部**。
  2. **转发 / 次条封面（`1:1`）**：将选框拖到**最底部**。
- **贴图 / 竖版封面**：直接上传 `<slug>-3x4.png`。

## 环境要求

- 仅生成 SVG：Python 3.9+（仅用标准库）
- 导出高清 PNG：macOS、Google Chrome、`ffmpeg`、`sips`

## 目录结构

| 路径 | 说明 |
| --- | --- |
| [SKILL.md](SKILL.md) | Agent 执行说明（构图选择、生成与验收流程） |
| [references/design-spec.md](references/design-spec.md) | 视觉规范、`pipeline` 坐标与 JSON 字段说明 |
| [references/platforms.md](references/platforms.md) | 各平台导出尺寸及微信公众号二合一细节 |
| [scripts/render_cover.py](scripts/render_cover.py) | 统一渲染入口，含 `LAYOUT_BUILDERS` 路由与 2× 导出管线 |
| [scripts/build_pipeline.py](scripts/build_pipeline.py) | `pipeline` 构图 JSON → SVG 生成器 |
| [scripts/cover_paths.py](scripts/cover_paths.py) | `slug` 校验与产物路径规则 |
| [examples/](examples/) | 可运行配置（`frontend-build.json`）及 Chrome / Next.js 示例 SVG |
| [tests/test_cover.py](tests/test_cover.py) | 单元测试与像素级集成测试 |
