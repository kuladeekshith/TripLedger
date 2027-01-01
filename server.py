#!/usr/bin/env python3
"""Trip Expense Tracker: Python 3 standard library only."""
import csv, hmac, io, json, os, secrets, sqlite3, socket, time
from datetime import date
from decimal import Decimal, InvalidOperation
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

ROOT = Path(__file__).resolve().parent
DB = Path(os.environ.get('TRIP_DB', str(ROOT / 'trip.db'))).expanduser().resolve()
PORT = int(os.environ.get('PORT', '8000'))
CODE = os.environ.get('TRIP_ACCESS_CODE', '')
SESSION = secrets.token_urlsafe(32)
CATEGORIES = ('Tickets','Food','Transport','Hotel','Shopping','Bills','Other')
TRIP_FIELDS = {
    'destination': ('Destination', 120),
    'start_date': ('Departure date', 10),
    'end_date': ('Return date', 10),
    'meeting_point': ('Meeting point', 160),
    'transport': ('Travel arrangements', 250),
    'accommodation': ('Accommodation', 250),
    'itinerary': ('Itinerary', 1500),
    'notes': ('Trip notes', 800),
}

# Undated, reusable itinerary based on the earlier Tirumala plan.
TIRUMALA_PLAN = {
    'destination': 'Tirumala / Tirupati',
    'transport': 'Saturday: overnight train, departure 8:47 PM. Sunday: arrive 4:20 AM.',
    'itinerary': '''Saturday
8:47 PM — Train departure

Sunday
4:20 AM — Arrive
4:30–5:30 AM — Freshen up
5:50–7:30 AM — Sri Govindaraja Swamy Temple
8:00–9:00 AM — Breakfast
10:00 AM–3:00 PM — Alipiri footpath trek
3:30–4:30 PM — Lunch at Vengamamba Annaprasadam
4:30–5:00 PM — Rest
5:00–6:00 PM — Freshen up
6:00–7:00 PM — Shopping / free time
7:00–8:00 PM — Temple visit
After 8:00 PM — Report at the ticket counter''',
    'notes': 'Undated plan. Confirm the evening temple, darshan reporting time and travel reservations.'
}

