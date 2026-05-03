# Vera Bot — Shivaanshi (magicpin AI Challenge)

## Approach

The bot is built on **FastAPI** with in-memory state, using **Google Gemini 2.0 Flash** (free tier) as the LLM via the OpenAI-compatible endpoint. It falls back to **Groq llama-3.3-70b-versatile** if no Gemini key is set.

### Key Design Decisions

**1. Trigger-kind-specific grounding**
Instead of dumping raw JSON at the LLM and hoping it extracts the right signal, the bot pre-processes each trigger into a specific instruction before the LLM sees it. There are 25 explicit branches — one per trigger kind (`research_digest`, `regulation_change`, `perf_spike`, `perf_dip`, `recall_due`, `competitor_opened`, `renewal_due`, `milestone_reached`, `review_theme_emerged`, `winback_eligible`, etc.). Each branch pre-extracts the sharpest fact and tells the LLM exactly why this message is being sent right now.

**2. Rubric-enforced prompting**
The system prompt for `compose_message` maps directly to the 5 judge dimensions:
- **Specificity**: Real numbers (`views`, `CTR`, `peer_ctr`, `lapsed count`) are injected as a `facts` string. Post-generation validator checks the body contains at least one digit; re-prompts once if not.
- **Category Fit**: `vocab_taboo`, `vocab_allowed`, `tone`, `register`, and `tone_examples` all injected verbatim.
- **Merchant Fit**: Language detection enforces Hindi-English code-mix. `conversation_history` is read to avoid repeating recent topics.
- **Trigger Relevance**: The trigger instruction tells the LLM the exact `WHY NOW` reason with pre-computed numbers.
- **Engagement Compulsion**: Social proof from `peer_stats` is always available. Binary YES/STOP vs open-ended is differentiated by trigger urgency.

**3. Deterministic reply routing (before LLM)**
`generate_reply` applies rule-based checks before any LLM call:
- **Hostile/STOP** → `action=end` immediately (13 phrases, English + Hindi)
- **Auto-reply** → `action=end` after 1 detection (13 canned-response patterns)
- **Customer slot booking** → `action=send` with confirmation (12 booking keywords, only when `from_role=customer`)
- **Off-topic** (GST, tax, legal) → `action=send`, politely redirect

**4. Context pass-through**
`conversation_metadata` maps `conversation_id` → `{merchant_id, customer_id, trigger_id, category_slug}`, so `/v1/reply` always has full context even though the judge doesn't resend it.

### Tradeoffs

- **In-memory state**: Zero latency, no DB setup. Safe for bounded 60-min test window. Would need Redis for multi-instance production.
- **Gemini 2.0 Flash**: Free, fast, frontier-quality instruction following. Slight risk: JSON output is validated and re-prompted on failure.
- **Rule-based reply routing first**: Deterministic and instant for the common cases (auto-reply, booking, hostile). LLM only called for genuine ambiguous mid-conversation turns.

### What additional context would have helped

- `historical_offer_conversion_rates` per merchant — would let the bot pick the offer most likely to convert, not just the first active one.
- `competitor_context` beyond just distance — their rating and review count would sharpen the competitive framing.
- `preferred_contact_time` per merchant — would enable scheduling nudges at optimal engagement windows.

## Setup

```bash
pip install -r requirements.txt
```

Set environment variables:
```
GEMINI_API_KEY=<your free key from aistudio.google.com/apikey>
OPENAI_API_KEY=<your Groq key — used as fallback if no Gemini key>
```

Run locally:
```bash
uvicorn bot:app --host 0.0.0.0 --port 8080
```
