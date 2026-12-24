import React, { useCallback, useEffect, useRef, useState } from 'react'
import { ArrowRight, ArrowUp, CircleAlert, Clock3, CookingPot, Leaf, LogOut, MapPin, MessageCircle, Plus, RefreshCw, Settings2, ShoppingBag, ShoppingCart, Sparkles, CheckCircle2, Store, Users, Square, Utensils, Wallet, X } from 'lucide-react'
import Auth, {Brand} from './Auth.jsx'
import {api, streamChat} from './api.js'
import {activeOrder, approvalPayload, cartFromTrace, DIETS, money, updateTrace, usablePreview} from './domain.js'
import {CartPanel, ConfirmDialog, DishResults, OrdersPage, PreviewCard, TextMessage, ToolTrace} from './components.jsx'

import {BrowsePage, CheckoutDialog, ProfileEditor} from './manual.jsx'
import './manual.css'
import {GuestPage, GroupHost, VoiceInput, SpeakReply, getInvite} from './bonus.jsx'
import './bonus.css'

const STORAGE = 'twiggy.genie.session'
const loadToken=()=>{try{return sessionStorage.getItem(STORAGE)||''}catch{return ''}}
const storeToken=token=>{try{token?sessionStorage.setItem(STORAGE,token):sessionStorage.removeItem(STORAGE)}catch{}}
let sequence=0
const msg=(role,content,extra={})=>({id:'msg-'+(++sequence),role,content,...extra})
const restored=history=>(history?.messages||[]).filter(m=>['user','assistant'].includes(m.role)).map(m=>msg(m.role,m.content))
function App() {
  const [invite]=useState(()=>getInvite(window.location.hash))
  const [token,setToken]=useState(()=>invite?'':loadToken())
  const [data,setData]=useState(null)
  const [loading,setLoading]=useState(Boolean(token))
  const [loginError,setLoginError]=useState('')
  const [bootError,setBootError]=useState('')
  const [attempt,setAttempt]=useState(0)
  const tokenRef=useRef(token)
  useEffect(()=>{
    if(!token||data)return
    const controller=new AbortController()
    setLoading(true);setBootError('')
    Promise.all([api.snapshot(token,controller.signal),api.conversation(token,controller.signal)]).then(([snapshot,history])=>{
      if(!controller.signal.aborted&&tokenRef.current===token){setData({snapshot,history});setLoading(false)}
    }).catch(e=>{
      if(controller.signal.aborted)return
      if(e.status===401){tokenRef.current='';storeToken('');setToken('');setLoginError('Your session expired. Connect again.')}
      else setBootError(e.message)
      setLoading(false)
    })
    return()=>controller.abort()
  },[token,data,attempt])
  const enter=async(value)=>{
    const [snapshot,history]=await Promise.all([api.snapshot(value),api.conversation(value)])
    tokenRef.current=value;storeToken(value);setLoginError('');setData({snapshot,history});setToken(value);setLoading(false)
  }
  const signOut=useCallback((error='')=>{
    tokenRef.current='';storeToken('');setData(null);setToken('');setLoading(false);setBootError('');setLoginError(typeof error==='string'?error:'')
  },[])
  if(invite)return <GuestPage invite={invite}/>
  if(token&&data)return <Workspace key={token} token={token} initial={data} signOut={signOut}/>
  if(token&&loading)return <div className="boot"><Brand/><div className="boot-animation"><Sparkles size={32}/></div><p>Connecting to your workspace…</p></div>
  if(token&&bootError)return <div className="boot"><Brand/><div className="error-box"><CircleAlert size={19}/>{bootError}</div><button className="primary-button" onClick={()=>setAttempt(a=>a+1)}><RefreshCw size={16}/> Retry connection</button><button className="secondary-button" onClick={()=>signOut()}>Sign out</button></div>
  return <Auth onEnter={enter} initialError={loginError}/>
}
export default App

