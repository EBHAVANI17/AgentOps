import json

transcript_path = r'C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e\.system_generated\logs\transcript.jsonl'
with open(transcript_path, 'r', encoding='utf-8') as f:
    for line in f:
        if 'verify_36' in line or '30 historical' in line or '36 Files' in line or '30 baseline' in line:
            obj = json.loads(line)
            step = obj.get('step_index')
            content = obj.get('content', '')
            print(f"Step {step}: {content[:200]}")
