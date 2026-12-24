import test from 'node:test'
import assert from 'node:assert/strict'
import {EVALUATION_MAX_ORDER,demoProfile,preferencePayload,needsBudgetReset,orderBudget} from '../src/budget_policy.js'

test('demo form has no required user budget, evaluation ceiling supplied to API',()=>{
  assert.deepEqual(demoProfile({city:'Delhi',diet:'veg',allergens:[]}),{city:'Delhi',diet:'veg',allergens:[],budget:2000})
})
test('profile save resets legacy fixed amount only on explicit save',()=>{
  assert.equal(needsBudgetReset({default_budget:400}),true)
  assert.equal(needsBudgetReset({default_budget:EVALUATION_MAX_ORDER}),false)
  assert.deepEqual(preferencePayload({city:'Delhi',diet:'veg',address:' New Delhi ',allergens:['peanut']}),{
    city:'Delhi',diet:'veg',address:'New Delhi',allergens:['peanut'],default_budget:2000})
})
test('no budget card for default ceiling or legacy profile alone',()=>{
  assert.equal(orderBudget({budget:2000,requested_constraints:{budget:null}}),null)
  assert.equal(orderBudget({budget:400,requested_constraints:{budget:null}}),null)
  assert.equal(orderBudget(null),null)
})
test('show effective limit only when user requested a per-order budget',()=>{
  assert.equal(orderBudget({budget:600,requested_constraints:{budget:600}}),600)
  assert.equal(orderBudget({budget:400,requested_constraints:{budget:600}}),400)
})
