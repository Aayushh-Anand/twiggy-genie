export class ApiError extends Error {
  constructor(message, status = 0) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}
function safeDetail(payload, fallback) {
  const detail = payload?.detail ?? payload?.message
  if (typeof detail === 'string') return detail.slice(0, 500)
  if (Array.isArray(detail)) return detail.map(x => x?.msg).filter(Boolean).join('; ').slice(0, 500) || fallback
  return fallback
}
function headers(token, body) {
  return {
    Accept: 'application/json',
    ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
    ...(token ? { Authorization: 'Bearer ' + token } : {}),
  }
}
export async function request(path, { token, invite, method = 'GET', body, signal } = {}) {
  let response
  try {
    response = await fetch(path, {
      method, headers: {...headers(token, body), ...(invite?{'X-Group-Invite':invite}:{})}, body: body === undefined ? undefined : JSON.stringify(body),
      signal, cache: 'no-store', credentials: 'same-origin', redirect: 'error',
    })
  } catch (e) {
    if (e.name === 'AbortError') throw e
    throw new ApiError('Could not reach the API. Check that the backend is running.')
  }
  let data = null
  if (response.status !== 204) {
    try { data = await response.json() } catch { /* do not expose raw HTML/errors */ }
  }
  if (!response.ok) throw new ApiError(method + ' ' + path + ': ' + safeDetail(data, 'Request failed (' + response.status + ').'), response.status)
  if (response.status !== 204 && data === null) throw new ApiError('The server did not return valid JSON.')
  return data
}

function catalogPath(path, query, offset, cuisine) {
  const params = new URLSearchParams({offset:String(offset)})
  if (query?.trim()) params.set('query',query.trim())
  if (cuisine?.trim()) params.set('cuisine',cuisine.trim())
  return path+'?'+params.toString()
}

export const api = {
  suggestions: (token,weather=false,signal) => request('/api/ui/suggestions?weather='+String(weather),{token,signal}),
  groupStatus: (token,signal) => request('/api/group/host',{token,signal}),
  createGroup: token => request('/api/group/host',{token,method:'POST'}),
  revokeGroup: token => request('/api/group/host',{token,method:'DELETE'}),
  guestState: (invite,signal) => request('/api/group/guest',{invite,signal}),
  guestRestaurants: (invite,query,offset=0,signal) => request(catalogPath('/api/group/guest/restaurants',query,offset),{invite,signal}),
  guestMenu: (invite,id,query,offset=0,signal) => request(catalogPath('/api/group/guest/restaurants/'+encodeURIComponent(id)+'/menu',query,offset),{invite,signal}),
  guestAdd: (invite,dish_id,quantity,expected_version) => request('/api/group/guest/items',{invite,method:'POST',body:{dish_id,quantity,expected_version}}),
  restaurants: (token,query,filter,offset=0,signal) => request(catalogPath('/api/ui/restaurants',query,offset,filter),{token,signal}),
  menu: (token,id,query,offset=0,signal) => request(catalogPath('/api/ui/restaurants/'+encodeURIComponent(id)+'/menu',query,offset),{token,signal}),
  saveProfile: (token,data) => request('/api/ui/profile',{token,method:'PUT',body:data}),
  add: (token,dish_id,quantity,expected_version) => request('/api/ui/cart/items',{token,method:'POST',body:{dish_id,quantity,expected_version}}),
  preview: (token,expected_version) => request('/api/ui/checkout/preview',{token,method:'POST',body:{expected_version}}),
  confirm: (token,confirmation_id,expected_version) => request('/api/ui/checkout/confirm',{token,method:'POST',body:{confirmation_id,expected_version}}),
  decline: (token,confirmation_id) => request('/api/ui/checkout/decline',{token,method:'POST',body:{confirmation_id}}),
  track: (token,id) => request('/api/ui/orders/'+encodeURIComponent(id),{token}),
  cancelOrder: (token,id) => request('/api/ui/orders/'+encodeURIComponent(id)+'/cancel',{token,method:'POST'}),
  demo: (profile, signal) => request('/api/eval/token', { method: 'POST', body: profile, signal }),
  snapshot: (token, signal) => request('/api/ui/snapshot', { token, signal }),
  orders: (token, signal) => request('/api/ui/orders', { token, signal }),
  conversation: (token, signal) => request('/api/genie/conversation', { token, signal }),
  reset: token => request('/api/genie/conversation', { token, method: 'DELETE' }),
  update: (token, id, quantity, version) => request('/api/ui/cart/items/' + encodeURIComponent(id), {
    token, method: 'PATCH', body: { quantity, expected_version: version },
  }),
  remove: (token, id, version) => request('/api/ui/cart/items/' + encodeURIComponent(id) + '?expected_version=' + version,
    { token, method: 'DELETE' }),
  clear: (token, version) => request('/api/ui/cart?expected_version=' + version, { token, method: 'DELETE' }),
}

