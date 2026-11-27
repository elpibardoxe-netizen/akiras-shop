import os, json, sqlite3, secrets, hmac, re, time, math
from pathlib import Path
from flask import Flask, request, session, redirect, render_template, abort, Response, flash
from werkzeug.utils import secure_filename
from PIL import Image, ImageOps
BASE=Path(__file__).resolve().parent
DATA=Path(os.getenv('DATA_DIR', str(BASE/'data'))); DATA.mkdir(parents=True,exist_ok=True)
UPLOAD=DATA/'uploads';UPLOAD.mkdir(exist_ok=True)
app=Flask(__name__)
app.secret_key=os.environ.get('SECRET_KEY') or secrets.token_hex(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE='Strict',SESSION_COOKIE_SECURE=os.getenv('COOKIE_SECURE','0')=='1',MAX_CONTENT_LENGTH=10*1024*1024,PERMANENT_SESSION_LIFETIME=3600)
PASSWORD=os.getenv('ADMIN_PASSWORD','')
DEFAULT={'name':'AKIRA’S SHOP','color':'#d32d28','headline':'Tu mundo. Tu colección.','subtitle':'Figuras, manga, videojuegos retro y objetos que cuentan historias. Descubre tu próxima obsesión.','announcement':'アキラストア / CULTURA JAPONESA, ANIME Y RETRO GAMING ✦ USD','whatsapp':'','about':'Un espacio para quienes coleccionan historias. Anime, manga, gaming y Japón.','note':'Catálogo de demostración · Imágenes ilustrativas'}
CATS=['Figuras','Manga','Gaming','Accesorios']
def db():
 c=sqlite3.connect(DATA/'store.db',timeout=15);c.row_factory=sqlite3.Row;return c
def init():
 with db() as c:
  c.execute('CREATE TABLE IF NOT EXISTS store (id INTEGER PRIMARY KEY, payload TEXT NOT NULL)');c.execute('INSERT OR IGNORE INTO store VALUES (1,?)',(json.dumps({'products':json.loads((BASE/'seed.json').read_text()),'settings':DEFAULT},ensure_ascii=False),));c.execute('CREATE TABLE IF NOT EXISTS attempts (ts REAL)')
init()
def load(c=None):
 if c is None:
  with db() as conn:return load(conn)
 return json.loads(c.execute('SELECT payload FROM store WHERE id=1').fetchone()[0])
def write(c,d):c.execute('UPDATE store SET payload=? WHERE id=1',(json.dumps(d,ensure_ascii=False),))
def csrf():
 if 'csrf' not in session:session['csrf']=secrets.token_urlsafe(32)
 return session['csrf']
app.jinja_env.globals['csrf']=csrf
@app.before_request
def guard():
 if request.method=='POST':
  token=session.get('csrf','');given=request.form.get('csrf','');
  if not token or not hmac.compare_digest(token,given):abort(403)
 if request.path.startswith('/admin') and request.path!='/admin/login' and not session.get('admin'):return redirect('/admin/login')
@app.after_request
def headers(r):
 r.headers['X-Content-Type-Options']='nosniff';r.headers['X-Frame-Options']='DENY';r.headers['Referrer-Policy']='strict-origin-when-cross-origin';r.headers['Content-Security-Policy']="default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' https: data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'";
 if request.path=='/' or request.path.startswith(('/admin','/cuenta','/checkout','/producto')) or request.path=='/store-data.js':r.headers['Cache-Control']='no-store'
 return r
@app.get('/')
def home():return render_template('store.html',appearance=public_appearance())
@app.get('/store-data.js')
def store_data():return Response('window.AKIRA='+json.dumps(load(),ensure_ascii=True)+';',mimetype='application/javascript')
@app.get('/uploads/<path:name>')
def uploads(name):
 from flask import send_from_directory
 return send_from_directory(UPLOAD,name)
@app.route('/admin/login',methods=['GET','POST'])
def login():
 if request.method=='POST':
  if len(PASSWORD)<12:flash('Configura ADMIN_PASSWORD con al menos 12 caracteres.');return render_template('login.html'),503
  with db() as c:
   c.execute('BEGIN IMMEDIATE');c.execute('DELETE FROM attempts WHERE ts<?',(time.time()-300,));n=c.execute('SELECT COUNT(*) FROM attempts').fetchone()[0]
   if n>=10:flash('Demasiados intentos. Inténtalo en cinco minutos.');return render_template('login.html'),429
   if not hmac.compare_digest(request.form.get('password','').encode(),PASSWORD.encode()):c.execute('INSERT INTO attempts VALUES (?)',(time.time(),));flash('Contraseña incorrecta.');return render_template('login.html'),401
   c.execute('DELETE FROM attempts');session.clear();session['admin']=True;session.permanent=True;csrf();return redirect('/admin')
 return render_template('login.html',configured=len(PASSWORD)>=12)
