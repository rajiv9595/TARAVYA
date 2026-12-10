# ADR-0004: Authorization and consultation failure boundaries

Status: Implemented locally; staging validation required

## Decisions

- Developer privileges require an active account with an explicitly provisioned `developer` role. `TARAVYA_DEV_EMAILS` remains parseable for configuration compatibility but no longer grants access. Public registration must never assign privileged roles. Existing email-only developers need an intentional database role assignment through the operator's trusted administrative process; do not infer that assignment from the allowlist.
- Access JWT validation accepts the model's developer role. Every authenticated request still checks the current database user, active state and role before privileged operations.
- A failed final interpretation is replaced with an abstention and remains `passed=false`. Appending a correction to an otherwise false response is not repair. Gemstone sentence replacements must pass a second check.
- The verifier catches common natal-Moon paraphrases, rejects unknown `kb_` citations and explicit promised ISO-dated life events, and refuses to compare explicitly non-D1 contexts to D1 anchors. These are conservative guards, not complete multilingual semantic or citation validation. Typed evidence-bound generation remains required before claiming comprehensive verification.
- The council has a 120-second total deadline. Timeout cancels awaited work and raises a structured 504. Cancellation does not guarantee that a remote provider stops billing work already accepted.
- In production/staging, Redis protection failure blocks auth and write requests with 503. Read/cache availability remains separate. Edge abuse controls and user budgets remain necessary.
- Message retrieval selects the latest bounded window and returns it chronologically. Full historical pagination and capture of arbitrary old messages remain follow-up work.
- Client tests, lint, type checks and web builds now join backend CI. Local test success is not evidence that hosted CI, production integrations or mobile binary builds passed.

## Validation and remaining launch gates

Regression tests cover privilege denial, valid developer JWTs, false-claim removal, fabricated citations, recent message ordering, protection outages and timeout cancellation. The five initial privilege/placement cases failed before repair.

Preserve engine 1.8.0 formulas until independent calculation references demonstrate a defect. Existing golden/fuzz/certification tests are regression evidence, not worldwide astronomical or traditional-method certification. Expand independently reviewed fixtures, including polar behavior and timezone/date boundaries, before worldwide release.

Outstanding: isolated database migration/integration tests, authenticated browser/device journeys, immutable fact-pack provenance, research consent/withdrawal, comprehensive structured claim verification, provider smoke/load tests, licensing, restore and rollback drills. No public deployment is implied by these edits.
