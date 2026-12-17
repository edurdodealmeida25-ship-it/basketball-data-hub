"""Football. One serialized batch. Count attempted calls even on HTTP failures."""
import base64,csv,datetime as dt,gzip,hashlib,io,json,os,subprocess,time,urllib.request,urllib.parse
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey,X25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes
def require(ok):
    if not ok: raise ValueError('invalid football batch')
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
def put(file,data,sha=None):
    body=dict(branch=branch,message='FUT price batch '+run+' [skip ci]',content=base64.b64encode(data).decode())
    if sha:body['sha']=sha
    subprocess.run(['gh','api','-X','PUT',url+file,'--input','-','--silent'],input=json.dumps(body).encode(),check=True)
def ledger(final=False):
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
        day,month=[sum(int(r[4]) for r in rows if dt.datetime.fromisoformat(r[0])>=cut) for cut in (start.replace(hour=0,minute=0,second=0,microsecond=0),start-dt.timedelta(days=30))]
        print('Usage',day,month,flush=True)
        if day+limit>500 or month+limit>39900 or (start.hour==23 and start.minute>=40):
            print('Budget or UTC rollover guard')
            raise SystemExit(0)
        if any(r[2]=='FUT_PRICE' and (start-dt.datetime.fromisoformat(r[0])).total_seconds()<1200 for r in rows):
            print('Recent batch')
            raise SystemExit(0)
        rows.append([stamp,run,'FUT_PRICE','reserved',limit,0,0,0])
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
if __name__=='__main__':
    key=os.environ['ODDS_API_NET_KEY']
    run=os.environ['GITHUB_RUN_ID']
    require(key and run.isdigit())
    peer=bytes.fromhex(os.environ['NBA_RECEIVER_PUBLIC'])
    require(len(peer)==32)
    start=now()
    limit=27
    events=[]; games=[]; calls=0; failed=True
    ledger()
    try:
        t=int(start.timestamp())
        end=t+22*3600 if start.hour in (0,22,23) else t+6*3600
        leagues={'UEFA Conference League','Polish Ekstraklasa','Saudi Pro League','UEFA Champions League','UEFA Europa League','English Premier League','Premier League','La Liga','Serie A','Bundesliga','Ligue 1','Eredivisie','Championship','Serie B','La Liga 2','2. Bundesliga','Primeira Liga','Brazil Serie A','Belgian Pro League','Turkish Super Lig'}
        params=dict(sport='soccer',start_from=t,start_to=end,limit=100)
        for page in range(4):
            d=get('events',**params)
            events.extend(e for e in d['items'] if e['league'] in leagues and t<int(e['start_time'])<=end)
            if not d.get('next_cursor'):break
            params['cursor']=d['next_cursor']
        # Conference 17/12/2026: reserve remaining calls for missing totals.
        conference=(1797537600-3600 <= t < 1797537600 or
                    (os.getenv("GITHUB_EVENT_NAME")=="workflow_dispatch" and
                     1797537600-7800 <= t < 1797537600-6600))
        if conference:
            fixtures={str(e['event_id']):e for e in events
                      if e['league']=='UEFA Conference League' and int(e['start_time'])==1797537600}
            queue=sorted(fixtures.values(), key=lambda e:e['home_team'] not in
                         ('FC Nordsjaelland','Borac Banja Luka'))
            print('Conference localizada',len(queue),'/18')
        else:
            queue=sorted(events,key=lambda x:int(x['start_time']))
        # One retry after primary requests, within the existing reservation.
        work=[(x,False) for x in queue]
        for e,retry in work:
            if calls>=limit or (conference and now().timestamp()>=1797537600):break
            eid=str(e['event_id'])
            require(eid.isdigit())
            d=get('events/'+eid+'/odds/snapshot',price_fields='all',bookmakers='betano,bet365,pinnacle')
            label=json.dumps([e['home_team'],e['away_team']])
            if not d['complete']:
                print('FDH incompleto',label,'retry',retry)
                if not retry:work.append((e,True))
                continue
            rows=[]
            for i in d['items']:
                if i['period']!='full time' or i.get('is_available') is not True or i['bookmaker'] in (d.get('stale_bookmakers') or []):continue
                require(str(i['event_id'])==eid)
                if i.get('line') is None:continue
                if 'total' in i['bet_type'] or 'over' in i['bet_type']:
                    rows.append([i.get(k) for k in ('bookmaker','bet_type','metric','side','line','selection_name','selection_key','odds')])
            print('FDH cobertura',label,'linhas',len(rows),'itens',len(d['items']),'desatualizadas',len(d.get('stale_bookmakers') or []),'retry',retry)
            if conference and not rows and not retry:work.append((e,True))
            if rows:games.append(dict(event={k:e[k] for k in ('event_id','league','start_time','home_team','away_team')},rows=rows,at=now().isoformat()))
        print('Jogos',len(games),'consultas',calls)
        if games:
            put('private-football/'+run+'.bin',seal(gzip.compress(json.dumps(games).encode())))
        failed=False
    finally:ledger(True)
