import React,{useEffect,useRef,useState} from 'react'
import {ArrowLeft,ArrowRight,Check,Clock3,CloudSun,CookingPot,Copy,Link2,Mic,MicOff,Plus,Search,ShoppingCart,Square,Users,Volume2} from 'lucide-react'
import {api} from './api.js'
import {Brand} from './Auth.jsx'
import {money} from './domain.js'

import {inviteLink,speechLanguage} from './bonus_domain.js'
export {getInvite} from './bonus_domain.js'

export function VoiceInput({language,setLanguage,disabled,onTranscript,onError}) {
  const ref=useRef(null),mounted=useRef(true)
  const [listening,setListening]=useState(false)
  const Recognition=typeof window!=='undefined'&&(window.SpeechRecognition||window.webkitSpeechRecognition)
  useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;ref.current?.abort();ref.current=null}},[])
  useEffect(()=>{if(disabled&&ref.current){ref.current.abort();ref.current=null;setListening(false)}},[disabled])
  const start=()=>{
    if(ref.current){ref.current.stop();return}
    if(!Recognition){onError(new Error('Speech recognition is not supported in this browser. Type your request instead.'));return}
    window.speechSynthesis?.cancel()
    const recognition=new Recognition()
    recognition.lang=speechLanguage(language);recognition.continuous=false;recognition.interimResults=false;recognition.maxAlternatives=1
    recognition.onresult=e=>{
      if(!mounted.current||ref.current!==recognition)return
      const transcript=Array.from(e.results).filter(x=>x.isFinal).map(x=>x[0].transcript).join(' ').trim()
      if(transcript)onTranscript(transcript)
    }
    recognition.onerror=e=>{
      if(mounted.current&&ref.current===recognition&&e.error!=='aborted')onError(new Error(e.error==='not-allowed'?'Microphone permission denied. You can still type your request.':'Speech recognition unavailable ('+e.error+'). Try typing.'))
    }
    recognition.onend=()=>{if(mounted.current&&ref.current===recognition){ref.current=null;setListening(false)}}
    try{ref.current=recognition;recognition.start();setListening(true)}catch{ref.current=null;setListening(false);onError(new Error('Microphone could not start. Check browser permissions.'))}
  }
  return <div className="voice-controls">
    <select className="voice-language" aria-label="Voice input language" value={language} disabled={listening||disabled} onChange={e=>setLanguage(e.target.value)}><option value="en-IN">English (India)</option><option value="hi-IN">Hindi / Hinglish</option></select>
    <button type="button" className={'icon-button voice-mic '+(listening?'listening':'')} disabled={disabled||!Recognition} aria-pressed={listening} aria-label={listening?'Stop listening':'Speak your request'} title={Recognition?'Dictate request':'Speech recognition is unsupported'} onClick={start}>{listening?<MicOff size={19}/>:<Mic size={19}/>}</button>
    {listening&&<span role="status" className="voice-status">Listening…</span>}
  </div>
}

export function SpeakReply({text,language}) {
  const [speaking,setSpeaking]=useState(false)
  const utteranceRef=useRef(null)
  useEffect(()=>()=>{if(utteranceRef.current)window.speechSynthesis?.cancel()},[])
  const supported=typeof window!=='undefined'&&Boolean(window.speechSynthesis&&window.SpeechSynthesisUtterance)
  function speak(){
    const synth=window.speechSynthesis
    if(speaking){synth.cancel();utteranceRef.current=null;setSpeaking(false);return}
    synth.cancel()
    const u=new window.SpeechSynthesisUtterance(String(text).replace(/\*\*/g,'').slice(0,3500))
    u.lang=speechLanguage(language)
    const voices=synth.getVoices()
    const voice=voices.find(v=>v.lang===u.lang)||voices.find(v=>v.lang.startsWith(u.lang.slice(0,2)))
    if(voice)u.voice=voice
    utteranceRef.current=u
    u.onend=u.onerror=()=>{if(utteranceRef.current===u){utteranceRef.current=null;setSpeaking(false)}}
    setSpeaking(true)
    try{synth.speak(u)}catch{utteranceRef.current=null;setSpeaking(false)}
  }
  return supported?<button className="text-button speak-reply" aria-label={speaking?'Stop reading reply':'Read reply aloud'} onClick={speak}>{speaking?<Square size={13}/>:<Volume2 size={15}/>} {speaking?'Stop':'Listen'}</button>:null
}

