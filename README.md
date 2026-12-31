<div align="center">
  <a href="https://youngluo.com">
    <img src="apps/docs/public/og.png" alt="前端边界 — 探索前端架构、全栈工程与 AI Agent 的技术边界" width="760" />
  </a>

  <p>
    <a href="https://youngluo.com">在线阅读</a>
    &nbsp;·&nbsp;
    <a href="https://youngluo.com/rss.xml">RSS 订阅</a>
    &nbsp;·&nbsp;
    <a href="https://youngluo.com/llms.txt">llms.txt</a>
  </p>
</div>

---

## 仓库结构

| 路径                                | 说明                                                                           |
| ----------------------------------- | ------------------------------------------------------------------------------ |
| [`apps/docs/`](apps/docs)           | Rspress 2 文档站点（`@thinking/docs`），涵盖前端架构、全栈工程与 AI Agent 笔记 |
| [`packages/utils/`](packages/utils) | TypeScript 工具函数、数据结构、算法与设计模式实现（`@thinking/utils`）         |
| [`packages/rc/`](packages/rc)       | React 组件库占位包（`@thinking/rc`）                                           |

## 常用命令

```bash
pnpm install        # 安装 workspace 依赖并注册 Lefthook hooks
pnpm docs:dev       # 启动本地文档站（http://localhost:3000/）+ 代码文档 watch
pnpm docs:build     # 生成代码文档并构建 Rspress 静态站点
pnpm test           # 运行全部单元测试
pnpm build          # 构建所有包
pnpm lint           # 运行 oxlint 检查
pnpm fmt            # 使用 oxfmt 格式化代码
pnpm fmt:check      # 检查代码格式
```
