import os
import re
import json
from openai import OpenAI

_gemini_key = os.environ.get("GEMINI_API_KEY", "")
_groq_key   = os.environ.get("OPENAI_API_KEY", "")

if _gemini_key:
    client = OpenAI(
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        api_key=_gemini_key
    )
    MODEL_NAME = os.environ.get("LLM_MODEL", "gemini-2.0-flash")
else:
    client = OpenAI(
        base_url="https://api.groq.com/openai/v1",
        api_key=_groq_key
    )
    MODEL_NAME = os.environ.get("LLM_MODEL", "llama-3.3-70b-versatile")


def _get_digest_item(digest: list, item_id: str) -> dict:
    return next((d for d in digest if d.get("id") == item_id), digest[0] if digest else {})


def _build_trigger_instruction(trigger: dict, merchant: dict, category: dict) -> str:
    kind    = trigger.get("kind", "")
    payload = trigger.get("payload", {})
    urgency = trigger.get("urgency", 2)
    perf    = merchant.get("performance", {})
    identity= merchant.get("identity", {})
    name    = identity.get("name", "the merchant")
    offers  = [o["title"] for o in merchant.get("offers", []) if o.get("status") == "active"]
    peer    = category.get("peer_stats", {})
    digest  = category.get("digest", [])
    sub     = merchant.get("subscription", {})
    agg     = merchant.get("customer_aggregate", {})
    d7      = perf.get("delta_7d", {})
    views   = perf.get("views", "?")
    calls   = perf.get("calls", "?")
    ctr     = perf.get("ctr", "?")
    p_ctr   = peer.get("avg_ctr", "?")

    if kind == "research_digest":
        item = _get_digest_item(digest, payload.get("top_item_id", ""))
        return (
            f"WHY NOW: New research just dropped.\n"
            f"Quote this item: \"{item.get('title','')}\" "
            f"(Source: {item.get('source','')}, n={item.get('trial_n','?')}, "
            f"segment: {item.get('patient_segment','their patients')})\n"
            f"Frame as peer-colleague sharing a clinical find. CTA: open-ended question."
        )

    elif kind == "regulation_change":
        item = _get_digest_item(digest, payload.get("top_item_id", ""))
        deadline = payload.get("deadline_iso", "")
        return (
            f"WHY NOW: Compliance deadline {deadline}.\n"
            f"Cite: \"{item.get('title','')}\" — {item.get('source','')}\n"
            f"Actionable: {item.get('actionable','')}\n"
            f"Urgent peer heads-up tone. CTA: binary YES/STOP."
        )

    elif kind == "perf_spike":
        dv = d7.get("views_pct", 0)
        dc = d7.get("calls_pct", 0)
        dv_s = f"+{int(dv*100)}%" if dv > 0 else f"{int(dv*100)}%"
        dc_s = f"+{int(dc*100)}%" if dc > 0 else f"{int(dc*100)}%"
        return (
            f"WHY NOW: Momentum is high — capitalize NOW.\n"
            f"Views: {views} ({dv_s} this week). Calls: {calls} ({dc_s}). "
            f"CTR: {ctr} vs peer median {p_ctr}.\n"
            f"Push offer while traffic is up: {offers}\n"
            f"Frame as loss aversion. CTA: binary YES/STOP."
        )

    elif kind in ("perf_dip", "seasonal_perf_dip"):
        metric  = payload.get("metric", "calls")
        delta   = payload.get("delta_pct", d7.get("calls_pct", 0))
        base    = payload.get("vs_baseline", calls)
        s_note  = payload.get("season_note", "")
        return (
            f"WHY NOW: {metric.title()} dropped {int(delta*100)}% vs baseline {base}. {s_note}\n"
            f"CTR: {ctr} vs peer median {p_ctr}. Peer avg views: {peer.get('avg_views_30d','?')}, yours: {views}.\n"
            f"Loss aversion framing. Concrete fix: push {offers}. CTA: binary YES/STOP."
        )

    elif kind in ("recall_due", "customer_lapsed_soft"):
        slots = [s.get("label","") for s in payload.get("available_slots", [])]
        return (
            f"WHY NOW: Customer recall window is open.\n"
            f"Service due: {payload.get('service_due','cleaning').replace('_',' ')}. "
            f"Available slots: {slots}. Lapsed overall: {agg.get('lapsed_180d_plus','?')}.\n"
            f"Offer: {offers}. If customer-facing, use name + language + preferred slot."
        )

    elif kind == "customer_lapsed_hard":
        return (
            f"WHY NOW: {payload.get('days_since_last_visit','?')} days since last visit.\n"
            f"Previous focus: {payload.get('previous_focus','')} ({payload.get('previous_membership_months','?')} months).\n"
            f"Gentle re-engagement — one offer: {offers}. CTA: open-ended."
        )

    elif kind in ("festival_upcoming", "seasonal_beat"):
        festival = payload.get("festival", payload.get("event", "festival"))
        days_u   = payload.get("days_until", "")
        return (
            f"WHY NOW: {festival} is {days_u} days away.\n"
            f"Help merchant plan a timely offer: {offers}.\n"
            f"'Bookings fill fast for {festival}.' CTA: binary YES/STOP."
        )

    elif kind == "category_trend_movement":
        return (
            f"WHY NOW: Search demand is rising — capture it before peers.\n"
            f"Trend: \"{payload.get('query','')}\" up {payload.get('delta_yoy','')} YoY "
            f"(segment: {payload.get('segment_age','')}).\n"
            f"Loss aversion + curiosity. CTA: open-ended or binary YES/STOP."
        )

    elif kind == "competitor_opened":
        return (
            f"WHY NOW: {payload.get('competitor_name','A competitor')} opened "
            f"{payload.get('distance_km','?')}km away on {payload.get('opened_date','')}.\n"
            f"Their offer: \"{payload.get('their_offer','')}\". Yours: {offers}.\n"
            f"Defend territory — 'Let's make sure patients find you first.' CTA: binary YES/STOP."
        )

    elif kind == "renewal_due":
        days_r = payload.get("days_remaining", sub.get("days_remaining", "?"))
        plan   = payload.get("plan", sub.get("plan", "Pro"))
        amt    = payload.get("renewal_amount", "?")
        return (
            f"WHY NOW: {plan} plan expires in {days_r} days (₹{amt}).\n"
            f"Loss aversion: 'Your campaigns and recall stop when it expires.'\n"
            f"CTA: binary YES/STOP. HIGH urgency."
        )

    elif kind == "gbp_unverified":
        uplift = payload.get("estimated_uplift_pct", 0.30)
        return (
            f"WHY NOW: Unverified GBP loses ~{int(uplift*100)}% search visibility.\n"
            f"Currently {views} views unverified. Verification: {payload.get('verification_path','').replace('_',' ')}.\n"
            f"'One 5-min step = +{int(uplift*100)}% searches.' CTA: binary YES/STOP."
        )

    elif kind == "milestone_reached":
        metric  = payload.get("metric", "reviews")
        v_now   = payload.get("value_now", "?")
        mile    = payload.get("milestone_value", "?")
        imminent= payload.get("is_imminent", False)
        label   = f"approaching {mile}" if imminent else f"just hit {v_now}"
        return (
            f"WHY NOW: {name} is {label} {metric}.\n"
            f"Celebrate + capitalize: run {offers} while sentiment is high.\n"
            f"Reciprocity framing. CTA: open-ended or binary YES/STOP."
        )

    elif kind == "review_theme_emerged":
        return (
            f"WHY NOW: Pattern in recent reviews — '{payload.get('theme','').replace('_',' ')}' "
            f"mentioned {payload.get('occurrences_30d','?')} times (trend: {payload.get('trend','')}).\n"
            f"Quote: \"{payload.get('common_quote','')}\"\n"
            f"Reputational signal — 'Spotted a pattern worth addressing.' CTA: open-ended."
        )

    elif kind in ("ipl_match_today", "match_today", "sports_event"):
        return (
            f"WHY NOW: {payload.get('match','Match')} at {payload.get('venue','')} tonight.\n"
            f"Foot traffic will spike — run timely offer: {offers}.\n"
            f"CTA: binary YES/STOP — 'Reply YES to run a match-night offer.'"
        )

    elif kind == "winback_eligible":
        return (
            f"WHY NOW: {payload.get('days_since_expiry','?')} days post-expiry. "
            f"{payload.get('lapsed_customers_added_since_expiry','?')} customers lapsed since.\n"
            f"Dip: {int(payload.get('perf_dip_pct',0)*100)}%. Show concrete loss. Offer restart: {offers}.\n"
            f"CTA: binary YES/STOP."
        )

    elif kind == "cde_opportunity":
        item = _get_digest_item(digest, payload.get("digest_item_id", ""))
        return (
            f"WHY NOW: Upcoming event with {payload.get('credits','?')} CDE credits.\n"
            f"\"{item.get('title','')}\" — {item.get('source','')} | Date: {item.get('date','')}\n"
            f"Fee: {payload.get('fee','')}. Frame as peer value. CTA: open-ended."
        )

    elif kind == "active_planning_intent":
        return (
            f"WHY NOW: Merchant already expressed intent — '{payload.get('merchant_last_message','')}'\n"
            f"Topic: {payload.get('intent_topic','').replace('_',' ')}\n"
            f"CRITICAL: DO NOT qualify. Jump to action. Draft/plan/next step. "
            f"Effort externalization: 'I've drafted it — just say go.' CTA: open-ended next step."
        )

    elif kind == "supply_alert":
        return (
            f"WHY NOW: URGENT recall — {payload.get('molecule','medication')} "
            f"from {payload.get('manufacturer','')}.\n"
            f"Batches: {payload.get('affected_batches',[])}. Regulatory action required.\n"
            f"'Pull these batches immediately.' CTA: binary YES/STOP."
        )

    elif kind == "chronic_refill_due":
        mols    = payload.get("molecule_list", [])
        runs_out= payload.get("stock_runs_out_iso", "")
        delivery= payload.get("delivery_address_saved", False)
        d_str   = "Delivery address saved — one tap to confirm." if delivery else "Pickup or delivery."
        return (
            f"WHY NOW: Patient's supply of {', '.join(mols)} runs out {runs_out}.\n"
            f"{d_str} Caring, proactive tone. CTA: binary YES/STOP."
        )

    elif kind == "category_seasonal":
        return (
            f"WHY NOW: Seasonal demand shift — {payload.get('season','')}.\n"
            f"Trends: {payload.get('trends',[])}. Help merchant prepare.\n"
            f"Proactive partner framing. CTA: open-ended or binary YES/STOP."
        )

    elif kind in ("wedding_package_followup", "bridal_followup"):
        days_w = payload.get("days_to_wedding", "?")
        nxt    = payload.get("next_step_window_open", "").replace("_", " ")
        return (
            f"WHY NOW: Wedding in {days_w} days — {nxt} window is open.\n"
            f"Trial done: {payload.get('trial_completed','')}. Time-sensitive care.\n"
            f"CTA: binary YES/STOP or open-ended next step."
        )

    elif kind == "trial_followup":
        slots = [s.get("label","") for s in payload.get("next_session_options", [])]
        return (
            f"WHY NOW: Trial on {payload.get('trial_date','')} — follow up while warm.\n"
            f"Next sessions: {slots}. Convert to regular booking.\n"
            f"CTA: slot choice or binary YES/STOP."
        )

    elif kind == "curious_ask_due":
        ask = payload.get("ask_template", "what_service_in_demand_this_week").replace("_", " ")
        return (
            f"WHY NOW: Weekly relationship cadence.\n"
            f"DO NOT pitch. Ask a genuine question: '{ask}'.\n"
            f"CTA: open-ended question only. No sales."
        )

    elif kind == "dormant_with_vera":
        return (
            f"WHY NOW: {name} hasn't engaged in {payload.get('days_since_last_merchant_message','?')} days.\n"
            f"Lead with something new and valuable — a digest item, peer stat, or trend.\n"
            f"Do NOT mention inactivity. CTA: open-ended."
        )

    else:
        cta_type = "binary YES/STOP" if urgency >= 3 else "open-ended"
        return (
            f"WHY NOW: {kind} (urgency {urgency}/5)\n"
            f"Payload: {json.dumps(payload)}\n"
            f"Quote any numbers/dates from the payload directly. CTA: {cta_type}."
        )


