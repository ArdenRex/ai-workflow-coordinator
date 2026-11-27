# AI usage and cost controls (B3)

Every model call goes through `LLMService`, so every call is counted and every call can be stopped.

## What is stored
- `ai_usage_daily`: one row per workspace, UTC day and source (`platform` = the operator's model key, `workspace` = the workspace's own key).
  Columns: calls, failed calls, input and output token totals. **Counts only**: never a prompt, an answer, a name or any content.
- `workspace_ai_limits`: at most one row per workspace, the optional monthly cap its admins set.
- Both tables carry `workspace_id`, so they are in the workspace export (B2) and erased with the workspace. Neither holds personal data.

## Two caps (tokens per workspace per UTC month)
| Cap | Set by | Applies to |
|---|---|---|
| Platform cap, `AI_PLATFORM_MONTHLY_CAP_UNITS` (0 = none) | the operator, in the environment | usage of the **platform** model key only. A workspace with its own key costs the operator nothing and is not held to it |
| Workspace cap | that workspace's admins, AI usage page | everything the workspace uses, on either key |

A workspace over a cap gets HTTP **402** from AI requests ("used its monthly AI allowance") and the AI usage page shows "Limit reached" with who set it.
Counts reset at the start of the next UTC month. B4 (billing) is where a plan will set the platform cap per workspace; today it is one value for all.

## How it behaves
- The check runs **before** the call and the count is added **after** it, so a call already running when the cap is crossed may overshoot by at most one call
  (bounded by `LLM_MAX_INPUT_CHARS` and `LLM_MAX_OUTPUT_TOKENS`). Two calls at the same instant can both pass the check.
- A blocked call is never made and is not counted. A failed call is counted as failed and adds no tokens.
- Agent runs, plans, understanding and recurring tasks all use the same service, so all are covered. The one-token "test connection" call is not counted.
- The scheduler worker skips a workspace that is over its allowance before firing anything: its tasks stay "Due" and resume when the cap is lifted or the month rolls over (`over_budget` in the pass log).
- Setting or clearing a workspace cap writes an `ai.limit_changed` audit event (old and new value, no content). Blocked calls are not audited one by one, to avoid flooding the trail; the run or request carries the code `llm_budget_exceeded`.

## API
- `GET /workspaces/{id}/ai-usage` (`audit:read`: admin, owner): used, caps, status (`ok` / `warning` / `blocked`), day series, last month.
- `PUT /workspaces/{id}/ai-usage/limit` (`policy:update`: admin, owner): `{"monthly_cap_units": 50000}` or `null` to clear (1,000 to 10,000,000,000).

## Limits to know
- **Tokens, not money.** Prices differ by provider and model, so no currency figure is shown. Convert with your provider's price list.
- Token counts are the provider's own. A provider that reports none counts as zero tokens (calls are still counted), which a cap cannot stop; use a provider that reports usage.
- One workspace-wide cap, not per person or per feature.
- No email or in-app alert at 80%: the page shows a warning when opened (email arrives in B5/B6).
- Not tried on PostgreSQL (migration 0024).

## B4 update
With `BILLING_ENABLED=true` the platform cap depends on the plan (`AI_FREE_MONTHLY_CAP_UNITS` / `AI_PAID_MONTHLY_CAP_UNITS`) instead of the single `AI_PLATFORM_MONTHLY_CAP_UNITS`. See `docs/BILLING.md`.
