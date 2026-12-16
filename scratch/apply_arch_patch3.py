file_path = r"agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md"

with open(file_path, "r", encoding="utf-8") as f:
    content = f.read()

old_sec534 = """- **Deterministic Pre-Dispatch Argument Normalization:** Before computing the idempotency key and evaluating authorization, tool arguments undergo strict canonicalization:
  1. JSON Schema validation and default value injection.
  2. String whitespace trimming and Unicode NFC normalization.
  3. Key sorting and numeric canonicalization (as specified by RFC 8785).
- **Retry Semantics:** If an execution attempt times out or fails with a retryable network error, the retry maintains the identical `tool_invocation_id` and therefore generates the **identical external idempotency key**, ensuring downstream deduplication.
- **Changed Arguments / Changed Tools:** If an agent decides in turn $N$ to execute the same tool with different arguments, the planning engine issues a **new logical `tool_invocation_id`**, ensuring discrete idempotency scopes.
- **Downstream Provider Retention Expiry & Compensation Rules:** Idempotency keys are recorded in `public.idempotency_records` with a local TTL of 72 hours. However, external payment/downstream providers often enforce shorter idempotency retention windows (e.g. 24 hours for Stripe). If an attempt or reconciliation is initiated after the downstream provider's retention window has elapsed, automated replay is **strictly prohibited**. The task transitions to `AWAITING_RECONCILIATION` with `side_effect_status = 'UNKNOWN'`. Recovery requires explicit manual business reconciliation or an explicit compensating transaction."""

new_sec534 = """- **Schema-Governed Field-Specific Argument Normalization:**
  Blanket string whitespace trimming and blanket Unicode NFC normalization are **strictly prohibited** because they can alter valid business data (e.g. passwords, code blocks, literal search strings, regular expressions, formatted documents). Normalization is governed strictly by tool parameter schema annotations:
  1. *Schema Validation & Default Injection:* Inbound arguments are validated against the tool's JSON Schema; explicit default values are injected into missing optional fields to ensure deterministic serialization.
  2. *Field-Specific Trimming:* Whitespace trimming is applied **only to string fields explicitly annotated** with `x-agentops-normalize: "trim"` (e.g. customer identifiers, email addresses, currency codes). Fields without this annotation preserve all whitespace verbatim.
  3. *Field-Specific Unicode Normalization:* Unicode NFC normalization is applied **only to text fields explicitly annotated** with `x-agentops-unicode: "nfc"`. Binary representations, cryptographic hashes, and verbatim strings remain un-normalized.
  4. *Single Effective Representation for Policy & Dispatch:* Authorization policy evaluation (OPA/ABAC) and downstream dispatch MUST evaluate and transmit the **exact same validated, normalized argument representation** (`effective_arguments`). No transformations occur between policy check and dispatch.
- **RFC 8785 (JCS) Serialization Constraints:**
  1. *Acyclic Tree Structure:* Input data must form an acyclic JSON tree (circular references are strictly rejected with `400 Bad Request`).
  2. *IEEE 754 Number Representation:* Numbers must strictly adhere to IEEE 754 float64 rules. `NaN`, `+Infinity`, and `-Infinity` are strictly prohibited (rejected with `400 Bad Request`). Integers are represented without a decimal point; floating-point values follow ECMAScript canonical number format without trailing zeros or unneeded exponent notation.
  3. *Lexicographical Key Sorting:* Dictionary keys are sorted lexicographically by UTF-16 code units.
  4. *Canonical UTF-8 Encoding:* The serialized JSON string is encoded to UTF-8 without byte order marks (BOM) or whitespace between structural tokens.
- **Retry Semantics:** If an execution attempt times out or fails with a retryable network error, the retry maintains the identical `tool_invocation_id` and therefore generates the **identical external idempotency key**, ensuring downstream deduplication.
- **Changed Arguments / Changed Tools:** If an agent decides in turn $N$ to execute the same tool with different arguments, the planning engine issues a **new logical `tool_invocation_id`**, ensuring discrete idempotency scopes.
- **Downstream Provider Retention Expiry & Compensation Rules:** Idempotency keys are recorded in `public.idempotency_records` with a local TTL of 72 hours. However, external payment/downstream providers often enforce shorter idempotency retention windows (e.g. 24 hours for Stripe). If an attempt or reconciliation is initiated after the downstream provider's retention window has elapsed, automated replay is **strictly prohibited**. The task transitions to `AWAITING_RECONCILIATION` with `side_effect_status = 'UNKNOWN'`. Recovery requires explicit manual business reconciliation or an explicit compensating transaction."""

assert old_sec534 in content, "old_sec534 not found"
content = content.replace(old_sec534, new_sec534)
print("Updated Section 5.3.4 successfully")

with open(file_path, "w", encoding="utf-8") as f:
    f.write(content)
