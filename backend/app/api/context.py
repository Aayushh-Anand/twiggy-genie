from fastapi import APIRouter, Depends, Response
from app.api.genie import Principal,principal
from app.core.database import SessionLocal
from app.mcp.bridge import active_user
from app.mcp.contracts import Dish
from app.services import commerce_service as commerce
from app.services.context_suggestions import fetch_weather,period_at,rank_dishes

router=APIRouter(prefix="/api/ui",tags=["Context suggestions"])

@router.get("/suggestions")
def suggestions(response:Response,weather:bool=False,auth:Principal=Depends(principal)):
    response.headers["Cache-Control"]="no-store"
    # Only the selected dataset city is sent to the weather provider. Fetch
    # outside the database session; no actual address or coordinates shared.
    forecast=fetch_weather(auth.profile["city"]) if weather else None
    period=period_at()
    with SessionLocal() as db:
        user=active_user(db,auth.token)
        if user.city!=auth.profile["city"]:
            forecast=None
        if not user.city:
            return {"city":None,"period":period,"weather":None,"weather_requested":weather,"suggestions":[]}
        cart=commerce.view_cart(db,user)
        eligible=commerce.search_dishes(db,user,city=user.city,restaurant_id=cart["restaurant_id"],limit=3000,offset=0)
        # Do not recommend adding an item outside the remaining budget.
        remaining=cart["budget"]-cart["total"]
        rows=[]
        for row in eligible:
            fee=0 if cart["item_count"] else (row.get("delivery") or {}).get("delivery_fee",cart["delivery_fee"])
            if row["price"]+fee<=remaining:
                rows.append(Dish.model_validate(row).model_dump(mode="json"))
        return {"city":user.city,"period":period,"weather":forecast,"weather_requested":weather,"suggestions":rank_dishes(rows,period,forecast)}
