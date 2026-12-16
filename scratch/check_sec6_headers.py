with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md', 'r', encoding='utf-8') as f:
    text = f.read()

idx = text.find('6.2 System-Scoped Table')
print("idx of 6.2:", idx)
idx7 = text.find('Cryptographic Helpers')
print("idx of Cryptographic Helpers:", idx7)
print("Text around 7:", repr(text[idx7-40:idx7+40]))
