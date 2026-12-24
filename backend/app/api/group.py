"""Capability-scoped group invites. Guests can view a redacted cart and add only.
Never mint a host JWT, expose the host profile, or accept a guest checkout.
"""
import hashlib
import json
import secrets
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.api.genie import Principal, principal
from app.api.ui_manual import leased
from app.core.database import SessionLocal
from app.genie import repository
from app.genie.settings import get_genie_settings
from app.mcp.bridge import search_restaurants, get_menu
from app.mcp.contracts import Search, Menu, RestaurantList, MenuResult
from app.models import User, Order, Cart
from app.models.group import GroupInvite
from app.services import commerce_service as commerce

router = APIRouter(prefix="/api/group", tags=["Group ordering"])

def now():
    return datetime.now(timezone.utc)

def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()

def profile_digest(user):
    data = {key:getattr(user,key,None) for key in ("city","diet","default_budget","address","lat","lng")}
    data["allergens"] = sorted(user.allergens or [])
    return digest(json.dumps(data, sort_keys=True, default=str))

def active(db, invite, user, cart):
    if not invite or invite.revoked or invite.expires_at <= now() or not user or not user.is_active or not cart:
        return False
    if invite.cart_id != cart.id or invite.profile_hash != profile_digest(user):
        return False
    # Any order placed after the link was created ends that group automatically,
    # including orders placed through Genie or the regular manual checkout.
    placed = db.scalar(select(Order.id).where(Order.user_id == user.id, Order.created_at >= invite.created_at).limit(1))
    return placed is None

def deny():
    return HTTPException(404, "Group link is expired, revoked, or no longer active.")

def read_identity(db, raw):
    if not raw or len(raw) != 43 or not all(c.isascii() and (c.isalnum() or c in "-_") for c in raw):
        raise deny()
    invite = db.scalar(select(GroupInvite).where(GroupInvite.token_hash == digest(raw)))
    if invite is None:
        raise deny()
    user = db.get(User, invite.owner_id)
    cart = db.get(Cart, invite.cart_id)
    if not active(db, invite, user, cart):
        raise deny()
    return invite, user, cart

