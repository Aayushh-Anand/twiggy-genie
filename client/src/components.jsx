import React, { useEffect, useRef, useState } from 'react'
import { ArrowRight, Check, CheckCircle2, ChevronDown, CircleAlert, Clock3, CookingPot, Flame, Leaf, LoaderCircle, MapPin, Minus, Plus, RefreshCw, ShoppingBag, ShoppingCart, Sparkles, Star, Trash2, X } from 'lucide-react'
import { ALLERGENS, DIETS, activeOrder, cancellable, label, money, orderStatus, remainingSeconds, traceLabel, usablePreview } from './domain.js'

export function TextMessage({text}) {
  // Deliberately render text only. No innerHTML, third-party markdown HTML, or links.
  return <div className="message-text">{String(text || '').split(/(\*\*[^*]+\*\*)/g).map((part,i)=>part.startsWith('**')&&part.endsWith('**')?<strong key={i}>{part.slice(2,-2)}</strong>:<React.Fragment key={i}>{part}</React.Fragment>)}</div>
}

export function ToolTrace({ traces, running=false }) {
  const [open,setOpen] = useState(false)
  if (!traces.length) return null
  const last = traces.at(-1)
  return <div className="trace-box">
    <button className="trace-summary" aria-expanded={open} onClick={()=>setOpen(!open)}>
      <span className="trace-dot">{running && last?.status==='running'?<LoaderCircle size={16} className="spin"/>:<CheckCircle2 size={16}/>}</span>
      <span><strong>{running?traceLabel(last?.name):'Tool activity'}</strong><small>{traces.length} {traces.length===1?'tool call':'tool calls'}</small></span>
      <ChevronDown size={17} className={open?'rotated':''}/>
    </button>
    {open && <ol className="trace-list">{traces.map((t,i)=><li key={i}><span className={'trace-state '+t.status}>{t.status==='running'?<LoaderCircle size={14} className="spin"/>:t.status==='success'?<Check size={14}/>:<CircleAlert size={14}/>}</span><div><strong>{traceLabel(t.name)}</strong><small>{t.name}{Number.isFinite(t.duration_ms)?' · '+t.duration_ms+' ms':''}</small>{t.status==='error'&&t.result?.message&&<span className="trace-error">{t.result.message}</span>}</div><span className="trace-word">{t.status==='running'?'Running':label(t.status)}</span></li>)}</ol>}
  </div>
}
function dishesFrom(traces) {
  const data = traces.filter(t=>t.status==='success'&&['get_menu','search_restaurants'].includes(t.name)).at(-1)
  if (!data) return []
  const list = data.name==='get_menu'?data.result?.dishes:data.result?.restaurants?.flatMap(r=>r.matching_dishes||[])
  return (Array.isArray(list)?list:[]).filter(d=>d?.id&&d?.name&&Number.isFinite(d.price)).slice(0,4)
}
export function DishResults({traces,onSelect,disabled}) {
  const dishes=dishesFrom(traces)
  if (!dishes.length) return null
  return <div className="dish-grid">{dishes.map((d,i)=><article key={d.id+'-'+i} className="dish-result"><div className="dish-meta"><span className="dish-icon"><CookingPot size={19}/></span><span className="dish-price">{money(d.price)}</span></div><strong className="dish-name">{d.name}</strong><small>{d.restaurant_name||d.cuisine||'Catalog result'}</small><div className="dish-facts">{d.veg_type&&<span><Leaf size={12}/>{DIETS[d.veg_type]||label(d.veg_type)}</span>}{Number.isFinite(d.rating)&&<span><Star size={12}/>{d.rating}</span>}{Number.isFinite(d.delivery?.eta_minutes)&&<span><Clock3 size={12}/>{d.delivery.eta_minutes} min</span>}</div><button className="text-button" disabled={disabled || !/^[A-Za-z0-9_-]{1,10}$/.test(d.id)} onClick={()=>onSelect('Add one dish with ID '+d.id+' to my cart, then preview the order. Do not place it.')}>Choose dish <ArrowRight size={14}/></button></article>)}</div>
}
export function PreviewCard({preview,cart,busy,onApprove,onDecline}) {
  const [now,setNow] = useState(Date.now())
  useEffect(()=>{ const interval=setInterval(()=>setNow(Date.now()),500); return()=>clearInterval(interval) },[])
  if(!preview) return null
  const remaining=remainingSeconds(preview,now)
  const can=usablePreview(preview,cart,now)
  const countdown=Math.floor(remaining/60)+':'+String(remaining%60).padStart(2,'0')
  return <section className="preview-card" aria-label="Order preview">
    <div className="preview-heading"><span className="preview-icon"><ShoppingBag size={23}/></span><div><div className="overline">{can?'READY FOR YOUR APPROVAL':'PREVIEW NO LONGER VALID'}</div><h3>Review your order</h3></div><span className={'timer '+(!can?'expired':'')}><Clock3 size={14}/>{remaining>0?countdown:'Expired'}</span></div>
    <div className="preview-restaurant"><strong>{preview.restaurant_name||'Your restaurant'}</strong><span>{Number.isFinite(preview.delivery?.eta_minutes)?preview.delivery.eta_minutes+' min estimate':'Delivery estimate unavailable'}</span></div>
    <div className="preview-lines">{preview.items?.map((i,index)=><div key={i.id||index}><span>{i.quantity} × {i.name}</span><strong>{money(i.line_total)}</strong></div>)}</div>
    <div className="bill"><div><span>Subtotal</span><span>{money(preview.subtotal)}</span></div><div><span>Delivery fee</span><span>{money(preview.delivery_fee)}</span></div><div className="bill-total"><strong>Total payable</strong><strong>{money(preview.total)}</strong></div></div>
    {preview.delivery_address&&<p className="delivery-address"><MapPin size={15}/>{preview.delivery_address}</p>}
    {!can&&<p className="inline-warning"><CircleAlert size={15}/> Cart or preview changed. Review your cart again.</p>}
    <button className="primary-button full" disabled={busy||!can} onClick={onApprove}>Confirm simulated order <ArrowRight size={17}/></button>
    <button className="secondary-button full" disabled={busy} onClick={onDecline}>Not now</button>
    <small className="secure-note">Payment is simulated. Nothing is placed until you approve.</small>
  </section>
}
export function CartPanel({cart,profile,busy,preview,onUpdate,onRemove,onClear,onPreview,onBrowse,onClose,mobileOpen}) {
  const items=cart?.items||[]
  const effective=cart?.effective_constraints||{}
  const budget=cart?.budget??profile?.default_budget
  const used=Number.isFinite(cart?.total)&&budget>0?Math.max(0,Math.min(100,cart.total/budget*100)):0
  return <aside className={'cart-panel '+(mobileOpen?'mobile-open':'')} aria-label="Cart">
    <header className="cart-header"><div><div className="overline">YOUR ORDER</div><h2>My cart <span className="count-badge">{cart?.item_count??0}</span></h2></div><button className="icon-button mobile-close" aria-label="Close cart" onClick={onClose}><X size={20}/></button><ShoppingCart size={23} className="desktop-cart-symbol"/></header>
    <div className="cart-panel-body">
      {cart?.restaurant_name&&<div className="cart-restaurant"><CookingPot size={18}/><div><strong>{cart.restaurant_name}</strong>{cart.delivery?.eta_minutes!=null&&<small>{cart.delivery.eta_minutes} min estimated delivery</small>}</div></div>}
      {!items.length ? <div className="cart-empty"><div className="empty-cart-icon"><ShoppingBag size={38} strokeWidth={1.4}/><span><Sparkles size={18}/></span></div><h3>Something delicious awaits.</h3><p>Browse restaurants or ask Genie to add a dish.</p><button className="secondary-button browse-cart-link" onClick={onBrowse}>Browse food <ArrowRight size={16}/></button></div> :
        <div className="cart-lines">{items.map(item=><article key={item.id} className="cart-line"><div className="cart-line-top"><span className="cart-food-icon"><CookingPot size={20}/></span><div><strong>{item.name}</strong><small>{money(item.unit_price)} each</small></div><button className="icon-button tiny" disabled={busy} aria-label={'Remove '+item.name} onClick={()=>onRemove(item)}><Trash2 size={16}/></button></div><div className="cart-line-bottom"><div className="quantity"><button disabled={busy||item.quantity<=1} aria-label={'Decrease '+item.name} onClick={()=>onUpdate(item,item.quantity-1)}><Minus size={14}/></button><span>{item.quantity}</span><button disabled={busy||item.quantity>=20} aria-label={'Increase '+item.name} onClick={()=>onUpdate(item,item.quantity+1)}><Plus size={14}/></button></div><strong>{money(item.line_total)}</strong></div></article>)}</div>}
      <section className="budget-card"><div><span><strong>Budget</strong><small>Including delivery</small></span><strong>{money(budget)}</strong></div><div className="budget-bar"><div style={{width:used+'%'}} className={cart?.total>budget?'over':''}/></div><p>{money(cart?.total??0)} used <span>{money(Math.max(0,budget-(cart?.total??0)))} remaining</span></p></section>
      <section className="preferences"><div className="overline">ACTIVE PREFERENCES</div><div className="pref-list"><span className="pref-pill"><Leaf size={14}/>{effective.jain_required?'Jain':effective.allowed_veg_types?.length===1?DIETS[effective.allowed_veg_types[0]]||label(effective.allowed_veg_types[0]):DIETS[profile?.diet]||'Any diet'}</span>{(effective.exclude_allergens??profile?.allergens??[]).map(a=><span key={a} className="pref-pill allergy"><span className="pref-dot"/>No {label(a)}</span>)}{Number.isFinite(effective.max_eta_minutes)&&<span className="pref-pill"><Clock3 size={13}/>≤ {effective.max_eta_minutes} min</span>}{Number.isFinite(effective.max_spice)&&effective.max_spice<5&&<span className="pref-pill"><Flame size={13}/>Max spice {effective.max_spice}/5</span>}</div></section>
    </div>
    <footer className="cart-footer"><div className="bill"><div><span>Subtotal</span><span>{money(cart?.subtotal??0)}</span></div><div><span>Delivery</span><span>{money(cart?.delivery_fee??0)}</span></div><div className="bill-total"><strong>Total</strong><strong>{money(cart?.total??0)}</strong></div></div><button className="primary-button full" disabled={busy||!items.length} onClick={onPreview}>{preview&&usablePreview(preview,cart)?'Open order preview':'Review order'} <ArrowRight size={18}/></button>{items.length>0&&<button className="clear-button" disabled={busy} onClick={onClear}><Trash2 size={15}/> Clear cart</button>}</footer>
  </aside>
}
const progress=['PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED']
export function OrdersPage({orders,busy,onRefresh,onTrack,onCancel}) {
  return <section className="page-content"><div className="section-heading"><div><span className="overline">ORDER HISTORY</span><h1>Your orders</h1><p>Follow your simulated orders as their status updates.</p></div><button className="secondary-button" onClick={onRefresh} disabled={busy}><RefreshCw size={16}/> Refresh</button></div>
    {!orders.length?<div className="page-empty"><ShoppingBag size={42}/><h3>No orders yet</h3><p>Once you approve an order, it will appear here.</p></div>:<div className="order-list">{orders.map(order=><article key={order.order_id} className="order-card"><div className="order-top"><span className="order-icon"><ShoppingBag size={25}/></span><div><h3>{order.items?.[0]?.name||'Food order'}{order.items?.length>1?' + more':''}</h3><small>{new Date(order.created_at).toLocaleString('en-IN',{dateStyle:'medium',timeStyle:'short'})} · #{order.order_id.slice(0,8).toUpperCase()}</small></div><span className={'status-pill '+order.status.toLowerCase()}>{orderStatus(order.status)}</span></div><div className="order-items">{order.items?.map((item,i)=><span key={i}>{item.quantity} × {item.name}</span>)}</div>{order.status!=='CANCELLED'&&<div className="order-progress" aria-label={'Order '+orderStatus(order.status)}>{progress.map((s,i)=><div key={s} className={i<=progress.indexOf(order.status)?'step complete':'step'}><span>{i<progress.indexOf(order.status)?<Check size={12}/>:i+1}</span><small>{orderStatus(s)}</small></div>)}</div>}<div className="order-bottom"><div><strong>{money(order.total)}</strong><small>{activeOrder(order)?order.remaining_minutes+' min remaining':'Simulated payment'}</small></div><div className="order-actions"><button className="secondary-button" disabled={busy} onClick={()=>onTrack(order)}><Clock3 size={15}/>Track</button>{cancellable(order)&&<button className="danger-button" disabled={busy} onClick={()=>onCancel(order)}>Cancel order</button>}</div></div></article>)}</div>}
  </section>
}
export function ProfilePage({profile,cart,onSignOut}) {
  return <section className="page-content"><div className="section-heading"><div><span className="overline">YOUR PROFILE</span><h1>Food preferences</h1><p>These settings come from your authenticated backend profile.</p></div></div><div className="profile-grid"><div className="profile-card"><MapPin size={25}/><h3>Delivery location</h3><strong>{profile.city||'Not set'}</strong><small>{profile.address||'Address not configured'}</small></div><div className="profile-card"><Leaf size={25}/><h3>Dietary preference</h3><strong>{DIETS[profile.diet]||label(profile.diet)}</strong><small>Used by backend diet guardrails</small></div><div className="profile-card"><ShoppingBag size={25}/><h3>Default budget</h3><strong>{money(profile.default_budget)}</strong><small>Cart limit: {money(cart?.budget??profile.default_budget)}</small></div><div className="profile-card"><CircleAlert size={25}/><h3>Allergen exclusions</h3><div className="pref-list">{profile.allergens?.length?profile.allergens.map(a=><span className="pref-pill allergy" key={a}>No {label(a)}</span>):<span>No exclusions configured</span>}</div><small>Based on the synthetic dataset labels.</small></div></div><div className="profile-info"><strong>Profile changes</strong><p>This dashboard displays your saved profile. For another simulated profile, sign out and create a fresh demo session. Cart-specific preferences can be tightened through Genie.</p><button className="secondary-button" onClick={onSignOut}>Sign out</button></div></section>
}
export function ConfirmDialog({dialog,onClose,onConfirm}) {
  const ref=useRef(null)
  useEffect(()=>{
    if(!dialog)return
    const prev=document.activeElement
    ref.current?.showModal()
    return()=>{ref.current?.close();prev?.focus?.()}
  },[dialog])
  if(!dialog)return null
  return <dialog ref={ref} className="confirm-dialog" onCancel={e=>{e.preventDefault();onClose()}}><div className="dialog-icon"><CircleAlert size={25}/></div><h2>{dialog.title}</h2><p>{dialog.message}</p><div><button className="secondary-button" onClick={onClose}>Keep it</button><button className="danger-solid" onClick={onConfirm}>{dialog.actionLabel||'Confirm'}</button></div></dialog>
}
