"""Deterministic contextual ranking over eligible catalog rows; no LLM/tool writes."""
from datetime import datetime, timedelta, timezone
import math
import threading
import time

import httpx
# Same six dataset city centres as the evaluation endpoint; never actual user GPS.
CITY_CENTERS={"Delhi":(28.6139,77.2090),"Mumbai":(19.0760,72.8777),
              "Bengaluru":(12.9716,77.5946),"Hyderabad":(17.3850,78.4867),
              "Pune":(18.5204,73.8567),"Chennai":(13.0827,80.2707)}

IST=timezone(timedelta(hours=5,minutes=30))
PERIOD_RULES={
    "Breakfast":("dosa","idli","vada","paratha","poha","upma"),
    "Lunch":("biryani","rice","dal","thali","khichdi","curry","masala","bowl"),
    "Evening snacks":("samosa","dabeli","bhel","roll","tikka","vada","pakora"),
    "Dinner":("biryani","rice","dal","khichdi","curry","masala","bowl"),
    "Late night":("khichdi","idli","roll","brownie","rice","custard"),
}
WEATHER_RULES={
    "Rainy":("pakora","samosa","vada","soup","khichdi","dal","roll"),
    "Cool":("soup","dal","khichdi","paratha","biryani","masala"),
    "Hot":("custard","lemon rice","salad","idli","bhel"),
}
CACHE={}
CACHE_LOCK=threading.Lock()

def period_at(moment=None):
    hour=(moment or datetime.now(IST)).astimezone(IST).hour
    return ("Breakfast" if 5<=hour<11 else "Lunch" if 11<=hour<16 else
            "Evening snacks" if 16<=hour<19 else "Dinner" if 19<=hour<23 else "Late night")

def weather_kind(temp,code):
    if code in {51,53,55,56,57,61,63,65,66,67,80,81,82,95,96,99}:
        return "Rainy"
    if temp>=30:
        return "Hot"
    if temp<=19:
        return "Cool"
    return "Mild"

def fetch_weather(city):
    """City center only, with 10-minute success cache. Failure means no weather."""
    if city not in CITY_CENTERS:
        return None
    with CACHE_LOCK:
        cached=CACHE.get(city)
        if cached and time.monotonic()-cached[0]<600:
            return cached[1]
    try:
        lat,lng=CITY_CENTERS[city]
        with httpx.Client(timeout=4.0,follow_redirects=False) as client:
            response=client.get("https://api.open-meteo.com/v1/forecast",params={
                "latitude":lat,"longitude":lng,"current":"temperature_2m,weather_code",
                "timezone":"Asia/Kolkata","temperature_unit":"celsius",
            })
            response.raise_for_status()
            current=response.json()["current"]
            temp=current["temperature_2m"];code=current["weather_code"]
            if not isinstance(temp,(int,float)) or isinstance(temp,bool) or not math.isfinite(temp) or not -80<=temp<=65 or type(code) is not int:
                return None
            stamp=datetime.fromisoformat(current["time"])
            if stamp.tzinfo is None:
                stamp=stamp.replace(tzinfo=IST)
            if abs((datetime.now(IST)-stamp).total_seconds())>3600:
                return None
            data={"temperature_c":round(temp,1),"condition":weather_kind(temp,code),
                  "observed_at":stamp.isoformat(),"source":"Open-Meteo"}
    except (httpx.HTTPError,ValueError,KeyError,TypeError):
        return None
    with CACHE_LOCK:
        CACHE[city]=(time.monotonic(),data)
    return data

def rank_dishes(rows, period, weather=None, limit=6):
    time_terms=PERIOD_RULES.get(period,())
    weather_terms=WEATHER_RULES.get((weather or {}).get("condition"),())
    def rank(d):
        name=d["name"].casefold()
        w=any(term in name for term in weather_terms)
        t=any(term in name for term in time_terms)
        return (-(2*int(w)+int(t)), -d["rating"],d["price"],d["id"])
    out=[];seen=set()
    for d in sorted(rows,key=rank):
        key=d["name"].casefold().split(" (")[0]
        if key in seen:
            continue
        seen.add(key)
        w=any(term in key for term in weather_terms)
        t=any(term in key for term in time_terms)
        reason=((weather or {}).get("condition","")+" weather pick") if w else period+" pick" if t else "Matches your saved preferences"
        out.append({"dish":d,"reason":reason})
        if len(out)>=limit:
            break
    return out
