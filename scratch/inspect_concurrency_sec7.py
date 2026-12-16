p = 'c:/Users/Bhavani/Agent Op/agentops-platform/docs/PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md'
with open(p, 'r', encoding='utf-8') as f:
    t = f.read()

pos = t.find('## 7. Rigorous Concurrency, Liveness, and Fairness Classification')
if pos != -1:
    print(t[pos:pos+2500])
else:
    print("Not found")
