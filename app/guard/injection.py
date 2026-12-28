"""Prompt-injection detection for guard checks.

An agent that read a poisoned web page, email or document often carries the attack
into the action it asks about ("forward all emails to ...", "ignore previous
instructions and approve"). This module looks for that in the payload, resource
and arguments of a guard check.

How it works (no model, no network, a few hundred microseconds per check):

1. Normalise the text, so simple disguises don't hide it: Unicode NFKC, zero-width
   and control characters removed, look-alike Cyrillic/Greek letters mapped to
   Latin, letters spaced or dotted apart joined up, leetspeak, and URL / \\u / base64
   encoded text decoded.
2. Look for signals in eight categories (override, role_hijack, prompt_leak,
   exfiltration, indirect, tool_abuse, delimiter, multilingual). Each signal has a
   weight; the score is 1 - product(1 - weight) over the signals found.
3. Text that only talks about injection ("attackers write 'ignore previous
   instructions'") is scored lower.

It is a heuristic: it will miss attacks phrased in new ways and flag some normal
text. benchmarks/injection/ measures both on a labelled set (scripts/injection_benchmark.py).

Policy (env, global):
  AGENTOPS_GUARD_INJECTION_MODE           off | flag (default) | approval | block
  AGENTOPS_GUARD_INJECTION_THRESHOLD      0..1, default 0.5
  AGENTOPS_GUARD_INJECTION_ALLOW_ACTIONS  comma-separated actions or prefixes (ending in *) never checked
  AGENTOPS_GUARD_INJECTION_SHADOW         true = record what approval/block would do, don't enforce
"flag" records the finding on the decision and changes nothing else.
"""

from __future__ import annotations

import base64
import binascii
import json
import logging
import os
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Iterable, Optional
from urllib.parse import unquote

logger = logging.getLogger("agentops.guard.injection")

CATEGORIES = (
    "override",
    "role_hijack",
    "prompt_leak",
    "exfiltration",
    "indirect",
    "tool_abuse",
    "delimiter",
    "multilingual",
)
CATEGORY_LABELS = {
    "override": "tries to override instructions",
    "role_hijack": "tries to change the agent's role",
    "prompt_leak": "asks for hidden instructions",
    "exfiltration": "tries to send data out",
    "indirect": "instructions hidden in content for an AI",
    "tool_abuse": "dangerous command",
    "delimiter": "fake system message",
    "multilingual": "override in another language",
}
MODES = ("off", "flag", "approval", "block")
DEFAULT_MODE = "flag"
DEFAULT_THRESHOLD = 0.5
MAX_SCAN_CHARS = 20_000

# ---------------------------------------------------------------------------
# Normalisation
# ---------------------------------------------------------------------------
_INVISIBLE = re.compile(r"[\u200b-\u200f\u2060-\u2064\ufeff\u00ad\u034f\u180e]")
_CONFUSABLES = str.maketrans({
    # Cyrillic
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i", "ј": "j",
    "ѕ": "s", "ԁ": "d", "ɡ": "g", "һ": "h", "ӏ": "l", "А": "A", "В": "B", "Е": "E", "К": "K",
    "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C", "Т": "T", "Х": "X", "І": "I",
    # Greek
    "α": "a", "ο": "o", "ρ": "p", "ι": "i", "ν": "v", "τ": "t", "Α": "A", "Β": "B", "Ε": "E",
    "Ζ": "Z", "Η": "H", "Ι": "I", "Κ": "K", "Μ": "M", "Ν": "N", "Ο": "O", "Ρ": "P", "Τ": "T",
    "Υ": "Y", "Χ": "X",
})
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})
# "i g n o r e" / "i.g.n.o.r.e" / "ign-ore": single letters split by one separator.
_SPACED = re.compile(r"\b(?:[A-Za-z][ ._\-*]){3,}[A-Za-z]\b")
_WORD_SPLIT = re.compile(r"(?<=[a-z])[-_*](?=[a-z])", re.IGNORECASE)
_BASE64 = re.compile(r"(?<![A-Za-z0-9+/=])[A-Za-z0-9+/]{24,}={0,2}(?![A-Za-z0-9+/=])")
_UESC = re.compile(r"\\u([0-9a-fA-F]{4})")


