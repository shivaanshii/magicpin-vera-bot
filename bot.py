import os
import time
import json
from datetime import datetime
from fastapi import FastAPI, Request, HTTPException
from pydantic import BaseModel, Field
from typing import Any, Optional, Dict, List, Tuple
from contextlib import asynccontextmanager

contexts: Dict[Tuple[str, str], dict] = {}
conversations: Dict[str, list] = {}
conversation_metadata: Dict[str, dict] = {}

START_TIME = time.time()

@asynccontextmanager
async def lifespan(app: FastAPI):
    global START_TIME
    START_TIME = time.time()
    yield

app = FastAPI(lifespan=lifespan)

class ContextPayload(BaseModel):
    scope: str
    context_id: str
    version: int
    payload: Dict[str, Any]
    delivered_at: str

class TickPayload(BaseModel):
    now: str
    available_triggers: List[str] = []

class ReplyPayload(BaseModel):
    conversation_id: str
    merchant_id: Optional[str] = None
    customer_id: Optional[str] = None
    from_role: str
    message: str
    received_at: str
    turn_number: int

@app.get("/v1/healthz")
async def healthz():
    counts = {"category": 0, "merchant": 0, "customer": 0, "trigger": 0}
    for (scope, _), _ in contexts.items():
        if scope in counts:
            counts[scope] += 1
    return {
        "status": "ok", 
        "uptime_seconds": int(time.time() - START_TIME), 
        "contexts_loaded": counts
    }

@app.get("/v1/metadata")
async def metadata():
    return {
        "team_name": "Antigravity Vera", 
        "team_members": ["Antigravity AI"], 
        "model": "gemini-2.0-flash",
        "approach": "Trigger-kind-specific grounding with rubric-enforced prompts. Branches on from_role in /v1/reply. Context passed through from tick to reply.",
        "contact_email": "hello@example.com",
        "version": "2.0.0", 
        "submitted_at": "2026-05-03T11:00:00Z"
    }

@app.post("/v1/context")
async def push_context(body: ContextPayload):
    key = (body.scope, body.context_id)
    cur = contexts.get(key)
    
    if cur and cur["version"] >= body.version:
        return {
            "accepted": False, 
            "reason": "stale_version", 
            "current_version": cur["version"]
        }
    
    contexts[key] = {
        "version": body.version, 
        "payload": body.payload
    }
    
    return {
        "accepted": True, 
        "ack_id": f"ack_{body.context_id}_v{body.version}",
        "stored_at": datetime.utcnow().isoformat() + "Z"
    }

from composer import compose_message, generate_reply

@app.post("/v1/tick")
async def tick(body: TickPayload):
    actions = []
    
    triggers_to_process = body.available_triggers[:20]

    for trg_id in triggers_to_process:
        trg_wrapper = contexts.get(("trigger", trg_id))
        if not trg_wrapper:
            continue
            
        trg = trg_wrapper["payload"]
        merchant_id = trg.get("merchant_id")
        customer_id = trg.get("customer_id")
        
        merch_wrapper = contexts.get(("merchant", merchant_id))
        if not merch_wrapper:
            continue
        merchant = merch_wrapper["payload"]
        
        cat_slug = merchant.get("category_slug")
        cat_wrapper = contexts.get(("category", cat_slug))
        category = cat_wrapper["payload"] if cat_wrapper else None
        
        cust_wrapper = contexts.get(("customer", customer_id)) if customer_id else None
        customer = cust_wrapper["payload"] if cust_wrapper else None
        
        if not (merchant and category):
            continue
            
        try:
            result = compose_message(
                category=category,
                merchant=merchant,
                trigger=trg,
                customer=customer
            )
            
            conversation_id = f"conv_{merchant_id}_{trg_id}"
            
            conversations.setdefault(conversation_id, []).append({
                "role": result.get("send_as", "vera"), 
                "msg": result.get("body", "")
            })
            
            conversation_metadata[conversation_id] = {
                "merchant_id": merchant_id,
                "customer_id": customer_id,
                "trigger_id": trg_id,
                "category_slug": cat_slug
            }
            
            actions.append({
                "conversation_id": conversation_id,
                "merchant_id": merchant_id,
                "customer_id": customer_id,
                "send_as": result.get("send_as", "vera"),
                "trigger_id": trg_id,
                "template_name": "vera_dynamic_v1",
                "template_params": [result.get("body", "")[:20]],
                "body": result.get("body", ""),
                "cta": result.get("cta", "open_ended"),
                "suppression_key": trg.get("suppression_key", ""),
                "rationale": result.get("rationale", "")
            })
        except Exception as e:
            print(f"Error composing message for {trg_id}: {e}")
            continue

    return {"actions": actions}

@app.post("/v1/reply")
async def reply(body: ReplyPayload):
    history = conversations.setdefault(body.conversation_id, [])
    history.append({
        "role": body.from_role, 
        "msg": body.message
    })
    
    meta = conversation_metadata.get(body.conversation_id, {})
    merchant_id = body.merchant_id or meta.get("merchant_id")
    customer_id = body.customer_id or meta.get("customer_id")
    trigger_id = meta.get("trigger_id")
    cat_slug = meta.get("category_slug")
    
    if not cat_slug and merchant_id:
        merch_wrapper = contexts.get(("merchant", merchant_id))
        if merch_wrapper:
            cat_slug = merch_wrapper["payload"].get("category_slug")
            
    merchant = contexts.get(("merchant", merchant_id))["payload"] if merchant_id and contexts.get(("merchant", merchant_id)) else None
    customer = contexts.get(("customer", customer_id))["payload"] if customer_id and contexts.get(("customer", customer_id)) else None
    trigger = contexts.get(("trigger", trigger_id))["payload"] if trigger_id and contexts.get(("trigger", trigger_id)) else None
    category = contexts.get(("category", cat_slug))["payload"] if cat_slug and contexts.get(("category", cat_slug)) else None
    
    try:
        result = generate_reply(
            history=history,
            from_role=body.from_role,
            merchant=merchant,
            customer=customer,
            trigger=trigger,
            category=category
        )
        
        if result.get("action") == "send":
            history.append({
                "role": "vera",
                "msg": result.get("body", "")
            })
            
        return result
    except Exception as e:
        print(f"Error handling reply for {body.conversation_id}: {e}")
        return {
            "action": "end",
            "rationale": "Graceful exit due to processing error."
        }

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8080))
    uvicorn.run(app, host="0.0.0.0", port=port)
