"""Check the two canonical downloads together before replacing either."""
import hashlib, csv, io, json, pathlib, re, sys, urllib.request, datetime
from urllib.parse import urlsplit

def require(ok):
    if not ok:
        raise ValueError("Release validation failed")

def fetch(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'TRTq-Prices/1.0 (+https://trtq.org/price-data)'})
    with urllib.request.urlopen(request, timeout=30) as response:
        require(response.status == 200)
        blob = response.read(5000000)
        require(len(blob) < 5000000)
        return blob

files = ['trtq-prices.json', 'trtq-prices.csv']
local = [pathlib.Path(f).read_bytes() for f in files]
verify = '--verify-hf' in sys.argv
base = 'https://huggingface.co/datasets/trtq/trtq-prices/resolve/main/' if verify else 'https://trtq.org/'
raw = local if '--local' in sys.argv else [fetch(base+f) for f in files]
data = json.loads(raw[0])
old = json.loads(local[0])
require(set(data)=={'records','edition','checked','currency'} and data['currency']=='USD')
require(datetime.date.fromisoformat(data['checked'])>=datetime.date.fromisoformat(old['checked']))
require(re.fullmatch(re.escape(data['checked'])+r'-\d{2}',data['edition']) and data['edition']>=old['edition'])
rows = data['records']
require(len(rows)>=len(old['records'])*0.8 and len({r['quote_id'] for r in rows})==len(rows))
require({r['service'] for r in rows}=={'TRT','ED','HRT'})
out=io.StringIO()
writer=csv.writer(out, quoting=csv.QUOTE_ALL)
keys=list(old['records'][0])
writer.writerow(keys)
for row in rows:
    require(list(row)==keys and row['edition']==data['edition'] and datetime.date.fromisoformat(row['checked']) <= datetime.date.fromisoformat(data['checked']))
    require(re.fullmatch('[a-z0-9-]+',row['provider']) and row['review']=='https://trtq.org/review-'+row['provider'])
    require(re.fullmatch(re.escape(row['provider'])+'-[a-f0-9]{14}',row['quote_id']))
    identity=json.dumps([row[k] for k in ('service','item','scope','unit','count')],ensure_ascii=False,separators=(',',':'))
    suffix=hashlib.sha256(identity.encode()).hexdigest()[:14]
    require(row['quote_id']==row['provider']+'-'+suffix)
    require(row['citation']=='https://trtq.org/research-data/quotes-'+data['edition']+'.json#'+row['quote_id'])
    url=urlsplit(row['source'])
    require(url.scheme=='https' and url.hostname and not url.username and not url.query)
    for k in ('cents','first_payment_cents','per_item_cents','count'):
        require(row[k] is None or type(row[k]) is int and 0<=row[k]<=10000000)
    values=[' | '.join(x) if isinstance(x,list) else '' if x is None else str(x) for x in row.values()]
    require(all(not re.search(r'^[\s=+@-]|@|[<>\r\n]|/Users/|/home/|github_pat_|ghp_|PRIVATE KEY|(?:\d[ -]?){10}',v.replace(data['edition'],'').replace('articles/40161781101335-', 'articles/-'),re.I) for key,v in zip(keys,values) if key not in ('quote_id','citation')))
    writer.writerow(values)
require(out.getvalue().encode()==raw[1])
if verify:
    require(local==raw)
elif raw!=local:
    require(data['edition']>old['edition'])
    for f,b in zip(files,raw):
        pathlib.Path(f).write_bytes(b)
print(data['edition'],len(rows),'validated records')

