import os

report_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_REPORT.md'
with open(report_path, 'r', encoding='utf-8') as f:
    text = f.read()

assert '5462672ae6198d7d611c933a0261763e592f005487313395720a7d8a3025143b' in text
assert '1ba9e61315c56b752e0b0cb1d21b2110183c341f54b08b5c171abb18f3f3c9f8' in text
assert 'fd2195c0226fdf9620b157ef8f4f3a8a5c90bd21d05ca5975a38b6b4c8f704c1' in text
assert '17e83a4839982352fa3ffe6b11bb82ab7688d0f41ac65e2f962a3747a451d392' in text
assert 'cb4ecbc8f16d3ec605488bec3f43752eb49ba59d81dd3f03b42c3db683e86337' in text
assert '137584ec4115f345439bd499ef40d20214959553b5fd676636422780155fd54c' in text
assert '2c57f470f07dd3227f2dc6e41b9af4a40c922ae122ac21e266e21edfd812a8be' in text
assert 'ffdbb8c6b0846455081a83fa79b6d935e7fd9f0e300d036673e64838393bbf6e' in text
print("All manifest hashes verified exactly matching in report!")
