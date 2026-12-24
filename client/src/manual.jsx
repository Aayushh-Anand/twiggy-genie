import React, {useEffect, useRef, useState} from 'react'
import {ArrowLeft, ArrowRight, Check, Clock3, CookingPot, Filter, Leaf, MapPin, Plus, Search, ShoppingCart, Star, X} from 'lucide-react'
import {api} from './api.js'
import {ALLERGENS,CITIES,DIETS,label,money} from './domain.js'
import {PreviewCard} from './components.jsx'
import {ContextPicks} from './bonus.jsx'
import {needsBudgetReset,preferencePayload,orderBudget} from './budget_policy.js'

export function BrowsePage({token,profile,cart,busy,onAdd,onError,onCart}) {
  const [restaurant,setRestaurant]=useState(null)
  const [query,setQuery]=useState('')
  const [filter,setFilter]=useState('')
  const [search,setSearch]=useState('')
  const [offset,setOffset]=useState(0)
  const [data,setData]=useState(null)
  const [loading,setLoading]=useState(true)
  const [error,setError]=useState('')
  const [retry,setRetry]=useState(0)
  const limit=restaurant?30:20
  useEffect(()=>{
    const controller=new AbortController()
    setLoading(true);setError('');setData(null)
    const promise=restaurant
      ?api.menu(token,restaurant.id,search,offset,controller.signal)
      :api.restaurants(token,search,filter,offset,controller.signal)
    promise.then(value=>{if(!controller.signal.aborted)setData(value)}).catch(e=>{
      if(!controller.signal.aborted&&e.name!=='AbortError'){setError(e.message);if(e.status===401)onError(e)}
    }).finally(()=>{if(!controller.signal.aborted)setLoading(false)})
    return()=>controller.abort()
  },[token,restaurant,search,filter,offset,retry,profile.city,cart.version,onError])
  const open=r=>{setRestaurant(r);setQuery('');setSearch('');setFilter('');setOffset(0)}
  const back=()=>{setRestaurant(null);setQuery('');setSearch('');setFilter('');setOffset(0)}
  const selected=restaurant?data?.restaurant:null
  const list=restaurant?data?.dishes:data?.restaurants
  return <section className="page-content browse-page">
    <div className="section-heading">
      <div>{restaurant&&<button className="text-button manual-back" onClick={back}><ArrowLeft size={16}/> All restaurants</button>}
        <h1>{restaurant?selected?.name||restaurant.name:'Explore food'}</h1>
        <p>{restaurant?selected?.cuisine||restaurant.cuisine:'Browse restaurants and order directly, without chatting with Genie.'}</p>
      </div>
      <button className="secondary-button manual-cart-button" onClick={onCart}><ShoppingCart size={17}/> Cart</button>
    </div>
    <div className="browse-meta"><span className="pref-pill"><MapPin size={14}/>{profile.city}</span><span className="pref-pill"><Leaf size={14}/>{DIETS[profile.diet]||label(profile.diet)}</span>{orderBudget(cart)!==null&&<span className="pref-pill">Order budget {money(orderBudget(cart))}</span>}</div>
    {!restaurant&&<ContextPicks token={token} cart={cart} profile={profile} busy={busy} onAdd={onAdd} onError={onError}/>}
    <form className="browse-search" onSubmit={e=>{e.preventDefault();setSearch(query.trim());setOffset(0);setRetry(r=>r+1)}}>
      <div className="browse-input"><Search size={19}/><input aria-label={restaurant?'Search dishes':'Search restaurants or dishes'} value={query} onChange={e=>setQuery(e.target.value)} maxLength={100} placeholder={restaurant?'Search dishes…':'Search restaurants, cuisines or dishes…'}/></div>
      {!restaurant&&<input className="browse-cuisine" aria-label="Filter cuisine" placeholder="Cuisine (optional)" maxLength={100} value={filter} onChange={e=>{setFilter(e.target.value);setOffset(0)}}/>}
      <button className="primary-button" type="submit">Search</button>
    </form>
    {cart.restaurant_id&&restaurant&&cart.restaurant_id!==restaurant.id&&<div className="manual-notice">Your cart contains items from {cart.restaurant_name}. Clear it before ordering from this restaurant.</div>}
    {loading?<div className="page-empty"><CookingPot size={32}/><p>Loading matching {restaurant?'dishes':'restaurants'}…</p></div>:error?<div className="error-box" role="alert">{error}<button className="secondary-button" onClick={()=>setRetry(n=>n+1)}>Retry</button></div>:!list?.length?<div className="page-empty"><CookingPot size={38}/><h3>No matching {restaurant?'dishes':'restaurants'}</h3><p>Try another search or review your saved preferences. Only eligible catalog items are shown.</p></div>:<>
      <div className="browse-count">{data.count} matching {restaurant?'dishes':'restaurants'}</div>
      <div className="browse-grid">
        {restaurant?list.map(d=><article className="browse-card menu-card" key={d.id}>
          <div className="browse-card-top"><span className="browse-food-icon"><CookingPot size={25}/></span><span className="dish-price">{money(d.price)}</span></div>
          <h3>{d.name}</h3><div className="browse-facts"><span><Leaf size={14}/>{d.jain_friendly?'Jain-friendly':DIETS[d.veg_type]||label(d.veg_type)}</span><span><Star size={14}/>{d.rating}</span>{d.delivery&&<span><Clock3 size={14}/>{d.delivery.eta_minutes} min</span>}</div>
          <div className="dish-allergens">{d.allergens?.length?'Contains: '+d.allergens.map(label).join(', '):'No listed allergens'}</div>
          <button className="primary-button full" disabled={busy||Boolean(cart.restaurant_id&&cart.restaurant_id!==d.restaurant_id)} onClick={()=>onAdd(d)}><Plus size={16}/> Add to cart</button>
        </article>):list.map(r=><article className="browse-card" key={r.id}>
          <div className="browse-card-top"><span className="browse-food-icon"><CookingPot size={26}/></span><span className="pref-pill"><Star size={15}/>{r.rating}</span></div>
          <h3>{r.name}</h3><p>{r.cuisine}</p>
          <div className="matching-dishes">{r.matching_dishes?.slice(0,3).map(d=><div key={d.id}><span>{d.name}</span><strong>{money(d.price)}</strong></div>)}</div>
          <button className="secondary-button full" onClick={()=>open(r)}>View menu <ArrowRight size={16}/></button>
        </article>)}
      </div>
      <div className="browse-pagination"><button className="secondary-button" disabled={offset===0} onClick={()=>setOffset(n=>Math.max(0,n-limit))}><ArrowLeft size={16}/> Previous</button><span>{offset+1}–{Math.min(offset+limit,data.count)} of {data.count}</span><button className="secondary-button" disabled={offset+limit>=data.count||offset+limit>3000} onClick={()=>setOffset(n=>n+limit)}>Next <ArrowRight size={16}/></button></div>
    </>}
  </section>
}

