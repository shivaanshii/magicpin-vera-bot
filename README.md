# Antigravity Vera Bot

## Approach
Our approach leverages a strict, structured-output prompting strategy with a frontier LLM (`gpt-4o` by default, but configurable). The bot is built on `FastAPI` for extremely fast request handling, processing up to the limit of 20 actions per tick comfortably within the 30-second window. 

We use an in-memory dictionary for state management (contexts and conversations). Because the judge harness simulation runs for a bounded ~60 simulated minutes without server restarts, an in-memory approach provides the absolute lowest latency and eliminates database I/O bottlenecks.

### Prompt Engineering Tradeoffs
We enforce the 5 scoring dimensions aggressively through the System Prompt:
- **Specificity & Merchant Fit**: The prompt injects numerical metrics directly from the state payloads (like `performance.views` or `category.peer_stats.avg_ctr`) and forces the LLM to anchor its hook on a verifiable metric or offer. 
- **Trigger Relevance**: The trigger context is isolated as "THE REASON FOR MESSAGING", explicitly ordering the LLM to explain "why now".
- **Engagement Compulsion**: We aggressively banned open-ended conversational loops. All proactive triggers end with a binary YES/STOP CTA.
- **Auto-reply Detection**: Instead of a complex rules engine, we use the LLM to evaluate the conversation history on `/v1/reply` to explicitly check for auto-replies or hostility before composing the next message.

### What additional context would have helped
To further improve response quality, providing `historical_offer_conversion_rates` in the `MerchantContext` would allow the LLM to dynamically select the offer with the highest probability of success based on past data, rather than guessing based on category norms.

## Execution Requirements
- Python 3.10+
- `pip install -r requirements.txt`
- Set `OPENAI_API_KEY` in your environment variables.

To run the bot locally:
```bash
uvicorn bot:app --host 0.0.0.0 --port 8080
```
