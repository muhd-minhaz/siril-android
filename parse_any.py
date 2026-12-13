import sys
p = sys.argv[1]
want = set(sys.argv[2:])
recs = []
cur = {}
for line in open(p, encoding='utf-8', errors='replace'):
    line = line.rstrip('\n')
    if line == '':
        if cur:
            recs.append(cur)
            cur = {}
    elif ': ' in line:
        k, v = line.split(': ', 1)
        cur[k] = v
if cur:
    recs.append(cur)
for r in recs:
    if r.get('Package') in want:
        print("=== %s %s" % (r.get('Package'), r.get('Version')))
        for k in ('Filename', 'Depends', 'Size'):
            print(k + ':', r.get(k))
