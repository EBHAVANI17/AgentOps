import hashlib
import json

v1_str = '{"alpha":2,"beta":{"delta":true,"gamma":null},"zebra":1}'
v2_str = '{"frac":3.14159,"int_val":42,"neg_int":-100,"zero":0}'
v3_str = '{"escapes":"Line 1\\nLine 2\\tTabbed","path":"/var/log/app.log","text":"Café 🚀"}'
v4_str = '{"database":"production_users","dry_run":false,"parameters":{"cluster_id":"us-east-prod-1","notify_emails":["ops@example.com","security@example.com"],"retention_policy":"7d"},"timeout_ms":5000}'

for name, s in [("V1", v1_str), ("V2", v2_str), ("V3", v3_str), ("V4", v4_str)]:
    b = s.encode("utf-8")
    h = hashlib.sha256(b).hexdigest()
    print(f"{name}: {h} (len={len(b)} bytes)")