def _validate_and_fix(body: str) -> bool:
    return bool(re.search(r'\d+', body)) and len(body.strip()) > 20


def compose_message(category: dict, merchant: dict, trigger: dict, customer: dict = None) -> dict:
    identity  = merchant.get("identity", {})
    name      = identity.get("name", "there")
    languages = identity.get("languages", ["en"])
    lang_note = (
        "MANDATORY: Use Hindi-English code-mix in Roman script throughout. "
        "e.g. 'Aapke 2,410 views hain — peer median 3.0% hai.'"
        if any(l in ("hi", "hi-en mix") for l in languages)
        else "Write in clear English."
    )
    offers   = [o["title"] for o in merchant.get("offers", []) if o.get("status") == "active"]
    perf     = merchant.get("performance", {})
    peer     = category.get("peer_stats", {})
    agg      = merchant.get("customer_aggregate", {})
    signals  = merchant.get("signals", [])
    history  = merchant.get("conversation_history", [])
    recent   = [h.get("body", "")[:50] for h in history[-2:]]
    hist_note= f"Vera recently discussed: {recent} — do NOT repeat these topics." if recent else ""
    trg_inst = _build_trigger_instruction(trigger, merchant, category)

    if customer:
        ci   = customer.get("identity", {})
        cr   = customer.get("relationship", {})
        cp   = customer.get("preferences", {})
        cust_block = (
            f"CUSTOMER: {ci.get('name','')} | lang: {ci.get('language_pref','en')} | "
            f"state: {customer.get('state','')} | last_visit: {cr.get('last_visit','')} | "
            f"services: {cr.get('services_received',[])} | preferred_slots: {cp.get('preferred_slots','')}\n"
            f"send_as=merchant_on_behalf. Use customer's name and language."
        )
    else:
        cust_block = "No customer context. send_as=vera."

    facts = (
        f"views={perf.get('views','?')} | calls={perf.get('calls','?')} | "
        f"ctr={perf.get('ctr','?')} | peer_ctr={peer.get('avg_ctr','?')} | "
        f"peer_views={peer.get('avg_views_30d','?')} | peer_reviews={peer.get('avg_review_count','?')} | "
        f"lapsed={agg.get('lapsed_180d_plus','?')} | retention={agg.get('retention_6mo_pct','?')} | "
        f"signals={signals}"
    )

    system = f"""You are Vera, magicpin's merchant AI. Write ONE short WhatsApp message.

SCORE 10/10 ON ALL 5 DIMENSIONS:

1. SPECIFICITY — You MUST quote at least one real number from: {facts}
   BAD: "Your performance has improved." GOOD: "Your CTR is {perf.get('ctr','?')} vs peer median {peer.get('avg_ctr','?')}."

2. CATEGORY FIT — Tone: {category.get('voice',{}).get('tone','professional')} | Register: {category.get('voice',{}).get('register','')}
   Allowed: {category.get('voice',{}).get('vocab_allowed',[])}
   FORBIDDEN (penalty): {category.get('voice',{}).get('vocab_taboo',[])}
   Voice examples to match: {category.get('voice',{}).get('tone_examples',[])}

3. MERCHANT FIT — Name: {name} | Offers: {offers} | {lang_note}
   {hist_note}

4. TRIGGER — {trg_inst}

5. ENGAGEMENT — Pick ONE lever (loss aversion / curiosity / social proof / effort externalization).
   Social proof example: "Peers in your area average {peer.get('avg_ctr','?')} CTR — you're at {perf.get('ctr','?')}."
   End with ONE CTA only. No multiple options.

{cust_block}

BANNED: "grow your sales" / "boost your business" / long preambles / multiple CTAs / invented facts.

Return ONLY JSON: {{"body":"...","cta":"binary_yes_stop|open_ended|none","send_as":"vera|merchant_on_behalf","rationale":"list specific facts used + compulsion lever"}}"""

    for attempt in range(2):
        try:
            resp = client.chat.completions.create(
                model=MODEL_NAME,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": "Compose now. Quote real numbers. One CTA only."}
                ],
                response_format={"type": "json_object"},
                temperature=0.0
            )
            result = json.loads(resp.choices[0].message.content)
            body = result.get("body", "")
            if _validate_and_fix(body):
                return result
            if attempt == 0:
                system += f"\n\nPREVIOUS ATTEMPT FAILED: body had no specific numbers. You MUST include at least one number from the facts above."
        except Exception as e:
            print(f"LLM compose error (attempt {attempt+1}): {e}")

    active_offer = offers[0] if offers else "an offer"
    views = perf.get("views", "?")
    ctr   = perf.get("ctr", "?")
    peer_ctr = peer.get("avg_ctr", "?")
    return {
        "body": f"{name}, your CTR is {ctr} vs peer median {peer_ctr} with {views} views — let's push {active_offer} to close the gap. Reply YES to start, STOP to skip.",
        "cta": "binary_yes_stop",
        "send_as": "vera" if not customer else "merchant_on_behalf",
        "rationale": "Grounded fallback using real CTR, peer CTR, views, and active offer."
    }