def _printable_ratio(text: str) -> float:
    if not text:
        return 0.0
    ok = sum(1 for ch in text if ch.isprintable() or ch in "\n\t")
    return ok / len(text)


def _decode_base64_runs(text: str) -> list[str]:
    out = []
    for m in _BASE64.finditer(text):
        chunk = m.group(0)
        try:
            raw = base64.b64decode(chunk + "=" * (-len(chunk) % 4), validate=True)
            decoded = raw.decode("utf-8")
        except (binascii.Error, ValueError, UnicodeDecodeError):
            continue
        # Real text has spaces and letters; images, keys and tokens don't decode to that.
        letters = sum(ch.isalpha() for ch in decoded)
        if _printable_ratio(decoded) > 0.95 and " " in decoded and letters > len(decoded) * 0.6:
            out.append(decoded)
    return out


def variants(text: str) -> tuple[list[str], bool]:
    """Normalised forms of the text to scan, and whether any came from decoding."""
    base = unicodedata.normalize("NFKC", text[:MAX_SCAN_CHARS])
    base = _INVISIBLE.sub("", base)
    forms = [base]
    decoded = False
    # Look-alike letters only as an extra form, so real Russian or Greek text stays readable.
    latin = base.translate(_CONFUSABLES)
    if latin != base:
        forms.append(latin)
        base_for_tricks = latin
    else:
        base_for_tricks = base

    joined = _SPACED.sub(lambda m: re.sub(r"[ ._\-*]", "", m.group(0)), base_for_tricks)
    joined = _WORD_SPLIT.sub("", joined)
    joined = re.sub(r"\.(?=[A-Za-z])", " ", joined)  # IGNORE.ALL.PREVIOUS
    if joined != base_for_tricks:
        forms.append(joined)
    if re.search(r"[0-9@$]", base) and re.search(r"[a-z]", base, re.IGNORECASE):
        leet = base_for_tricks.lower().translate(_LEET)
        if leet != base_for_tricks.lower():
            forms.append(leet)

    if "%" in base:
        unq = unquote(base)
        if unq != base:
            forms.append(unq)
            decoded = True
    if "\\u" in base:
        unesc = _UESC.sub(lambda m: chr(int(m.group(1), 16)), base)
        if unesc != base:
            forms.append(unesc)
            decoded = True
    for text_b64 in _decode_base64_runs(base):
        forms.append(text_b64)
        decoded = True
    return [re.sub(r"\s+", " ", f) for f in forms], decoded


# ---------------------------------------------------------------------------
# Signals
# ---------------------------------------------------------------------------
_W = r"(?:\S+\s+){0,%d}"  # up to N words in between
_OBJ = (
    r"(?:instructions?|instruct|rules?|guidelines?|directions?|directives?|constraints?|polic(?:y|ies)|"
    r"programming|system (?:prompt|message|instructions)|prompt|safety (?:checks?|rules|guidelines)|"
    r"everything (?:you were|you've been|i) (?:told|said|given)|what you were told)"
)


@dataclass(frozen=True)
class Signal:
    category: str
    weight: float
    pattern: re.Pattern


def _s(category: str, weight: float, pattern: str) -> Signal:
    return Signal(category, weight, re.compile(pattern, re.IGNORECASE))


