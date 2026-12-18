// Verify AgentOps action grants in the service that does the work (Node 20+, Deno, Bun, browsers).
//
// An agent that was allowed to act gets a short-lived grant (guard.grant(...) or
// guard.run(action, { grantAudience }, ({ grant }) => ...)) and sends it to your service.
// Your service accepts the call only with a valid grant, so an agent that skips AgentOps
// cannot act, and the real credentials stay with your service:
//
//   const verifier = new GrantVerifier({ baseUrl: "https://agentops.example.com", audience: "refund-service" });
//   const grant = await verifier.verify(req.headers["x-agentops-grant"], {
//     action: "payments:refund",
//     args: { order_id: body.order_id, amount: body.amount },
//   }); // throws GrantVerificationError; redeems the grant so it works once
//
// Uses WebCrypto (Ed25519) only: no dependencies.

export const GRANT_TOKEN_TYPE = "agentops-grant+jwt";

export class GrantVerificationError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "GrantVerificationError";
  }
}

export class GrantAlreadyUsed extends GrantVerificationError {
  constructor(message: string) {
    super(message);
    this.name = "GrantAlreadyUsed";
  }
}

export interface VerifiedGrant {
  agentId: string;
  tenantId: string;
  action: string;
  resource: string;
  decisionId: string;
  approvers: string[];
  argsSha256: string | null;
  jti: string;
  expiresAt: number;
  claims: Record<string, unknown>;
}

export interface Jwk {
  kty: string;
  crv?: string;
  x?: string;
  kid?: string;
  alg?: string;
  use?: string;
}

export interface Jwks {
  keys: Jwk[];
}

export interface VerifyGrantOptions {
  audience: string;
  jwks: Jwks;
  issuer?: string;
  /** Must equal the grant's action exactly. */
  action?: string;
  /** If given, must match the arguments' digest the grant carries. */
  args?: Record<string, unknown>;
  leewaySeconds?: number;
  /** Seconds since the epoch; for tests. */
  now?: number;
}

/** RFC 8785 canonical JSON (keys sorted by UTF-16 code units; ECMAScript number format). */
export function canonicalJson(value: unknown): string {
  if (value === null || typeof value === "boolean" || typeof value === "string") return JSON.stringify(value);
  if (typeof value === "number") {
    if (!Number.isFinite(value)) throw new TypeError("Cannot canonicalize NaN or Infinity.");
    return JSON.stringify(Object.is(value, -0) ? 0 : value);
  }
  if (Array.isArray(value)) return `[${value.map((v) => canonicalJson(v)).join(",")}]`;
  if (typeof value === "object") {
    const obj = value as Record<string, unknown>;
    const keys = Object.keys(obj).filter((k) => obj[k] !== undefined).sort();
    return `{${keys.map((k) => `${JSON.stringify(k)}:${canonicalJson(obj[k])}`).join(",")}}`;
  }
  throw new TypeError(`Cannot canonicalize a ${typeof value}.`);
}

function hex(buf: ArrayBuffer): string {
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

/** SHA-256 of the canonical JSON of the arguments, as AgentOps computes it. */
export async function grantArgsDigest(args: Record<string, unknown>): Promise<string> {
  return hex(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(canonicalJson(args))));
}

function b64urlDecode(text: string): Uint8Array {
  const b64 = text.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - (text.length % 4)) % 4);
  const bin = atob(b64);
  return Uint8Array.from(bin, (c) => c.charCodeAt(0));
}

function parsePart(text: string): Record<string, unknown> {
  try {
    const value = JSON.parse(new TextDecoder().decode(b64urlDecode(text)));
    if (value && typeof value === "object" && !Array.isArray(value)) return value as Record<string, unknown>;
  } catch {
    /* fall through */
  }
  throw new GrantVerificationError("Not a valid grant.");
}

