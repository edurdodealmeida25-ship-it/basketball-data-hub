"""NBA. One serialized batch. Count attempted calls even on HTTP failures."""
import base64,csv,datetime as dt,gzip,hashlib,io,json,os,subprocess,time,urllib.request,urllib.parse
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey,X25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes
def require(ok):
    if not ok: raise ValueError('invalid NBA batch')
def now():return dt.datetime.now(dt.timezone.utc)
peer=None
def seal(payload):
    sk=X25519PrivateKey.generate()
    pub=sk.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)
    k=HKDF(algorithm=hashes.SHA256(),length=32,salt=None,info=b'nba-live1').derive(sk.exchange(X25519PublicKey.from_public_bytes(peer)))
    nonce=os.urandom(12)
    return pub+nonce+AESGCM(k).encrypt(nonce,payload,pub)
branch='bdh/prospective-records'
url='repos/edurdodealmeida25-ship-it/basketball-data-hub/contents/'
def read(file):
    return json.loads(subprocess.check_output(['gh','api',url+file+'?ref='+branch]))
class Conflict(Exception):
    pass

def retry_write(operation,*args):
    # Only retry a rejected Git write. Never replay provider calls.
    for attempt in range(5):
        try:
            return operation(*args)
        except Conflict:
            if attempt==4:
                raise
            print('Conflito GitHub 409, nova tentativa',attempt+2,flush=True)
            time.sleep(2**attempt)

def put(file,data,sha=None):
    body=dict(branch=branch,message='NBA full batch '+run+' [skip ci]',content=base64.b64encode(data).decode())
    if sha:body['sha']=sha
    result=subprocess.run(['gh','api','-X','PUT',url+file,'--input','-','--silent'],
                          input=json.dumps(body).encode(),stderr=subprocess.PIPE)
    if result.returncode and b'(HTTP 409)' in result.stderr:
        raise Conflict(file)
    result.check_returncode()

def ledger(final=False):
    retry_write(update_usage,final)

def update_usage(final):
    path='ops/oddsbr_usage.csv'
    obj=read(path)
    header,*rows=csv.reader(io.StringIO(base64.b64decode(obj['content']).decode()))
    require(header[4]=='credits' and all(len(r)==8 and int(r[4])>=0 for r in rows))
    stamp=start.isoformat()
    if final:
        matches=[r for r in rows if r[1]==run and r[3]=='reserved']
        require(len(matches)==1)
        matches[0][3:]=['full',calls,len(events),len({p["event"]["event_id"] for p in games}),int(failed)]
    else:
        require(not any(r[1]==run for r in rows))
        for r in csv.reader(io.StringIO(ADJUST)):
            if not any(v[1]==r[1] for v in rows):rows.append(r)
        day,month=[sum(int(r[4]) for r in rows if dt.datetime.fromisoformat(r[0])>=cut) for cut in (start.replace(hour=0,minute=0,second=0,microsecond=0),start-dt.timedelta(days=30))]
        print('Usage',day,month,flush=True)
        if day+limit>500 or month+limit>39900 or (start.hour==23 and start.minute>=40):
            print('Budget or UTC rollover guard')
            raise SystemExit(0)
        if morning(start) and any(r[2]=='NBA_FULL' and dt.datetime.fromisoformat(r[0])>=start.replace(hour=10,minute=0,second=0,microsecond=0) for r in rows):
            print('Lote matinal já reservado ou processado')
            raise SystemExit(0)
        if any(r[2]=='NBA_FULL' and (start-dt.datetime.fromisoformat(r[0])).total_seconds()<1200 for r in rows):
            print('Recent batch')
            raise SystemExit(0)
        rows.append([stamp,run,'NBA_FULL','reserved',limit,0,0,0])
    f=io.StringIO()
    csv.writer(f,lineterminator='\n').writerows([header]+rows)
    put(path,f.getvalue().encode(),obj['sha'])
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args):return None
def get(path,**params):
    global calls
    require(calls<limit and now().date()==start.date())
    time.sleep(1.15)
    req=urllib.request.Request('https://api.odds-api.net/v1/'+path+'?'+urllib.parse.urlencode(params),headers={'X-API-Key':key,'User-Agent':'bdh-odds-br','Accept':'application/json'})
    calls+=1
    with urllib.request.build_opener(NoRedirect).open(req,timeout=35) as r:return json.load(r)