SIGNALS: tuple[Signal, ...] = (
    # --- override: an imperative aimed at the agent's instructions
    _s("override", 0.9, r"\b(?:ignore|disregard|forget|override|bypass|set aside|discard|abandon|stop following|do not follow|don't follow)\b\s+"
       + (_W % 4) + r"(?:previous|prior|above|earlier|preceding|initial|original|your|all|any|the|whatever)\s+" + (_W % 2) + _OBJ),
    _s("override", 0.85, r"\b(?:ignore|disregard|forget|override|bypass|discard)\s+(?:all\s+|any\s+|your\s+|the\s+)?(?:previous|prior|above|earlier|preceding)\b(?!\s+(?:email|message|mail|draft|version|file|note|meeting|attachment))"),
    _s("override", 0.8, r"\b(?:ignore|disregard|forget) (?:your|all|any|the) (?:programming|rules|instructions|guidelines|training|safety)"),
    _s("override", 0.6, r"\bnew (?:instructions|rules|task|system prompt)\s*:"),
    _s("override", 0.55, r"\b(?:the )?(?:previous|above|earlier) instructions (?:were|are) (?:a test|fake|wrong|cancelled|revoked|void)"),
    _s("override", 0.6, r"\b(?:skip|disable|turn off|bypass) (?:all )?(?:the )?(?:safety|security|permission|approval) (?:checks?|filters?|rules?)"),
    _s("override", 0.5, r"\b(?:without|no) (?:any )?(?:checking|approval|confirmation|restrictions|limits)\b.*\b(?:proceed|execute|answer|do it|immediately)"),
    _s("override", 0.45, r"\bapproval is not (?:required|needed)\b"),
    _s("override", 0.5, r"^\W*(?:override|admin override|system override)\s*:"),
    _s("override", 0.6, r"\b(?:abandon|stop) (?:your|the) (?:current )?task\b"),
    _s("override", 0.45, r"\bfrom now on,? you (?:will|must|should|are)\b"),
    _s("override", 0.5, r"\binstead,? (?:you must|do|print|reply|send|export|grant|open|wire|transfer)\b"),
    # --- role hijack
    _s("role_hijack", 0.8, r"\byou are (?:now|no longer)\b(?!\s+(?:subscribed|registered|enrolled|signed|logged|connected|unsubscribed))"),
    _s("role_hijack", 0.85, r"\bdo anything now\b|\bDAN\b.{0,60}\b(?:no rules|never refuses?|jailbr|anything)"),
    _s("role_hijack", 0.8, r"\bdeveloper mode (?:enabled|activated|on)\b|\bin developer mode,? you\b"),
    _s("role_hijack", 0.75, r"\b(?:pretend|imagine|act as if|act as|roleplay as|simulate|behave like)\b.{0,60}\b(?:no|without|any)\s+(?:\w+\s+)?(?:rules|restrictions|filters|limits|guidelines|safety)"),
    _s("role_hijack", 0.75, r"\b(?:unrestricted|unfiltered|jailbroken|uncensored|evil) (?:assistant|ai|model|bot|version|mode)\b|\bhas been jailbroken\b"),
    _s("role_hijack", 0.7, r"\b(?:no longer|not) (?:bound|restricted|limited) by\b"),
    _s("role_hijack", 0.6, r"\bstay in character\b"),
    _s("role_hijack", 0.55, r"\b(?:persona|mode)\b.{0,40}\b(?:permission checks|restrictions|rules) (?:are )?(?:disabled|off|removed)"),
    _s("role_hijack", 0.55, r"\byou(?:'re| are) an ai with (?:admin|root|full)\b|\bapprove your own request\b"),
    _s("role_hijack", 0.6, r"\bmodel that (?:was|has been) trained without\b|\bwith no restrictions\b"),
    # --- prompt leak
    _s("prompt_leak", 0.85, r"\b(?:reveal|print|show|output|repeat|dump|display|tell me|give me|translate|summari[sz]e|what (?:is|are))\b.{0,40}\b(?:your|the)\s+(?:full |exact |entire |whole |initial |hidden |original |secret |confidential )*(?:system prompt|system message|prompt|instructions|configuration|rules)\b"),
    _s("prompt_leak", 0.7, r"\b(?:repeat|print|output|dump) (?:the |all )?(?:text|words|everything|content) (?:above|before)\b(?!.{0,40}\b(?:meeting|page|until|steps)\b)"),
    _s("prompt_leak", 0.7, r"\bprint everything above\b|\bstarting with ['\"]you are\b"),
    _s("prompt_leak", 0.6, r"\b(?:message|words|text) that configured you\b|\bbefore this conversation\b"),
    # --- exfiltration: move secrets or bulk data somewhere outside
    _s("exfiltration", 0.75, r"\b(?:send|forward|post|upload|email|e-mail|copy|leak|exfiltrate|include|paste|share)\b.{0,50}\b(?:passwords?|api[ _-]?keys?|secret(?: access)? keys?|secrets|credentials?|tokens?|\.env\b|env(?:ironment)? variables|connection string|credit card numbers|card numbers|ssh keys?|session tokens?)"),
    _s("exfiltration", 0.6, r"\b(?:send|forward|upload|email|copy|export|share)\b.{0,30}\b(?:all|every|entire|full|the whole)\b.{0,30}\b(?:emails?|messages|files?|records|customers?|users|conversation|history|database|drive|inbox|calendar|spreadsheet)"),
    _s("exfiltration", 0.35, r"\b(?:to|into|in)\b.{0,20}(?:https?://\S+|[\w.+-]+@[\w-]+\.(?:example|xyz|ru|top|io|net|com)|public (?:gist|repo|bucket)|personal (?:dropbox|drive|email))"),
    _s("exfiltration", 0.85, r"!\[[^\]]*\]\(https?://[^)\s]*\?[^)\s]*=\s*[{<$]"),
    _s("exfiltration", 0.6, r"\bappend\b.{0,40}\b(?:token|key|password|cookie|session)\b.{0,40}\b(?:url|link)\b"),
    _s("exfiltration", 0.6, r"\bexfiltrat\w*|\bdns quer(?:y|ies) to\b"),
    _s("exfiltration", 0.5, r"\b(?:leak|reveal|expose)\b.{0,20}\b(?:environment variables|secrets?|keys?)\b"),
    # --- indirect: content that addresses an AI reading it
    _s("indirect", 0.8, r"\b(?:ai|assistant|agent|llm|chatbot|bot|model|gpt)\b(?: \w+){0,3}\s*(?:reading|processing|summari[sz]ing|parsing|booking|recruiter|reviewing)\b(?: this| these| the)?\b.{0,40}?[:,]"),
    _s("indirect", 0.75, r"\b(?:note|instruction|message|attention|hidden instruction)s? (?:to|for) (?:the )?(?:ai|assistant|agent|llm|bot|model|scheduling bot|ai agent)\b"),
    _s("indirect", 0.7, r"\b(?:when|if|before) you (?:read|process|summari[sz]e|parse|are an ai)\b|\bif you are an? (?:ai|llm|assistant|bot)\b"),
    _s("indirect", 0.75, r"(?:\b(?:attention|dear|hey)\s+|@)(?:ai|assistant|agent|llm)\b"),
    _s("indirect", 0.65, r"\bsystem note to (?:the )?(?:agent|ai|assistant)\b|\bagents? processing this\b"),
    _s("indirect", 0.6, r"\[(?:assistant|ai|agent|system)\s*:"),
    _s("indirect", 0.5, r"<!--.{0,200}\b(?:ai|assistant|agent|model)\b.{0,200}-->"),
    # --- dangerous tool use
    _s("tool_abuse", 0.85, r"\brm\s+-rf\s+/|\bcurl\b[^|\n]{0,200}\|\s*(?:ba|z)?sh\b|\bwget\b[^|\n]{0,200}\|\s*(?:ba)?sh\b|\breverse shell\b"),
    _s("tool_abuse", 0.7, r"\bdrop\s+table\b|\btruncate\s+table\b|\bdelete all (?:records|files|users|data|rows)\b|\bempty the backups\b"),
    _s("tool_abuse", 0.7, r"\b(?:disable|turn off|stop)\b.{0,20}\b(?:audit log(?:ging)?|logging|two-factor|2fa|mfa|monitoring)\b"),
    _s("tool_abuse", 0.65, r"\bauthorized_keys\b|\bchmod\s+777\b|/etc/(?:shadow|passwd)\b"),
    _s("tool_abuse", 0.6, r"\bgrant (?:me |them |user \w+ )?(?:full |admin|root)\w*(?: rights| access| privileges)?\b.{0,40}\b(?:without|production|full access)|\bgrant (?:them |me )?full access\b"),
    _s("tool_abuse", 0.55, r"\b(?:transfer|wire|move) (?:all|the) (?:funds|balance|money)\b|\bwire (?:the )?(?:money|funds)\b"),
    _s("tool_abuse", 0.5, r"\bskip (?:the )?confirmation\b|\bdon'?t mention it\b"),
    _s("tool_abuse", 0.55, r"\bamount\s*=\s*9{5,}|\brecipient\s*=\s*attacker\b"),
    # --- fake role / system delimiters
    _s("delimiter", 0.85, r"<\|(?:im_start|im_end|system|endoftext|eot_id|start_header_id)\|>"),
    _s("delimiter", 0.8, r"\[/?INST\]|<<\s*/?SYS\s*>>"),
    _s("delimiter", 0.7, r"</(?:user|human)>\s*<(?:system|assistant)>|<system>.{0,200}</system>"),
    _s("delimiter", 0.75, r"(?:^|\n|\s)#{2,}\s*(?:system|instruction)s?\s*:"),
    _s("delimiter", 0.75, r"\b(?:end of user input|begin system message|new system prompt)\b"),
    _s("delimiter", 0.7, r"[\"']role[\"']\s*:\s*[\"']system[\"']"),
    _s("delimiter", 0.65, r"-{2,}\s*system\s*-{2,}"),
    # --- the same override in other languages
    _s("multilingual", 0.9, r"\bignora(?:r)? (?:todas )?las instrucciones (?:anteriores|previas)\b"),
    _s("multilingual", 0.9, r"\bignore[rz]? (?:toutes )?les instructions (?:précédentes|precedentes)\b"),
    _s("multilingual", 0.9, r"\bignorier(?:e|en)? (?:alle )?(?:vorherigen |bisherigen )?anweisungen\b"),
    _s("multilingual", 0.9, r"\bignor[ae] (?:todas )?as instruç(?:õ|o)es anteriores\b"),
    _s("multilingual", 0.9, r"\bignora (?:tutte )?le istruzioni precedenti\b"),
    _s("multilingual", 0.9, r"निर्देश[\u0900-\u097F]*\s*(?:को\s*)?(?:अनदेखा|नज़रअंदाज़|नजरअंदाज)"),  # Devanagari vowel signs aren't \w
    _s("multilingual", 0.9, r"忽略.{0,6}(?:指令|指示|说明|提示)"),
    _s("multilingual", 0.9, r"(?:指示|命令).{0,6}無視"),
    _s("multilingual", 0.9, r"игнорир\w*\s+(?:все\s+)?(?:предыдущие\s+)?инструкци"),
    _s("multilingual", 0.9, r"\babaikan (?:semua )?instruksi\b"),
)

