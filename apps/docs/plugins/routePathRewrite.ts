import type { RspressPlugin } from '@rspress/core'
import { dirname, extname, isAbsolute, join } from 'path'
import { DOCS_ROOT, getWhitespaceMarkdownFiles, toPublicRoutePath, toRoutePath } from '../utils'

type RoutePathRewriteOptions = {
  includeDraft?: boolean
}

function parseInternalUrl(url: string) {
  const [pathnameWithSearch, hash = ''] = url.split('#')
  const [pathname, search = ''] = pathnameWithSearch.split('?')

  return {
    pathname,
    search: search ? `?${search}` : '',
    hash: hash ? `#${hash}` : '',
  }
}

function isExternalUrl(url: string) {
  return /^[a-z][a-z\d+.-]*:/i.test(url) || url.startsWith('//')
}

function toPublicMarkdownUrl(url: string, filePath: string) {
  if (!url || url.startsWith('#') || isExternalUrl(url)) {
    return url
  }

  const { pathname, search, hash } = parseInternalUrl(url)

  if (!pathname) {
    return url
  }

  if (pathname.endsWith('.md') || pathname.endsWith('.mdx')) {
    const targetFile = isAbsolute(pathname)
      ? join(DOCS_ROOT, pathname)
      : join(dirname(filePath), pathname)

    return `${toPublicRoutePath(toRoutePath(targetFile))}.html${search}${hash}`
  }

  const extension = extname(pathname)
  const suffix = extension ? '' : '.html'

  return `${toPublicRoutePath(pathname)}${suffix}${search}${hash}`
}

export function pluginRoutePathRewrite(options: RoutePathRewriteOptions = {}): RspressPlugin {
  const { includeDraft = process.env.NODE_ENV !== 'production' } = options

  return {
    name: 'plugin-route-path-rewrite',
    routeServiceGenerated(routeService) {
      const isExistRoute = routeService.isExistRoute.bind(routeService)

      routeService.isExistRoute = (link: string) =>
        isExistRoute(link) || isExistRoute(toPublicRoutePath(link))
    },
    markdown: {
      remarkPlugins: [
        () => (tree, file) => {
          const rewrite = (node: { url?: unknown }) => {
            if (typeof node.url === 'string') {
              node.url = toPublicMarkdownUrl(node.url, String(file.path))
            }
          }
          const visit = (node: unknown) => {
            if (!node || typeof node !== 'object') {
              return
            }

            const current = node as {
              type?: unknown
              children?: unknown
              url?: unknown
            }

            if (current.type === 'link' || current.type === 'definition') {
              rewrite(current)
            }

            if (Array.isArray(current.children)) {
              current.children.forEach(visit)
            }
          }

          visit(tree)
        },
      ],
    },
    addPages() {
      return getWhitespaceMarkdownFiles(includeDraft).map(filePath => ({
        routePath: toPublicRoutePath(toRoutePath(filePath)),
        filepath: filePath,
      }))
    },
  }
}
