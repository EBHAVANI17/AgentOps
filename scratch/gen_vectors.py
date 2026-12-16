import json, hashlib

def c(name, d):
    # Sort keys by UTF-8 bytes per RFC 8785
    sorted_keys = sorted(d.keys(), key=lambda k: k.encode('utf-8'))
    # Escape values per RFC 8785 / ECMAScript
    parts = []
    for k in sorted_keys:
        k_str = json.dumps(k, ensure_ascii=False, separators=(',', ':'))
        v_str = json.dumps(d[k], ensure_ascii=False, separators=(',', ':'))
        parts.append(f"{k_str}:{v_str}")
    s = "{" + ",".join(parts) + "}"
    b = s.encode('utf-8')
    digest = hashlib.sha256(b).hexdigest()
    print(f"{name}: len={len(b)}, sha256={digest}")
    print(f"  bytes={s}")

c("V1", {"approval_id": "11111111-2222-3333-4444-555555555555", "execution_id": "exec-001", "tenant_id": "tenant-alpha"})
c("V2", {"approval_id": "11111111-2222-3333-4444-555555555555", "execution_id": "exec-len-128-" + ("x" * 100) + "-end", "tenant_id": "tenant-max"})
c("V3", {"approval_id": "11111111-2222-3333-4444-555555555555", "execution_id": "exec\n\t\"quote\"", "tenant_id": "tenant-alpha"})
c("V4", {"approval_id": "11111111-2222-3333-4444-555555555555", "execution_id": "école-exécution", "tenant_id": "tenant-fr"})
c("V5", {"approval_id": "11111111-2222-3333-4444-555555555555", "execution_id": "rocket-🚀-launch", "tenant_id": "tenant-space"})
c("V6", {"approval_id": "11111111-2222-3333-4444-555555555555", "execution_id": "执行-001", "tenant_id": "tenant-zh"})
