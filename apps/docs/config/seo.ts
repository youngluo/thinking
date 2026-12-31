type HeadItem = string | [string, Record<string, string>]

export const SITE_URL = 'https://youngluo.com'
export const SITE_NAME = '前端边界'
export const SITE_TAGLINE = '前端架构、全栈工程与 AI Agent 技术博客'
export const SITE_DESCRIPTION =
  '前端边界，聚焦前端架构、全栈工程、React、Vue、TypeScript 与 AI Agent 实践。'
export const AUTHOR_NAME = 'Young'
export const AUTHOR_ALTERNATE_NAMES = ['youngluo']
export const AUTHOR_URL = 'https://github.com/youngluo'
export const REPO_URL = 'https://github.com/youngluo/thinking'
export const LOGO_WIDTH = 1200
export const LOGO_HEIGHT = 1200
export const OG_IMAGE_WIDTH = 1200
export const OG_IMAGE_HEIGHT = 630
export const SECTION_LABELS: Record<string, string> = {
  experiences: '前端',
  ai: 'AI',
  code: '代码笔记',
  interview: '面试题',
}

export type SeoConfig = {
  siteHomeUrl: string
  siteOrigin: string
  siteTitle: string
  siteDescription: string
  head: HeadItem[]
}

export type PageJsonLdInput = {
  siteOrigin: string
  pageType: string
  routePath: string
  title: string
  description: string
  datePublished?: string
  dateModified?: string
  sectionLabel?: string
  sectionUrl?: string
}

function safeDecodeSegment(segment: string): string {
  try {
    return decodeURIComponent(segment)
  } catch {
    return segment
  }
}

/**
 * 将路径中的空白字符替换为下划线，生成站点统一路由格式。
 */
export function sanitizeRoutePath(pathname: string): string {
  return pathname.replace(/\s+/g, '_')
}

/**
 * 将内部文档路由转换为对外公开路径。
 */
export function toPublicRoutePath(pathname: string): string {
  return sanitizeRoutePath(pathname)
}

/**
 * 按路径段进行 RFC 3986 百分号编码，避免重复编码。
 */
export function encodeRoutePath(pathname: string): string {
  return pathname
    .split('/')
    .map(segment => (segment ? encodeURIComponent(safeDecodeSegment(segment)) : ''))
    .join('/')
}

export function getSiteOrigin(basePath: string): string {
  const normalizedBase = basePath.startsWith('/') ? basePath : `/${basePath}`

  return `${SITE_URL}${normalizedBase.endsWith('/') ? normalizedBase : `${normalizedBase}/`}`
}

/**
 * 基于站点根地址生成已编码的绝对 URL。
 */