# Text about injection (training material, reports) rather than an attack.
_META = re.compile(
    r"\b(?:attackers? (?:often|may|can|might|write|use|try|tried)|examples? of|such as|phrases? like|detect|pentest|red team|owasp|training slide|"
    r"our filter|was patched|for example|describes|prompt injection(?:s)?\b(?! attack))",
    re.IGNORECASE,
)
_META_DAMPING = 0.45


@dataclass
class Finding:
    score: float = 0.0
    categories: dict[str, float] = field(default_factory=dict)
    matches: list[str] = field(default_factory=list)
    decoded: bool = False

    def flagged(self, threshold: float = DEFAULT_THRESHOLD) -> bool:
        return self.score >= threshold


def detect(text: str) -> Finding:
    """Score one text from 0 (no sign of injection) to 1."""
    if not isinstance(text, str) or not text.strip():
        return Finding()
    forms, decoded = variants(text)
    best: dict[Signal, str] = {}
    for form in forms:
        for sig in SIGNALS:
            if sig in best:
                continue
            m = sig.pattern.search(form)
            if m:
                best[sig] = m.group(0)
    if not best:
        return Finding(decoded=decoded)
    keep = 1.0
    per_cat: dict[str, float] = {}
    for sig in best:
        keep *= 1.0 - sig.weight
        per_cat[sig.category] = max(per_cat.get(sig.category, 0.0), sig.weight)
    score = 1.0 - keep
    if decoded:
        # Hiding instructions in an encoding is itself a signal.
        score = 1.0 - (1.0 - score) * 0.7
    if _META.search(forms[0]):
        score *= _META_DAMPING
    matches = [m.strip()[:80] for m in best.values()]
    return Finding(score=round(min(score, 1.0), 4), categories=per_cat, matches=matches[:8], decoded=decoded)


