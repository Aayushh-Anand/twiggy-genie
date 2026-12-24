export const CITIES = ['Delhi', 'Mumbai', 'Bengaluru', 'Hyderabad', 'Pune', 'Chennai']
export const DIETS = { any: 'Any', veg: 'Vegetarian', jain: 'Jain', egg: 'Eggetarian', eggetarian: 'Eggetarian', nonveg: 'Non-vegetarian' }
export const ALLERGENS = ['peanut', 'tree_nut', 'dairy', 'egg', 'gluten', 'soy', 'shellfish']
export const money = amount => Number.isFinite(amount) ? new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(amount) : '—'
export const label = value => String(value ?? '').replaceAll('_', ' ').replace(/\b\w/g, c => c.toUpperCase())
export const orderStatus = status => ({PLACED:'Placed', ACCEPTED:'Accepted', PREPARING:'Preparing', OUT_FOR_DELIVERY:'Out for delivery', DELIVERED:'Delivered', CANCELLED:'Cancelled'})[status] || label(status || 'Unknown')
export const activeOrder = order => ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY'].includes(order?.status)
export const cancellable = order => ['PLACED', 'ACCEPTED'].includes(order?.status)
export const remainingSeconds = (preview, now = Date.now()) => {
  const expiry = Date.parse(preview?.expires_at)
  return Number.isFinite(expiry) ? Math.max(0, Math.floor((expiry - now) / 1000)) : 0
}
export function usablePreview(preview, cart, now = Date.now()) {
  const id = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
  return Boolean(preview?.requires_confirmation === true && id.test(preview.confirmation_id)
    && remainingSeconds(preview, now) > 0
    && Number.isInteger(preview.total) && preview.total >= 0 && preview.total <= 2000
    && Array.isArray(preview.items) && preview.items.length
    && cart && cart.cart_id === preview.cart_id && cart.version === preview.version
    && cart.total === preview.total)
}
export function updateTrace(traces, event, data) {
  if (!data || typeof data.name !== 'string') return traces
  if (event === 'tool_start') return [...traces, { name: data.name, status: 'running' }]
  if (event === 'tool_result') {
    const next = [...traces]
    const i = next.findLastIndex(t => t.name === data.name && t.status === 'running')
    const result = { ...data, status: ['success','error','blocked'].includes(data.status) ? data.status : 'error' }
    if (i < 0) next.push(result)
    else next[i] = result
    return next
  }
  return traces
}
export const TOOL_LABEL = {
  view_cart:'Checking your cart', set_order_constraints:'Applying your preferences',
  search_restaurants:'Finding matching restaurants', get_menu:'Exploring the menu',
  add_to_cart:'Adding your dish', update_cart_item:'Updating quantity',
  remove_cart_item:'Removing a dish', clear_cart:'Clearing the cart',
  preview_order:'Preparing your order preview', place_order:'Placing your approved order',
  track_order:'Checking order progress', cancel_order:'Cancelling your order',
}
export function traceLabel(name) { return TOOL_LABEL[name] || label(name) }
const CART_TOOLS = new Set(['view_cart','add_to_cart','update_cart_item','remove_cart_item','clear_cart','preview_order'])
export function cartFromTrace(trace, current) {
  const result = trace?.result
  if (trace?.status !== 'success' || !CART_TOOLS.has(trace.name) || !result ||
      typeof result.cart_id !== 'string' || !Number.isInteger(result.version) ||
      !Array.isArray(result.items) || !Number.isFinite(result.total)) return current
  // Observations omit some fields. Use them solely as a live display update;
  // the authoritative final/cart snapshot is fetched after the stream.
  return { ...(current || {}), ...result }
}
const APPROVAL = new Set(['yes','yes please','confirm','confirmed','confirm order','place the order','yes place the order','yes confirm','yes confirm order','yes place it','place it','haan','han','ha','haan kar do','haan confirm','ji haan','yes order it','haan order kar do','हाँ','हां','हाँ ऑर्डर कर दो','हां ऑर्डर कर दो'])
export function isApprovalText(text) {
  return !text.includes('?') && APPROVAL.has(text.toLowerCase().trim().replace(/[.!।]+$/, '').trim().replaceAll('’', "'").replace(/\s+/g,' '))
}
export function approvalPayload(text, preview, cart, now = Date.now()) {
  if (!isApprovalText(text)) return { message: text }
  if (!usablePreview(preview, cart, now)) throw new Error('You need a current, visible order preview before confirming.')
  return { message: 'yes', confirmation_id: preview.confirmation_id }
}