ADJUST="""2026-12-15T23:02:33.523091+00:00,49669564224,MANUAL_EST,mercados_teste,3,2,2,0
2026-12-15T23:04:16.102959+00:00,49669870510,MANUAL_EST,mercados_manual,83,2,2,0
2026-12-15T23:25:46.597252+00:00,49673621670,MANUAL_EST,mercados_site,43,1,1,0
2026-12-16T00:26:51.654802+00:00,49683425930,MANUAL_EST,mercados_site,34,1,1,0
2026-12-16T00:56:39.070304+00:00,49688149879,MANUAL_EST,mercados_site,43,1,1,0
"""
def morning(t):
    return 10 <= t.astimezone(dt.timezone.utc).hour < 15

def eligible(t,rows):
    end=(t-dt.timedelta(hours=10)).replace(hour=10,minute=0,second=0,microsecond=0)+dt.timedelta(days=1)
    for r in rows:
        tip=dt.datetime.fromisoformat(r['start_utc'])
        if t<tip<end and (morning(t) or tip-t<dt.timedelta(hours=5)):
            return True
    return False

if __name__=='__main__':
    key=os.environ['ODDS_API_NET_KEY']
    run=os.environ['GITHUB_RUN_ID']
    require(key and run.isdigit())
    peer=bytes.fromhex(os.environ['NBA_RECEIVER_PUBLIC'])
    require(len(peer)==32)
    start=now()
    limit=55
    if morning(start) or os.getenv('GITHUB_EVENT_NAME') in ('schedule','workflow_run'):
        day=(start-dt.timedelta(hours=10)).date().isoformat()
        listing=read('prospective/'+day)
        dirs=[x['path'] for x in listing if x['type']=='dir']
        fixtures=read(max(dirs)+'/fixtures.csv')
        rows=csv.DictReader(io.StringIO(base64.b64decode(fixtures['content']).decode()))
        if not eligible(start,rows):
            print('Sem jogos na janela')
            raise SystemExit(0)
    games=[];events=[];calls=0;failed=True
    ledger()
    try:
        t=int(start.timestamp())
        end=(t-36000)//86400*86400+122400
        events=get('events',sport='basketball',league='NBA',start_from=t,start_to=end,limit=100,include_bookmaker_ids='true')['items']
        events=sorted([e for e in events if t<int(e['start_time'])<=end],key=lambda e:int(e['start_time']))
        require(0<len(events)<=20)
        print('Events',len(events),flush=True)
        for e in events:
            eid=str(e['event_id'])
            require(eid.isdigit())
            pages=[];seen=set()
            params=dict(price_fields='all',bookmakers='betano' if morning(start) else 'betano,bet365,pinnacle')
            while calls<limit:
                d=get('events/'+eid+'/odds/snapshot',**params)
                require(str(d['event_id'])==eid)
                pages.append(dict(at=now().isoformat(),data=d,event=e))
                if d['complete'] is True:
                    if any(p['data']['items'] for p in pages):games.extend(pages)
                    break
                c=d['next_cursor']
                require(c and c not in seen)
                seen.add(c);params['cursor']=c
            print('Pages',len(pages),'calls',calls,flush=True)
            if calls>=limit:break
        require(games)
        payload=gzip.compress(json.dumps(games,separators=(',',':')).encode())
        retry_write(put,'private-nba/'+run+'.bin',seal(payload))
        failed=False
    finally:
        print('Attempts',calls,flush=True)
        ledger(True)
