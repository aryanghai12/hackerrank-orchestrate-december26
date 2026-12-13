# Token usage and cost — run final

Requests in run: **500**. All models were used on free tiers, so the billed cost is **$0**; token counts are reported as the providers returned them (output includes thinking tokens). Cached calls were served from the local response cache and consumed no tokens or quota.

| Provider | Model | Live calls | Cached calls | Failed calls | Input tokens | Output tokens | Total tokens | Est. cost |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| gemini | gemini-3.1-flash-lite | 403 | 15 | 15 | 1,916,221 | 280,037 | 2,196,258 | $0.00 |
| gemini | gemini-3.5-flash-lite | 795 | 10 | 8 | 4,610,898 | 223,751 | 4,834,649 | $0.00 |
| gemini | gemma-4-26b-a4b-it | 91 | 10 | 101 | 107,470 | 97,109 | 204,579 | $0.00 |
| gemini | gemma-4-26b-it | 0 | 0 | 1 | 0 | 0 | 0 | $0.00 |
| gemini | gemma-4-31b-it | 83 | 14 | 394 | 107,268 | 102,725 | 209,993 | $0.00 |
| **All** | | **1372** | **49** | **519** | **6,741,857** | **703,622** | **7,445,479** | **$0.00** |

### By purpose

| Purpose | Model | Live calls | Input tokens | Output tokens |
| --- | --- | ---: | ---: | ---: |
| agent | gemini-3.1-flash-lite | 253 | 1,391,297 | 163,667 |
| agent | gemini-3.5-flash-lite | 795 | 4,610,898 | 223,751 |
| prepass | gemini-3.1-flash-lite | 11 | 11,628 | 18,669 |
| prepass | gemma-4-26b-a4b-it | 91 | 107,470 | 97,109 |
| prepass | gemma-4-31b-it | 83 | 107,268 | 102,725 |
| vlm | gemini-3.1-flash-lite | 139 | 513,296 | 97,701 |

- Average tokens per request: **14,891**
- Average model calls per request (live + cached): **2.84**
- Estimated cost per request: **$0.00** (free tier).
