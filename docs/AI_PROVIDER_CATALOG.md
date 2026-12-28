# AI provider catalog (Smart Tutor)

This catalog distinguishes API compatibility from price. **A working API is not proof of a free quota.** The router only activates a provider when its API key and model are both available (or a documented default exists). Models and quotas can change; choose model IDs from each provider's live catalog where a model variable is intentionally blank.

## Text-generation providers

| Provider | Protocol / endpoint | Key and model variables | Free-use status from official material |
|---|---|---|---|
| OpenAI | OpenAI Chat Completions | `OPENAI_API_KEY`, `OPENAI_MODEL` | Paid API; no free quota assumed |
| Groq | OpenAI-compatible | `GROQ_API_KEY`, `GROQ_MODEL` | Account/model-specific limits; verify current console |
| DeepSeek | OpenAI-compatible | `DEEPSEEK_API_KEY`, `DEEPSEEK_MODEL` | No free quota assumed |
| OpenRouter | OpenAI-compatible gateway | `OPENROUTER_API_KEY`, `OPENROUTER_MODEL` | Only models explicitly marked free; other routes may be paid |
| Gemini | Google Generative Language API (native adapter) | `GEMINI_API_KEY`, `GEMINI_MODEL` | Google account quota applies |
| Z.AI | OpenAI-compatible | `ZAI_API_KEY`, `ZAI_MODEL` | No free quota assumed |
| Kimi / Moonshot | OpenAI-compatible, `https://api.moonshot.ai/v1` | `MOONSHOT_API_KEY`, `KIMI_MODEL` | No free API quota verified here |
| NVIDIA NIM | OpenAI-compatible, `https://integrate.api.nvidia.com/v1` | `NVIDIA_API_KEY`, `NVIDIA_MODEL` | Some Build endpoints are marked free; model and rate limits vary |
| Mixlayer | OpenAI-compatible, `https://mixlayer.ai/v1` | `MIXLAYER_API_KEY`, `MIXLAYER_MODEL` | Docs show a model named `qwen/qwen3.5-4b-free`; verify current catalog |
| IteraCompute | OpenAI-compatible, `https://api.iteracompute.com/v1` | `ITERACOMPUTE_API_KEY`, `ITERACOMPUTE_MODEL` | Docs state 3 free Auto test calls in console; API-key use requires a token plan or wallet |
| SiliconFlow | OpenAI-compatible, `https://api.siliconflow.com/v1` | `SILICONFLOW_API_KEY`, `SILICONFLOW_MODEL` | No free API quota assumed; select model from live catalog |
| Vaaya | OpenAI-compatible router, `https://vaaya.ai/api/llm/v1` | `VAAYA_API_KEY`, `VAAYA_MODEL` | Metered per token from Vaaya balance |
| Synap402 | OpenAI-compatible, `https://synap402.com/v1` | `SYNAP402_API_KEY`, `SYNAP402_MODEL` | Docs describe a limited daily free allowance; other models require credits |
| CLōD | OpenAI-compatible aggregator, `https://api.clod.io/v1` | `CLOD_API_KEY`, `CLOD_MODEL` | Free text models: 50 requests and 200K tokens/day; paid balance/top-ups also exist |
| SambaNova | OpenAI-compatible, `https://api.sambanova.ai/v1` | `SAMBANOVA_API_KEY`, `SAMBANOVA_MODEL` | Quota depends on account and model; no blanket free quota assumed |
| Pollinations | OpenAI-compatible, `https://gen.pollinations.ai/v1` | `POLLINATIONS_API_KEY`, `POLLINATIONS_MODEL` | Text API requires a key; usage depends on model/key balance. Legacy free image endpoint is not a free text quota |
| Inferbase | OpenAI-compatible gateway, `https://api.inferbase.ai/api/v1/inference` | `INFERBASE_API_KEY`, `INFERBASE_MODEL` | Pricing/allowance is account and route dependent; no free quota assumed |
| KiosAPI | OpenAI-compatible, `https://kiosapi.com/v1` | `KIOSAPI_API_KEY`, `KIOSAPI_MODEL` | Docs direct users to prepare a small test balance |
| Runcrate | OpenAI-compatible, `https://api.runcrate.ai/v1` | `RUNCRATE_API_KEY`, `RUNCRATE_MODEL` | Model inference billed from account balance |
| AionLabs | OpenAI-compatible, `https://api.aionlabs.ai/v1` | `AIONLABS_API_KEY`, `AIONLABS_MODEL` | API docs mention free allowance activation/permission; verify account requirements |
| AIHubMix | OpenAI-compatible, `https://aihubmix.com/v1` | `AIHUBMIX_API_KEY`, `AIHUBMIX_MODEL` | Gateway key and account pricing; no free quota assumed |
| BazaarLink | OpenAI-compatible, `https://api.bazaarlink.ai/v1` | `BAZAARLINK_API_KEY`, `BAZAARLINK_MODEL` | Model/route prices vary; no free quota assumed |

## Separate document-security service

**Inola is not an LLM fallback.** It has a different inference contract and does not generate chat responses.

- Secret: `INOLA_API_KEY`
- Endpoint: `POST https://api.inola.ai/v1/infer`
- Cordon model: `cordon-mini`
- Purpose: detect indirect prompt-injection instructions embedded in retrieved web pages/documents before those pages reach generative agents.
- Free plan on the official site: up to 30,000 batch documents/month and 15,000 real-time requests/month, no card to start; usage beyond plan allowance can be billed from prepaid balance.
- Cordon does **not** prove that curriculum facts are scientifically correct. Source grounding and curriculum review gates remain mandatory.

## Router safety behavior

- Provider order is randomized per request; each provider is attempted at most once in that request.
- A provider with a blank model setting and no documented default stays inactive.
- A 401/403 configuration failure disables that provider for the current process; 402/429 triggers quota cooldown; transient failures allow fallback.
- Provider cooldown state is process-local at present. It does not survive a new GitHub Actions process.
- Never commit API keys. Add values only as GitHub Actions Secrets; model IDs and non-secret settings belong in GitHub Variables.
- The current branch does not automatically activate a provider merely because its name is listed. Live API verification still requires a user-owned key and a test request.