export function ContextPicks({token,profile,cart,busy,onAdd,onError}) {
  const [weather,setWeather]=useState(false),[data,setData]=useState(null),[loading,setLoading]=useState(true),[error,setError]=useState('')
  useEffect(()=>{
    const controller=new AbortController()
    setLoading(true);setError('')
    api.suggestions(token,weather,controller.signal).then(x=>{if(!controller.signal.aborted)setData(x)}).catch(e=>{if(!controller.signal.aborted){setError(e.message);if(e.status===401)onError(e)}}).finally(()=>{if(!controller.signal.aborted)setLoading(false)})
    return()=>controller.abort()
  },[token,profile.city,cart.version,weather,onError])
  return <section className="context-card">
    <div className="context-head"><div className="context-heading"><span className="browse-food-icon"><CloudSun size={24}/></span><div><h2>{data?.period||'For you'} picks</h2><p>{data?.weather?data.weather.condition+' · '+data.weather.temperature_c+'°C in '+data.city:'Based on your meal time and preferences'}</p></div></div><button className="secondary-button" disabled={loading} onClick={()=>setWeather(x=>!x)}>{weather?'Time only':'Use weather'}</button></div>
    {weather&&data?.weather&&<small>Weather model data: Open-Meteo · {new Date(data.weather.observed_at).toLocaleTimeString('en-IN',{hour:'2-digit',minute:'2-digit',timeZone:'Asia/Kolkata'})} IST</small>}
    {weather&&!data?.weather&&!loading&&<small>Weather unavailable. Showing time-based picks instead.</small>}
    {error?<p role="alert" className="context-error">{error}</p>:loading?<p className="context-loading">Finding matching dishes…</p>:!data?.suggestions?.length?<p className="context-loading">No picks meet your current preferences and remaining budget.</p>:<div className="context-grid">{data.suggestions.slice(0,6).map(({dish,reason})=><div className="context-dish" key={dish.id}><span className="context-reason">{reason}</span><strong>{dish.name}</strong><small>{dish.restaurant_name}</small><div><span>{money(dish.price)}</span><button disabled={busy||Boolean(cart.restaurant_id&&cart.restaurant_id!==dish.restaurant_id)} className="text-button" onClick={()=>onAdd(dish)}><Plus size={15}/> Add</button></div></div>)}</div>}
    <small className="context-foot">Weather uses the selected city centre only. These suggestions never place orders automatically.</small>
  </section>
}

