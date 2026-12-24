import React, { useEffect, useRef, useState } from 'react'
import { ArrowRight, ChevronRight, CircleAlert, Eye, EyeOff, LockKeyhole, Sparkles, Utensils } from 'lucide-react'
import { api } from './api.js'
import { ALLERGENS, CITIES, DIETS, label, money } from './domain.js'
import { loadLogin, login } from './auth.js'

export function Brand({ light = false }) {
  return <div className={'brand ' + (light ? 'brand-light' : '')}>
    <span className="brand-mark"><Utensils size={21} strokeWidth={2.8}/><span className="brand-spark"><Sparkles size={11}/></span></span>
    <span className="brand-word">twiggy<span>genie</span><small>INTELLIGENT FOOD ORDERING</small></span>
  </div>
}
const DEMO = import.meta.env.VITE_ENABLE_DEMO === 'true' || (import.meta.env.DEV && import.meta.env.VITE_ENABLE_DEMO !== 'false')
export default function Auth({ onEnter, initialError }) {
  const [mode, setMode] = useState(DEMO ? 'demo' : 'token')
  const [city,setCity] = useState('Delhi')
  const [diet,setDiet] = useState('veg')
  const [budget,setBudget] = useState('500')
  const [allergens,setAllergens] = useState([])
  const [token,setToken] = useState('')
  const [identity,setIdentity] = useState('')
  const [password,setPassword] = useState('')
  const [showPassword,setShowPassword] = useState(false)
  const [loginConfig,setLoginConfig] = useState(null)
  const [error,setError] = useState(initialError || '')
  const [busy,setBusy] = useState(false)
  const lock = useRef(false)
  useEffect(() => { let alive = true; loadLogin().then(c => { if (alive) setLoginConfig(c) }); return () => { alive = false } }, [])
  const toggleAllergen = a => setAllergens(old => old.includes(a) ? old.filter(x=>x!==a) : [...old,a])
  function changeMode(next) { if (!busy) { setMode(next); setError(''); setShowPassword(false); setPassword(''); setToken('') } }
  async function submit(e) {
    e.preventDefault()
    if (lock.current) return
    lock.current = true; setBusy(true); setError('')
    try {
      let value
      if (mode === 'demo') {
        const amount = Number(budget)
        if (!Number.isInteger(amount) || amount < 1 || amount > 2000) throw new Error('Enter a whole-rupee budget between ₹1 and ₹2,000.')
        const result = await api.demo({diet, allergens, city, budget:amount})
        value = result?.token
      } else if (mode === 'login') {
        if (!loginConfig) throw new Error('Credential sign-in is not available.')
        value = await login(loginConfig, identity.trim(), password)
      } else value = token.trim()
      if (typeof value !== 'string' || !value || /\s/.test(value)) throw new Error('Enter a valid bearer token without the Bearer prefix.')
      await onEnter(value)
    } catch(e) {
      setError(e.message || 'Unable to connect to Genie.')
    } finally { lock.current = false; setBusy(false) }
  }
  return <div className="auth-layout">
    <section className="auth-main">
      <Brand/>
      <div className="auth-form-wrap">
        <div className="auth-heading"><span className="eyebrow"><Sparkles size={15}/> YOUR FOOD COMPANION</span><h1>Good food.<br/>Less guesswork.</h1><p>Set your preferences, then tell Genie what you're craving.</p></div>
        <div className="auth-tabs" role="group" aria-label="Authentication method">
          {DEMO && <button className={mode==='demo'?'active':''} onClick={()=>changeMode('demo')} disabled={busy}>Demo profile</button>}
          {loginConfig && <button className={mode==='login'?'active':''} onClick={()=>changeMode('login')} disabled={busy}>Sign in</button>}
          <button className={mode==='token'?'active':''} onClick={()=>changeMode('token')} disabled={busy}>Bearer token</button>
        </div>
        <form onSubmit={submit} className="auth-form">
          {mode==='demo' && <>
            <div className="field-row">
              <label>Delivery city<select value={city} onChange={e=>setCity(e.target.value)}>{CITIES.map(c=><option key={c}>{c}</option>)}</select></label>
              <label>Dietary preference<select value={diet} onChange={e=>setDiet(e.target.value)}>{['any','veg','jain','egg','nonveg'].map(d=><option key={d} value={d}>{DIETS[d]}</option>)}</select></label>
            </div>
            <label>Default budget (INR)<div className="input-with-prefix"><span>₹</span><input type="number" min="1" max="2000" step="1" required value={budget} onChange={e=>setBudget(e.target.value)}/></div></label>
            <fieldset className="allergen-field"><legend>Exclude allergens <span>(optional)</span></legend><div className="allergen-options">{ALLERGENS.map(a=><button type="button" key={a} aria-pressed={allergens.includes(a)} className={'pill '+(allergens.includes(a)?'selected':'')} onClick={()=>toggleAllergen(a)}>{label(a)}</button>)}</div></fieldset>
            <div className="form-note"><LockKeyhole size={15}/> Demo account · simulated orders only</div>
          </>}
          {mode==='login' && <>
            <label>{loginConfig?.username==='email'?'Email':'Username'}<input type={loginConfig?.username==='email'?'email':'text'} autoComplete="username" value={identity} onChange={e=>setIdentity(e.target.value)} required/></label>
            <label>Password<div className="input-with-prefix password"><input type={showPassword?'text':'password'} autoComplete="current-password" value={password} onChange={e=>setPassword(e.target.value)} required/><button type="button" aria-label={showPassword?'Hide password':'Show password'} onClick={()=>setShowPassword(!showPassword)}>{showPassword?<EyeOff size={17}/>:<Eye size={17}/>}</button></div></label>
          </>}
          {mode==='token' && <><label>Existing account token<div className="input-with-prefix password"><input type={showPassword?'text':'password'} placeholder="Paste your JWT" autoComplete="off" value={token} onChange={e=>setToken(e.target.value)} required/><button type="button" aria-label={showPassword?'Hide token':'Show token'} onClick={()=>setShowPassword(!showPassword)}>{showPassword?<EyeOff size={17}/>:<Eye size={17}/>}</button></div></label><p className="form-note">Use a JWT from your existing authenticated backend. Never paste a Gemini API key.</p></>}
          {error && <div className="error-box" role="alert"><CircleAlert size={18}/><span>{error}</span></div>}
          <button className="primary-button auth-submit" disabled={busy} type="submit">{busy ? 'Connecting…' : mode==='demo'?'Start with Genie':'Continue to Genie'} {!busy && <ArrowRight size={19}/>}</button>
        </form>
      </div>
      <footer className="auth-footer"><span>Powered by Genie & MCP</span><span>Simulated ordering</span></footer>
    </section>
    <section className="auth-visual" aria-label="Illustrative paneer tikka photography">
      <div className="auth-visual-copy"><span className="visual-dot"><Sparkles size={20}/></span><h2>Cravings meet<br/>your constraints.</h2><p>Discover meals with your budget, diet, and preferences in mind.</p><div className="visual-tags"><span>Diet-aware</span><span>Budget-first</span><span>You approve</span></div></div>
      <span className="photo-note">Illustrative food photography</span>
    </section>
  </div>
}
