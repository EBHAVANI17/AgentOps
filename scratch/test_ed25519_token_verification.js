/**
 * Normative Ed25519 Actor Assertion Signing & Verification Test Suite (T1-R14)
 * Author: AgentOps Security Engineering
 * Phase 2.5: Track 1 Compliance Suite
 *
 * Verifies:
 * 1. Valid Ed25519 signed assertion -> PASS
 * 2. Algorithm substitution rejection (HS256, ES256, 'none') -> FAIL
 * 3. Unknown 'kid' rejection -> FAIL
 * 4. Revoked key rejection -> FAIL
 * 5. Expired token rejection -> FAIL
 * 6. Invalid issuer rejection -> FAIL
 * 7. Invalid audience rejection -> FAIL
 * 8. Invalid actor identity rejection -> FAIL
 * 9. Modified execution-binding digest rejection -> FAIL
 * 10. Modified tool arguments digest rejection -> FAIL
 * 11. Invalid cryptographic signature rejection -> FAIL
 */

const crypto = require('crypto');

// Generate test Ed25519 keypair for gateway
const { publicKey, privateKey } = crypto.generateKeyPairSync('ed25519');
const rawPublicKeyBytes = publicKey.export({ type: 'spki', format: 'der' });
const rawPrivateKeyBytes = privateKey.export({ type: 'pkcs8', format: 'der' });

const KEY_REGISTRY = {
  'kms-gw-key-2026-v1': {
    status: 'active',
    publicKey: publicKey,
    retiredAt: null,
    retirementGraceDeadline: null
  },
  'kms-gw-key-2026-retired': {
    status: 'retired',
    publicKey: publicKey,
    retiredAt: Math.floor(Date.now() / 1000) - 100,
    retirementGraceDeadline: Math.floor(Date.now() / 1000) + 200 // within 300s
  },
  'kms-gw-key-2026-revoked': {
    status: 'revoked',
    publicKey: publicKey,
    retiredAt: null,
    retirementGraceDeadline: null
  }
};

