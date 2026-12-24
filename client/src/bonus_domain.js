export function getInvite(hash) {
  const raw=new URLSearchParams((hash||'').replace(/^#/,'')).get('group')
  return raw&&/^[A-Za-z0-9_-]{43}$/.test(raw)?raw:''
}
export function inviteLink(origin,path,token) {
  return origin+path+'#group='+encodeURIComponent(token)
}
export function speechLanguage(lang) {return lang==='hi-IN'?'hi-IN':'en-IN'}

