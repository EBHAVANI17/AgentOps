with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch\generate_master_closeout.py', 'r', encoding='utf-8') as f:
    text = f.read()

text = text.replace('Container {cid} cleanup failed: {s_err} {rm_err}', 'Container {{cid}} cleanup failed: {{s_err}} {{rm_err}}')
text = text.replace('Network {nid} cleanup failed: {net_err}', 'Network {{nid}} cleanup failed: {{net_err}}')

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch\generate_master_closeout.py', 'w', encoding='utf-8') as f:
    f.write(text)
print('Fixed error message braces')
