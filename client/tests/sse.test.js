import test from 'node:test'
import assert from 'node:assert/strict'
import {createSseParser, streamChat} from '../src/api.js'
const frame=(event,payload)=>'event: '+event+'\ndata: '+JSON.stringify(payload)+'\n\n'
const valid={status:'reply',reply:'Hello',cart:null}
test('stream parser accepts arbitrary one-character chunks and heartbeats',()=>{
 const events=[];const p=createSseParser(x=>events.push(x));const text=': heartbeat\n\n'+frame('tool_start',{name:'view_cart'})+frame('final',valid)
 for(const c of text)p.push(c)
 p.end();assert.deepEqual(events.map(x=>x.event),['tool_start','final'])
})
test('CRLF split across chunks and multiline data',()=>{
 const events=[];const p=createSseParser(x=>events.push(x))
 for(const c of ['event: hi\r','\ndata: first\r','\ndata: second\r\n','\r','\n'])p.push(c)
 p.end();assert.deepEqual(events,[{event:'hi',data:'first\nsecond'}])
})
test('unframed truncated final cannot dispatch',()=>{
 const events=[];const p=createSseParser(x=>events.push(x))
 p.push('event: final\ndata: '+JSON.stringify(valid)+'\n');p.end();assert.equal(events.length,0)
})
test('streamChat sends auth only as header, emits progress and final',async t=>{
 const orig=globalThis.fetch;t.after(()=>{globalThis.fetch=orig})
 const seen=[]
 globalThis.fetch=async (url,options)=>{
   assert.equal(url,'/api/genie/chat/stream');assert.equal(options.headers.Authorization,'Bearer my-token')
   assert.deepEqual(JSON.parse(options.body),{message:'hello'})
   return new Response(frame('tool_start',{name:'view_cart'})+frame('final',valid),{headers:{'content-type':'text/event-stream'}})
 }
 const got=await streamChat('my-token',{message:'hello'},(event,payload)=>seen.push(event))
 assert.equal(got.reply,'Hello');assert.deepEqual(seen,['tool_start'])
})
test('streamChat rejects broken stream without final',async t=>{
 const orig=globalThis.fetch;t.after(()=>{globalThis.fetch=orig})
 globalThis.fetch=async()=>new Response(frame('tool_result',{name:'view_cart',status:'success'}),{headers:{'content-type':'text/event-stream'}})
 await assert.rejects(streamChat('token',{message:'hello'}),/interrupted/)
})
test('streamChat respects SSE error status',async t=>{
 const orig=globalThis.fetch;t.after(()=>{globalThis.fetch=orig})
 globalThis.fetch=async()=>new Response(frame('error',{status:409,message:'Busy'}),{headers:{'content-type':'text/event-stream'}})
 await assert.rejects(streamChat('token',{message:'hello'}),e=>e.status===409&&e.message==='Busy')
})
