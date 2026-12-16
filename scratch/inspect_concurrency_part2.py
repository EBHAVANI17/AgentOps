p = 'c:/Users/Bhavani\Agent Op/agentops-platform/docs/PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md'
with open(p, 'r', encoding='utf-8') as f:
    t = f.read()

pos = t.find('| **Starvation Freedom (Item Level)** | **UNPROVEN** |')
if pos != -1:
    print(t[pos:pos+1500])
