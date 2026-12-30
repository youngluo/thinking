import type { D2PreRenderOptions } from './plugins/d2PreRender'
import { dirname, join } from 'path'
import { fileURLToPath } from 'url'
import { pluginNodePolyfill } from '@rsbuild/plugin-node-polyfill'
import { defineConfig } from '@rspress/core'
import { transformerNotationErrorLevel } from '@shikijs/transformers'
import { config as loadEnv } from 'dotenv'
import { createSeoConfig } from './config/seo'
import { d2PreRenderPlugin } from './plugins/d2PreRender'
import { pluginImageZoom } from './plugins/imageZoom'
import { pluginRoutePathRewrite } from './plugins/routePathRewrite'
import { pluginSeoAssets } from './plugins/seoAssets'
import {
  AI_PATH,
  CODE_PATH,
  EXPERIENCES_PATH,
  INTERVIEW_PATH,
  getDraftMarkdownExcludePaths,
  getFirstLink,
  getGeneratedSidebar,
  getWhitespaceMarkdownExcludePaths,
} from './utils'

const CONFIG_DIR = dirname(fileURLToPath(import.meta.url))

loadEnv({ path: join(CONFIG_DIR, '.env.local') })

const IS_PROD = process.env.NODE_ENV === 'production'
const BASE_PATH = IS_PROD ? '/' : '/thinking/'
const SEO = createSeoConfig(BASE_PATH)
const UMAMI_SCRIPT_URL = process.env.DOCS_UMAMI_SCRIPT_URL
const UMAMI_WEBSITE_ID = process.env.DOCS_UMAMI_WEBSITE_ID
const INCLUDE_DRAFT = !IS_PROD
const SIDEBAR_GROUP_ORDERS: Record<string, string[]> = {
  [EXPERIENCES_PATH]: [
    '架构',
    '微前端',
    '多端',
    '构建工具',
    'React',
    'Vue',
    'BFF',
    '性能优化与监控',
  ],
  [AI_PATH]: ['AI 工程', 'Agent', 'Pi Agent', 'DeepSeek Harness'],
  [CODE_PATH]: ['算法', '设计模式', '数据结构', '函数式', '工具函数'],
}

const d2PreRenderOptions: D2PreRenderOptions = {
  prelude: `
  vars: {
    d2-config: {
      theme-overrides: {
        B1: "#333"
        B2: "#333"
        N4: "#E2E3F5"
      }
    }
  }


  ***.style.stroke-width: 1
  (*** -> ***)[*]: {
    style.stroke-width: 2
  }
  `,
}

const experiences = getGeneratedSidebar(EXPERIENCES_PATH, SIDEBAR_GROUP_ORDERS, {
  includeDraft: INCLUDE_DRAFT,
})
const ai = getGeneratedSidebar(AI_PATH, SIDEBAR_GROUP_ORDERS, {
  includeDraft: INCLUDE_DRAFT,
})
const code = getGeneratedSidebar(CODE_PATH, SIDEBAR_GROUP_ORDERS, {
  includeDraft: INCLUDE_DRAFT,
})
const interview = getGeneratedSidebar(INTERVIEW_PATH, SIDEBAR_GROUP_ORDERS, {
  includeDraft: INCLUDE_DRAFT,
})

export default defineConfig({
  root: '.',
  base: BASE_PATH,
  lang: 'zh',
  title: SEO.siteTitle,
  description: SEO.siteDescription,
  llms: true,
  icon: '/logo.svg',
  logo: '/logo.svg',
  logoText: SEO.siteTitle,
  head: [
    ...SEO.head,
    ...(UMAMI_SCRIPT_URL && UMAMI_WEBSITE_ID
      ? [`<script defer src="${UMAMI_SCRIPT_URL}" data-website-id="${UMAMI_WEBSITE_ID}"></script>`]
      : []),
  ],
  route: {
    exclude: [
      'components/**',
      'config/**',
      'doc_build/**',
      'plugins/**',
      'public/**',
      'rspress.config.ts',
      'scripts/**',
      'theme/**',
      'utils.ts',
      ...(IS_PROD ? ['code/**', 'interview/**'] : []),
      ...(IS_PROD ? getDraftMarkdownExcludePaths() : []),
      ...getWhitespaceMarkdownExcludePaths(INCLUDE_DRAFT),
    ],
  },
  themeConfig: {
    nav: [
      {
        text: '前端',
        link: getFirstLink(experiences),
        activeMatch: '^/experiences/',
      },
      { text: 'AI', link: getFirstLink(ai), activeMatch: '^/ai/' },
      ...(IS_PROD
        ? []
        : [
            {
              text: '代码笔记',
              link: getFirstLink(code),
              activeMatch: '^/code/',
            },
          ]),
      ...(IS_PROD
        ? []
        : [
            {
              text: '面试题',
              link: getFirstLink(interview),
              activeMatch: '^/interview/',
            },
          ]),
    ],
    socialLinks: [
      {
        icon: 'github',
        mode: 'link',
        content: 'https://github.com/youngluo/thinking',
      },
    ],
    sidebar: {
      '/experiences/': experiences,
      '/ai/': ai,
      ...(IS_PROD ? {} : { '/code/': code }),
      ...(IS_PROD ? {} : { '/interview/': interview }),
    },
    lastUpdated: true,
    llmsUI: false,
  },
  builderConfig: {
    plugins: [pluginNodePolyfill()],
    source: {
      define: {
        'process.env.DOCS_GISCUS_REPO': JSON.stringify(process.env.DOCS_GISCUS_REPO ?? ''),
        'process.env.DOCS_GISCUS_REPO_ID': JSON.stringify(process.env.DOCS_GISCUS_REPO_ID ?? ''),
        'process.env.DOCS_GISCUS_CATEGORY': JSON.stringify(process.env.DOCS_GISCUS_CATEGORY ?? ''),
        'process.env.DOCS_GISCUS_CATEGORY_ID': JSON.stringify(
          process.env.DOCS_GISCUS_CATEGORY_ID ?? ''
        ),
      },
    },
    ...(IS_PROD ? { performance: { buildCache: false } } : {}),
    dev: {
      lazyCompilation: false,
    },
  },
  plugins: [
    pluginSeoAssets({
      siteOrigin: SEO.siteOrigin,
      siteTitle: SEO.siteTitle,
      siteDescription: SEO.siteDescription,
    }),
    pluginRoutePathRewrite({ includeDraft: INCLUDE_DRAFT }),
    pluginImageZoom({
      selector: '.rspress-doc .d2-diagram > svg',
    }),
    d2PreRenderPlugin(d2PreRenderOptions),
  ],
  markdown: {
    shiki: {
      transformers: [transformerNotationErrorLevel()],
    },
  },
  mediumZoom: false,
})