export function getSiteUrl(siteOrigin: string, pathname = ''): string {
  const normalizedOrigin = siteOrigin.endsWith('/') ? siteOrigin : `${siteOrigin}/`
  const encodedPath = encodeRoutePath(toPublicRoutePath(pathname)).replace(/^\//, '')

  return `${normalizedOrigin}${encodedPath}`
}

/**
 * 生成与 Cloudflare Pages clean URLs 一致的页面绝对 URL（不带 `.html` 后缀且已编码）。
 */
export function getRouteUrl(siteOrigin: string, routePath: string): string {
  if (!routePath || routePath === '/' || routePath === '/index' || routePath === '/index.html') {
    return getSiteUrl(siteOrigin)
  }

  const normalizedRoute = routePath.replace(/\/index\.html$/, '/').replace(/\.html$/, '')

  return getSiteUrl(siteOrigin, normalizedRoute)
}

/**
 * 将 frontmatter 中的日期字符串解析为 ISO 8601 字符串（默认按东八区解析）。
 */
export function parseFrontmatterDateIso(value: unknown): string | undefined {
  if (typeof value !== 'string') {
    return undefined
  }

  const trimmed = value.trim()

  if (!trimmed) {
    return undefined
  }

  const hasTimezone = /(?:Z|[+-]\d{2}:\d{2})$/i.test(trimmed)
  const normalized = hasTimezone ? trimmed.replace(' ', 'T') : `${trimmed.replace(' ', 'T')}+08:00`
  const parsed = Date.parse(normalized)

  if (Number.isNaN(parsed)) {
    return undefined
  }

  return new Date(parsed).toISOString()
}

export function createSeoConfig(basePath: string): SeoConfig {
  const siteOrigin = getSiteOrigin(basePath)
  const siteHomeUrl = getSiteUrl(siteOrigin)
  const ogImageUrl = getSiteUrl(siteOrigin, '/og.png')
  const rssUrl = getSiteUrl(siteOrigin, '/rss.xml')

  return {
    siteHomeUrl,
    siteOrigin,
    siteTitle: SITE_NAME,
    siteDescription: SITE_DESCRIPTION,
    head: [
      ['meta', { name: 'author', content: AUTHOR_NAME }],
      ['meta', { name: 'theme-color', content: '#ffffff' }],
      ['meta', { property: 'og:site_name', content: SITE_NAME }],
      ['meta', { property: 'og:locale', content: 'zh_CN' }],
      ['meta', { property: 'og:image', content: ogImageUrl }],
      ['meta', { property: 'og:image:alt', content: SITE_NAME }],
      ['meta', { property: 'og:image:type', content: 'image/png' }],
      ['meta', { property: 'og:image:width', content: String(OG_IMAGE_WIDTH) }],
      ['meta', { property: 'og:image:height', content: String(OG_IMAGE_HEIGHT) }],
      ['meta', { name: 'twitter:card', content: 'summary_large_image' }],
      ['meta', { name: 'twitter:image', content: ogImageUrl }],
      ['meta', { name: 'twitter:image:alt', content: SITE_NAME }],
      [
        'link',
        {
          rel: 'alternate',
          type: 'application/rss+xml',
          title: `${SITE_NAME} RSS`,
          href: rssUrl,
        },
      ],
    ],
  }
}

/**
 * 为首页与文档页生成结构化数据 JSON-LD；404 页面返回 null。
 */
export function buildPageJsonLd(params: PageJsonLdInput): Record<string, unknown> | null {
  const {
    siteOrigin,
    pageType,
    routePath,
    title,
    description,
    datePublished,
    dateModified,
    sectionLabel,
    sectionUrl,
  } = params

  if (pageType === '404') {
    return null
  }

  const siteHomeUrl = getSiteUrl(siteOrigin)
  const logoImageUrl = getSiteUrl(siteOrigin, '/logo.png')
  const ogImageUrl = getSiteUrl(siteOrigin, '/og.png')
  const personId = `${siteHomeUrl}#person`
  const organizationId = `${siteHomeUrl}#organization`
  const websiteId = `${siteHomeUrl}#website`
  const blogId = `${siteHomeUrl}#blog`

  const personNode = {
    '@type': 'Person',
    '@id': personId,
    name: AUTHOR_NAME,
    alternateName: AUTHOR_ALTERNATE_NAMES,
    url: AUTHOR_URL,
    sameAs: [AUTHOR_URL],
  }

  const organizationNode = {
    '@type': 'Organization',
    '@id': organizationId,
    name: SITE_NAME,
    url: siteHomeUrl,
    logo: {
      '@type': 'ImageObject',
      url: logoImageUrl,
      width: LOGO_WIDTH,
      height: LOGO_HEIGHT,
    },
    sameAs: [REPO_URL, AUTHOR_URL],
  }

  const websiteNode = {
    '@type': 'WebSite',
    '@id': websiteId,
    name: SITE_NAME,
    description: SITE_DESCRIPTION,
    url: siteHomeUrl,
    inLanguage: 'zh-CN',
    publisher: {
      '@id': organizationId,
    },
  }

  if (pageType === 'home') {
    return {
      '@context': 'https://schema.org',
      '@graph': [
        personNode,
        organizationNode,
        websiteNode,
        {
          '@type': 'Blog',
          '@id': blogId,
          name: SITE_NAME,
          description: SITE_DESCRIPTION,
          url: siteHomeUrl,
          author: {
            '@id': personId,
          },
          publisher: {
            '@id': organizationId,
          },
          isPartOf: {
            '@id': websiteId,
          },
          inLanguage: 'zh-CN',
        },
      ],
    }
  }

  if (pageType === 'doc' || pageType === 'doc-wide') {
    const pageUrl = getRouteUrl(siteOrigin, routePath)
    const breadcrumbItems: Array<Record<string, unknown>> = [
      {
        '@type': 'ListItem',
        position: 1,
        name: '首页',
        item: siteHomeUrl,
      },
    ]

    if (sectionLabel && sectionUrl && sectionUrl !== pageUrl) {
      breadcrumbItems.push({
        '@type': 'ListItem',
        position: 2,
        name: sectionLabel,
        item: sectionUrl,
      })
    }

    breadcrumbItems.push({
      '@type': 'ListItem',
      position: breadcrumbItems.length + 1,
      name: title,
      item: pageUrl,
    })

    const techArticleNode: Record<string, unknown> = {
      '@type': 'TechArticle',
      '@id': `${pageUrl}#article`,
      headline: title,
      description,
      url: pageUrl,
      mainEntityOfPage: {
        '@type': 'WebPage',
        '@id': pageUrl,
      },
      image: ogImageUrl,
      inLanguage: 'zh-CN',
      author: {
        '@id': personId,
      },
      publisher: {
        '@id': organizationId,
      },
      isPartOf: {
        '@id': blogId,
      },
      ...(sectionLabel ? { articleSection: sectionLabel } : {}),
      ...(datePublished ? { datePublished } : {}),
      ...(dateModified ? { dateModified } : {}),
    }

    return {
      '@context': 'https://schema.org',
      '@graph': [
        personNode,
        organizationNode,
        websiteNode,
        techArticleNode,
        {
          '@type': 'BreadcrumbList',
          itemListElement: breadcrumbItems,
        },
      ],
    }
  }

  return {
    '@context': 'https://schema.org',
    '@graph': [personNode, organizationNode, websiteNode],
  }
}
