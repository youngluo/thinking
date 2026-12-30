# 前端边界

聚焦前端架构、全栈工程、React、Vue、TypeScript 与 AI Agent 实践的技术知识库与工具代码库。

在线阅读：[前端边界](https://thinking.youngluo.com)

## 项目结构

| 路径 | 说明 |
| --- | --- |
| `apps/docs/` | Rspress 文档站点（`@thinking/docs`） |
| `packages/utils/` | TypeScript 工具与算法代码库（`@thinking/utils`） |
| `packages/rc/` | React 组件库（`@thinking/rc`） |
| `images/` | 品牌视觉源文件（Logo 等） |

## 技术栈

- **Rspress** - 文档站点
- **Turbo** - monorepo 构建流水线
- **pnpm** - workspace 包管理
- **TypeScript** - 示例代码与工具脚本
- **D2** - 文档图表

## 常用命令

```bash
rtk pnpm test           # 运行全部测试（turbo）
rtk pnpm build          # 构建所有包（turbo）
rtk pnpm docs:dev       # 启动 Rspress 文档开发服务器 + 代码文档 watch
rtk pnpm docs:build     # 生成代码文档并构建 Rspress 站点
```