@app.post('/admin/logout')
def logout():session.clear();return redirect('/')
@app.get('/admin')
def admin():
 d=load();edit=request.args.get('edit',type=int);p=next((p for p in d['products'] if p['id']==edit),None)
 return render_template('admin.html',d=d,p=p,cats=CATS,tab=request.args.get('tab','products'))
def field(k,limit,required=False):
 v=request.form.get(k,'').strip()
 if len(v)>limit or (required and not v):raise ValueError('Revisa el campo '+k+'.')
 return v
@app.post('/admin/product')
def product():
 try:
  ident=request.form.get('id',type=int);name=field('name',120,True);cat=field('cat',30,True);price=float(field('price',20,True));old=field('old',20);old=float(old) if old else None;stock=int(field('stock',9,True));series=field('series',100);tag=field('tag',30);description=field('description',1500)
  if cat not in CATS or not math.isfinite(price) or price<0 or price>100000 or (old is not None and (not math.isfinite(old) or old<=price or old>100000)) or not 0<=stock<=100000:raise ValueError('Precio, descuento, categoría o stock inválido.')
  with db() as c:
   c.execute('BEGIN IMMEDIATE');d=load(c);p=next((p for p in d['products'] if p['id']==ident),None)
   if ident and not p:raise ValueError('Producto no encontrado.')
   image=p['image'] if p else '/static/hero.webp';f=request.files.get('photo')
   if f and f.filename:
    im=Image.open(f.stream);im=ImageOps.exif_transpose(im);im.thumbnail((1200,1200));namefile=secrets.token_hex(16)+'.webp';im.convert('RGB').save(UPLOAD/namefile,'WEBP',quality=86);image='/uploads/'+namefile
   elif request.form.get('image_url','').strip():
    url=field('image_url',1000);from urllib.parse import urlparse
    u=urlparse(url)
    if u.scheme!='https' or not u.hostname or u.username or u.password:raise ValueError('La imagen debe usar HTTPS.')
    image=url
   new=dict(id=ident or max([x['id'] for x in d['products']]+[d.get('last_product_id',0)])+1,name=name,cat=cat,price=round(price,2),old=round(old,2) if old else None,stock=stock,series=series,tag=tag,description=description,image=image)
   d['last_product_id']=max(d.get('last_product_id',0),new['id'])
   if p:d['products'][d['products'].index(p)]=new
   else:d['products'].append(new)
   write(c,d)
  flash('Producto guardado.');return redirect('/admin')
 except (ValueError,TypeError,OSError,Image.DecompressionBombError) as e:flash('No se guardó: '+str(e));return redirect('/admin'+('?edit='+str(ident) if ident else ''))
@app.post('/admin/delete/<int:ident>')
def delete(ident):
 with db() as c:
  c.execute('BEGIN IMMEDIATE');d=load(c);d['last_product_id']=max([p['id'] for p in d['products']]+[d.get('last_product_id',0)]);
  if any(any(i['id']==ident for i in json.loads(o['items'])) for o in c.execute("SELECT items FROM orders WHERE status IN ('pending','paid','packing','shipped')")):
   flash('No puedes eliminar un producto con pedidos abiertos.');return redirect('/admin')
  d['products']=[p for p in d['products'] if p['id']!=ident];write(c,d)
 flash('Producto eliminado.');return redirect('/admin')
@app.post('/admin/settings')
def settings():
 try:
  s={k:field(k,n,k in ('name','headline','color')) for k,n in {'name':50,'color':7,'headline':70,'subtitle':240,'announcement':180,'whatsapp':15,'about':1500,'note':150}.items()}
  if not re.fullmatch(r'#[0-9a-fA-F]{6}',s['color']) or (s['whatsapp'] and not re.fullmatch(r'[1-9][0-9]{7,14}',s['whatsapp'])):raise ValueError('Color o número WhatsApp inválido. Usa código de país sin + ni espacios.')
  with db() as c:
   c.execute('BEGIN IMMEDIATE');d=load(c);d['settings']=s;write(c,d)
  flash('Configuración guardada.')
 except ValueError as e:flash(str(e))
 return redirect('/admin?tab=settings')
from commerce import mount
public_appearance=mount(app,db,load,write,csrf)
if __name__=='__main__':app.run(host='127.0.0.1',port=int(os.environ.get('PORT','8000')))