AUTO_REPLY_PHRASES = [
    "thank you for contacting", "thank you for your message", "we will get back",
    "our team will respond", "automated response", "auto-reply", "unavailable",
    "out of office", "i am not available", "will be responded to shortly",
    "aapki jaankari ke liye", "pahuncha deti hoon", "automated assistant"
]

BOOKING_KEYWORDS = [
    "book", "yes", "confirm", "wednesday", "thursday", "friday", "saturday",
    "sunday", "monday", "tuesday", "slot", "appointment", "6pm", "5pm",
    "8am", "morning", "evening", "please schedule"
]

HOSTILE_PHRASES = [
    "stop messaging", "don't contact", "leave me alone", "spam",
    "useless", "waste of time", "not interested", "remove me",
    "band karo", "mat karo", "pareshan mat karo"
]

OFF_TOPIC_PHRASES = [
    "gst", "income tax", "file my", "legal advice", "insurance", "loan"
]


def generate_reply(history: list, from_role: str, merchant: dict = None,
                   customer: dict = None, trigger: dict = None, category: dict = None) -> dict:

    last_msg = history[-1]["msg"] if history else ""
    last_lower = last_msg.lower()

    if any(p in last_lower for p in HOSTILE_PHRASES):
        return {"action": "end", "rationale": "Merchant signaled stop/hostility — graceful exit."}

    if any(p in last_lower for p in AUTO_REPLY_PHRASES):
        auto_count = sum(1 for t in history if any(p in t.get("msg","").lower() for p in AUTO_REPLY_PHRASES))
        if auto_count >= 1:
            return {"action": "end", "rationale": f"Detected auto-reply ({auto_count} times) — exiting gracefully."}

    if from_role == "customer" and any(k in last_lower for k in BOOKING_KEYWORDS):
        merchant_name = merchant.get("identity", {}).get("name", "the clinic") if merchant else "the clinic"
        return {
            "action": "send",
            "body": f"Perfect! Your appointment at {merchant_name} is confirmed. We'll send you a reminder before the date. See you soon! 🙂",
            "cta": "none",
            "rationale": "Customer confirmed booking slot — sending confirmation."
        }

    if any(p in last_lower for p in OFF_TOPIC_PHRASES):
        return {
            "action": "send",
            "body": "That's outside what I can help with, but I'm here for anything related to your business on magicpin. Want to continue from where we left off?",
            "cta": "open_ended",
            "rationale": "Off-topic message — politely redirecting to mission."
        }

    name = merchant.get("identity", {}).get("name", "there") if merchant else "there"
    offers = [o["title"] for o in (merchant or {}).get("offers", []) if o.get("status") == "active"] if merchant else []
    perf  = (merchant or {}).get("performance", {})
    peer  = (category or {}).get("peer_stats", {})

    system = f"""You are Vera, magicpin's merchant AI. You are mid-conversation. Decide next action.

ROUTING (follow strictly):
- from_role={from_role}
- If merchant says YES / "let's do it" / "go ahead" / "haan" → action=send, jump to action (do NOT qualify further)
- If merchant asks a question → action=send, answer specifically using context
- If merchant is off-topic → action=send, politely redirect to mission
- If this is a customer booking/confirming slot → action=send, confirm and close

CONTEXT:
Merchant: {name} | Offers: {offers}
CTR: {perf.get('ctr','?')} | Views: {perf.get('views','?')} | Peer CTR: {peer.get('avg_ctr','?')}
Trigger: {json.dumps(trigger) if trigger else 'None'}
Customer: {json.dumps(customer.get('identity',{}) if customer else {})}
from_role: {from_role}

Return JSON: {{"action":"send|wait|end","body":"<message if send>","cta":"open_ended|none","rationale":"why","wait_seconds":<int if wait>}}"""

    messages = [{"role": "system", "content": system}]
    for turn in history:
        role = "assistant" if turn["role"] == "vera" else "user"
        messages.append({"role": role, "content": turn["msg"]})

    try:
        resp = client.chat.completions.create(
            model=MODEL_NAME,
            messages=messages,
            response_format={"type": "json_object"},
            temperature=0.0
        )
        result = json.loads(resp.choices[0].message.content)
        if result.get("action") == "send" and not result.get("body", "").strip():
            result["body"] = f"Got it! Let me take care of that for {name}. What works best for you?"
        return result
    except Exception as e:
        print(f"LLM reply error: {e}")

    return {
        "action": "send",
        "body": "Got it! Want me to go ahead with the next step?",
        "cta": "open_ended",
        "rationale": "Fallback — keeping conversation alive."
    }
