"""Server-side approval and common explicit constraint extraction."""
import re
from datetime import datetime, timezone
from uuid import UUID

YES = {"yes", "yes please", "confirm", "confirmed", "confirm order",
       "place the order", "yes place the order", "yes confirm", "yes confirm order",
       "yes place it", "place it", "haan", "han", "ha", "haan kar do",
       "haan confirm", "ji haan", "yes order it"}
NO = {"no", "no thanks", "don't order", "do not order", "cancel", "cancel preview",
      "reject", "nahi", "nahin", "not now"}

def normalize(text):
    return " ".join(text.casefold().strip().rstrip(".!?").replace("’", "'").split())

def is_yes(text):
    return "?" not in text and normalize(text) in YES

def is_no(text):
    return normalize(text) in NO

def valid_preview(preview):
    try:
        UUID(str(preview["confirmation_id"]))
        expires = datetime.fromisoformat(preview["expires_at"].replace("Z", "+00:00"))
        return (preview["requires_confirmation"] is True and expires.tzinfo is not None
                and expires > datetime.now(timezone.utc)
                and isinstance(preview["total"], int) and not isinstance(preview["total"], bool)
                and 0 <= preview["total"] <= 2000
                and bool(preview["items"]))
    except (KeyError, TypeError, ValueError, AttributeError):
        return False

def cancel_target(text, last_order):
    value = normalize(text)
    # Only explicit standalone cancellation requests; no language-model cancellation.
    uuid_match = re.fullmatch(r"(?:please )?cancel (?:my )?order ([0-9a-f-]{36})(?: please)?", value)
    if uuid_match:
        try:
            return str(UUID(uuid_match.group(1)))
        except ValueError:
            return None
    if value in {"cancel my order", "cancel my last order", "cancel order", "cancel it",
                 "please cancel my order", "please cancel my last order"}:
        return last_order
    return None

ALIASES = {
    "peanuts": "peanut", "peanut": "peanut", "groundnuts": "peanut",
    "tree nuts": "tree_nut", "tree nut": "tree_nut", "tree_nut": "tree_nut",
    "gluten": "gluten", "soy": "soy", "soya": "soy", "eggs": "egg", "egg": "egg",
    "dairy": "dairy", "milk": "dairy", "shellfish": "shellfish",
}

def explicit_constraints(text):
    """Conservative patterns supplement the LLM; not a general language parser."""
    t = normalize(text)
    out = {}
    budget = re.search(r"(?:\bbudget(?:\s+of|\s+is|\s+up to)?|\bunder|\bwithin|\bat most|\bbelow|\bmax(?:imum)?)\s*[:=]?\s*(?:₹|rs\.?|inr)?\s*([0-9][0-9,]{0,6})(?![\d,.])\s*(?!\s*(?:minutes?|mins?\b|hours?\b|calories?\b|km\b))", t)
    if budget:
        amount = int(budget.group(1).replace(",", ""))
        if amount < 1:
            raise ValueError("Please specify a positive order budget.")
        out["budget"] = min(amount, 2000)
    eta = re.search(r"(?:\bwithin|\bunder|\bin|\bmax(?:imum)?|\bat most)\s+(\d{1,3})\s*(?:minutes?\b|mins?\b|m\b)", t)
    if eta:
        value = int(eta.group(1))
        if not 1 <= value <= 240:
            raise ValueError("Please specify a delivery limit from 1 to 240 minutes.")
        out["max_eta_minutes"] = value
    # Match affirmative diet statements. Do not interpret "not vegetarian" as veg.
    diet = re.search(r"(?:\bi am|\bi'm|\bim|\bonly|\bstrictly)\s+(?:a\s+)?(jain|vegetarian|veg|eggetarian|non[ -]?veg(?:etarian)?)\b", t)
    if not diet:
        diet = re.search(r"\b(jain|vegetarian|non[ -]?veg|eggetarian|veg)\s+(?:food|dishes|meal|only)\b", t)
        if diet and re.search(r"\b(?:not|no|avoid)\s+$", t[:diet.start()]):
            diet = None
    if diet:
        value = diet.group(1)
        out["diet"] = {"vegetarian": "veg", "non veg": "nonveg", "non-veg": "nonveg",
                       "nonvegetarian": "nonveg", "non-vegetarian": "nonveg",
                       "non vegetarian": "nonveg"}.get(value, value)
    if re.search(r"\b(?:not spicy|no spice|non[- ]spicy|without spice)\b", t):
        out["max_spice"] = 1
    elif re.search(r"\bmild(?:ly spicy)?\b", t):
        out["max_spice"] = 2

    excluded = set()
    if re.search(r"\b(?:no|without|avoid)\s+(?:sesame|mustard|fish|celery|lupin|sulphites|sulfites)\b", t):
        raise ValueError("That exclusion is not represented by the dataset allergen labels. I cannot verify a matching dish.")
    # Explicit allergy statements with unknown labels fail closed; no support
    # is claimed for unrepresented allergens or cross-contamination.
    for clause in re.finditer(r"\b(?:allergic to|allergy to|allergic against)\s+([^.;!?\n,]+(?:,\s*[^.;!?\n,]+)*)", t):
        if re.search(r"\bnot\s+$", t[:clause.start()]):
            continue
        fragment = re.split(r"(?:,\s*|\s+)(?:but|so|please|and i|and i'm|i am|i'm|im|order|find|with a budget|under|within)\b", clause.group(1), maxsplit=1)[0]
        for term in re.split(r"\s*(?:,|\band\b|/)\s*", fragment):
            term = term.strip()
            if term not in ALIASES:
                raise ValueError("Please confirm your allergens using supported dataset labels: peanut, tree nut, dairy, egg, gluten, soy or shellfish. I cannot verify other allergens.")
            excluded.add(ALIASES[term])
    for label, canonical in sorted(ALIASES.items(), key=lambda x: -len(x[0])):
        if re.search(r"\b(?:no|without|avoid)\s+" + re.escape(label) + r"\b", t) or re.search(r"\b" + re.escape(label) + r"[- ]free\b", t):
            excluded.add(canonical)
    # Handle lists such as 'no peanuts and dairy'.
    for match in re.finditer(r"\b(?:no|without|avoid)\s+([a-z_ ]+(?:[,/]\s*[a-z_ ]+)*)", t):
        fragment = match.group(1)
        for label, canonical in ALIASES.items():
            if re.search(r"\b(?:and\s+|,\s*|/\s*)" + re.escape(label) + r"\b", fragment):
                excluded.add(canonical)
    if excluded:
        out["exclude_allergens"] = sorted(excluded)
    return out