// SSE parser for POST fetch streams, including arbitrary chunk splits, CRLF,
// comments/heartbeats, named events, multi-line data and EOF.
export function createSseParser(onEvent) {
  let buffer = '', event = 'message', data = [], ended = false
  const emit = () => {
    if (data.length) onEvent({ event, data: data.join('\n') })
    event = 'message'; data = []
  }
  const line = text => {
    if (text === '') { emit(); return }
    if (text.startsWith(':')) return
    const index = text.indexOf(':')
    const field = index < 0 ? text : text.slice(0, index)
    let value = index < 0 ? '' : text.slice(index + 1)
    if (value.startsWith(' ')) value = value.slice(1)
    if (field === 'event') event = value || 'message'
    if (field === 'data') data.push(value)
  }
  const drain = final => {
    let start = 0
    for (let i = 0; i < buffer.length; i++) {
      if (buffer[i] !== '\n' && buffer[i] !== '\r') continue
      if (buffer[i] === '\r' && i === buffer.length - 1 && !final) break
      line(buffer.slice(start, i))
      if (buffer[i] === '\r' && buffer[i + 1] === '\n') i++
      start = i + 1
    }
    buffer = buffer.slice(start)
    if (final) {
      // SSE dispatch requires a blank line; an incomplete final event is not a
      // reliable server confirmation and must not be accepted as an order result.
      buffer = ''
      data = []
      event = 'message'
    }
  }
  return {
    push(chunk) {
      if (ended) throw new Error('Parser already ended')
      buffer += chunk
      if (buffer.length > 2_000_000) throw new ApiError('Stream frame was too large.')
      drain(false)
    },
    end() { if (!ended) { drain(true); ended = true } },
  }
}

export async function streamChat(token, body, onEvent, signal) {
  let response
  try {
    response = await fetch('/api/genie/chat/stream', {
      method: 'POST', headers: { ...headers(token, body), Accept: 'text/event-stream' },
      body: JSON.stringify(body), signal, cache: 'no-store', credentials: 'same-origin', redirect: 'error',
    })
  } catch (e) {
    if (e.name === 'AbortError') throw e
    throw new ApiError('Connection lost. Check cart and orders before trying again.')
  }
  if (!response.ok) {
    let error = null
    try { error = await response.json() } catch {}
    throw new ApiError(safeDetail(error, 'Chat request failed (' + response.status + ').'), response.status)
  }
  if (!response.body || !response.headers.get('content-type')?.includes('text/event-stream')) {
    throw new ApiError('Server did not return a Genie event stream.')
  }
  const reader = response.body.getReader(), decoder = new TextDecoder()
  let final = null, terminalError = null
  const parser = createSseParser(({ event, data }) => {
    let value
    try { value = JSON.parse(data) } catch {
      terminalError = new ApiError('Malformed server event. Refresh cart and orders.')
      return
    }
    if (final || terminalError) return
    if (event === 'error') {
      terminalError = new ApiError(safeDetail(value, 'Genie could not complete the request.'), Number(value?.status) || 0)
      return
    }
    if (event === 'final') {
      if (!value || typeof value.reply !== 'string' || !['reply','awaiting_confirmation','order_placed','cancelled','error'].includes(value.status)) {
        terminalError = new ApiError('Invalid final response. Refresh cart and orders.')
      } else final = value
      return
    }
    if (['start','tool_start','tool_result'].includes(event)) onEvent?.(event, value)
  })
  try {
    while (!final && !terminalError) {
      const { value, done } = await reader.read()
      if (done) { parser.push(decoder.decode()); parser.end(); break }
      parser.push(decoder.decode(value, { stream: true }))
    }
    if (terminalError) throw terminalError
    if (!final) throw new ApiError('The response was interrupted. Check cart and orders before trying again.')
    return final
  } finally {
    try { await reader.cancel() } catch {}
    reader.releaseLock()
  }
}
