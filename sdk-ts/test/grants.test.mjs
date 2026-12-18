import { test } from "node:test";
import assert from "node:assert/strict";
import {
  Guard,
  GrantVerifier,
  GrantVerificationError,
  GrantAlreadyUsed,
  canonicalJson,
  grantArgsDigest,
  verifyGrant,
} from "../dist/index.js";

const enc = (obj) => Buffer.from(JSON.stringify(obj)).toString("base64url");

async function keyPair(kid = "k1") {
  const { privateKey, publicKey } = await crypto.subtle.generateKey({ name: "Ed25519" }, true, ["sign", "verify"]);
  const jwk = await crypto.subtle.exportKey("jwk", publicKey);
  return { privateKey, jwks: { keys: [{ kty: "OKP", crv: "Ed25519", x: jwk.x, kid, alg: "EdDSA", use: "sig" }] }, kid };
}

async function sign(privateKey, claims, header = {}) {
  const h = enc({ alg: "EdDSA", typ: "agentops-grant+jwt", kid: "k1", ...header });
  const p = enc(claims);
  const sig = await crypto.subtle.sign({ name: "Ed25519" }, privateKey, new TextEncoder().encode(`${h}.${p}`));
  return `${h}.${p}.${Buffer.from(sig).toString("base64url")}`;
}

const ARGS = { order_id: "A-1001", amount: 120, currency: "USD" };

async function claims(extra = {}) {
  const now = Math.floor(Date.now() / 1000);
  return {
    iss: "agentops", aud: "refund-service", sub: "billing-bot", tid: "tenant-acme", act: "payments:refund",
    res: "agent://billing-bot", did: "run-1", apv: ["alice", "bob"], args: await grantArgsDigest(ARGS),
    iat: now, nbf: now, exp: now + 60, jti: "j-1", ...extra,
  };
}

test("canonical JSON and digest match the Python server byte for byte", async () => {
  // Same value as tests/unit/test_grants.py::test_canonical_digest_is_stable_across_languages.
  const args = { b: [1, 2.5, "é"], a: { z: null, y: true }, amount: 120.0 };
  assert.equal(canonicalJson(args), '{"a":{"y":true,"z":null},"amount":120,"b":[1,2.5,"é"]}');
  assert.equal(await grantArgsDigest(args), "480f5d00c14acdabd6a30960b5f9ddd58fc57c9a2d3b69a9dcea4249804a8788");
  assert.throws(() => canonicalJson({ x: NaN }), TypeError);
});

test("a valid grant verifies and exposes who, what and which approvers", async () => {
  const { privateKey, jwks } = await keyPair();
  const token = await sign(privateKey, await claims());
  const g = await verifyGrant(token, { audience: "refund-service", jwks, issuer: "agentops", action: "payments:refund", args: { currency: "USD", amount: 120.0, order_id: "A-1001" } });
  assert.equal(g.agentId, "billing-bot");
  assert.equal(g.decisionId, "run-1");
  assert.deepEqual(g.approvers, ["alice", "bob"]);
});

test("anything else is rejected", async () => {
  const { privateKey, jwks } = await keyPair();
  const token = await sign(privateKey, await claims());
  const bad = async (opts, re) => assert.rejects(verifyGrant(opts.token ?? token, { audience: "refund-service", jwks, ...opts }), (e) => e instanceof GrantVerificationError && re.test(e.message));
  await bad({ audience: "deploy-service" }, /different service/);
  await bad({ action: "payments:payout" }, /not 'payments:payout'/);
  await bad({ args: { ...ARGS, amount: 1200 } }, /differ/);
  await bad({ issuer: "https://other" }, /different AgentOps/);
  await bad({ token: await sign(privateKey, await claims({ exp: 1000, nbf: 900, iat: 900 })) }, /expired/);
  const [h, , s] = token.split(".");
  await bad({ token: `${h}.${enc({ ...(await claims()), act: "payments:payout" })}.${s}` }, /failed verification/);
  await bad({ token: await sign(privateKey, await claims(), { kid: "other" }) }, /unknown key/);
  await bad({ token: await sign(privateKey, await claims(), { typ: "JWT" }) }, /Not an AgentOps/);
  const other = await keyPair();
  await bad({ token: await sign(other.privateKey, await claims()) }, /failed verification/);
  await bad({ token: "" }, /No grant/);
});

test("GrantVerifier caches keys, redeems once, and fails closed", async () => {
  const { privateKey, jwks } = await keyPair();
  const used = new Set();
  let jwksCalls = 0, down = false;
  const fetch = async (url, init = {}) => {
    const path = new URL(url).pathname;
    if (down) throw new TypeError("fetch failed");
    if (path === "/.well-known/jwks.json") { jwksCalls++; return Response.json(jwks); }
    if (path === "/api/v1/grants/consume") {
      const { grant, audience } = JSON.parse(init.body);
      assert.equal(audience, "refund-service");
      if (used.has(grant)) return Response.json({ detail: "This grant was already used." }, { status: 409 });
      used.add(grant);
      return Response.json({ consumed: true });
    }
    return Response.json({}, { status: 404 });
  };
  const v = new GrantVerifier({ baseUrl: "http://agentops.test/", audience: "refund-service", fetch });
  const token = await sign(privateKey, await claims());
  await v.verify(token, { action: "payments:refund", args: ARGS });
  await assert.rejects(v.verify(token), GrantAlreadyUsed);
  assert.equal(jwksCalls, 1);
  const second = await sign(privateKey, await claims({ jti: "j-2" }));
  await v.verify(second, { consume: false });
  down = true;
  await assert.rejects(v.verify(second), /Could not redeem/);
});

test("guard.run with grantAudience passes the grant to the callback", async () => {
  const calls = [];
  const fetch = async (url, init = {}) => {
    const path = new URL(url).pathname;
    const body = init.body ? JSON.parse(init.body) : undefined;
    calls.push({ path, body });
    if (path === "/api/v1/guard/check") return Response.json({ decision_id: "run-9", status: "allow", reason: "ok", action: body.action });
    if (path === "/api/v1/guard/decisions/run-9/grant") return Response.json({ grant: "tok-123" });
    return Response.json({});
  };
  const g = new Guard({ apiKey: "aops_test", agentId: "billing-bot", fetch, propagateTrace: false });
  const out = await g.run("payments:refund", { payload: ARGS, grantAudience: "refund-service" }, ({ grant, decision }) => `${grant}/${decision.decisionId}`);
  assert.equal(out, "tok-123/run-9");
  assert.deepEqual(calls[1].body, { audience: "refund-service", ttl_seconds: 60 });
  assert.equal(await g.run("x:y", {}, ({ grant }) => grant), undefined);
});
