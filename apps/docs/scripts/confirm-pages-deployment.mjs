import { setTimeout } from 'node:timers/promises'

const MAX_ATTEMPTS = 12
const TERMINAL_FAILURES = ['failure', 'canceled', 'skipped']

/**
 * 轮询 Cloudflare Pages API，确认本次生产环境部署达到 deploy success。
 */
export async function confirmPagesDeployment(
  { accountId, apiToken, projectName, deploymentId, commitSha },
  pollIntervalMs = 5000
) {
  if (![accountId, apiToken, projectName, deploymentId, commitSha].every(Boolean)) {
    throw new Error('Pages credentials, project, deployment ID, and commit SHA are required')
  }

  const [account, project, deployment] = [accountId, projectName, deploymentId].map(
    encodeURIComponent
  )
  const url =
    `https://api.cloudflare.com/client/v4/accounts/${account}/pages/projects/` +
    `${project}/deployments/${deployment}`

  for (let attempt = 1; attempt <= MAX_ATTEMPTS; attempt += 1) {
    const response = await fetch(url, {
      headers: { Authorization: `Bearer ${apiToken}` },
      signal: AbortSignal.timeout(10_000),
    })
    if (!response.ok) {
      throw new Error(`Pages deployment status request failed (HTTP ${response.status})`)
    }

    const { success, result } = await response.json()
    if (!success || !result) {
      throw new Error('Pages API did not return the deployment status')
    }
    if (
      result.environment !== 'production' ||
      result.deployment_trigger?.metadata?.commit_hash !== commitSha
    ) {
      throw new Error('Pages deployment does not match the production release commit')
    }

    const stage = result.latest_stage
    const status = result.is_skipped ? 'skipped' : stage?.status
    if (TERMINAL_FAILURES.includes(status)) {
      throw new Error(`Pages deployment ${deploymentId} ${status}`)
    }
    if (stage?.name === 'deploy' && stage.status === 'success') {
      return
    }
    if (attempt < MAX_ATTEMPTS) {
      await setTimeout(pollIntervalMs)
    }
  }

  throw new Error(
    `Production deployment ${deploymentId} could not be confirmed. Check Pages before retrying.`
  )
}

if (import.meta.main) {
  await confirmPagesDeployment({
    accountId: process.env.CLOUDFLARE_ACCOUNT_ID,
    apiToken: process.env.CLOUDFLARE_API_TOKEN,
    projectName: process.env.PROJECT_NAME,
    deploymentId: process.env.DEPLOYMENT_ID,
    commitSha: process.env.COMMIT_SHA,
  })
}