export function ProfileEditor({profile,cart,busy,onSave,onSignOut}) {
  const [city,setCity]=useState(profile.city||'Delhi')
  const [address,setAddress]=useState(profile.address||'')
  const [diet,setDiet]=useState(profile.diet==='eggetarian'?'egg':profile.diet||'any')
  const [allergens,setAllergens]=useState(profile.allergens||[])
  const legacyLimit=needsBudgetReset(profile)
  const changed=city!==profile.city||address.trim()!==(profile.address||'')||diet!==(profile.diet==='eggetarian'?'egg':profile.diet)||legacyLimit||[...allergens].sort().join(',')!==[...(profile.allergens||[])].sort().join(',')
  const toggle=a=>setAllergens(old=>old.includes(a)?old.filter(x=>x!==a):[...old,a])
  return <section className="page-content profile-editor">
    <div className="section-heading"><div><h1>Food preferences</h1><p>Update your profile anytime. Genie and manual ordering share these preferences.</p></div></div>
    <form onSubmit={e=>{e.preventDefault();onSave(preferencePayload({city,address,diet,allergens}))}}>
      <div className="profile-grid">
        <div className="profile-card"><MapPin size={25}/><h3>Delivery location</h3><label>City<select value={city} onChange={e=>setCity(e.target.value)} required>{CITIES.map(c=><option key={c}>{c}</option>)}</select></label><label>Delivery address<textarea value={address} onChange={e=>setAddress(e.target.value)} required maxLength={500} rows={3}/></label><small>Simulated delivery uses city-level coordinates if your location changes.</small></div>
        <div className="profile-card"><Leaf size={25}/><h3>Dietary preference</h3><label>Diet<select value={diet} onChange={e=>setDiet(e.target.value)}>{Object.entries(DIETS).filter(([key])=>key!=='eggetarian').map(([key,name])=><option key={key} value={key}>{name}</option>)}</select></label><small>Applies to catalog, chat and every checkout.</small></div>
        <div className="profile-card profile-allergens"><h3>Allergen exclusions</h3><div className="allergen-options">{ALLERGENS.map(a=><button type="button" key={a} className={'pill '+(allergens.includes(a)?'selected':'')} aria-pressed={allergens.includes(a)} onClick={()=>toggle(a)}>{allergens.includes(a)&&<Check size={13}/>} {label(a)}</button>)}</div><small>These exclusions use the synthetic dataset labels, not a real-world food safety guarantee.</small></div>
      </div>
      <div className="profile-info"><strong>Save changes</strong>{legacyLimit&&<p role="status">Your account has a saved spending limit from the earlier version. Saving removes that personal limit; the evaluation order ceiling still applies. You can give Genie a new budget for any order.</p>}<p>Saving resets the current order's constraints and conversation to prevent stale recommendations. {cart.item_count>0?'You will be asked before clearing your current cart. ':''}Previous orders and your account stay unchanged.</p><div className="profile-editor-actions"><button type="submit" className="primary-button" disabled={busy||!changed||!address.trim()}>Save preferences</button><button type="button" className="secondary-button" disabled={busy} onClick={onSignOut}>Sign out</button></div></div>
    </form>
  </section>
}

export function CheckoutDialog({preview,cart,busy,onApprove,onDecline,onClose}) {
  const ref=useRef(null)
  useEffect(()=>{const before=document.activeElement;ref.current?.showModal();return()=>{ref.current?.close();before?.focus?.()}},[])
  return <dialog ref={ref} className="manual-checkout-dialog" onCancel={e=>{e.preventDefault();if(!busy)onClose()}}>
    <div className="manual-checkout-head"><strong>Checkout</strong><button className="icon-button" disabled={busy} aria-label="Close checkout" onClick={onClose}><X size={20}/></button></div>
    <PreviewCard preview={preview} cart={cart} busy={busy} onApprove={onApprove} onDecline={onDecline}/>
  </dialog>
}
