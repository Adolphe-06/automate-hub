# Initial free model council profile

**Checked:** 2026-12-10. This is a candidate configuration for controlled testing,
not a claim that the models are equally capable or profitable.

## Assignment

| Council role | Model ID | API route |
|---|---|---|
| Market Analyst | `nvidia/nemotron-3-ultra-550b-a55b:free` | OpenRouter |
| Bullish Analyst | `google/gemma-4-26b-a4b-it:free` | OpenRouter |
| Bearish Analyst | `meta/muse-ember-1.1:free` | OpenRouter |
| Technical Analyst | `nvidia/nemotron-3.5-lightning:free` | OpenRouter |
| Quant Analyst | `google/gemma-4-31b-it:free` | OpenRouter |
| Devil's Advocate | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free` | OpenRouter |
| Risk Guardian | `nvidia/nemotron-3.5-super-vl:free` | OpenRouter |
| Chief Judge | `gemini-3.8-flash` | Google Gemini API |

This arrangement uses seven different free OpenRouter model variants and one
Gemini model through Google's OpenAI-compatible chat-completions endpoint.
There are two API gateways, not eight independent API providers. The model
publishers and model families differ, but real independence and reasoning
quality must be measured rather than assumed.

## Quota arithmetic

The current debate protocol uses:
- 8 initial proposals
- 8 cross-examinations
- 8 revisions
- 4 tribunal votes
- 1 Risk Guardian veto

That is 29 model calls in total. With the profile above, the seven OpenRouter
roles consume 25 calls (21 proposal/critique/revision calls, 3 tribunal votes,
and 1 veto). The Chief Judge consumes 4 Gemini calls.

OpenRouter currently states that free variants ending in `:free` have a shared
limit of 20 requests/minute and 50 requests/day; failed attempts count. A full
council run therefore consumes half of the daily free-variant allowance. Start
with at most one complete run per day and preserve the remaining quota for
provider errors and controlled checks. These limits can change.

Google lists Gemini 3.8 Flash as free on the Developer API pricing page, but
model access and exact request/token quotas depend on the Google AI Studio
project. Check that project's Rate Limits page before use. Do not assume a
published free price means unlimited availability.

## Data protection

Free endpoints may log prompts or use submitted content to improve services.
For this first integration, send only public market candles and locally
calculated technical features. Do not send Binance API keys, account balances,
account history, personal data, or any other confidential information. Keep
risk limits and execution locks deterministic and local.

## Known limitations

- A model listed as free may be temporarily unavailable or rate limited.
- The adapter requires strict JSON in the response. A model that returns
  markdown, malformed JSON, or missing fields aborts the debate.
- The seven OpenRouter calls are subject to one shared OpenRouter quota even
  though the model publishers differ.
- The Gemini endpoint is OpenAI-compatible for chat completions. Its endpoint
  is `https://generativelanguage.googleapis.com/v1beta/openai`; the adapter
  appends `/chat/completions` and uses the required Bearer authentication.
- The model list is a dated snapshot. Verify current IDs and free availability
  before each major test campaign.

## Official references

- OpenRouter free model catalogue: https://openrouter.ai/collections/free-models
- OpenRouter free model rate limits and chat-completions usage: https://openrouter.ai/collections/free-models
- Gemini OpenAI compatibility: https://ai.google.dev/gemini-api/docs/openai
- Gemini Developer API pricing and free-tier availability: https://ai.google.dev/gemini-api/docs/pricing
- Groq model and rate-limit documentation was reviewed but not selected for this
  zero-cost profile because the current published model table lists paid token
  pricing for the general text models considered: https://console.groq.com/docs/models

No API credentials are included in this repository. No provider request has
been made from this repository yet.
