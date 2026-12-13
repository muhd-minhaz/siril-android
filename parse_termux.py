import sys
p=r"E:\Siril Android Port\deps\termux-Packages.txt"
want=set(sys.argv[1:])
recs=[]
cur={}
for line in open(p, encoding='utf-8', errors='replace'):
    line=line.rstrip('\n')
    if line=='':
        if cur: recs.append(cur); cur={}
    elif ': ' in line:
        k,v=line.split(': ',1); cur[k]=v
if cur: recs.append(cur)
for r in recs:
    if r.get('Package') in want:
        print("=== %s %s" % (r.get('Package'), r.get('Version')))
        print("Filename:", r.get('Filename'))
        print("Depends:", r.get('Depends'))
        print("Size:", r.get('Size'), "SHA256:", r.get('SHA256'))
