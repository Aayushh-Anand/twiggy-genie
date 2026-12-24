import test from 'node:test'
import assert from 'node:assert/strict'
import {api} from '../src/api.js'
import {getInvite,inviteLink,speechLanguage} from '../src/bonus_domain.js'
import {approvalPayload,isApprovalText} from '../src/domain.js'
const invite='A'.repeat(43),token='hostJWT'
async function mocked(run,data={ok:true},status=200){
 const old=globalThis.fetch,calls=[]
 globalThis.fetch=async(path,opts)=>{calls.push({path,...opts});return new Response(JSON.stringify(data),{status,headers:{'Content-Type':'application/json'}})}
 try{await run(calls)}finally{globalThis.fetch=old}
}
test('invite is a URL fragment rather than query parameter',()=>{
 const url=new URL(inviteLink('https://example.org','/',invite))
 assert.equal(url.search,'');assert.equal(getInvite(url.hash),invite)
 assert.equal(getInvite('#group=invalid'),'')
})
test('voice selects supported Indian locale only',()=>{
 assert.equal(speechLanguage('hi-IN'),'hi-IN')
 assert.equal(speechLanguage('en-IN'),'en-IN')
 assert.equal(speechLanguage('en-US'),'en-IN')
})
test('Hinglish and Hindi explicit approval match the guard; questions do not',()=>{
 assert.equal(isApprovalText('haan order kar do'),true)
 assert.equal(isApprovalText('हाँ ऑर्डर कर दो।'),true)
 assert.equal(isApprovalText('haan order kar do?'),false)
 assert.equal(isApprovalText('haan but change quantity'),false)
 assert.throws(()=>approvalPayload('हाँ ऑर्डर कर दो।',null,null))
})
test('guest capability is sent only via dedicated header, never JWT or URL',()=>mocked(async c=>{
 await api.guestState(invite);await api.guestRestaurants(invite,'dosa',0);await api.guestMenu(invite,'R001','',30)
 for(const req of c){assert.equal(req.headers['X-Group-Invite'],invite);assert.equal(req.headers.Authorization,undefined);assert(!req.path.includes(invite))}
 assert.equal(c[2].path,'/api/group/guest/restaurants/R001/menu?offset=30')
}))
test('guest add is scoped and versioned',()=>mocked(async c=>{
 await api.guestAdd(invite,'D0001',1,4)
 assert.equal(c[0].path,'/api/group/guest/items')
 assert.deepEqual(JSON.parse(c[0].body),{dish_id:'D0001',quantity:1,expected_version:4})
 assert.equal(c[0].headers.Authorization,undefined)
}))
test('host create and revoke use bearer JWT, not guest token',()=>mocked(async c=>{
 await api.createGroup(token);await api.revokeGroup(token)
 assert.equal(c[0].path,'/api/group/host');assert.equal(c[0].method,'POST')
 assert.equal(c[1].method,'DELETE')
 for(const req of c){assert.equal(req.headers.Authorization,'Bearer '+token);assert.equal(req.headers['X-Group-Invite'],undefined)}
}))
test('weather lookup explicitly selected, default false',()=>mocked(async c=>{
 await api.suggestions(token);await api.suggestions(token,true)
 assert.equal(c[0].path,'/api/ui/suggestions?weather=false')
 assert.equal(c[1].path,'/api/ui/suggestions?weather=true')
}))
test('guest stale add error does not retry',()=>mocked(async c=>{
 await assert.rejects(api.guestAdd(invite,'D0001',1,1),e=>e.status===409)
 assert.equal(c.length,1)
},{detail:'Cart changed'},409))