function Workspace({token,initial,signOut}) {
  const [profile,setProfile]=useState(initial.snapshot.profile)
  const [cart,setCart]=useState(initial.snapshot.cart)
  const [orders,setOrders]=useState(initial.snapshot.orders||[])
  const [messages,setMessages]=useState(()=>restored(initial.history))
  const [preview,setPreview]=useState(initial.history.pending_preview||null)
  const [page,setPage]=useState('chat')
  const [text,setText]=useState('')
  const [busy,setBusy]=useState(false)
  const [streaming,setStreaming]=useState(false)
  const [traces,setTraces]=useState([])
  const [error,setError]=useState('')
  const [notice,setNotice]=useState('')
  const [checkoutOpen,setCheckoutOpen]=useState(false)
  const [voiceLang,setVoiceLang]=useState('en-IN')
  const [groupState,setGroupState]=useState({active:false})
  const [mobileCart,setMobileCart]=useState(false)
  const [dialog,setDialog]=useState(null)
  const lock=useRef(false),controller=useRef(null),alive=useRef(true),scroll=useRef(null),traceRef=useRef([])
  const operationId=useRef(0),ordersRequest=useRef(0)
  useEffect(()=>{alive.current=true;return()=>{alive.current=false;controller.current?.abort()}},[])
  const handleError=useCallback(e=>{if(e.status===401){signOut('Your session expired. Connect again.');return}if(alive.current)setError(e.message||'Something went wrong.')},[signOut])
  const take=()=>{if(lock.current)return false;lock.current=true;operationId.current++;ordersRequest.current++;setBusy(true);setError('');setNotice('');return true}
  const release=()=>{lock.current=false;if(alive.current)setBusy(false)}
  async function sync({history=false, allowPreview=true, signal}={}) {
    const [snapshot,conversation]=await Promise.all([api.snapshot(token,signal),api.conversation(token,signal)])
    if(!alive.current)return
    setProfile(snapshot.profile);setCart(snapshot.cart);setOrders(snapshot.orders||[])
    setPreview(allowPreview?conversation.pending_preview||null:null)
    if(history)setMessages(restored(conversation))
    return conversation
  }
  useEffect(()=>{
    let disposed=false
    let running=false
    const poll=async()=>{
      if(lock.current||running)return
      running=true
      const epoch=operationId.current
      try{
        const status=await api.groupStatus(token)
        if(disposed||!alive.current||lock.current||epoch!==operationId.current)return
        setGroupState(status)
        if(status.active){
          const [snapshot,conversation]=await Promise.all([api.snapshot(token),api.conversation(token)])
          if(disposed||!alive.current||lock.current||epoch!==operationId.current)return
          setCart(snapshot.cart);setProfile(snapshot.profile);setOrders(snapshot.orders||[])
          setPreview(conversation.pending_preview||null)
        }
      }catch(e){if(!disposed&&epoch===operationId.current&&e.status===401)handleError(e)}
      finally{running=false}
    }
    poll();const timer=setInterval(poll,5000)
    return()=>{disposed=true;clearInterval(timer)}
  },[token,handleError])
  async function groupMutation(action){
    if(!take())return null
    setPreview(null);setCheckoutOpen(false)
    try{
      const result=await (action==='create'?api.createGroup(token):api.revokeGroup(token))
      setGroupState({active:result.active,expires_at:result.expires_at||null})
      await sync({allowPreview:false})
      setNotice(result.active?'Group invite created. Share only with your friends.':'Group link closed.')
      return result
    }catch(e){handleError(e);if(e.status!==401)try{await sync({allowPreview:false})}catch(ex){handleError(ex)};return null}
    finally{release()}
  }
  const hasActive=orders.some(activeOrder)
  useEffect(()=>{
    if(!hasActive||busy)return
    let disposed=false
    const tick=async()=>{
      if(lock.current)return
      const serial=++ordersRequest.current,epoch=operationId.current
      try{
        const rows=await api.orders(token)
        if(!disposed&&alive.current&&!lock.current&&serial===ordersRequest.current&&epoch===operationId.current)setOrders(rows)
      }catch(e){if(!disposed&&serial===ordersRequest.current&&e.status===401)handleError(e)}
    }
    const id=setInterval(tick,12000)
    return()=>{disposed=true;clearInterval(id)}
  },[token,busy,hasActive,handleError])
  useEffect(()=>{if(page==='chat'&&scroll.current)scroll.current.scrollTop=scroll.current.scrollHeight},[messages,traces,preview,page])
  async function refresh() {
    if(!take())return
    try{await sync({history:true})}catch(e){setPreview(null);handleError(e)}finally{release()}
  }
  async function send(raw, forcedId=null) {
    const message=raw.trim()
    if(!message||message.length>2000||lock.current)return
    let payload
    try{
      payload=approvalPayload(message,preview,cart)
      if(forcedId&&payload.confirmation_id!==forcedId)throw new Error('This preview has changed. Request a new preview.')
    }catch(e){handleError(e);return}
    if(!take())return
    setPage('chat');setMobileCart(false);setText('');setPreview(null);setTraces([]);traceRef.current=[];setStreaming(true)
    setMessages(old=>[...old,msg('user',message)])
    let finalized=false
    const active=new AbortController();controller.current=active
    try {
      const result=await streamChat(token,payload,(event,data)=>{
        if(!alive.current||active.signal.aborted)return
        traceRef.current=updateTrace(traceRef.current,event,data)
        setTraces(traceRef.current)
        if(event==='tool_result')setCart(old=>cartFromTrace(data,old))
      },active.signal)
      if(!alive.current)return
      finalized=true
      const finalTrace=Array.isArray(result.tool_calls)?result.tool_calls:traceRef.current
      setMessages(old=>[...old,msg('assistant',result.reply,{traces:finalTrace,status:result.status,order:result.order})])
      if(result.cart)setCart(result.cart)
      if(result.status==='error')setError('Genie could not complete the requested action. Check your cart and orders.')
      // Do not arm a preview from a trace or free-form text. Sync verifies the persisted
      // server preview and authoritative cart version before enabling the button.
      await sync({allowPreview:result.status==='awaiting_confirmation'})
    }catch(e) {
      if(!alive.current)return
      setPreview(null)
      if(e.name==='AbortError')setError('Stopped waiting for the response. Checking the latest cart and order state; completed actions are not undone.')
      else handleError(e)
      if(e.status!==401){
        try{await sync({allowPreview:false})}catch(refreshError){handleError(refreshError)}
      }
      if(!finalized)setMessages(old=>[...old,msg('assistant','The response was interrupted or unavailable. Please check your cart and orders before retrying.',{traces:traceRef.current,status:'error'})])
    }finally{controller.current=null;traceRef.current=[];if(alive.current){setTraces([]);setStreaming(false)}release()}
  }
  async function editCart(operation,success='') {
    if(!take())return
    const version=cart?.version
    if(!Number.isInteger(version)){release();return}
    setPreview(null)
    try{
      const next=await operation(version)
      if(alive.current)setCart(next)
      await sync({allowPreview:false})
      if(success)setNotice(success)
    }catch(e){
      handleError(e)
      if(e.status!==401)try{await sync({allowPreview:false})}catch(ex){handleError(ex)}
    }finally{release()}
  }
  async function reset() {
    if(!take())return
    setPreview(null)
    try{await api.reset(token);setMessages([]);setTraces([]);setPage('chat');await sync({allowPreview:false})}
    catch(e){handleError(e)}finally{release()}
  }
  function addManual(dish) {
    if(cart.restaurant_id&&cart.restaurant_id!==dish.restaurant_id){setError('Clear your current restaurant cart before adding a dish from another restaurant.');return}
    editCart(version=>api.add(token,dish.id,1,version),dish.name+' added to your cart.')
  }
  async function saveProfile(form,clearCart=false) {
    if(!take())return
    setPreview(null);setCheckoutOpen(false)
    try {
      await api.saveProfile(token,{...form,expected_version:cart.version,clear_cart:clearCart})
      await sync({history:true,allowPreview:false})
      setNotice('Preferences saved. Your new profile is active.')
    }catch(e){handleError(e);if(e.status!==401)try{await sync({allowPreview:false})}catch(ex){handleError(ex)}}
    finally{release()}
  }
  function requestSave(form) {
    if(cart.item_count>0){
      confirmAction('Save preferences and clear cart?','Your current cart and conversation will be reset so old preferences cannot affect a new order. Any legacy saved spending limit is removed. Existing order history is preserved.','Save and clear',()=>saveProfile(form,true))
    }else{
      confirmAction('Save new preferences?','Your conversation and per-order restrictions will reset. Any legacy saved spending limit is removed. Existing order history is preserved.','Save preferences',()=>saveProfile(form,false))
    }
  }
  async function manualReview() {
    if(lock.current||!cart.item_count)return
    if(usablePreview(preview,cart)){setCheckoutOpen(true);setMobileCart(false);return}
    if(!take())return
    setPreview(null);setMobileCart(false)
    try{
      const generated=await api.preview(token,cart.version)
      const current=await sync()
      if(current?.pending_preview?.confirmation_id!==generated.confirmation_id)throw new Error('Preview changed. Review your cart again.')
      setCheckoutOpen(true)
    }catch(e){setPreview(null);handleError(e);if(e.status!==401)try{await sync({allowPreview:false})}catch(ex){handleError(ex)}}
    finally{release()}
  }
  async function manualConfirm() {
    if(!usablePreview(preview,cart)){setError('Preview expired or cart changed. Review the cart again.');setCheckoutOpen(false);return}
    if(!take())return
    const id=preview.confirmation_id,version=cart.version
    setCheckoutOpen(false);setPreview(null)
    try {
      const order=await api.confirm(token,id,version)
      setPage('orders')
      setNotice('Simulated order placed. Total '+money(order.total)+'.')
      await sync({allowPreview:false})
    }catch(e){handleError(e);if(e.status!==401)try{await sync({allowPreview:false})}catch(ex){handleError(ex)}}
    finally{release()}
  }
  async function manualDecline() {
    if(!preview||!take())return
    const id=preview.confirmation_id
    setCheckoutOpen(false);setPreview(null)
    try{await api.decline(token,id);await sync({allowPreview:false});setNotice('Order not placed. Your cart is unchanged.')}
    catch(e){handleError(e);if(e.status!==401)try{await sync({allowPreview:false})}catch(ex){handleError(ex)}}
    finally{release()}
  }
  async function manualOrderAction(order,action) {
    if(!take())return
    if(action==='cancel'){setPreview(null);setCheckoutOpen(false)}
    try {
      const next=await (action==='cancel'?api.cancelOrder(token,order.order_id):api.track(token,order.order_id))
      await sync({allowPreview:action!=='cancel'})
      setNotice(action==='cancel'?'Order cancellation confirmed.':'Current status: '+next.status.replaceAll('_',' ').toLowerCase()+'.')
    }catch(e){handleError(e);if(e.status!==401)try{await sync({allowPreview:false})}catch(ex){handleError(ex)}}
    finally{release()}
  }
  const confirmAction=(title,message,actionLabel,action)=>setDialog({title,message,actionLabel,action})
  const logout=()=>confirmAction('Sign out?','Your saved cart and conversation remain linked to this account.','Sign out',()=>signOut())
  const nav=[{id:'chat',name:'Genie chat',icon:MessageCircle},{id:'browse',name:'Explore food',icon:Store},{id:'group',name:'Group order',icon:Users},{id:'orders',name:'My orders',icon:ShoppingBag},{id:'profile',name:'Preferences',icon:Settings2}]
  const suggestions=[
    {icon:Wallet,title:'Affordable meals',detail:'Find good-value dishes',prompt:'Recommend affordable dishes including delivery, with prices and ETA. Do not add anything to my cart.'},
    {icon:Leaf,title:'Match my preferences',detail:'Diet and allergens',prompt:'Find dishes that match my diet and saved allergen exclusions. Give me a few options.'},
    {icon:Clock3,title:'Something quick',detail:'Find a fast meal',prompt:'Find a meal that arrives within 30 minutes and fits my dietary preferences and current order constraints.'},
    {icon:CookingPot,title:'Surprise me',detail:'Let Genie choose',prompt:'Choose one dish that fits my dietary preferences, allergen exclusions and current order constraints. Add one to my cart and prepare a preview. Do not place the order.'},
  ]
  return <div className="workspace">
    <aside className="sidebar">
      <Brand light/>
      <button className="new-chat" disabled={busy} onClick={()=>confirmAction('Start a new chat?','This clears conversation history and the pending preview, but keeps your cart and previous orders.','New chat',reset)}><Plus size={19}/> New chat</button>
      <div className="nav-label">WORKSPACE</div>
      <nav aria-label="Main navigation">{nav.map(({id,name,icon:Icon})=><button key={id} className={'nav-link '+(page===id?'active':'')} onClick={()=>setPage(id)}><Icon size={20}/><span>{name}</span>{id==='orders'&&hasActive&&<span className="nav-dot"/>}</button>)}</nav>
      <div className="sidebar-bottom"><div className="sidebar-profile"><span className="avatar user-avatar"><Utensils size={18}/></span><span><strong>{profile.city||'Your account'}</strong><small>{DIETS[profile.diet]||'Food profile'}</small></span></div><button className="nav-link signout" disabled={busy} onClick={logout}><LogOut size={18}/> Sign out</button><span className="sidebar-foot">Simulated food ordering</span></div>
    </aside>
    <main className="main-panel">
      <header className="topbar"><div className="topbar-left"><div className="mobile-brand"><Brand/></div><div className="desktop-title"><span className="genie-icon"><Sparkles size={19}/></span><div><strong>Genie</strong><small>Your intelligent food companion</small></div></div></div><div className="topbar-right"><span className="location"><MapPin size={17}/><span>{profile.city||'No city'}</span></span><button className="icon-button mobile-new-chat" disabled={busy} aria-label="New chat" onClick={()=>confirmAction('Start a new chat?','This clears conversation history and the pending preview, but keeps your cart and previous orders.','New chat',reset)}><Plus size={19}/></button><button className="icon-button" disabled={busy} aria-label="Refresh dashboard" onClick={refresh}><RefreshCw size={19}/></button><button className="icon-button mobile-cart-toggle" aria-label="Open cart" onClick={()=>setMobileCart(true)}><ShoppingCart size={21}/><span>{cart?.item_count??0}</span></button></div></header>
      <nav className="mobile-nav" aria-label="Mobile navigation">{nav.map(({id,name,icon:Icon})=><button key={id} className={id===page?'active':''} onClick={()=>setPage(id)}><Icon size={17}/>{name}</button>)}</nav>
      {notice&&<div className="workspace-success" role="status"><CheckCircle2 size={18}/><span>{notice}</span><button className="icon-button" aria-label="Dismiss notification" onClick={()=>setNotice('')}><X size={16}/></button></div>}
      {error&&<div className="workspace-error" role="alert"><CircleAlert size={19}/><span>{error}</span><button className="icon-button" aria-label="Dismiss error" onClick={()=>setError('')}><X size={17}/></button></div>}
      {page==='chat'?<>
        <div className="chat-scroll" ref={scroll}>
          {!messages.length&&!streaming?<div className="welcome">
            <div className="welcome-banner"><div className="welcome-copy"><span className="welcome-kicker"><Sparkles size={15}/> YOUR PERSONAL FOOD ASSISTANT</span><h1>What are you<br/>craving today?</h1><p>Tell Genie what you like and when you want it delivered. Mention a budget if you have one.</p><span className="welcome-location"><MapPin size={15}/> Ordering in {profile.city||'your city'}</span></div></div>
            <div className="suggestion-heading"><h2>Try asking Genie</h2><button className="text-button" onClick={()=>setPage('browse')}>Browse food instead <ArrowRight size={14}/></button></div>
            <div className="suggestion-grid">{suggestions.map(({icon:Icon,title,detail,prompt})=><button disabled={busy} className="suggestion" key={title} onClick={()=>send(prompt)}><span className="suggestion-icon"><Icon size={21}/></span><span><strong>{title}</strong><small>{detail}</small></span><ArrowRight size={16}/></button>)}</div>
          </div>:<div className="conversation">
            {messages.map(m=><div key={m.id} className={'chat-message '+m.role}><div className={'message-avatar '+m.role}>{m.role==='assistant'?<Sparkles size={18}/>:<span>You</span>}</div><div className="message-body"><span className="message-author">{m.role==='assistant'?'Genie':'You'}</span>{m.traces?.length>0&&<ToolTrace traces={m.traces}/>}<div className="message-bubble"><TextMessage text={m.content}/></div>{m.role==='assistant'&&<SpeakReply text={m.content} language={voiceLang}/>}{m.status==='order_placed'&&m.order&&<div className="order-placed"><ShoppingBag size={20}/><span><strong>Simulated order placed</strong><small>{money(m.order.total)} · {m.order.eta_minutes} min estimate</small></span><button className="text-button" onClick={()=>setPage('orders')}>View order <ArrowRight size={14}/></button></div>}{m.traces&&m.status!=='awaiting_confirmation'&&m.status!=='order_placed'&&<DishResults traces={m.traces} onSelect={send} disabled={busy}/>}</div></div>)}
            {streaming&&<div className="chat-message assistant"><div className="message-avatar assistant"><Sparkles size={18}/></div><div className="message-body"><span className="message-author">Genie</span><div className="typing"><span/><span/><span/><small>Working on your request</small></div><ToolTrace traces={traces} running/></div></div>}
          </div>}
          {preview&&<div className="preview-container"><PreviewCard preview={preview} cart={cart} busy={busy} onApprove={()=>send('yes',preview.confirmation_id)} onDecline={()=>send('no')}/></div>}
        </div>
        <div className="composer-wrap"><form className="composer" onSubmit={e=>{e.preventDefault();send(text)}}><Sparkles size={20} className="composer-spark"/><textarea rows={2} aria-label="Message Genie" placeholder="Ask Genie anything about your food…" value={text} maxLength={2000} disabled={busy} onChange={e=>setText(e.target.value)} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();send(text)}}}/><VoiceInput language={voiceLang} setLanguage={setVoiceLang} disabled={busy} onTranscript={value=>setText(old=>(old.trim()?old.trim()+' '+value:value).slice(0,2000))} onError={handleError}/>{streaming?<button type="button" className="send-button stop" aria-label="Stop waiting for reply" onClick={()=>controller.current?.abort()}><Square size={18} fill="currentColor"/></button>:<button className="send-button" disabled={busy||!text.trim()} aria-label="Send message" type="submit"><ArrowUp size={23}/></button>}</form><div className="composer-note"><span>Review dictated text before sending. Browser speech services may process audio. Confirm orders explicitly.</span><span>{text.length?text.length+'/2000':''}</span></div></div>
      </>:page==='browse'?<BrowsePage token={token} profile={profile} cart={cart} busy={busy} onAdd={addManual} onError={handleError} onCart={()=>setMobileCart(true)}/>:page==='group'?<GroupHost state={groupState} cart={cart} busy={busy} onCreate={()=>groupMutation('create')} onRevoke={()=>groupMutation('revoke')}/>:page==='orders'?<OrdersPage orders={orders} busy={busy} onRefresh={refresh} onTrack={order=>manualOrderAction(order,'track')} onCancel={order=>confirmAction('Cancel this order?','Only eligible simulated orders can be cancelled.','Cancel order',()=>manualOrderAction(order,'cancel'))}/>:<ProfileEditor key={JSON.stringify(profile)} profile={profile} cart={cart} busy={busy} onSave={requestSave} onSignOut={logout}/>}
    </main>
    {mobileCart&&<button className="drawer-backdrop" aria-label="Close cart overlay" onClick={()=>setMobileCart(false)}/>}
    <CartPanel cart={cart} profile={profile} busy={busy} preview={preview}
      onUpdate={(item,quantity)=>editCart(version=>api.update(token,item.id,quantity,version))}
      onRemove={item=>editCart(version=>api.remove(token,item.id,version))}
      onClear={()=>confirmAction('Clear your cart?','All items will be removed. Any pending preview will be invalidated.','Clear cart',()=>editCart(version=>api.clear(token,version)))}
      onPreview={manualReview}
      onBrowse={()=>{setPage('browse');setMobileCart(false)}}
      mobileOpen={mobileCart} onClose={()=>setMobileCart(false)}/>
    {checkoutOpen&&preview&&<CheckoutDialog preview={preview} cart={cart} busy={busy} onApprove={manualConfirm} onDecline={manualDecline} onClose={()=>setCheckoutOpen(false)}/>}
    {dialog&&<ConfirmDialog dialog={dialog} onClose={()=>setDialog(null)} onConfirm={()=>{const action=dialog.action;setDialog(null);action()}}/>}
  </div>
}
