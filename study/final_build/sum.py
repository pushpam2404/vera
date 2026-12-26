import json,sys
f=sys.argv[1]; d=json.load(open(f+'.json'))
if f.startswith('controls'):
    for n in dict.fromkeys(k[:-2] for k in d): print(n[:26].ljust(26),*[d.get(f'{n} {m}',{}).get('verdict','-').ljust(15) for m in 'SCF'],d.get(n+' S',{}).get('blocks_read'))
else:
    for k,v in d.items():
        if f!='hits_new' or v['hits'] or v['verdict']!='clean_sampled': print(k.ljust(30),v['verdict'].ljust(15),[(h[1][-4:],h[3]) for h in v['hits']],v['seconds'])
print(len(d))