function base64UrlEncode(buf) {
  return buf.toString('base64').replace(/=/g, '').replace(/\+/g, '-').replace(/\//g, '_');
}

function base64UrlDecode(str) {
  str = str.replace(/-/g, '+').replace(/_/g, '/');
  while (str.length % 4) str += '=';
  return Buffer.from(str, 'base64');
}

function mintEd25519Token(payload, kid = 'kms-gw-key-2026-v1', headerOverrides = {}) {
  const header = {
    alg: 'EdDSA',
    typ: 'agentops-tool-auth+jwt',
    kid: kid,
    ...headerOverrides
  };

  const headerB64 = base64UrlEncode(Buffer.from(JSON.stringify(header)));
  const payloadB64 = base64UrlEncode(Buffer.from(JSON.stringify(payload)));
  const signingInput = `${headerB64}.${payloadB64}`;

  let signatureB64;
  if (header.alg === 'none') {
    signatureB64 = '';
  } else if (header.alg === 'HS256') {
    const hmac = crypto.createHmac('sha256', 'dummy-secret').update(signingInput).digest();
    signatureB64 = base64UrlEncode(hmac);
  } else {
    const sig = crypto.sign(null, Buffer.from(signingInput), privateKey);
    signatureB64 = base64UrlEncode(sig);
  }

  return `${signingInput}.${signatureB64}`;
}

function verifyAssertionToken(tokenStr, expectedContext) {
  const parts = tokenStr.split('.');
  if (parts.length !== 3) {
    throw new Error('TOKEN_MALFORMED: Expected 3 compact segments');
  }

  const [headerB64, payloadB64, sigB64] = parts;
  const header = JSON.parse(base64UrlDecode(headerB64).toString('utf8'));
  const payload = JSON.parse(base64UrlDecode(payloadB64).toString('utf8'));

  // 1. Algorithm and Type Pinning (reject HS256, ES256, none, invalid typ, etc.)
  if (header.alg !== 'EdDSA') {
    throw new Error(`ALGORITHM_SUBSTITUTION_REJECTED: Expected EdDSA, got ${header.alg}`);
  }
  if (header.typ !== 'agentops-tool-auth+jwt') {
    throw new Error(`INVALID_TYP: Expected agentops-tool-auth+jwt, got ${header.typ}`);
  }

  // 2. Key Lookup
  const keyEntry = KEY_REGISTRY[header.kid];
  if (!keyEntry) {
    throw new Error(`KEY_NOT_FOUND: Unknown kid ${header.kid}`);
  }

  // 3. Key Status & Lifecycle Checks
  const now = Math.floor(Date.now() / 1000);
  if (keyEntry.status === 'revoked') {
    throw new Error(`KEY_REVOKED: Key ${header.kid} is revoked`);
  }
  if (keyEntry.status === 'retired') {
    if (payload.iat > keyEntry.retiredAt) {
      throw new Error('TOKEN_ISSUED_AFTER_RETIREMENT: Token iat exceeds key retirement timestamp');
    }
    if (now >= keyEntry.retirementGraceDeadline) {
      throw new Error('KEY_RETIREMENT_GRACE_EXPIRED: Key grace deadline has elapsed');
    }
  }

  // 4. Token Lifetime & Expiration Invariants
  if (payload.exp <= now) {
    throw new Error('TOKEN_EXPIRED: Token exp is in the past');
  }
  if (payload.exp - payload.iat > 300) {
    throw new Error('TOKEN_LIFETIME_EXCEEDED: Token lifetime exceeds maximum 300 seconds');
  }
  if (payload.iat > now + 5) {
    throw new Error('CLOCK_SKEW_EXCEEDED: Token issued too far in the future');
  }

  // 5. Standard Claims Verification
  if (payload.iss !== 'agentops-gateway') {
    throw new Error(`INVALID_ISSUER: Expected agentops-gateway, got ${payload.iss}`);
  }
  if (payload.aud !== 'agentops-worker-runtime') {
    throw new Error(`INVALID_AUDIENCE: Expected agentops-worker-runtime, got ${payload.aud}`);
  }

  // 6. Security Context Binding Checks
  if (payload.tenant_id !== expectedContext.tenant_id) {
    throw new Error('TENANT_MISMATCH: Token tenant does not match request tenant');
  }
  if (payload.actor_type !== expectedContext.actor_type || payload.actor_id !== expectedContext.actor_id) {
    throw new Error('ACTOR_MISMATCH: Token actor identity does not match request caller');
  }
  if (payload.execution_binding_digest !== expectedContext.execution_binding_digest) {
    throw new Error('BINDING_DIGEST_MISMATCH: Token execution-binding digest does not match computed binding digest');
  }
  if (payload.tool_arguments_digest !== expectedContext.tool_arguments_digest) {
    throw new Error('ARGUMENTS_DIGEST_MISMATCH: Token arguments digest does not match computed arguments digest');
  }

  // 7. Cryptographic Signature Verification
  const signingInput = `${headerB64}.${payloadB64}`;
  const sigBuf = base64UrlDecode(sigB64);
  const isValidSig = crypto.verify(null, Buffer.from(signingInput), keyEntry.publicKey, sigBuf);
  if (!isValidSig) {
    throw new Error('INVALID_SIGNATURE: Cryptographic Ed25519 signature verification failed');
  }

  return true;
}

// ==============================================================================
// TEST SCENARIOS
// ==============================================================================

console.log('='.repeat(80));
console.log('ED25519 TOKEN VERIFICATION & ATTACK SCENARIO SUITE (T1-R14)');
console.log('='.repeat(80));

const now = Math.floor(Date.now() / 1000);
const validPayload = {
  iss: 'agentops-gateway',
  aud: 'agentops-worker-runtime',
  sub: 'agent-orchestrator-01',
  iat: now - 10,
  exp: now + 200,
  tenant_id: 'tenant-prod-01',
  actor_type: 'agent',
  actor_id: 'agent-orchestrator-01',
  action_id: '9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d',
  execution_id: '3f8d3840-7e3e-4d43-9831-29471f54cf21',
  tool_identifier: 'database_migration_tool',
  tool_version: '1.2.0',
  tool_contract_digest: 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
  tool_arguments_digest: 'c4c5881652e73a647da6e3b5beeb094b2937cf75a48d05bdc727797ee5ac8869',
  execution_binding_digest: 'd077f9e29f9a74f45160e2b98f474ebe3c3baea98e0e6a656e398a32b94a2182'
};

const validContext = {
  tenant_id: 'tenant-prod-01',
  actor_type: 'agent',
  actor_id: 'agent-orchestrator-01',
  tool_arguments_digest: 'c4c5881652e73a647da6e3b5beeb094b2937cf75a48d05bdc727797ee5ac8869',
  execution_binding_digest: 'd077f9e29f9a74f45160e2b98f474ebe3c3baea98e0e6a656e398a32b94a2182'
};

const scenarios = [
  {
    name: '1. Valid Ed25519 token',
    token: mintEd25519Token(validPayload, 'kms-gw-key-2026-v1'),
    context: validContext,
    expectedError: null
  },
  {
    name: '2. Algorithm substitution (alg: none)',
    token: mintEd25519Token(validPayload, 'kms-gw-key-2026-v1', { alg: 'none' }),
    context: validContext,
    expectedError: 'ALGORITHM_SUBSTITUTION_REJECTED'
  },
  {
    name: '3. Algorithm substitution (alg: HS256)',
    token: mintEd25519Token(validPayload, 'kms-gw-key-2026-v1', { alg: 'HS256' }),
    context: validContext,
    expectedError: 'ALGORITHM_SUBSTITUTION_REJECTED'
  },
  {
    name: '4. Unknown kid',
    token: mintEd25519Token(validPayload, 'kms-gw-key-unknown-999'),
    context: validContext,
    expectedError: 'KEY_NOT_FOUND'
  },
  {
    name: '5. Revoked key',
    token: mintEd25519Token(validPayload, 'kms-gw-key-2026-revoked'),
    context: validContext,
    expectedError: 'KEY_REVOKED'
  },
  {
    name: '6. Expired token',
    token: mintEd25519Token({ ...validPayload, iat: now - 400, exp: now - 100 }, 'kms-gw-key-2026-v1'),
    context: validContext,
    expectedError: 'TOKEN_EXPIRED'
  },
  {
    name: '7. Invalid issuer (evil-gateway)',
    token: mintEd25519Token({ ...validPayload, iss: 'evil-gateway' }, 'kms-gw-key-2026-v1'),
    context: validContext,
    expectedError: 'INVALID_ISSUER'
  },
  {
    name: '8. Invalid audience (other-service)',
    token: mintEd25519Token({ ...validPayload, aud: 'other-service' }, 'kms-gw-key-2026-v1'),
    context: validContext,
    expectedError: 'INVALID_AUDIENCE'
  },
  {
    name: '9. Invalid actor identity (impersonating agent-02)',
    token: mintEd25519Token({ ...validPayload, actor_id: 'agent-02' }, 'kms-gw-key-2026-v1'),
    context: validContext,
    expectedError: 'ACTOR_MISMATCH'
  },
  {
    name: '10. Modified execution-binding digest in context',
    token: mintEd25519Token(validPayload, 'kms-gw-key-2026-v1'),
    context: { ...validContext, execution_binding_digest: 'ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff' },
    expectedError: 'BINDING_DIGEST_MISMATCH'
  },
  {
    name: '11. Modified tool arguments digest in context',
    token: mintEd25519Token(validPayload, 'kms-gw-key-2026-v1'),
    context: { ...validContext, tool_arguments_digest: '0000000000000000000000000000000000000000000000000000000000000000' },
    expectedError: 'ARGUMENTS_DIGEST_MISMATCH'
  },
  {
    name: '12. Tampered signature bytes',
    token: mintEd25519Token(validPayload, 'kms-gw-key-2026-v1').slice(0, -6) + 'xxxxxx',
    context: validContext,
    expectedError: 'INVALID_SIGNATURE'
  }
];

let allPassed = true;
for (const s of scenarios) {
  try {
    verifyAssertionToken(s.token, s.context);
    if (s.expectedError !== null) {
      console.error(`  ${s.name.padEnd(55)} -> FAIL (Expected error ${s.expectedError}, got success)`);
      allPassed = false;
    } else {
      console.log(`  ${s.name.padEnd(55)} -> PASS (Valid verification)`);
    }
  } catch (err) {
    if (s.expectedError && err.message.includes(s.expectedError)) {
      console.log(`  ${s.name.padEnd(55)} -> PASS (Correctly rejected: ${err.message})`);
    } else {
      console.error(`  ${s.name.padEnd(55)} -> FAIL (Unexpected error: ${err.message})`);
      allPassed = false;
    }
  }
}

console.log('='.repeat(80));
if (allPassed) {
  console.log('ALL 12 ED25519 VERIFICATION & ATTACK SCENARIOS SUCCEEDED.');
} else {
  console.error('FAILURES DETECTED IN ED25519 TEST SUITE.');
  process.exit(1);
}
console.log('='.repeat(80));