export function GroupHost({state,cart,busy,onCreate,onRevoke}) {
  const [link,setLink]=useState(''),[copied,setCopied]=useState(false)
  const input=useRef(null)
  useEffect(()=>{if(!state?.active){setLink('');setCopied(false)}},[state?.active])
  async function create(){
    const data=await onCreate()
    if(data?.invite_token){setLink(inviteLink(window.location.origin,window.location.pathname,data.invite_token));setCopied(false)}
  }
  async function copy(){
    try{await navigator.clipboard.writeText(link);setCopied(true)}catch{input.current?.select();setCopied(false)}
  }
  return <section className="page-content group-page">
    <div className="section-heading"><div><h1>Group order</h1><p>Invite friends to add dishes to your cart. You remain the only person who can review and place the order.</p></div></div>
    <div className="group-card"><span className="browse-food-icon"><Users size={28}/></span><div><h2>{state?.active?'Your group link is active':'Start a shared cart'}</h2><p>Anyone with the link can add eligible dishes to your current cart for up to two hours. The host’s saved diet, exclusions, budget and one-restaurant rule apply to everyone.</p></div>
      {state?.active&&<div className="group-status"><span className="pref-pill"><Check size={14}/> Active</span><span><Clock3 size={14}/> Expires {new Date(state.expires_at).toLocaleTimeString('en-IN',{hour:'numeric',minute:'2-digit'})}</span></div>}
      {link&&state?.active&&<div className="group-link-row"><input ref={input} aria-label="Shared group link" readOnly value={link} onClick={e=>e.target.select()}/><button className="primary-button" onClick={copy}><Copy size={16}/>{copied?'Copied':'Copy'}</button></div>}
      {state?.active&&!link&&<p className="group-hint">For security, an existing raw invite token is not stored. Generate a replacement link to share again.</p>}
      <div className="group-buttons"><button className="primary-button" disabled={busy} onClick={create}><Link2 size={17}/>{state?.active?'Replace invite link':'Create group link'}</button>{state?.active&&<button className="secondary-button" disabled={busy} onClick={onRevoke}>Close link</button>}</div>
      <p className="group-hint">Close the link when your friends finish adding items, then review the cart. Changing your saved profile or placing an order automatically invalidates it. Localhost links work only on this computer until the app is deployed to a shared HTTPS URL.</p>
    </div>
    <div className="group-card"><h2>Shared cart</h2><p>{cart.item_count} items · {money(cart.total)} / {money(cart.budget)} including delivery</p><div className="matching-dishes">{cart.items.map(i=><div key={i.id}><span>{i.quantity} × {i.name}</span><strong>{money(i.line_total)}</strong></div>)}</div><small>Changes appear automatically while your invite is active. No split payments or participant accounts in this MVP.</small></div>
  </section>
}

