import type { FC } from 'react'
import { useMemo } from 'react'
import { useFrontmatter, useHead, useNav, usePage, usePages, useSite } from '@rspress/core/runtime'
import {
  AUTHOR_NAME,
  SECTION_LABELS,
  SITE_DESCRIPTION,
  SITE_NAME,
  SITE_TAGLINE,
  buildPageJsonLd,
  getRouteUrl,
  getSiteOrigin,
  parseFrontmatterDateIso,
} from '../config/seo'

type MetaTag = { name: string; content: string } | { property: string; content: string }

function concatTitle(title: string, suffix?: string): string {
  if (!suffix) {
    return title
  }

  const trimmedTitle = title.trim()
  const trimmedSuffix = suffix.trim()

  if (!trimmedSuffix.startsWith('-') && !trimmedSuffix.startsWith('|')) {
    return `${trimmedTitle} - ${trimmedSuffix}`
  }

  return `${trimmedTitle} ${trimmedSuffix}`
}

/**
 * 根据当前路由动态输出页面级 SEO meta 标签与结构化 JSON-LD。
 */
export const SeoHead: FC = () => {
  const { page } = usePage()
  const { pages } = usePages()
  const { site } = useSite()
  const { frontmatter } = useFrontmatter()
  const navItems = useNav()

  const isHome = page.pageType === 'home'
  const isDoc = page.pageType === 'doc' || page.pageType === 'doc-wide'
  const is404 = page.pageType === '404'
  const isDraft = frontmatter.draft === true

  const siteOrigin = getSiteOrigin(site.base || '/')
  const pageUrl = is404 ? undefined : getRouteUrl(siteOrigin, page.routePath)
  const mainTitle = site.title || SITE_NAME
  const titleSuffix =
    typeof frontmatter.titleSuffix === 'string' ? frontmatter.titleSuffix : undefined
  const articleTitle =
    (typeof frontmatter.title === 'string' && frontmatter.title) || page.title || SITE_NAME
  const fullTitle = isDoc
    ? concatTitle(articleTitle, titleSuffix || mainTitle)
    : isHome
      ? concatTitle(mainTitle, titleSuffix || SITE_TAGLINE)
      : is404
        ? concatTitle('404', mainTitle)
        : mainTitle
  const description = page.description || site.description || SITE_DESCRIPTION
  const publishedTime = parseFrontmatterDateIso(frontmatter.createdAt)
  const modifiedTime = parseFrontmatterDateIso(frontmatter.updatedAt) ?? publishedTime

  const sectionKey = page.routePath.split('/').filter(Boolean)[0] ?? ''
  const sectionLabel = SECTION_LABELS[sectionKey]
  const sectionUrl = useMemo(() => {
    if (!sectionKey || !sectionLabel) {
      return undefined
    }

    const navItem = navItems.find(
      item => 'link' in item && typeof item.link === 'string' && item.text === sectionLabel
    )

    if (navItem && 'link' in navItem && typeof navItem.link === 'string') {
      return getRouteUrl(siteOrigin, navItem.link)
    }

    const prefix = `/${sectionKey}/`
    const firstSectionPage = pages.find(item => item.routePath.startsWith(prefix))

    return firstSectionPage ? getRouteUrl(siteOrigin, firstSectionPage.routePath) : undefined
  }, [navItems, pages, sectionKey, sectionLabel, siteOrigin])

  const jsonLdScript = useMemo(() => {
    const jsonLd = buildPageJsonLd({
      siteOrigin,
      pageType: page.pageType,
      routePath: page.routePath,
      title: isDoc ? articleTitle : fullTitle,
      description,
      datePublished: publishedTime,
      dateModified: modifiedTime,
      sectionLabel,
      sectionUrl,
    })

    if (!jsonLd) {
      return undefined
    }

    return JSON.stringify(jsonLd).replace(/</g, '\\u003c')
  }, [
    articleTitle,
    description,
    fullTitle,
    isDoc,
    modifiedTime,
    page.pageType,
    page.routePath,
    publishedTime,
    sectionLabel,
    sectionUrl,
    siteOrigin,
  ])

  const metaTags = useMemo<MetaTag[]>(() => {
    const tags: Array<MetaTag | undefined> = [
      {
        name: 'robots',
        content: is404 || isDraft ? 'noindex,follow' : 'index,follow',
      },
      { property: 'og:type', content: isDoc ? 'article' : 'website' },
      pageUrl ? { property: 'og:url', content: pageUrl } : undefined,
      { name: 'twitter:title', content: fullTitle },
      { name: 'twitter:description', content: description },
    ]

    if (isDoc) {
      if (publishedTime) {
        tags.push({
          property: 'article:published_time',
          content: publishedTime,
        })
      }

      if (modifiedTime) {
        tags.push({
          property: 'article:modified_time',
          content: modifiedTime,
        })
      }

      if (sectionLabel) {
        tags.push({ property: 'article:section', content: sectionLabel })
      }

      tags.push({ property: 'article:author', content: AUTHOR_NAME })
    }

    return tags.filter((tag): tag is MetaTag => tag !== undefined)
  }, [
    description,
    fullTitle,
    is404,
    isDoc,
    isDraft,
    modifiedTime,
    pageUrl,
    publishedTime,
    sectionLabel,
  ])

  useHead({
    htmlAttrs: {
      lang: 'zh-CN',
    },
    link: pageUrl ? [{ rel: 'canonical', href: pageUrl }] : [],
    meta: metaTags,
    script: jsonLdScript
      ? [
          {
            key: 'seo-json-ld',
            type: 'application/ld+json',
            innerHTML: jsonLdScript,
          },
        ]
      : [],
  })

  return null
}

SeoHead.displayName = 'SeoHead'
