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
| Mixlayer | OpenAI-compatible, `https://models.mixlayer.ai/v1` | `MIXLAYER_API_KEY`, `MIXLAYER_MODEL` | Docs show a model named `qwen/qwen3.5-4b-free`; verify current catalog |
| IteraCompute | OpenAI-compatible, `https://api.iteracompute.com/v1` | `ITERACOMPUTE_API_KEY`, `ITERACOMPUTE_MODEL` | Docs state 3 free Auto test calls in console; API-key use requires a token plan or wallet |
| Vaaya | OpenAI-compatible router, `https://vaaya.ai/api/llm/v1` | `VAAYA_API_KEY`, `VAAYA_MODEL` | Metered per token from Vaaya balance |
| SambaNova | OpenAI-compatible, `https://api.sambanova.ai/v1` | `SAMBANOVA_API_KEY`, `SAMBANOVA_MODEL` | SambaCloud has a Free Tier when no payment method is linked; quotas vary by model |
| Pollinations | OpenAI-compatible, `https://gen.pollinations.ai/v1` | `POLLINATIONS_API_KEY`, `POLLINATIONS_MODEL` | Text API requires a key; usage depends on model/key balance. Legacy free image endpoint is not a free text quota |
| Inferbase | OpenAI-compatible gateway, `https://api.inferbase.ai/api/v1/inference` | `INFERBASE_API_KEY`, `INFERBASE_MODEL` | Pricing/allowance is account and route dependent; no free quota assumed |
| KiosAPI | OpenAI-compatible, `https://kiosapi.com/v1` | `KIOSAPI_API_KEY`, `KIOSAPI_MODEL` | Free group available after one-time Telegram verification; use the Free-group key |
| AionLabs | OpenAI-compatible, `https://api.aionlabs.ai/v1` | `AIONLABS_API_KEY`, `AIONLABS_MODEL` | 20,000 tokens/day free; card verification required but not charged |
| BazaarLink | OpenAI-compatible, `https://api.bazaarlink.ai/v1` | `BAZAARLINK_API_KEY`, `BAZAARLINK_MODEL` | Model/route prices vary; no free quota assumed |
| Kimi / Moonshot | OpenAI-compatible, `https://api.moonshot.ai/v1` | `MOONSHOT_API_KEY`, `MOONSHOT_MODEL` | Account/model quota; no free quota assumed |
| NVIDIA NIM | OpenAI-compatible, `https://integrate.api.nvidia.com/v1` | `NVIDIA_API_KEY`, `NVIDIA_MODEL` | Model and account limits vary; no free quota assumed |
| SiliconFlow | OpenAI-compatible, `https://api.siliconflow.com/v1` | `SILICONFLOW_API_KEY`, `SILICONFLOW_MODEL` | Metered service; no free quota assumed |
| CLōD | OpenAI-compatible, `https://api.clod.io/v1` | `CLOD_API_KEY`, `CLOD_MODEL` | Official docs advertise 50 free text requests and 200K tokens/day for free text models |
| AIHubMix | OpenAI-compatible, `https://aihubmix.com/v1` | `AIHUBMIX_API_KEY`, `AIHUBMIX_MODEL` | Account/model billing varies; no free quota assumed |
| Synap402 | OpenAI-compatible, `https://synap402.com/v1` | `SYNAP_API_KEY`, `SYNAP402_MODEL` | Default model `synap-v1` uses automatic routing; daily free allowance applies to eligible accounts/models |
| Runcrate | OpenAI-compatible, `https://api.runcrate.ai/v1` | `RUNCRATE_API_KEY`, `RUNCRATE_MODEL` | Pay-per-token inference; no free quota assumed |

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

## Official documentation checked for the expanded providers

- Mixlayer: https://docs.mixlayer.com/quickstart
- IteraCompute: https://iteracompute.com/docs.html
- Vaaya: https://vaaya.ai/docs/reference/llm
- SambaNova: https://docs.sambanova.ai/
- Pollinations: https://gen.pollinations.ai/docs
- Inferbase: https://inferbase.ai/docs/api
- KiosAPI: https://kiosapi.mintlify.app/getting-started/free-models
- Aion Labs: https://api.aionlabs.ai/docs/
- BazaarLink: https://bazaarlink.ai/en/docs
- Inola Cordon: https://inola.ai/docs/models/cordon/


## Quota-aware fallback (Neon-backed)

When a provider returns HTTP 402/429, its cooldown is persisted in the Neon table `ai_provider_cooldowns`. New Vercel serverless instances load active cooldowns before routing, so an exhausted daily provider is skipped and the next configured provider is tried. Short `Retry-After` values are respected; otherwise quota errors default to a 24-hour cooldown. Providers are randomized among the remaining eligible providers per request.

- Synap402: https://synap402.com/api
- Runcrate: https://www.runcrate.ai/docs/getting-started/concepts
