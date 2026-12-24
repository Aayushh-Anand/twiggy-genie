// UI compatibility with the existing challenge contract. This is the evaluation
// ceiling, not a user-facing saved preference. Backend remains authoritative.
export const EVALUATION_MAX_ORDER = 2000
export function needsBudgetReset(profile) {
  return Number.isInteger(profile?.default_budget) && profile.default_budget < EVALUATION_MAX_ORDER
}
export function demoProfile({city,diet,allergens}) {
  return {city,diet,allergens,budget:EVALUATION_MAX_ORDER}
}
export function preferencePayload({city,address,diet,allergens}) {
  return {city,address:address.trim(),diet,allergens,default_budget:EVALUATION_MAX_ORDER}
}
export function orderBudget(cart) {
  // Only show a spending target when one was explicitly requested for this order.
  const requested=cart?.requested_constraints?.budget
  if(!Number.isInteger(requested)||requested<1)return null
  return Number.isInteger(cart?.budget)?Math.min(requested,cart.budget):requested
}
