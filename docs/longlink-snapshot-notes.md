# Long Link Snapshot Notes

Date: 2026-06-08

## Current Completed

- Captured browser snapshots for the comparison targets:
  - `logs/site-snapshots/chixiaotao.png`
  - `logs/site-snapshots/ark2.png`
  - `logs/site-snapshots/local8080_session_extractor.png`
  - `logs/site-snapshots/local8787_ours.png`
- Captured structured DOM summaries beside each screenshot as `.json`.
- Started local long-link service at `http://127.0.0.1:8787` and verified `GET /api/health`.
- Probed API behavior with invalid token `test`.
- Fixed local invalid-session handling: checkout now returns 401 immediately instead of retrying proxy three times and returning 502.
- Ran the latest supplied session JSON through the requested sites:
  - `https://api.chixiaotao.cn/paypal/`
  - `https://payurl.ark2.cn/`
  - `http://127.0.0.1:8787/`
- Captured post-submit artifacts:
  - `logs/site-snapshots/chixiaotao_after_submit.png`
  - `logs/site-snapshots/chixiaotao_after_submit.json`
  - `logs/site-snapshots/ark2_current_after_timeout.png`
  - `logs/site-snapshots/ark2_current_after_timeout.json`
  - `logs/site-snapshots/local8787_after_submit.png`
  - `logs/site-snapshots/local8787_after_submit.json`
- Fixed local JSON handling so a full session/cookie JSON is not split into fake batch tokens.
- Added local cookie-session handling: when a session JSON contains ChatGPT cookies but no `accessToken`, the backend attempts `https://chatgpt.com/api/auth/session` before failing.
- Updated local PayPal defaults to match the tested sites more closely: PP defaults to `DE/EUR`, and provider extraction uses `checkout_ui_mode=custom`.
- Tightened provider URL extraction so PayPal mode only returns a true `paypal.com/agreements/approve?ba_token=BA-...` link.

## Current Issues

- The latest supplied "session" is a cookie/session-token record and does not include a usable `accessToken`.
- Local cookie-to-session exchange with the supplied cookies returns ChatGPT/Cloudflare `403` HTML, not session JSON.
- End-to-end PayPal BA extraction is still unverified because all tested sites require a parseable ChatGPT access token or `/api/auth/session` JSON containing `accessToken`.
- `https://api.chixiaotao.cn/paypal/api/long-link` returned `524 Receive timeout from origin` for the invalid-token probe.
- `https://payurl.ark2.cn/api/checkout` returned `401` with `请先登录 Linux DO 后再使用 CDK` when `skip_stripe_page=true`.
- `http://127.0.0.1:8080` is a ChatGPT Session extractor, not a payment long-link generator.

## Key Findings

- `chixiaotao` exposes `paypal`, `hosted`, `paypal_exp`, and `gopay`; `paypal_exp` appears to be an experimental checkout-region path.
- `chixiaotao` actual run with the supplied JSON reached backend checkout construction and logged `custom` checkout with `plus-1-month-free`, `DE/EUR`, then failed at OpenAI with `Could not parse your authentication token`.
- `ark2` exposes `skip_stripe_page`, `approve_proxy_mode`, separate default/Stripe proxy selectors, and country selection defaults around DE/JP for PayPal.
- `ark2` actual run with the supplied JSON stopped at frontend recognition: `没有识别到 accessToken`; its skip-Stripe path also requires Linux DO/CDK login.
- Local `8787` exposes batch token support, `mode`, payment email, Kookeey dynamic API, provider fields, and SSE logs.
- Local issue found from probe: invalid session was misclassified as a checkout/proxy failure before the fix.
- Local issue found from supplied JSON: frontend treated multi-line JSON as 19 batch tokens. Fixed by parsing JSON before line splitting and by ignoring non-`accessToken` cookie/string fields.
- Reference project distinguishes success redirects from provider authorization links. Local extraction now treats `pm-redirects...status=success`, `pay.openai.com...redirect_status=succeeded`, and `chatgpt.com/payments/success` as status signals, not final PayPal BA links.

## Verification

- `python -m py_compile app.py`
- `GET http://127.0.0.1:8787/api/health` -> `{"ok":true}`
- URL extraction sample:
  - Nested Stripe authorize URL containing encoded PayPal BA URL returns the PayPal `BA-` approve link.
  - `pm-redirects.stripe.com/return?...status=success` is recognized as a success redirect, not the final PP long link.
- Browser UI verification after fixes:
  - PP mode defaults to `DE/EUR`.
  - Local page contains the strict JSON warning path for session JSON without `accessToken`.
- Cookie-session probe:
  - Input has `__Secure-next-auth.session-token.*` cookies.
  - `GET https://chatgpt.com/api/auth/session` with those cookies returns `403` HTML.
  - `POST http://127.0.0.1:8787/api/long-link` now returns a precise diagnostic: the JSON has cookies but no `accessToken`, and cookie exchange was rejected by ChatGPT/Cloudflare.
- Invalid token probe after fix:
  - `POST http://127.0.0.1:8787/api/long-link`
  - Response: `401 Unauthorized`
  - Body: `{"detail":"session/access token 已过期或不可解析，请换一个新的 session/token 后再试"}`

## Next Steps

- Re-run all target sites with a real `accessToken` or `/api/auth/session` JSON that contains `accessToken`.
- Capture result screenshots and raw response fields: `long_url`, `provider_redirect_url`, `stripe_redirect_url`, `stripe_hosted_url`, `billing_country`, `currency`.
- If local 8787 fails while reference succeeds, compare:
  - checkout country/currency
  - `checkout_ui_mode`
  - approve proxy region
  - provider proxy region
  - whether redirect appears in Stripe API payload, HTTP history, or embedded response text
- Consider adding an explicit `approve_proxy_mode` option only after real-session evidence shows JP-only approve is the failing layer.
