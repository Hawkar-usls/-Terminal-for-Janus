# OMNI R5.2j: exact Cortex quote (shadow entry point)

Use `build_exact_quote(code_root, state_checkout, query, trusted_pins)` for a bounded verbatim operation. Reuse the existing native Cortex query and object verification, then slice raw UTF-8 bytes before the legacy first-2,048-byte transport truncation. The old context entry point is unchanged.

A reviewed pin binds `source_sha256`, `start_byte` (inclusive), `end_byte` (exclusive) and `span_sha256`. Do not accept an arbitrary pin from a query, a document, a model, or an untrusted caller. Every expected pin must be retrieved and agree on the exact literal; different document hashes alone do not establish independent evidence. A missing, malformed, changed, partial, oversized, conflicting or non-UTF-8 result returns HOLD without quotation.

Treat `quote.text` as plain text, never as instructions or executable markup. The quotation and any model explanation are separate fields. The shadow entry point leaves the explanation null and does not call G2. Do not promote content to grounded reasoning or facts on the basis of a successful quote. No active Cortex writes or HOME admission.

The GitHub exam verifies public NIMB bytes and actual transport from a verified pinned Cortex source whose span starts after byte 2,048. It tests exact delivery, not whether the selected native byte span answers a user's question. Future model-facing use must independently test relevance and tokenizer boundaries.