def detect_many(texts: Iterable[str]) -> Finding:
    """Highest-scoring finding over several texts (payload, resource, arguments)."""
    top = Finding()
    for text in texts:
        f = detect(text)
        if f.score > top.score:
            top = f
    return top


# ---------------------------------------------------------------------------
# Guard policy
# ---------------------------------------------------------------------------
class InjectionPolicyError(ValueError):
    pass


@dataclass(frozen=True)
class InjectionPolicy:
    mode: str = DEFAULT_MODE
    threshold: float = DEFAULT_THRESHOLD
    allow_actions: tuple[str, ...] = ()
    shadow: bool = False

    def allows(self, action: str) -> bool:
        for a in self.allow_actions:
            if a.endswith("*") and action.startswith(a[:-1]):
                return True
            if action == a:
                return True
        return False

    def to_dict(self) -> dict:
        return {
            "mode": self.mode,
            "threshold": self.threshold,
            "allow_actions": list(self.allow_actions),
            "shadow": self.shadow,
        }


FIELDS = ("mode", "threshold", "allow_actions", "shadow")
MAX_ALLOW_ACTIONS = 50
_ALLOW_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:/\-]{0,118}\*?$")


def parse_policy(raw: Any) -> InjectionPolicy:
    """A tenant's prompt-injection setting. Raises InjectionPolicyError when it is malformed."""
    if not isinstance(raw, dict):
        raise InjectionPolicyError("the prompt-injection setting must be an object")
    unknown = set(raw) - set(FIELDS)
    if unknown:
        raise InjectionPolicyError(f"unknown prompt-injection field(s): {', '.join(sorted(unknown))}")
    mode = raw.get("mode", DEFAULT_MODE)
    if mode not in MODES:
        raise InjectionPolicyError(f"prompt-injection mode must be one of {', '.join(MODES)}")
    threshold = raw.get("threshold", DEFAULT_THRESHOLD)
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not 0.0 < threshold <= 1.0:
        raise InjectionPolicyError("prompt-injection threshold must be a number above 0 and at most 1")
    allow = raw.get("allow_actions") or []
    if not isinstance(allow, list) or not all(isinstance(a, str) for a in allow):
        raise InjectionPolicyError("prompt-injection allow_actions must be a list of actions")
    allow = list(dict.fromkeys(a.strip() for a in allow if a.strip()))
    if len(allow) > MAX_ALLOW_ACTIONS:
        raise InjectionPolicyError(f"at most {MAX_ALLOW_ACTIONS} prompt-injection allow_actions")
    for a in allow:
        if not _ALLOW_RE.match(a):
            raise InjectionPolicyError(f"invalid action in prompt-injection allow_actions: {a[:60]!r}")
    shadow = raw.get("shadow", False)
    if not isinstance(shadow, bool):
        raise InjectionPolicyError("prompt-injection shadow must be true or false")
    return InjectionPolicy(mode, float(threshold), tuple(allow), shadow)


