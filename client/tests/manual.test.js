import test from 'node:test'
import assert from 'node:assert/strict'
import {api,ApiError} from '../src/api.js'

const id='0ca4e9dc-82d7-4d44-82ba-bf232853c07b'
async function mocked(run, response={status:200,data:{ok:true}}) {
  const old=globalThis.fetch, calls=[]
  globalThis.fetch=async(path,options)=>{
    calls.push({path,...options})
    return new Response(response.status===204?null:JSON.stringify(response.data),{
      status:response.status,headers:{'Content-Type':'application/json'}
    })
  }
  try { await run(calls) } finally {globalThis.fetch=old}
}
test('catalog query encoded, authenticated, no browser token in URL',()=>mocked(async calls=>{
  await api.restaurants('secret','paneer & roti','North Indian',20)
  const req=calls[0],url=new URL(req.path,'http://localhost')
  assert.equal(url.pathname,'/api/ui/restaurants')
  assert.equal(url.searchParams.get('query'),'paneer & roti')
  assert.equal(url.searchParams.get('cuisine'),'North Indian')
  assert.equal(url.searchParams.get('offset'),'20')
  assert.equal(req.headers.Authorization,'Bearer secret')
  assert(!req.path.includes('secret'))
}))
test('menu request encodes restaurant ID, search and pagination',()=>mocked(async calls=>{
  await api.menu('t','R001',' paneer ',30)
  assert.equal(calls[0].path,'/api/ui/restaurants/R001/menu?offset=30&query=paneer')
}))
test('profile save sends strict version and clear consent',()=>mocked(async calls=>{
  const body={city:'Delhi',diet:'veg',allergens:[],address:'Demo',default_budget:500,expected_version:3,clear_cart:false}
  await api.saveProfile('t',body)
  assert.equal(calls[0].method,'PUT')
  assert.equal(calls[0].path,'/api/ui/profile')
  assert.deepEqual(JSON.parse(calls[0].body),body)
}))
test('manual add sends dish ID, quantity and cart version',()=>mocked(async calls=>{
  await api.add('t','D001',1,4)
  assert.equal(calls[0].method,'POST')
  assert.deepEqual(JSON.parse(calls[0].body),{dish_id:'D001',quantity:1,expected_version:4})
}))
test('review and explicit approval are distinct endpoints',()=>mocked(async calls=>{
  await api.preview('t',7);await api.confirm('t',id,7)
  assert.equal(calls[0].path,'/api/ui/checkout/preview')
  assert.deepEqual(JSON.parse(calls[0].body),{expected_version:7})
  assert.equal(calls[1].path,'/api/ui/checkout/confirm')
  assert.deepEqual(JSON.parse(calls[1].body),{confirmation_id:id,expected_version:7})
}))
test('decline is explicit and tolerates 204',()=>mocked(async calls=>{
  assert.equal(await api.decline('t',id),null)
  assert.equal(calls[0].path,'/api/ui/checkout/decline')
  assert.deepEqual(JSON.parse(calls[0].body),{confirmation_id:id})
},{status:204}))
test('manual order tracking and cancellation do not call Genie',()=>mocked(async calls=>{
  await api.track('t',id);await api.cancelOrder('t',id)
  assert.equal(calls[0].path,'/api/ui/orders/'+id)
  assert.equal(calls[0].method,'GET')
  assert.equal(calls[1].path,'/api/ui/orders/'+id+'/cancel')
  assert.equal(calls[1].method,'POST')
}))
test('stale approval error is descriptive and never retried',()=>mocked(async calls=>{
  await assert.rejects(api.confirm('t',id,1),e=>e instanceof ApiError&&e.status===409&&e.message.includes('/api/ui/checkout/confirm'))
  assert.equal(calls.length,1)
},{status:409,data:{detail:'Cart changed'}}))
