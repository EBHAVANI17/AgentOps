import json

transcript_path = r'C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e\.system_generated\logs\transcript_full.jsonl'
with open(transcript_path, 'r', encoding='utf-8') as f:
    for line in f:
        obj = json.loads(line)
        step = obj.get('step_index')
        if step in [10685, 10687, 10717, 10719]:
            print(f"=== Step {step} ===")
            tc = obj.get('tool_calls', [])
            content = obj.get('content', '')
            if tc:
                for call in tc:
                    print("Tool call:", call.get('name'))
                    args = call.get('args', {})
                    for k, v in args.items():
                        v_str = str(v)
                        print(f"  {k}: {v_str[:300]}")
            if content:
                print("Content:", content[:500])
