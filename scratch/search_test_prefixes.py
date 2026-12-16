import glob, os, re

docs_dir = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs"
for p in sorted(glob.glob(os.path.join(docs_dir, "*.md"))):
    with open(p, "r", encoding="utf-8") as f:
        content = f.read()
    
    tc_stat = re.findall(r"TC-STAT-\d+", content)
    tc_pg = re.findall(r"TC-PG-\d+", content)
    tc_redis = re.findall(r"TC-REDIS-\d+", content)
    tc_live = re.findall(r"TC-LIVE-\d+", content)
    tc_key = re.findall(r"TC-CRYPTO-KEY-\d+", content)
    
    if tc_stat or tc_pg or tc_redis or tc_live or tc_key or "73" in content:
        fname = os.path.basename(p)
        print(f"=== {fname} ===")
        if tc_stat:
            print(f"  TC-STAT: {len(set(tc_stat))} unique, e.g., {sorted(set(tc_stat))[:3]}")
        if tc_pg:
            print(f"  TC-PG: {len(set(tc_pg))} unique, e.g., {sorted(set(tc_pg))[:3]}")
        if tc_redis:
            print(f"  TC-REDIS: {len(set(tc_redis))} unique, e.g., {sorted(set(tc_redis))[:3]}")
        if tc_live:
            print(f"  TC-LIVE: {len(set(tc_live))} unique, e.g., {sorted(set(tc_live))[:3]}")
        if tc_key:
            print(f"  TC-CRYPTO-KEY: {len(set(tc_key))} unique, e.g., {sorted(set(tc_key))[:3]}")
