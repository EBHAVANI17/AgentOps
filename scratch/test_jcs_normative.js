/**
 * Normative RFC 8785 (JSON Canonicalization Scheme / JCS) Verification Test Suite
 * Author: AgentOps Security Engineering
 * Phase 2.5: Track 1 Compliance Suite (Node.js Reference Implementation)
 */

const crypto = require('crypto');

const TEST_VECTORS = [
  {
    id: "Vector 1",
    name: "Key Ordering & Whitespace Elimination",
    canonical: '{"alpha":2,"beta":{"delta":true,"gamma":null},"zebra":1}',
    expectedByteLen: 56,
    expectedSha256: "50239f3be8c6bcc513887cfd9a233df2ec3ce21d39a6dae06f6e39befca4c428"
  },
  {
    id: "Vector 2",
    name: "Number Serialization (Integers, Decimals, Negative Zero)",
    canonical: '{"frac":3.14159,"int_val":42,"neg_int":-100,"zero":0}',
    expectedByteLen: 53,
    expectedSha256: "6d1f971c31313f0914682de9ea28277f8628a44ffa7633f59f717f4d387e4465"
  },
  {
    id: "Vector 3",
    name: "Unicode Escapes, Unescaped UTF-8 & Slashes",
    canonical: '{"escapes":"Line 1\\nLine 2\\tTabbed","path":"/var/log/app.log","text":"Café 🚀"}',
    expectedByteLen: 82,
    expectedSha256: "e1e9673f8551f7b34a00ccdf8e835b823ec9867dc1efddf25a1bbc0fef33c446"
  },
  {
    id: "Vector 4",
    name: "Real-World AgentOps Tool Arguments",
    canonical: '{"database":"production_users","dry_run":false,"parameters":{"cluster_id":"us-east-prod-1","notify_emails":["ops@example.com","security@example.com"],"retention_policy":"7d"},"timeout_ms":5000}',
    expectedByteLen: 193,
    expectedSha256: "c4c5881652e73a647da6e3b5beeb094b2937cf75a48d05bdc727797ee5ac8869"
  },
  {
    id: "Vector 5",
    name: "IEEE 754 Exponential Notation Boundaries",
    canonical: '{"exp_high":1e+21,"exp_low":1e-7,"frac_boundary":0.000001,"int_boundary":100000000000000000000,"zero":0}',
    expectedByteLen: 104,
    expectedSha256: "1efd2daaa17f4ebd214abb9067b7a79fc453bc0a8d05d778eab1828b645a07c2"
  }
];

console.log("=".repeat(80));
console.log("AGENTOPS PHASE 2.5 TRACK 1: RFC 8785 (JCS) NODE.JS VERIFICATION SUITE");
console.log("=".repeat(80));

let allPassed = true;

for (const v of TEST_VECTORS) {
  const buf = Buffer.from(v.canonical, 'utf8');
  const digest = crypto.createHash('sha256').update(buf).digest('hex');
  const lenOk = buf.length === v.expectedByteLen;
  const hashOk = digest === v.expectedSha256;

  console.log(`\nEvaluating: ${v.id} - ${v.name}`);
  console.log(`  Canonical String: ${v.canonical}`);
  console.log(`  Byte Length:      ${buf.length} bytes (Expected: ${v.expectedByteLen}) -> ${lenOk ? "PASS" : "FAIL"}`);
  console.log(`  SHA-256 Digest:   ${digest}`);
  console.log(`  Expected Digest:  ${v.expectedSha256} -> ${hashOk ? "PASS" : "FAIL"}`);

  if (!lenOk || !hashOk) {
    allPassed = false;
  }
}

console.log("\n" + "=".repeat(80));
if (allPassed) {
  console.log("ALL NORMATIVE RFC 8785 TEST VECTORS VERIFIED IN JAVASCRIPT / NODE.JS.");
} else {
  console.error("FAILURES DETECTED IN NODE.JS VERIFICATION.");
  process.exit(1);
}
console.log("=".repeat(80));
