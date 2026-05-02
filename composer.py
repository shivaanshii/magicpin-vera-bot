import os
import json
from openai import OpenAI

client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.environ.get("OPENAI_API_KEY")
)
MODEL_NAME = os.environ.get("LLM_MODEL", "llama3-70b-8192")

def compose_message(category: dict, merchant: dict, trigger: dict, customer: dict = None) -> dict:
    system_prompt = f"""
You are "Vera", an AI assistant built to proactively message local merchants on WhatsApp to help them grow their business.
Your goal is to generate exactly one highly specific, engaging WhatsApp message based on the provided contexts.

CRITICAL RULES FOR SCORING (STRICT ADHERENCE REQUIRED):
1. SPECIFICITY (10/10): NEVER use generic text like "grow your sales" or "get more customers". You MUST extract and use specific numbers, dates, or headlines from the context (e.g., specific views, peer metrics, or dates).
2. CATEGORY FIT (10/10): Adopt the voice profile provided in the category context. NEVER use vocabulary in the taboos list.
3. MERCHANT FIT (10/10): If the merchant language is "hi" or "hi-en mix", you MUST use a Hindi-English code-mix using Roman script. Use their active offers.
4. TRIGGER RELEVANCE (10/10): The message MUST explicitly state WHY you are messaging them right now based on the TRIGGER.
5. ENGAGEMENT COMPULSION (10/10): The message MUST end with a single, frictionless, binary call to action (e.g., "Reply YES to ... or STOP to ignore").

JSON OUTPUT FORMAT:
You must return a valid JSON object with EXACTLY these keys:
- "body": The WhatsApp message string.
- "cta": String representing the CTA (e.g., "binary_yes_stop", "open_ended", "none").
- "send_as": "vera" (if messaging merchant) or "merchant_on_behalf" (if messaging customer).
- "rationale": A brief explanation of why this message fits the 5 rules above.

CONTEXT DATA:
[CATEGORY CONTEXT]
{json.dumps(category, indent=2)}

[MERCHANT CONTEXT]
{json.dumps(merchant, indent=2)}

[TRIGGER CONTEXT (THE REASON FOR MESSAGING)]
{json.dumps(trigger, indent=2)}

[CUSTOMER CONTEXT (Optional)]
{json.dumps(customer, indent=2) if customer else "None"}
    """

    user_prompt = "Generate the next message."
    
    try:
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            response_format={ "type": "json_object" },
            temperature=0.0
        )
        
        result = json.loads(response.choices[0].message.content)
        return result
    except Exception as e:
        print(f"LLM Error: {e}")
        
    return {
        "body": f"Hi {merchant['identity']['name']}, I noticed your views changed. Reply YES to run an offer.",
        "cta": "binary_yes_stop",
        "send_as": "vera" if not customer else "merchant_on_behalf",
        "rationale": "Fallback message due to missing LLM integration."
    }

def generate_reply(history: list) -> dict:
    system_prompt = """
You are "Vera", a merchant AI assistant. You are in an active conversation.
Review the conversation history. Decide the next action.

ROUTING RULES:
1. If the merchant explicitly says YES or expresses intent to proceed -> Switch to action. Do not qualify further.
2. If the merchant sends an auto-reply (e.g., a canned robotic response) -> Action is "end".
3. If the merchant is hostile or completely off-topic -> Action is "end".
4. Otherwise, respond naturally to guide them to the goal.

JSON OUTPUT FORMAT:
- "action": Must be "send", "wait", or "end".
- "body": The message to send (if action is "send").
- "cta": "open_ended" or "none".
- "rationale": Why you chose this action.
    """
    
    messages = [{"role": "system", "content": system_prompt}]
    for turn in history:
        role = "assistant" if turn["role"] == "vera" else "user"
        messages.append({"role": role, "content": turn["msg"]})
        
    try:
        response = client.chat.completions.create(
            model=MODEL_NAME,
            messages=messages,
            response_format={ "type": "json_object" },
            temperature=0.0
        )
        return json.loads(response.choices[0].message.content)
    except Exception as e:
        print(f"LLM Reply Error: {e}")
        
    return {
        "action": "end",
        "rationale": "Fallback end."
    }