def no_store(response:Response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"

class GuestAdd(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    dish_id: Annotated[str, Field(min_length=1,max_length=10)]
    quantity: Annotated[int, Field(strict=True,ge=1,le=5)] = 1
    expected_version: Annotated[int, Field(strict=True,ge=0)]

def guest_catalog(data, kind):
    # Return only the public catalog contract; omit distances and travel details
    # that could reveal the host's approximate address by triangulation.
    value=(RestaurantList if kind=="restaurants" else MenuResult).model_validate(data).model_dump(mode="json")
    dishes=([d for r in value["restaurants"] for d in r["matching_dishes"]] if kind=="restaurants" else value["dishes"])
    for dish in dishes:
        if dish.get("delivery"):
            dish["delivery"]={k:dish["delivery"][k] for k in ("eta_minutes","delivery_fee")}
    return value

def redacted(cart):
    return {
        **{key:cart[key] for key in ("restaurant_id","restaurant_name","version","item_count","subtotal","delivery_fee","total","budget")},
        "items":[{key:item[key] for key in ("dish_id","name","quantity","unit_price","line_total")} for item in cart["items"]],
    }

@router.get("/host")
def status(response:Response, auth:Principal=Depends(principal)):
    no_store(response)
    with SessionLocal() as db:
        user=db.get(User,auth.user_id)
        invite=db.get(GroupInvite,auth.user_id)
        cart=db.get(Cart,invite.cart_id) if invite else None
        enabled=active(db,invite,user,cart)
        return {"active":enabled,"expires_at":invite.expires_at.isoformat() if enabled else None}

@router.post("/host")
def create(response:Response, auth:Principal=Depends(principal)):
    no_store(response)
    with leased(auth) as (db,user,memory,_):
        cart=commerce.get_locked_cart(db,user)
        token=secrets.token_urlsafe(32)
        invite=db.get(GroupInvite,user.id)
        created=now(); expiry=created+timedelta(hours=2)
        if invite is None:
            invite=GroupInvite(owner_id=user.id)
            db.add(invite)
        invite.token_hash=digest(token)
        invite.cart_id=cart.id
        invite.profile_hash=profile_digest(user)
        invite.created_at=created
        invite.expires_at=expiry
        invite.revoked=False
        db.commit()
        return {"active":True,"invite_token":token,"expires_at":expiry.isoformat()}

@router.delete("/host")
def revoke(response:Response, auth:Principal=Depends(principal)):
    no_store(response)
    with leased(auth) as (db,user,memory,_):
        invite=db.get(GroupInvite,user.id)
        if invite:
            invite.revoked=True
        db.commit()
        return {"active":False}

@router.get("/guest")
def guest(response:Response, invite:Annotated[str|None,Header(alias="X-Group-Invite")]=None):
    no_store(response)
    with SessionLocal() as db:
        share,user,cart=read_identity(db,invite)
        # Pure read: no guest address, email, user id, preview, or order history.
        value=commerce.cart_snapshot(db,cart,user)
        return {"city":user.city,"expires_at":share.expires_at.isoformat(),"cart":redacted(value)}

@router.get("/guest/restaurants")
def guest_restaurants(
    response:Response,
    invite:Annotated[str|None,Header(alias="X-Group-Invite")]=None,
    query:Annotated[str|None,Query(max_length=100)]=None,
    offset:Annotated[int,Query(ge=0,le=3000)]=0,
):
    no_store(response)
    with SessionLocal() as db:
        _,user,_=read_identity(db,invite)
        return guest_catalog(search_restaurants(db,user,Search(query=(query or "").strip() or None,limit=20,offset=offset).model_dump()),"restaurants")

@router.get("/guest/restaurants/{restaurant_id}/menu")
def guest_menu(
    restaurant_id:Annotated[str,Path(min_length=1,max_length=10)],
    response:Response,
    invite:Annotated[str|None,Header(alias="X-Group-Invite")]=None,
    query:Annotated[str|None,Query(max_length=100)]=None,
    offset:Annotated[int,Query(ge=0,le=3000)]=0,
):
    no_store(response)
    with SessionLocal() as db:
        _,user,_=read_identity(db,invite)
        return guest_catalog(get_menu(db,user,Menu(restaurant_id=restaurant_id,query=(query or "").strip() or None,limit=30,offset=offset).model_dump()),"menu")

@router.post("/guest/items")
def add(request:GuestAdd,response:Response,invite:Annotated[str|None,Header(alias="X-Group-Invite")]=None):
    no_store(response)
    # Identity is looked up before acquiring the owner's lease. Recheck under
    # the user/cart lock in a fresh session to catch revoke, rotation or checkout.
    with SessionLocal() as db:
        share,_,_=read_identity(db,invite)
        owner=share.owner_id
    cfg=get_genie_settings()
    claim=repository.claim(owner,max(cfg.GENIE_LEASE_SECONDS,cfg.GENIE_TURN_TIMEOUT_SECONDS+45))
    memory=claim.memory.model_copy(deep=True)
    memory.pending=None
    memory.observations=[]
    try:
        with SessionLocal() as db:
            user=db.get(User,owner)
            if not user or not user.is_active:
                raise deny()
            cart=commerce.get_locked_cart(db,user)
            share,user,_=read_identity(db,invite)
            if share.owner_id!=owner:
                raise deny()
            if cart.version!=request.expected_version:
                raise HTTPException(409,"Cart changed. Refresh the shared cart and try again.")
            result=commerce.add_cart_item(db,user,request.dish_id,request.quantity)
            return redacted(result)
    finally:
        if not repository.finish(owner,claim.lease_token,memory):
            raise HTTPException(409,"Request lease expired. Refresh before retrying.")
