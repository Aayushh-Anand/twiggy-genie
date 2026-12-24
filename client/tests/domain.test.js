import test from 'node:test'
import assert from 'node:assert/strict'
import { approvalPayload, usablePreview, isApprovalText, updateTrace, cartFromTrace, remainingSeconds, cancellable, activeOrder } from '../src/domain.js'
import { discoverLogin } from '../src/auth.js'

const now = Date.parse('2026-12-24T12:00:00Z')
const cart = {cart_id:'123',version:2,total:300,items:[{id:'item',quantity:1}]}
const preview = {...cart,confirmation_id:'a1b2c3d4-1234-4abc-8234-123456789abc',expires_at:'2026-12-24T12:05:00Z',requires_confirmation:true}
test('approval binds exact visible preview ID',()=>{
 assert.deepEqual(approvalPayload('YES!',preview,cart,now),{message:'yes',confirmation_id:preview.confirmation_id})
})
test('approval rejects absent preview',()=> assert.throws(()=>approvalPayload('yes',null,cart,now)))
test('approval rejects stale cart version',()=> assert.throws(()=>approvalPayload('yes',preview,{...cart,version:3},now)))
test('approval rejects mismatched total',()=> assert.equal(usablePreview(preview,{...cart,total:301},now),false))
test('expired preview rejected',()=> assert.equal(usablePreview(preview,cart,Date.parse('2026-12-24T12:05:01Z')),false))
test('preview with invalid id/cap cannot authorize',()=>{
 assert.equal(usablePreview({...preview,confirmation_id:'bad'},cart,now),false)
 assert.equal(usablePreview({...preview,total:2001},{...cart,total:2001},now),false)
})
test('yes but make it two is an edit, not approval',()=>assert.deepEqual(approvalPayload('yes but make it two',preview,cart,now),{message:'yes but make it two'}))
test('question and reject not approval',()=>{assert.equal(isApprovalText('yes?'),false);assert.equal(isApprovalText('no'),false)})
test('remaining duration clamps to zero',()=>{assert.equal(remainingSeconds(preview,now),300);assert.equal(remainingSeconds(preview,now+999999),0)})
test('trace start plus result update matched entry',()=>{
 const initial=updateTrace([],'tool_start',{name:'view_cart'})
 const result=updateTrace(initial,'tool_result',{name:'view_cart',status:'success',duration_ms:25,result:cart})
 assert.equal(result.length,1);assert.equal(result[0].status,'success');assert.equal(initial[0].status,'running')
})
test('block trace works without start event',()=>assert.equal(updateTrace([],'tool_result',{name:'place_order',status:'blocked'})[0].status,'blocked'))
test('cart trace updates only from successful cart tool',()=>{
 const next={...cart,version:3,total:400}
 assert.equal(cartFromTrace({name:'add_to_cart',status:'success',result:next},cart).version,3)
 assert.equal(cartFromTrace({name:'add_to_cart',status:'error',result:next},cart),cart)
 assert.equal(cartFromTrace({name:'search_restaurants',status:'success',result:next},cart),cart)
})
test('order status cancellation rules',()=>{
 assert.equal(cancellable({status:'PLACED'}),true);assert.equal(cancellable({status:'PREPARING'}),false)
 assert.equal(activeOrder({status:'OUT_FOR_DELIVERY'}),true);assert.equal(activeOrder({status:'CANCELLED'}),false)
})
test('openapi login discovery supports verified JSON schema',()=>{
 const doc={paths:{'/api/auth/login':{post:{requestBody:{content:{'application/json':{schema:{$ref:'#/components/schemas/Login'}}}}}}},components:{schemas:{Login:{properties:{email:{},password:{}},required:['email','password']}}}}
 assert.deepEqual(discoverLogin(doc),{path:'/api/auth/login',media:'application/json',username:'email'})
})
test('does not invent login for eval token',()=>assert.equal(discoverLogin({paths:{'/api/eval/token':{post:{}}}}),null))

test('approval normalization matches server for whitespace before punctuation',()=>assert.deepEqual(approvalPayload('yes !',preview,cart,now),{message:'yes',confirmation_id:preview.confirmation_id}))
