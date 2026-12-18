"""Optional repeat of public Figshare metadata searches. Save to a NEW path."""
import json, sys, urllib.request,datetime
from pathlib import Path
terms=['"Hannover" AND "missed connections"','"rail passenger" AND "Göttingen"','"Hildesheim" AND "passenger transfer"','"missed connections" AND "railway"']
out={}
for query in terms:
    request=urllib.request.Request('https://api.figshare.com/v2/articles/search',data=json.dumps(dict(search_for=query,page_size=50)).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(request,timeout=20) as response:
        out[query]=[dict(title=r['title'],doi=r.get('doi')) for r in json.load(response)]
with Path(sys.argv[1]).open('x',encoding='utf8') as f:json.dump(out,f,indent=2)