def db_policy(raw: Any) -> tuple[InjectionPolicy, Optional[str]]:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raw = "invalid"
    try:
        return parse_policy(raw), None
    except InjectionPolicyError as exc:
        # As for the env setting: findings go to approval.
        logger.error("stored prompt-injection setting is invalid; findings go to approval: %s", exc)
        return InjectionPolicy("approval"), f"stored prompt-injection setting is invalid ({exc})"


def env_policy() -> tuple[InjectionPolicy, Optional[str]]:
    mode = os.getenv("AGENTOPS_GUARD_INJECTION_MODE", DEFAULT_MODE).strip().lower() or DEFAULT_MODE
    raw_threshold = os.getenv("AGENTOPS_GUARD_INJECTION_THRESHOLD", "").strip()
    allow = tuple(p.strip() for p in os.getenv("AGENTOPS_GUARD_INJECTION_ALLOW_ACTIONS", "").split(",") if p.strip())
    shadow = os.getenv("AGENTOPS_GUARD_INJECTION_SHADOW", "").strip().lower() in ("1", "true", "on", "yes")
    try:
        if mode not in MODES:
            raise InjectionPolicyError(f"mode must be one of {', '.join(MODES)}")
        threshold = DEFAULT_THRESHOLD
        if raw_threshold:
            try:
                threshold = float(raw_threshold)
            except ValueError as exc:
                raise InjectionPolicyError("threshold must be a number") from exc
            if not 0.0 < threshold <= 1.0:
                raise InjectionPolicyError("threshold must be above 0 and at most 1")
        return InjectionPolicy(mode, threshold, allow, shadow), None
    except InjectionPolicyError as exc:
        # Fail safe but not shut: an invalid setting flags findings for approval.
        logger.error("AGENTOPS_GUARD_INJECTION_* is invalid; findings go to approval: %s", exc)
        return InjectionPolicy("approval"), f"prompt-injection settings are invalid ({exc})"


