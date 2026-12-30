import type { RspressPlugin } from '@rspress/core'
import { mkdir, writeFile } from 'node:fs/promises'
import { isAbsolute, join } from 'node:path'
import { SECTION_LABELS, getRouteUrl, getSiteUrl, parseFrontmatterDateIso } from '../config/seo'

const ARTICLE_ROUTE_PREFIXES = ['/experiences/', '/ai/'] as const
const RSS_ITEM_LIMIT = 30

export type SeoPageEntry = {
  routePath: string
  loc: string
  title: string
  description: string
  publishedIso?: string
  modifiedIso?: string
  sectionLabel?: string
  isArticle: boolean
}

export type SeoAssetsPluginOptions = {
  siteOrigin: string
  siteTitle: string
  siteDescription: string
}

function escapeXml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&apos;')
}

function getLatestIso(entries: SeoPageEntry[]): string | undefined {
  let latestMs = Number.NEGATIVE_INFINITY
  let latestIso: string | undefined

  for (const entry of entries) {
    const candidate = entry.modifiedIso ?? entry.publishedIso

    if (!candidate) {
      continue
    }

    const ms = Date.parse(candidate)

    if (!Number.isNaN(ms) && ms > latestMs) {
      latestMs = ms
      latestIso = candidate
    }
  }

  return latestIso
}

function sortSitemapEntries(entries: SeoPageEntry[]): SeoPageEntry[] {
  return [...entries].sort((a, b) => {
    if (a.routePath === '/') {
      return -1
    }

    if (b.routePath === '/') {
      return 1
    }

    if (a.isArticle !== b.isArticle) {
      return a.isArticle ? -1 : 1
    }

    const aTime = a.modifiedIso ? Date.parse(a.modifiedIso) : 0
    const bTime = b.modifiedIso ? Date.parse(b.modifiedIso) : 0

    if (aTime !== bTime) {
      return bTime - aTime
    }

    return a.routePath.localeCompare(b.routePath, 'zh-CN')
  })
}

/**
 * 生成符合 Sitemap 0.9 协议的 XML 字符串。
 */
export function generateSitemapXml(entries: SeoPageEntry[]): string {
  const sortedEntries = sortSitemapEntries(entries)
  const latestArticleIso = getLatestIso(sortedEntries.filter(entry => entry.isArticle))

  const urlNodes = sortedEntries.map(entry => {
    const isHome = entry.routePath === '/'
    const lastmod = isHome ? latestArticleIso : entry.modifiedIso
    const changefreq = isHome ? 'weekly' : 'monthly'
    const priority = isHome ? '1.0' : entry.isArticle ? '0.8' : '0.5'
    const parts = [`<loc>${escapeXml(entry.loc)}</loc>`]

    if (lastmod) {
      parts.push(`<lastmod>${escapeXml(lastmod)}</lastmod>`)
    }

    parts.push(`<changefreq>${changefreq}</changefreq>`)
    parts.push(`<priority>${priority}</priority>`)

    return `<url>${parts.join('')}</url>`
  })

  return `<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">${urlNodes.join('')}</urlset>`
}

/**
 * 生成 RSS 2.0 Feed XML 字符串。
 */
export function generateRssXml(entries: SeoPageEntry[], options: SeoAssetsPluginOptions): string {
  const { siteOrigin, siteTitle, siteDescription } = options
  const siteHomeUrl = getSiteUrl(siteOrigin)
  const rssUrl = getSiteUrl(siteOrigin, '/rss.xml')
  const articles = entries
    .filter(
      (entry): entry is SeoPageEntry & { publishedIso: string } =>
        entry.isArticle && Boolean(entry.publishedIso)
    )
    .sort((a, b) => Date.parse(b.publishedIso) - Date.parse(a.publishedIso))
    .slice(0, RSS_ITEM_LIMIT)

  const latestIso = getLatestIso(articles)
  const lastBuildDate = latestIso ? new Date(latestIso).toUTCString() : undefined

  const itemNodes = articles.map(article => {
    const parts = [
      `<title>${escapeXml(article.title)}</title>`,
      `<link>${escapeXml(article.loc)}</link>`,
      `<guid isPermaLink="true">${escapeXml(article.loc)}</guid>`,
      `<pubDate>${escapeXml(new Date(article.publishedIso).toUTCString())}</pubDate>`,
      `<description>${escapeXml(article.description)}</description>`,
    ]

    if (article.sectionLabel) {
      parts.push(`<category>${escapeXml(article.sectionLabel)}</category>`)
    }

    return `<item>${parts.join('')}</item>`
  })

  const channelParts = [
    `<title>${escapeXml(siteTitle)}</title>`,
    `<link>${escapeXml(siteHomeUrl)}</link>`,
    `<description>${escapeXml(siteDescription)}</description>`,
    `<language>zh-CN</language>`,
    `<atom:link href="${escapeXml(rssUrl)}" rel="self" type="application/rss+xml" />`,
    ...(lastBuildDate ? [`<lastBuildDate>${escapeXml(lastBuildDate)}</lastBuildDate>`] : []),
    ...itemNodes,
  ]

  return `<?xml version="1.0" encoding="UTF-8"?><rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>${channelParts.join('')}</channel></rss>`
}

/**
 * 生产构建时生成与 Canonical 一致的 sitemap.xml 与 rss.xml。
 */
export function pluginSeoAssets(options: SeoAssetsPluginOptions): RspressPlugin {
  const { siteOrigin, siteTitle, siteDescription } = options
  const pageMap = new Map<string, SeoPageEntry>()

  return {
    name: 'plugin-seo-assets',
    beforeBuild() {
      pageMap.clear()
    },
    extendPageData(pageData, isProd) {
      if (!isProd) {
        return
      }

      const routePath = pageData.routePath
      const frontmatter = pageData.frontmatter ?? {}

      if (routePath === '/404' || frontmatter.draft === true) {
        return
      }

      if (pageMap.has(routePath)) {
        return
      }

      const sectionKey = routePath.split('/').filter(Boolean)[0] ?? ''
      const publishedIso = parseFrontmatterDateIso(frontmatter.createdAt)
      const modifiedIso = parseFrontmatterDateIso(frontmatter.updatedAt) ?? publishedIso
      const title =
        (typeof frontmatter.title === 'string' && frontmatter.title) || pageData.title || siteTitle
      const description = pageData.description || siteDescription
      const isArticle = ARTICLE_ROUTE_PREFIXES.some(prefix => routePath.startsWith(prefix))

      pageMap.set(routePath, {
        routePath,
        loc: getRouteUrl(siteOrigin, routePath),
        title,
        description,
        publishedIso,
        modifiedIso,
        sectionLabel: SECTION_LABELS[sectionKey],
        isArticle,
      })
    },
    async afterBuild(config, isProd) {
      if (!isProd) {
        return
      }

      const distPathConfig = config.builderConfig?.output?.distPath
      const distPathRoot =
        typeof distPathConfig === 'string' ? distPathConfig : distPathConfig?.root
      const configOutDir = config.outDir || distPathRoot || 'doc_build'
      const baseDir =
        typeof config.root === 'string' && isAbsolute(config.root) ? config.root : process.cwd()
      const outputDir = isAbsolute(configOutDir) ? configOutDir : join(baseDir, configOutDir)
      const entries = Array.from(pageMap.values())

      await mkdir(outputDir, { recursive: true })
      await Promise.all([
        writeFile(join(outputDir, 'sitemap.xml'), generateSitemapXml(entries)),
        writeFile(join(outputDir, 'rss.xml'), generateRssXml(entries, options)),
      ])
    },
  }
}