def connect():
    con = sqlite3.connect(DB, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    return con

def init():
    DB.parent.mkdir(parents=True, exist_ok=True)
    with connect() as c:
        c.executescript('''PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS people(id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE UNIQUE);
        CREATE TABLE IF NOT EXISTS expenses(id INTEGER PRIMARY KEY, person_id INTEGER NOT NULL REFERENCES people(id), category TEXT NOT NULL, item TEXT NOT NULL, paise INTEGER NOT NULL CHECK(paise>0), day TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '', created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        INSERT OR IGNORE INTO settings VALUES('title','Our Trip');
        CREATE TABLE IF NOT EXISTS trips(id INTEGER PRIMARY KEY, name TEXT NOT NULL, name_key TEXT NOT NULL UNIQUE, version TEXT NOT NULL DEFAULT '', details TEXT NOT NULL DEFAULT '{}', created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS trip_people(id INTEGER PRIMARY KEY, trip_id INTEGER NOT NULL REFERENCES trips(id), name TEXT NOT NULL COLLATE NOCASE, UNIQUE(trip_id,name), UNIQUE(trip_id,id));
        CREATE TABLE IF NOT EXISTS trip_expenses(id INTEGER PRIMARY KEY, trip_id INTEGER NOT NULL REFERENCES trips(id), person_id INTEGER NOT NULL, category TEXT NOT NULL, item TEXT NOT NULL, paise INTEGER NOT NULL CHECK(paise>0), day TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '', created TEXT DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY(trip_id,person_id) REFERENCES trip_people(trip_id,id));
        CREATE INDEX IF NOT EXISTS trip_expense_lookup ON trip_expenses(trip_id,day,id);''')
        c.execute('BEGIN IMMEDIATE')
        if not c.execute("SELECT 1 FROM settings WHERE key='multitrip_migration_v1'").fetchone():
            legacy_row=c.execute("SELECT value FROM settings WHERE key='trip_details'").fetchone()
            legacy=json.loads(legacy_row['value']) if legacy_row else {'details':{}}
            merged=dict(TIRUMALA_PLAN)
            merged.update({k:v for k,v in legacy.get('details',{}).items() if v})
            tid=c.execute("INSERT INTO trips(name,name_key,version,details) VALUES(?,?,?,?)",
                ('Tirumala','tirumala',secrets.token_hex(16),json.dumps(merged,ensure_ascii=False))).lastrowid
            c.execute('INSERT INTO trip_people(id,trip_id,name) SELECT id,?,name FROM people',(tid,))
            c.execute('INSERT INTO trip_expenses(id,trip_id,person_id,category,item,paise,day,notes,created) SELECT id,?,person_id,category,item,paise,day,notes,created FROM expenses',(tid,))
            c.execute("INSERT INTO trips(name,name_key,version,details) VALUES(?,?,?,?)",
                ('Sabarimala','sabarimala',secrets.token_hex(16),json.dumps({'destination':'Sabarimala'},ensure_ascii=False)))
            c.execute("INSERT INTO settings(key,value) VALUES('multitrip_migration_v1','complete')")

def clean(v, label, limit=100, required=True):
    if not isinstance(v, str): raise ValueError(label+' must be text.')
    v = v.strip()
    if required and not v: raise ValueError(label+' is required.')
    if len(v)>limit: raise ValueError(label+' is too long.')
    return v

def trip_name(v):
    name=' '.join(clean(v,'Trip name',80).split())
    if not name: raise ValueError('Trip name is required.')
    key=name.casefold()
    aliases={'tirumala trip':('Tirumala','tirumala'),
             'tirumala':('Tirumala','tirumala'),
             'shabarimala':('Sabarimala','sabarimala'),
             'shabarimala trip':('Sabarimala','sabarimala'),
             'sabarimala trip':('Sabarimala','sabarimala'),
             'sabarimala':('Sabarimala','sabarimala')}
    return aliases.get(key,(name,key))

def person(c, tid, name):
    c.execute('INSERT OR IGNORE INTO trip_people(trip_id,name) VALUES(?,?)',(tid,name))
    return c.execute('SELECT id FROM trip_people WHERE trip_id=? AND name=? COLLATE NOCASE',(tid,name)).fetchone()['id']

def expense_data(c, tid, d):
    name=clean(d.get('person',''),'Person name',80)
    item=clean(d.get('item',''),'Item',120)
    cat=d.get('category')
    if cat not in CATEGORIES: raise ValueError('Choose a valid category.')
    try:
        a=Decimal(str(d.get('amount','')))
        if not a.is_finite() or a<=0 or a>10000000 or a!=a.quantize(Decimal('0.01')): raise ValueError()
        paise=int(a*100)
    except (ValueError, InvalidOperation): raise ValueError('Enter an amount between ₹0.01 and ₹1,00,00,000, with up to two decimals.')
    day=clean(d.get('day',''),'Date',10)
    try: date.fromisoformat(day)
    except ValueError: raise ValueError('Enter a valid date.')
    notes=clean(d.get('notes',''),'Notes',300,False)
    return person(c,tid,name),cat,item,paise,day,notes

def validate_trip_details(d):
    details={key:clean(d.get(key,''),label,limit,False) for key,(label,limit) in TRIP_FIELDS.items()}
    for key in ('start_date','end_date'):
        value=details[key]
        if value:
            try:
                if date.fromisoformat(value).isoformat()!=value: raise ValueError()
            except ValueError:
                raise ValueError(TRIP_FIELDS[key][0]+' must be a valid date.')
    if details['start_date'] and details['end_date'] and details['end_date']<details['start_date']:
        raise ValueError('Return date cannot be before departure date.')
    return details

def get_trip_id(url):
    vals=parse_qs(urlsplit(url).query).get('trip',[])
    try:
        if len(vals)!=1 or int(vals[0])<=0: raise ValueError()
        return int(vals[0])
    except (ValueError,IndexError):
        raise ValueError('Select a trip first.')

def snapshot(tid):
    with connect() as c:
        c.execute('BEGIN')
        trip=c.execute('SELECT * FROM trips WHERE id=?',(tid,)).fetchone()
        if not trip: return None
        people=[dict(r) for r in c.execute('SELECT id,name FROM trip_people WHERE trip_id=? ORDER BY name COLLATE NOCASE',(tid,))]
        expenses=[dict(r) for r in c.execute('SELECT e.id,p.name AS person,e.person_id,e.category,e.item,e.paise,e.day,e.notes FROM trip_expenses e JOIN trip_people p ON p.id=e.person_id AND p.trip_id=e.trip_id WHERE e.trip_id=? ORDER BY e.day DESC,e.id DESC',(tid,))]
    return {'id':tid,'title':trip['name'],'people':people,'expenses':expenses,
            'trip_details':json.loads(trip['details']),'trip_version':trip['version']}

class Handler(BaseHTTPRequestHandler):
    def send(self, status, data, mime='application/json; charset=utf-8', headers=None):
        if isinstance(data, (dict,list)): data=json.dumps(data,ensure_ascii=False).encode()
        elif isinstance(data,str): data=data.encode()
        self.send_response(status); self.send_header('Content-Type',mime); self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','no-referrer'); self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        for k,v in (headers or {}).items(): self.send_header(k,v)
        self.end_headers(); self.wfile.write(data)
    def auth(self):
        if not CODE: return True
        try:
            jar=cookies.SimpleCookie(self.headers.get('Cookie',''))
            return hmac.compare_digest(jar['trip_session'].value,SESSION)
        except (KeyError,cookies.CookieError,TypeError): return False
    def body(self):
        if self.headers.get_content_type()!='application/json': raise ValueError('Expected JSON.')
        n=int(self.headers.get('Content-Length','0'))
        if n<1 or n>16384: raise ValueError('Invalid request size.')
        d=json.loads(self.rfile.read(n))
        if not isinstance(d,dict): raise ValueError('Invalid request.')
        return d
    def do_GET(self):
        path=urlsplit(self.path).path
        static={'/':'index.html','/style.css':'style.css','/app.js':'app.js'}
        if path in static:
            mime={'index.html':'text/html','style.css':'text/css','app.js':'text/javascript'}[static[path]]+'; charset=utf-8'
            return self.send(200,(ROOT/static[path]).read_bytes(),mime)
        if path=='/api/session': return self.send(200,{'authenticated':self.auth(),'protected':bool(CODE)})
        if not self.auth(): return self.send(401,{'error':'Access code required.'})
        try:
            if path=='/api/trips':
                with connect() as c:
                    trips=[dict(r) for r in c.execute('SELECT id,name FROM trips ORDER BY id')]
                return self.send(200,{'trips':trips})
            if path not in ('/api/data','/api/export'): return self.send(404,{'error':'Not found.'})
            data=snapshot(get_trip_id(self.path))
            if not data: return self.send(404,{'error':'Trip not found.'})
            if path=='/api/data': return self.send(200,data)
            s=io.StringIO(); w=csv.writer(s); w.writerow(['Date','Person','Category','Item','Amount (INR)','Notes'])
            def safe(v): return "'"+v if v.startswith(('=','+','-','@','\t','\r','\n')) else v
            for e in data['expenses']: w.writerow([e['day'],safe(e['person']),e['category'],safe(e['item']),f"{e['paise']/100:.2f}",safe(e['notes'])])
            return self.send(200,'\ufeff'+s.getvalue(),'text/csv; charset=utf-8',{'Content-Disposition':f'attachment; filename="trip-{data["id"]}-expenses.csv"'})
        except (ValueError,TypeError,OverflowError) as e: return self.send(400,{'error':str(e) or 'Invalid request.'})
        except sqlite3.Error: return self.send(500,{'error':'Database error. Try again.'})
    def do_POST(self): self.mutate('POST')
    def do_PUT(self): self.mutate('PUT')
    def do_DELETE(self): self.mutate('DELETE')
    def mutate(self,method):
        path=urlsplit(self.path).path
        if self.headers.get_content_type()!='application/json' or self.headers.get('Sec-Fetch-Site')=='cross-site': return self.send(403,{'error':'Request not allowed.'})
        try:
            d=self.body()
            if path=='/api/login' and method=='POST':
                supplied=d.get('code','')
                if not CODE or (isinstance(supplied,str) and hmac.compare_digest(supplied.encode(),CODE.encode())):
                    secure='; Secure' if self.headers.get('X-Forwarded-Proto')=='https' else ''
                    return self.send(200,{'ok':True},'application/json; charset=utf-8',{'Set-Cookie':f'trip_session={SESSION}; Path=/; HttpOnly; SameSite=Strict{secure}'})
                time.sleep(0.7); return self.send(403,{'error':'Incorrect access code.'})
            if not self.auth(): return self.send(401,{'error':'Access code required.'})
            if path=='/api/trips' and method=='POST':
                name,key=trip_name(d.get('name',''))
                with connect() as c:
                    c.execute('BEGIN IMMEDIATE')
                    if d.get('create_only') is True and c.execute('SELECT 1 FROM trips WHERE name_key=?',(key,)).fetchone():
                        return self.send(409,{'error':'A trip with this name already exists. Open it using Switch trip, or enter a different name.'})
                    c.execute('INSERT OR IGNORE INTO trips(name,name_key,version) VALUES(?,?,?)',(name,key,secrets.token_hex(16)))
                    trip=dict(c.execute('SELECT id,name FROM trips WHERE name_key=?',(key,)).fetchone())
                return self.send(200,trip)
            tid=get_trip_id(self.path)
            with connect() as c:
                c.execute('BEGIN IMMEDIATE')
                trip=c.execute('SELECT * FROM trips WHERE id=?',(tid,)).fetchone()
                if not trip: return self.send(404,{'error':'Trip not found.'})
                if path=='/api/people' and method=='POST':
                    person(c,tid,clean(d.get('name',''),'Name',80))
                elif path=='/api/title' and method=='POST':
                    name,key=trip_name(d.get('title',''))
                    if c.execute('SELECT 1 FROM trips WHERE name_key=? AND id!=?',(key,tid)).fetchone():
                        return self.send(409,{'error':'Another trip already uses that name.'})
                    c.execute('UPDATE trips SET name=?,name_key=? WHERE id=?',(name,key,tid))
                elif path=='/api/trip-details' and method=='POST':
                    details=validate_trip_details(d)
                    if d.get('version')!=trip['version']:
                        return self.send(409,{'error':'Trip details changed on another device. Cancel this edit and reopen to see the latest details.'})
                    c.execute('UPDATE trips SET version=?,details=? WHERE id=?',(secrets.token_hex(16),json.dumps(details,ensure_ascii=False),tid))
                elif path=='/api/expenses' and method=='POST':
                    c.execute('INSERT INTO trip_expenses(trip_id,person_id,category,item,paise,day,notes) VALUES(?,?,?,?,?,?,?)',(tid,*expense_data(c,tid,d)))
                elif path.startswith('/api/expenses/') and method in ('PUT','DELETE'):
                    id=int(path.rsplit('/',1)[1])
                    if not c.execute('SELECT 1 FROM trip_expenses WHERE trip_id=? AND id=?',(tid,id)).fetchone():
                        return self.send(404,{'error':'Expense not found in this trip.'})
                    if method=='DELETE': c.execute('DELETE FROM trip_expenses WHERE trip_id=? AND id=?',(tid,id))
                    else: c.execute('UPDATE trip_expenses SET person_id=?,category=?,item=?,paise=?,day=?,notes=? WHERE trip_id=? AND id=?',(*expense_data(c,tid,d),tid,id))
                elif path.startswith('/api/people/') and method=='DELETE':
                    id=int(path.rsplit('/',1)[1])
                    if not c.execute('SELECT 1 FROM trip_people WHERE trip_id=? AND id=?',(tid,id)).fetchone():
                        return self.send(404,{'error':'Member not found in this trip.'})
                    if c.execute('SELECT 1 FROM trip_expenses WHERE trip_id=? AND person_id=?',(tid,id)).fetchone(): raise ValueError('Remove or reassign this person’s expenses first.')
                    c.execute('DELETE FROM trip_people WHERE trip_id=? AND id=?',(tid,id))
                else: return self.send(404,{'error':'Not found.'})
            self.send(200,{'ok':True})
        except (ValueError,TypeError,OverflowError) as e: self.send(400,{'error':str(e) or 'Invalid input.'})
        except sqlite3.Error: self.send(500,{'error':'Database error. Try again.'})

if __name__=='__main__':
    if os.environ.get('RAILWAY_ENVIRONMENT') and not CODE:
        raise SystemExit('Set TRIP_ACCESS_CODE before deploying publicly.')
    init()
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
            s.connect(('192.0.2.1',80)); ip=s.getsockname()[0]
    except OSError: ip='YOUR-LOCAL-IP'
    print(f'On this device: http://localhost:{PORT}\nOn the same Wi-Fi: http://{ip}:{PORT}\nDatabase: {DB}\nAccess code: {"enabled" if CODE else "disabled (trusted local network only)"}',flush=True)
    ThreadingHTTPServer(('0.0.0.0',PORT),Handler).serve_forever()