export function GuestPage({invite}) {
  const [state,setState]=useState(null),[error,setError]=useState(''),[closed,setClosed]=useState(false),[loading,setLoading]=useState(true),[busy,setBusy]=useState(false)
  const [restaurant,setRestaurant]=useState(null),[query,setQuery]=useState(''),[search,setSearch]=useState(''),[offset,setOffset]=useState(0),[catalog,setCatalog]=useState(null),[catalogError,setCatalogError]=useState('')
  const alive=useRef(true),lock=useRef(false),epoch=useRef(0)
  const limit=restaurant?30:20
  const report=e=>{if(alive.current){setError(e.message);if(e.status===404)setClosed(true)}}
  useEffect(()=>{
    alive.current=true;let disposed=false
    const refresh=async()=>{
      if(lock.current)return
      const version=epoch.current
      try{const result=await api.guestState(invite);if(!disposed&&!lock.current&&epoch.current===version){setState(result);setClosed(false)}}
      catch(e){if(!disposed&&epoch.current===version)report(e)}
      finally{if(!disposed)setLoading(false)}
    }
    refresh();const timer=setInterval(refresh,5000)
    return()=>{alive.current=false;disposed=true;clearInterval(timer)}
  },[invite])
  useEffect(()=>{
    if(!state||closed)return
    const controller=new AbortController()
    setCatalog(null);setCatalogError('')
    const promise=restaurant?api.guestMenu(invite,restaurant.id,search,offset,controller.signal):api.guestRestaurants(invite,search,offset,controller.signal)
    promise.then(x=>{if(!controller.signal.aborted)setCatalog(x)}).catch(e=>{if(!controller.signal.aborted){setCatalogError(e.message);if(e.status===404)setClosed(true)}})
    return()=>controller.abort()
  },[invite,Boolean(state),closed,restaurant,search,offset,state?.cart.version])
  async function add(dish){
    if(lock.current||closed||!state)return
    lock.current=true;epoch.current++;setBusy(true);setError('')
    try{
      const cart=await api.guestAdd(invite,dish.id,1,state.cart.version)
      if(alive.current)setState(old=>({...old,cart}))
    }catch(e){
      report(e)
      if(e.status!==404)try{const current=await api.guestState(invite);if(alive.current)setState(current)}catch(ex){report(ex)}
    }finally{lock.current=false;if(alive.current)setBusy(false)}
  }
  const open=r=>{setRestaurant(r);setQuery('');setSearch('');setOffset(0)}
  const list=restaurant?catalog?.dishes:catalog?.restaurants
  return <div className="guest-screen">
    <header className="guest-header"><Brand/><span className="pref-pill"><Users size={15}/> Shared cart</span></header>
    <main className="guest-main">
      <h1>Let's order together.</h1><p>Add dishes to the host's cart. Only the host can confirm or place the order.</p>
      {error&&<div className="error-box" role="alert">{error}</div>}
      {loading?<div className="page-empty">Connecting to group…</div>:closed||!state?<div className="page-empty"><Users size={42}/><h2>Group link unavailable</h2><p>Ask the host for a new invite. No orders can be placed here.</p></div>:<div className="guest-grid">
        <div>
          {restaurant&&<button className="text-button" onClick={()=>open(null)}><ArrowLeft size={16}/> Restaurants</button>}
          <h2>{restaurant?restaurant.name:'Restaurants in '+state.city}</h2>
          <form className="browse-search" onSubmit={e=>{e.preventDefault();setSearch(query.trim());setOffset(0)}}><div className="browse-input"><Search size={18}/><input aria-label="Search food" placeholder="Search…" value={query} maxLength={100} onChange={e=>setQuery(e.target.value)}/></div><button className="primary-button">Search</button></form>
          {catalogError?<p role="alert">{catalogError}</p>:!catalog?<p>Loading eligible options…</p>:!list?.length?<p>No matching items.</p>:<div className="browse-grid">{restaurant?list.map(d=><article className="browse-card" key={d.id}><span className="browse-food-icon"><CookingPot size={23}/></span><h3>{d.name}</h3><p>{money(d.price)}</p><button className="primary-button full" disabled={busy||Boolean(state.cart.restaurant_id&&state.cart.restaurant_id!==d.restaurant_id)} onClick={()=>add(d)}><Plus size={16}/> Add</button></article>):list.map(r=><article className="browse-card" key={r.id}><span className="browse-food-icon"><CookingPot size={23}/></span><h3>{r.name}</h3><p>{r.cuisine} · {r.rating} ★</p><button className="secondary-button full" onClick={()=>open(r)}>View menu <ArrowRight size={16}/></button></article>)}</div>}
          {catalog?.count>0&&<div className="browse-pagination"><button className="secondary-button" disabled={!offset} onClick={()=>setOffset(x=>Math.max(0,x-limit))}>Previous</button><span>{offset+1}–{Math.min(offset+limit,catalog.count)} of {catalog.count}</span><button className="secondary-button" disabled={offset+limit>=catalog.count||offset+limit>3000} onClick={()=>setOffset(x=>x+limit)}>Next</button></div>}
        </div>
        <aside className="group-card guest-cart"><h2><ShoppingCart size={21}/> Shared cart</h2><p>{state.cart.restaurant_name||'No restaurant selected'}</p><div className="matching-dishes">{state.cart.items.map(i=><div key={i.dish_id}><span>{i.quantity} × {i.name}</span><strong>{money(i.line_total)}</strong></div>)}</div><div className="bill"><div><span>Delivery</span><span>{money(state.cart.delivery_fee)}</span></div><div className="bill-total"><strong>Total</strong><strong>{money(state.cart.total)}</strong></div></div><small>Budget {money(state.cart.budget)} · Already-added dishes can only be edited by the host.</small></aside>
      </div>}
      <a className="text-button guest-leave" href={window.location.pathname}>Leave group</a>
    </main>
  </div>
}
