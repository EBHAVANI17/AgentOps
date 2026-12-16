/**
 * Real RFC 8785 (JSON Canonicalization Scheme / JCS) Canonicalizer Implementation in Node.js
 * Author: AgentOps Security Engineering
 * Phase 2.5: Track 1 Compliance Suite (Resolving T1-R17)
 */

const crypto = require('crypto');

function ecmascriptNumberToString(val) {
  if (typeof val !== 'number') {
    throw new TypeError('Expected number');
  }
  if (!Number.isFinite(val)) {
    throw new Error(`RFC 8785 prohibits non-finite numbers: ${val}`);
  }
  if (Object.is(val, -0) || val === 0) {
    return '0';
  }
  return val.toString();
}

function escapeString(str) {
  let out = '';
  for (let i = 0; i < str.length; i++) {
    const code = str.charCodeAt(i);
    const ch = str.charAt(i);

    if (ch === '"') {
      out += '\\"';
    } else if (ch === '\\') {
      out += '\\\\';
    } else if (ch === '\b') {
      out += '\\b';
    } else if (ch === '\f') {
      out += '\\f';
    } else if (ch === '\n') {
      out += '\\n';
    } else if (ch === '\r') {
      out += '\\r';
    } else if (ch === '\t') {
      out += '\\t';
    } else if (code < 0x20) {
      out += '\\u' + code.toString(16).padStart(4, '0');
    } else {
      out += ch;
    }
  }
  return '"' + out + '"';
}

function utf16Compare(a, b) {
  const minLen = Math.min(a.length, b.length);
  for (let i = 0; i < minLen; i++) {
    const codeA = a.charCodeAt(i);
    const codeB = b.charCodeAt(i);
    if (codeA !== codeB) {
      return codeA - codeB;
    }
  }
  return a.length - b.length;
}

function rfc8785Canonicalize(data) {
  if (data === null) {
    return 'null';
  }
  if (typeof data === 'boolean') {
    return data ? 'true' : 'false';
  }
  if (typeof data === 'number') {
    return ecmascriptNumberToString(data);
  }
  if (typeof data === 'string') {
    return escapeString(data);
  }
  if (Array.isArray(data)) {
    return '[' + data.map(rfc8785Canonicalize).join(',') + ']';
  }
  if (typeof data === 'object') {
    const keys = Object.keys(data).sort(utf16Compare);
    const pairs = keys.map(k => `${escapeString(k)}:${rfc8785Canonicalize(data[k])}`);
    return '{' + pairs.join(',') + '}';
  }
  throw new TypeError(`Unsupported type in RFC 8785: ${typeof data}`);
}

function parseAndCanonicalize(rawJson) {
  const parsed = JSON.parse(rawJson);
  return rfc8785Canonicalize(parsed);
}

// ==============================================================================
// VERIFICATION RUN
// ==============================================================================

console.log('='.repeat(80));
console.log('REAL RFC 8785 NODE.JS CANONICALIZER VERIFICATION');
console.log('='.repeat(80));

const v1Raw = '{"zebra": 1, "alpha": 2, "beta": {"delta": true, "gamma": null}}';
const v1Res = parseAndCanonicalize(v1Raw);
const v1Exp = '{"alpha":2,"beta":{"delta":true,"gamma":null},"zebra":1}';
if (v1Res !== v1Exp) throw new Error('V1 mismatch');
const v1Sha = crypto.createHash('sha256').update(Buffer.from(v1Res, 'utf8')).digest('hex');
if (v1Sha !== '50239f3be8c6bcc513887cfd9a233df2ec3ce21d39a6dae06f6e39befca4c428') throw new Error('V1 hash mismatch');
console.log('  Vector 1: PASS');

const v2Raw = '{"frac": 3.14159, "int_val": 42, "neg_int": -100, "zero": -0.0}';
const v2Res = parseAndCanonicalize(v2Raw);
const v2Exp = '{"frac":3.14159,"int_val":42,"neg_int":-100,"zero":0}';
if (v2Res !== v2Exp) throw new Error('V2 mismatch');
const v2Sha = crypto.createHash('sha256').update(Buffer.from(v2Res, 'utf8')).digest('hex');
if (v2Sha !== '6d1f971c31313f0914682de9ea28277f8628a44ffa7633f59f717f4d387e4465') throw new Error('V2 hash mismatch');
console.log('  Vector 2: PASS');

const v3Raw = '{"escapes": "Line 1\\nLine 2\\tTabbed", "path": "/var/log/app.log", "text": "Café 🚀"}';
const v3Res = parseAndCanonicalize(v3Raw);
const v3Exp = '{"escapes":"Line 1\\nLine 2\\tTabbed","path":"/var/log/app.log","text":"Café 🚀"}';
if (v3Res !== v3Exp) throw new Error('V3 mismatch');
const v3Sha = crypto.createHash('sha256').update(Buffer.from(v3Res, 'utf8')).digest('hex');
if (v3Sha !== 'e1e9673f8551f7b34a00ccdf8e835b823ec9867dc1efddf25a1bbc0fef33c446') throw new Error('V3 hash mismatch');
console.log('  Vector 3: PASS');

const v4Raw = '{"database":"production_users","dry_run":false,"parameters":{"cluster_id":"us-east-prod-1","notify_emails":["ops@example.com","security@example.com"],"retention_policy":"7d"},"timeout_ms":5000}';
const v4Res = parseAndCanonicalize(v4Raw);
const v4Sha = crypto.createHash('sha256').update(Buffer.from(v4Res, 'utf8')).digest('hex');
if (v4Sha !== 'c4c5881652e73a647da6e3b5beeb094b2937cf75a48d05bdc727797ee5ac8869') throw new Error('V4 hash mismatch');
console.log('  Vector 4: PASS');

const v5Raw = '{"exp_high": 1e21, "exp_low": 1e-7, "frac_boundary": 0.000001, "int_boundary": 100000000000000000000, "zero": -0.0}';
const v5Res = parseAndCanonicalize(v5Raw);
const v5Exp = '{"exp_high":1e+21,"exp_low":1e-7,"frac_boundary":0.000001,"int_boundary":100000000000000000000,"zero":0}';
if (v5Res !== v5Exp) throw new Error('V5 mismatch');
const v5Sha = crypto.createHash('sha256').update(Buffer.from(v5Res, 'utf8')).digest('hex');
if (v5Sha !== '1efd2daaa17f4ebd214abb9067b7a79fc453bc0a8d05d778eab1828b645a07c2') throw new Error('V5 hash mismatch');
console.log('  Vector 5: PASS');

// UTF-16 code unit non-BMP sorting: 🚀 U+1F680 (UTF-16 0xD83D 0xDE80) sorts before U+FFFD (0xFFFD)
const nonBmpRaw = '{"\\ufffd": "bmp", "\\uD83D\\uDE80": "non_bmp"}';
const nonBmpRes = parseAndCanonicalize(nonBmpRaw);
const nonBmpExp = '{"\uD83D\uDE80":"non_bmp","\ufffd":"bmp"}';
if (nonBmpRes !== nonBmpExp) throw new Error('Non-BMP sorting mismatch: ' + nonBmpRes);
console.log('  Non-BMP UTF-16 Code-Unit Key Sorting: PASS');

console.log('='.repeat(80));
console.log('ALL NODE.JS REAL RFC 8785 CANONICALIZATION CHECKS SUCCEEDED.');
console.log('='.repeat(80));