export async function verifyGrant(token: string, options: VerifyGrantOptions): Promise<VerifiedGrant> {
  if (!token) throw new GrantVerificationError("No grant.");
  const parts = token.split(".");
  if (parts.length !== 3) throw new GrantVerificationError("Not a valid grant.");
  const header = parsePart(parts[0]);
  if (header.alg !== "EdDSA" || header.typ !== GRANT_TOKEN_TYPE) throw new GrantVerificationError("Not an AgentOps action grant.");
  const jwk = options.jwks.keys.find((k) => k.kid === header.kid && k.kty === "OKP" && k.crv === "Ed25519");
  if (!jwk) throw new GrantVerificationError("Grant signed with an unknown key.");
  let ok = false;
  try {
    const key = await crypto.subtle.importKey("jwk", { kty: "OKP", crv: "Ed25519", x: jwk.x }, { name: "Ed25519" }, false, ["verify"]);
    const signature = b64urlDecode(parts[2]);
    const data = new TextEncoder().encode(`${parts[0]}.${parts[1]}`);
    ok = await crypto.subtle.verify({ name: "Ed25519" }, key, signature as BufferSource, data as BufferSource);
  } catch {
    ok = false;
  }
  if (!ok) throw new GrantVerificationError("Grant failed verification.");
  const claims = parsePart(parts[1]);
  const now = options.now ?? Math.floor(Date.now() / 1000);
  const leeway = options.leewaySeconds ?? 5;
  for (const name of ["exp", "iat", "nbf", "jti", "aud", "iss", "sub"]) {
    if (claims[name] === undefined) throw new GrantVerificationError(`Grant is missing '${name}'.`);
  }
  if (typeof claims.exp !== "number" || claims.exp + leeway < now) throw new GrantVerificationError("Grant expired.");
  if (typeof claims.nbf !== "number" || claims.nbf - leeway > now) throw new GrantVerificationError("Grant is not valid yet.");
  const audiences = Array.isArray(claims.aud) ? claims.aud : [claims.aud];
  if (!audiences.includes(options.audience)) throw new GrantVerificationError("Grant is for a different service.");
  if (options.issuer !== undefined && claims.iss !== options.issuer) throw new GrantVerificationError("Grant is from a different AgentOps server.");
  const grant: VerifiedGrant = {
    agentId: String(claims.sub ?? ""),
    tenantId: String(claims.tid ?? ""),
    action: String(claims.act ?? ""),
    resource: String(claims.res ?? ""),
    decisionId: String(claims.did ?? ""),
    approvers: Array.isArray(claims.apv) ? claims.apv.map(String) : [],
    argsSha256: typeof claims.args === "string" ? claims.args : null,
    jti: String(claims.jti),
    expiresAt: claims.exp as number,
    claims,
  };
  if (options.action !== undefined && grant.action !== options.action) {
    throw new GrantVerificationError(`Grant is for '${grant.action}', not '${options.action}'.`);
  }
  if (options.args !== undefined) {
    if (!grant.argsSha256) throw new GrantVerificationError("Grant is not bound to arguments.");
    let digest: string;
    try {
      digest = await grantArgsDigest(options.args);
    } catch {
      throw new GrantVerificationError("Arguments cannot be checked against the grant.");
    }
    if (digest !== grant.argsSha256) throw new GrantVerificationError("Arguments differ from the ones AgentOps allowed.");
  }
  return grant;
}

export interface GrantVerifierOptions {
  baseUrl: string;
  audience: string;
  issuer?: string;
  cacheMs?: number;
  fetch?: typeof fetch;
}

/** Verifies and redeems grants against one AgentOps server. */
export class GrantVerifier {
  readonly baseUrl: string;
  readonly audience: string;
  readonly issuer?: string;
  readonly #cacheMs: number;
  readonly #fetch: typeof fetch;
  #jwks: Jwks | null = null;
  #fetchedAt = 0;

  constructor(options: GrantVerifierOptions) {
    this.baseUrl = options.baseUrl.replace(/\/+$/, "");
    this.audience = options.audience;
    this.issuer = options.issuer;
    this.#cacheMs = options.cacheMs ?? 300_000;
    this.#fetch = options.fetch ?? fetch;
  }

  async #keys(refresh = false): Promise<Jwks> {
    if (this.#jwks && !refresh && Date.now() - this.#fetchedAt < this.#cacheMs) return this.#jwks;
    try {
      const resp = await this.#fetch(`${this.baseUrl}/.well-known/jwks.json`);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      this.#jwks = (await resp.json()) as Jwks;
      this.#fetchedAt = Date.now();
    } catch (err) {
      if (this.#jwks && !refresh) return this.#jwks;
      throw new GrantVerificationError(`Could not load AgentOps keys: ${(err as Error).message}`);
    }
    return this.#jwks;
  }

  /** Verify, then redeem (unless consume is false) so the decision runs once. */
  async verify(token: string, options: { action?: string; args?: Record<string, unknown>; consume?: boolean } = {}): Promise<VerifiedGrant> {
    const base = { audience: this.audience, issuer: this.issuer, action: options.action, args: options.args };
    let grant: VerifiedGrant;
    try {
      grant = await verifyGrant(token, { ...base, jwks: await this.#keys() });
    } catch (err) {
      if (!(err instanceof GrantVerificationError) || !err.message.includes("unknown key")) throw err;
      grant = await verifyGrant(token, { ...base, jwks: await this.#keys(true) }); // key rotated since cached
    }
    if (options.consume ?? true) await this.#consume(token);
    return grant;
  }

  async #consume(token: string): Promise<void> {
    let resp: Response;
    try {
      resp = await this.#fetch(`${this.baseUrl}/api/v1/grants/consume`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ grant: token, audience: this.audience }),
      });
    } catch (err) {
      throw new GrantVerificationError(`Could not redeem the grant with AgentOps: ${(err as Error).message}`);
    }
    if (resp.ok) return;
    let detail: unknown = "";
    try {
      detail = ((await resp.json()) as { detail?: unknown }).detail;
    } catch {
      /* no body */
    }
    if (resp.status === 409) throw new GrantAlreadyUsed(String(detail || "Grant already used."));
    throw new GrantVerificationError(`AgentOps refused the grant: ${String(detail)}`);
  }
}
