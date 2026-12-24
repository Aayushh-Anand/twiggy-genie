// Discover compatible existing Phase 3 auth routes, without guessing a password
// endpoint or introducing a second authentication implementation.
function resolveSchema(doc, schema) {
  if (!schema?.$ref) return schema || {}
  const prefix = '#/components/schemas/'
  return schema.$ref.startsWith(prefix) ? doc.components?.schemas?.[schema.$ref.slice(prefix.length)] || {} : {}
}
export function discoverLogin(doc) {
  for (const path of ['/api/auth/login', '/api/auth/token', '/auth/login', '/auth/token']) {
    const operation = doc?.paths?.[path]?.post
    const content = operation?.requestBody?.content
    if (!content) continue
    for (const media of ['application/json', 'application/x-www-form-urlencoded']) {
      if (!content[media]) continue
      const schema = resolveSchema(doc, content[media].schema)
      const props = schema.properties || {}
      const username = props.email ? 'email' : props.username ? 'username' : null
      const supported = new Set([username, 'password', 'grant_type', 'scope', 'client_id', 'client_secret'])
      if (!username || !props.password || (schema.required || []).some(k => !supported.has(k))) continue
      return { path, media, username }
    }
  }
  return null
}
export async function loadLogin() {
  try {
    const resp = await fetch('/openapi.json', { cache: 'no-store', redirect: 'error' })
    if (!resp.ok) return null
    return discoverLogin(await resp.json())
  } catch { return null }
}
export async function login(config, identity, password) {
  const values = { [config.username]: identity, password }
  const form = config.media === 'application/x-www-form-urlencoded'
  const body = form ? new URLSearchParams({ ...values, grant_type:'password' }) : JSON.stringify(values)
  let resp
  try {
    resp = await fetch(config.path, {
      method: 'POST', headers: { 'Content-Type': config.media, Accept:'application/json' }, body,
      redirect:'error', cache:'no-store', credentials:'same-origin',
    })
  } catch { throw new Error('Could not reach the sign-in endpoint.') }
  let data = {}
  try { data = await resp.json() } catch {}
  if (!resp.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Sign-in failed. Check your credentials.')
  const token = data.access_token ?? data.token
  if (typeof token !== 'string' || !token) throw new Error('Sign-in did not return a bearer token. Use an existing token instead.')
  return token
}