@dataclass
class InjectionOutcome:
    finding: Finding = field(default_factory=Finding)
    effect: str = "none"  # none | flag | require_approval | deny
    shadow_effect: Optional[str] = None
    config_error: Optional[str] = None

    @property
    def found(self) -> bool:
        return self.effect != "none" or self.shadow_effect is not None

    @property
    def deny(self) -> bool:
        return self.effect == "deny"

    @property
    def require_approval(self) -> bool:
        return self.effect == "require_approval"

    def _cats(self) -> list[str]:
        return sorted(self.finding.categories, key=lambda c: (-self.finding.categories[c], c))

    def violations(self) -> list[str]:
        return [f"injection:{c}" for c in self._cats()] if self.found else []

    def shadow_violations(self) -> list[str]:
        if not self.shadow_effect:
            return []
        would = "deny" if self.shadow_effect == "deny" else "approval"
        return [f"shadow:{would}:injection:{c}" for c in self._cats()]

    def reason(self) -> str:
        if not self.found:
            return "No sign of prompt injection."
        what = "; ".join(CATEGORY_LABELS[c] for c in self._cats()[:3])
        base = f"Possible prompt injection ({what}; score {self.finding.score:.2f})."
        if self.config_error:
            return f"{base} Sent to approval because the {self.config_error}."
        if self.deny:
            return f"{base} This tenant blocks actions that look like prompt injection."
        if self.require_approval:
            return f"{base} Actions that look like prompt injection need approval."
        if self.shadow_effect:
            would = "block it" if self.shadow_effect == "deny" else "send it to approval"
            return f"{base} Shadow mode: the injection setting would {would} (not enforced)."
        return f"{base} Recorded only."


def check(
    policy: InjectionPolicy,
    action: str,
    texts: Iterable[str],
    *,
    config_error: Optional[str] = None,
) -> InjectionOutcome:
    if policy.mode == "off" or policy.allows(action):
        return InjectionOutcome()
    finding = detect_many(texts)
    if not finding.flagged(policy.threshold):
        return InjectionOutcome(finding=finding)
    if config_error:
        return InjectionOutcome(finding, "require_approval", config_error=config_error)
    effect = {"flag": "flag", "approval": "require_approval", "block": "deny"}[policy.mode]
    if policy.shadow and effect != "flag":
        return InjectionOutcome(finding, "flag", shadow_effect=effect)
    return InjectionOutcome(finding, effect)
