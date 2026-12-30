import type { FC } from 'react'
import { useEffect, useMemo, useState } from 'react'
import { NoSSR, isProduction, useNav, usePages, withBase } from '@rspress/core/runtime'
import { SearchPanel } from '@rspress/core/theme'
import './index.css'

type LatestArticle = {
  title: string
  href: string
  category: string
  createdAt: string
  dateTime: string
  createdAtMs: number
  isDraft: boolean
}

const CURRENT_YEAR = new Date().getFullYear()
const CREATED_AT_TIMEZONE = '+08:00'
const LATEST_ARTICLE_LIMIT = 12
const ARTICLE_ROUTE_PREFIXES = ['/experiences/', '/ai/'] as const
const ARTICLE_SECTION_LABELS: Record<string, string> = {
  experiences: '前端',
  ai: 'AI',
}

function compareDesc(a: string, b: string) {
  if (a === b) {
    return 0
  }

  return a > b ? -1 : 1
}

function getCreatedAtMeta(createdAt: unknown) {
  if (typeof createdAt !== 'string') {
    return undefined
  }

  const createdAtMs = Date.parse(`${createdAt.replace(' ', 'T')}${CREATED_AT_TIMEZONE}`)

  if (Number.isNaN(createdAtMs)) {
    return undefined
  }

  return {
    createdAt: createdAt.split(' ')[0] ?? createdAt,
    dateTime: new Date(createdAtMs).toISOString(),
    createdAtMs,
  }
}

function getArticleCategory(routePath: string) {
  const segments = routePath.split('/').filter(Boolean)
  const section = segments[0] ?? ''
  const sectionLabel = ARTICLE_SECTION_LABELS[section] ?? section

  if (segments.length >= 3 && segments[1]) {
    const groupLabel = segments[1].replace(/_/g, ' ')
    return `${sectionLabel} · ${groupLabel}`
  }

  return sectionLabel
}

export const HomePage: FC = () => {
  const { pages } = usePages()
  const navItems = useNav()
  const showDraftBadge = !isProduction()
  const [isSearchOpen, setIsSearchOpen] = useState(false)

  useEffect(() => {
    let rafId: number | undefined

    const onKeyDown = (event: KeyboardEvent) => {
      if (
        isSearchOpen ||
        rafId !== undefined ||
        event.key !== '/' ||
        event.metaKey ||
        event.ctrlKey ||
        event.altKey
      ) {
        return
      }

      const target = event.target as HTMLElement | null
      const tagName = target?.tagName

      if (
        tagName === 'INPUT' ||
        tagName === 'TEXTAREA' ||
        tagName === 'SELECT' ||
        target?.isContentEditable
      ) {
        return
      }

      event.preventDefault()
      rafId = window.requestAnimationFrame(() => {
        rafId = undefined
        setIsSearchOpen(true)
      })
    }

    window.addEventListener('keydown', onKeyDown)

    return () => {
      window.removeEventListener('keydown', onKeyDown)
      if (rafId !== undefined) {
        window.cancelAnimationFrame(rafId)
      }
    }
  }, [isSearchOpen])

  const blogHref = useMemo(() => {
    const firstInternalNav = navItems.find(
      item => 'link' in item && typeof item.link === 'string' && item.link.startsWith('/')
    )

    if (
      firstInternalNav &&
      'link' in firstInternalNav &&
      typeof firstInternalNav.link === 'string'
    ) {
      const normalized =
        firstInternalNav.link.endsWith('.html') || firstInternalNav.link.endsWith('/')
          ? firstInternalNav.link
          : `${firstInternalNav.link}.html`

      return withBase(normalized)
    }

    const firstExperiencePage = pages.find(page => page.routePath.startsWith('/experiences/'))

    if (firstExperiencePage) {
      return withBase(`${firstExperiencePage.routePath}.html`)
    }

    return withBase('/experiences/架构/如何理解前端架构.html')
  }, [navItems, pages])

  const latestArticles = useMemo(() => {
    return pages
      .filter(page => ARTICLE_ROUTE_PREFIXES.some(prefix => page.routePath.startsWith(prefix)))
      .map(page => {
        const createdAt = getCreatedAtMeta(page.frontmatter.createdAt)

        if (!createdAt) {
          return undefined
        }

        return {
          title: page.title,
          href: withBase(`${page.routePath}.html`),
          category: getArticleCategory(page.routePath),
          isDraft: showDraftBadge && page.frontmatter.draft === true,
          ...createdAt,
        }
      })
      .filter((page): page is LatestArticle => page !== undefined)
      .sort((a, b) => {
        if (a.createdAtMs !== b.createdAtMs) {
          return b.createdAtMs - a.createdAtMs
        }

        return compareDesc(a.href, b.href)
      })
      .slice(0, LATEST_ARTICLE_LIMIT)
  }, [pages, showDraftBadge])

  return (
    <main className="thinking-home">
      <div className="thinking-home__inner">
        <header className="thinking-home__header">
          <div className="thinking-home__masthead">
            <div className="thinking-home__identity">
              <div className="thinking-home__brand">
                <img
                  className="thinking-home__logo"
                  src={withBase('/logo.svg')}
                  alt=""
                  width={36}
                  height={36}
                />
                <h1 className="thinking-home__eyebrow">前端边界</h1>
              </div>
              <p className="thinking-home__intro">探索前端架构、全栈工程与 AI Agent 的技术边界。</p>
            </div>
            <nav className="thinking-home__links" aria-label="常用入口">
              <a href={blogHref}>Blog</a>
              <a href="https://github.com/youngluo" target="_blank" rel="noopener noreferrer">
                GitHub
              </a>
              <a href={withBase('/rss.xml')}>RSS</a>
            </nav>
          </div>
        </header>

        <section className="thinking-home__panel" aria-labelledby="thinking-home-latest-title">
          <h2 className="thinking-home__panel-title" id="thinking-home-latest-title">
            最新文章
          </h2>
          <ol className="thinking-home__latest-list">
            {latestArticles.map(article => (
              <li key={article.href}>
                <a className="thinking-home__latest-link" href={article.href}>
                  <div className="thinking-home__latest-meta">
                    <time className="thinking-home__latest-date" dateTime={article.dateTime}>
                      {article.createdAt}
                    </time>
                    {article.category && (
                      <span className="thinking-home__latest-category">{article.category}</span>
                    )}
                    {article.isDraft && <span className="thinking-home__latest-draft">草稿</span>}
                  </div>
                  <span className="thinking-home__latest-title" title={article.title}>
                    {article.title}
                  </span>
                </a>
              </li>
            ))}
          </ol>
        </section>

        <footer className="thinking-home__footer">
          <span>© {CURRENT_YEAR} 前端边界</span>
        </footer>
      </div>
      <NoSSR>
        <SearchPanel focused={isSearchOpen} setFocused={setIsSearchOpen} />
      </NoSSR>
    </main>
  )
}

HomePage.displayName = 'HomePage'
