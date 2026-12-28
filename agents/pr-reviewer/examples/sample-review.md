# Sample review outputs

Illustrative examples of the exact comment format `claude-review.mjs` posts.

## Example 1 — request changes

> # 🤖 Claude PR Review
>
> ## Summary
> Adds password-reset tokens and a `/reset` endpoint. The flow works, but
> tokens never expire and are stored in plaintext, which is a security risk.
>
> ## 🔴 Blocking
> - **src/auth/reset.ts** — reset tokens are stored unhashed; a DB leak gives
>   attackers live reset links. Store a SHA-256 hash and compare hashes.
> - **src/auth/reset.ts** — no expiry check on token use; add `expires_at`
>   (≤ 1 hour) and reject expired tokens.
>
> ## 🟡 Should fix
> - **src/routes/reset.ts** — endpoint returns different messages for known vs
>   unknown emails, enabling account enumeration. Return one generic message.
> - No tests for the expiry path.
>
> ## 🔵 Nits
> - `makeToken()` could be named `generateResetToken()` for clarity.
>
> ## Verdict
> ❌ Request changes — token storage and expiry must be fixed before merge.

## Example 2 — approve

> # 🤖 Claude PR Review
>
> ## Summary
> Extracts date formatting into `lib/format.ts` and adds unit tests.
> Behavior-preserving refactor, low risk.
>
> ## 🔴 Blocking
> None.
>
> ## 🟡 Should fix
> None.
>
> ## 🔵 Nits
> - **lib/format.ts** — `formatDate` and `formatDateTime` share most logic;
>   consider one helper with options.
>
> ## Verdict
> ✅ Approve — clean refactor with tests.
