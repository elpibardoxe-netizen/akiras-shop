"""Commerce extension. All amounts stored in integer cents; existing catalog untouched."""
import json, re, secrets, time, sqlite3, math
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.parse import urlparse
from flask import Blueprint, request, session, redirect, render_template, abort, flash, url_for
from markupsafe import Markup
from werkzeug.security import generate_password_hash, check_password_hash

STATES=['Aguascalientes', 'Baja California', 'Baja California Sur', 'Campeche', 'Chiapas', 'Chihuahua', 'Ciudad de México', 'Coahuila', 'Colima', 'Durango', 'Estado de México', 'Guanajuato', 'Guerrero', 'Hidalgo', 'Jalisco', 'Michoacán', 'Morelos', 'Nayarit', 'Nuevo León', 'Oaxaca', 'Puebla', 'Querétaro', 'Quintana Roo', 'San Luis Potosí', 'Sinaloa', 'Sonora', 'Tabasco', 'Tamaulipas', 'Tlaxcala', 'Veracruz', 'Yucatán', 'Zacatecas']
PROVINCES=['Azuay','Bolívar','Cañar','Carchi','Chimborazo','Cotopaxi','El Oro','Esmeraldas','Galápagos','Guayas','Imbabura','Loja','Los Ríos','Manabí','Morona Santiago','Napo','Orellana','Pastaza','Pichincha','Santa Elena','Santo Domingo de los Tsáchilas','Sucumbíos','Tungurahua','Zamora Chinchipe']
REGIONS={'Ecuador':PROVINCES,'México':STATES}
ALL_REGIONS=PROVINCES+STATES
DEFAULT={'mxn_rate':'','bank':'','bank_ec':'','bank_mx':'','pickup_country':'','card_enabled':False,'shipping':{},'pickup':False,'pickup_text':'','paper':'#f7f2e8','ink':'#181817','hero_image':'','radius':0,'terms':'','privacy':'','card_hosts':'www.paypal.com,paypal.me','costs':{}}
STATUS={'pending':'Pendiente de pago','paid':'Pago confirmado','packing':'Preparando','shipped':'Enviado','delivered':'Entregado','cancelled':'Cancelado'}

def cents(v):
 d=Decimal(str(v));
 if not d.is_finite() or d<0 or d>100000: raise ValueError('Importe inválido.')
 return int((d*100).quantize(Decimal('1'),rounding=ROUND_HALF_UP))
def money(v):return f'${int(v)/100:,.2f} USD'
def display_money(v):
 n=int(v);return Markup('<span class="fx-amount" data-usd-cents="{}">{}</span>').format(n,money(n))
def coupon_date():return datetime.now(ZoneInfo('America/Guayaquil')).date().isoformat()
def bank_for(s,country):return s.get({'Ecuador':'bank_ec','México':'bank_mx'}.get(country,''),'') or s.get('bank','')
def address_country(info):return info.get('country') or ('México' if info.get('province') in STATES else 'Ecuador' if info.get('province') in PROVINCES else '')
def mount(app,db,load,write,csrf):
 bp=Blueprint('commerce',__name__)
 with db() as c:
  c.executescript('''
  CREATE TABLE IF NOT EXISTS commerce_config(id INTEGER PRIMARY KEY, payload TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL, password TEXT NOT NULL, created INTEGER NOT NULL);
  CREATE TABLE IF NOT EXISTS customer_attempts(k TEXT, ts INTEGER);
  CREATE TABLE IF NOT EXISTS coupons(code TEXT PRIMARY KEY, percent INTEGER NOT NULL, remaining INTEGER NOT NULL, expires TEXT NOT NULL, active INTEGER NOT NULL);
  CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY, customer_id INTEGER NOT NULL, created INTEGER NOT NULL, status TEXT NOT NULL, method TEXT NOT NULL, items TEXT NOT NULL, subtotal INTEGER NOT NULL, discount INTEGER NOT NULL, shipping INTEGER NOT NULL, total INTEGER NOT NULL, coupon TEXT, shipping_info TEXT NOT NULL, bank_ref TEXT DEFAULT '', pay_link TEXT DEFAULT '', carrier TEXT DEFAULT '', tracking TEXT DEFAULT '', fees INTEGER DEFAULT 0, shipping_cost INTEGER DEFAULT 0, paid_at INTEGER, note TEXT DEFAULT '', events TEXT NOT NULL);
  CREATE INDEX IF NOT EXISTS orders_customer ON orders(customer_id,created);
  CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY AUTOINCREMENT, customer_id INTEGER NOT NULL, product_id INTEGER NOT NULL, stars INTEGER NOT NULL, body TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending', created INTEGER NOT NULL, UNIQUE(customer_id,product_id));
  ''')
  c.execute('INSERT OR IGNORE INTO commerce_config VALUES(1,?)',(json.dumps(DEFAULT),))
 def cfg(c=None):
  if c is None:
   with db() as c:return cfg(c)
  return {**DEFAULT,**json.loads(c.execute('SELECT payload FROM commerce_config WHERE id=1').fetchone()[0])}
 def savecfg(c,s):c.execute('UPDATE commerce_config SET payload=? WHERE id=1',(json.dumps(s,ensure_ascii=False),))
 def user():return session.get('customer_id')
 def req(v,n,required=True):
  x=request.form.get(v,'').strip()
  if len(x)>n or (required and not x):raise ValueError('Revisa el campo '+v+'.')
  return x
 def parsed(o):
  o=dict(o);o['items']=json.loads(o['items']);o['shipping_info']=json.loads(o['shipping_info']);o['shipping_info']['country']=address_country(o['shipping_info']);o['events']=json.loads(o['events']);return o
 def owned(oid):
  with db() as c:o=c.execute('SELECT * FROM orders WHERE id=? AND customer_id=?',(oid,user())).fetchone()
  if not o:abort(404)
  return parsed(o)
 def history(o,status):
  ev=json.loads(o['events']);ev.append({'status':status,'at':int(time.time())});return json.dumps(ev)
 def go_login():return redirect('/cuenta/login?next=checkout' if request.path.startswith('/checkout') else '/cuenta/login')
 def public_config():
  s=cfg();return {k:s[k] for k in ('paper','ink','radius','hero_image','mxn_rate')}
 app.jinja_env.globals.update(money=money,display_money=display_money,fx_rate=lambda:cfg()['mxn_rate'],statuses=STATUS,regions=REGIONS,province_list=PROVINCES,state_list=STATES,bank_for=bank_for,fmtdate=lambda t:time.strftime('%d/%m/%Y %H:%M UTC',time.gmtime(t)))
 @bp.route('/cuenta/registro',methods=['GET','POST'])
 def register():
  if request.method=='POST':
   try:
    email=req('email',200).lower();name=req('name',100);pw=req('password',128)
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or len(pw)<10 or not request.form.get('consent'):raise ValueError('Correo válido, contraseña de 10 caracteres y aceptación de privacidad requeridos.')
    with db() as c:
     c.execute('BEGIN IMMEDIATE');now=int(time.time());c.execute('DELETE FROM customer_attempts WHERE ts<?',(now-600,));n=c.execute("SELECT count(*) FROM customer_attempts WHERE k='registration'").fetchone()[0]
     if n>=30:raise ValueError('Demasiados registros recientes. Intenta más tarde.')
     c.execute("INSERT INTO customer_attempts VALUES('registration',?)",(now,))
    hashed=generate_password_hash(pw)
    with db() as c:
     cur=c.execute('INSERT INTO customers(email,name,password,created) VALUES(?,?,?,?)',(email,name,hashed,now));ident=cur.lastrowid
    session['customer_id']=ident;return redirect('/checkout' if session.get('shop_cart') else '/cuenta')
   except (ValueError,sqlite3.IntegrityError) as e:flash(str(e) if isinstance(e,ValueError) else 'No se pudo registrar ese correo. Si ya tienes cuenta, inicia sesión.')
  return render_template('customer_login.html',register=True,s=cfg())
 @bp.route('/cuenta/login',methods=['GET','POST'])
 def customer_login():
  if request.method=='POST':
   email=request.form.get('email','').strip().lower()[:200];pw=request.form.get('password','')[:128];now=int(time.time());key='login:'+email
   with db() as c:
    c.execute('BEGIN IMMEDIATE');c.execute('DELETE FROM customer_attempts WHERE ts<?',(now-600,));n=c.execute('SELECT count(*) FROM customer_attempts WHERE k=?',(key,)).fetchone()[0];alln=c.execute("SELECT count(*) FROM customer_attempts WHERE k LIKE 'login:%'").fetchone()[0];u=c.execute('SELECT * FROM customers WHERE email=?',(email,)).fetchone()
    if n>=8 or alln>=200:flash('Demasiados intentos. Intenta en diez minutos.');return render_template('customer_login.html',register=False,s=cfg()),429
    c.execute('INSERT INTO customer_attempts VALUES(?,?)',(key,now))
   if u and check_password_hash(u['password'],pw):session['customer_id']=u['id'];return redirect('/checkout' if session.get('shop_cart') else '/cuenta')
   flash('Correo o contraseña incorrectos.')
  return render_template('customer_login.html',register=False,s=cfg())
 @bp.post('/cuenta/logout')
 def customer_logout():session.pop('customer_id',None);session.pop('shop_cart',None);return redirect('/')
 @bp.get('/cuenta')
 def account():
  if not user():return go_login()
  with db() as c:
   u=c.execute('SELECT id,name,email FROM customers WHERE id=?',(user(),)).fetchone();orders=[parsed(o) for o in c.execute('SELECT * FROM orders WHERE customer_id=? ORDER BY created DESC',(user(),))]
  if not u:session.pop('customer_id',None);return go_login()
  return render_template('account.html',u=u,orders=orders)
 @bp.get('/politicas')
 def policies():return render_template('policies.html',s=cfg())
 @bp.post('/checkout/cart')
 def cart():
  try:
   raw=json.loads(request.form.get('cart','{}'));assert isinstance(raw,dict) and 0<len(raw)<=30;cart={str(int(k)):int(v) for k,v in raw.items() if type(v) is int and 1<=v<=100};assert cart and len(cart)==len(raw)
  except (ValueError,TypeError,AssertionError,OverflowError):flash('Carrito inválido o vacío.');return redirect('/')
  session['shop_cart']=cart;return redirect('/checkout')
 def quote(c,cart,info):
  s=cfg(c);d=load(c);byid={str(p['id']):p for p in d['products']};items=[];subtotal=0
  if not cart:raise ValueError('Tu carrito está vacío.')
  for k,q in cart.items():
   p=byid.get(k)
   if not p or not 1<=q<=100 or p['stock']<q:raise ValueError('No hay suficiente stock. Actualiza tu carrito en la tienda.')
   price=cents(p['price']);subtotal+=price*q;items.append({'id':p['id'],'name':p['name'],'qty':q,'price':price,'cost':s['costs'].get(str(p['id']))})
  prov=info['province'];ship=info['delivery'];country=info['country']
  if ship=='pickup' and s['pickup'] and country==s['pickup_country']:shipping=0
  elif ship=='shipping' and prov in REGIONS.get(country,[]) and prov in s['shipping']:shipping=int(s['shipping'][prov]);
  else:raise ValueError('El método de entrega no está disponible.')
  method=info['method']
  if not ((method=='transfer' and bank_for(s,country)) or (method=='card' and s['card_enabled'])):raise ValueError('Método de pago no disponible.')
  code=info['coupon'];discount=0
  if code:
   cp=c.execute('SELECT * FROM coupons WHERE code=?',(code,)).fetchone()
   if not cp or not cp['active'] or cp['remaining']<=0 or (cp['expires'] and cp['expires']<coupon_date()):raise ValueError('Cupón inválido o vencido.')
   discount=(subtotal*cp['percent']+50)//100
  return {'items':items,'subtotal':subtotal,'shipping':shipping,'discount':discount,'total':subtotal-discount+shipping,'coupon':code,'method':method}
 def form_info():
  info={k:req(k,n,k not in ('coupon','address','city','province','postal_code','colony')) for k,n in {'name':100,'phone':25,'country':20,'province':50,'city':100,'address':300,'postal_code':6,'colony':120,'delivery':12,'method':12,'coupon':32}.items()};info['coupon']=info['coupon'].upper()
  country=info['country']
  if country not in REGIONS:raise ValueError('Selecciona Ecuador o México.')
  if info['delivery']=='shipping':
   if info['province'] not in REGIONS[country] or not all(info[k] for k in ('address','city')):raise ValueError('Completa la región, ciudad o municipio y dirección del país seleccionado.')
   if country=='México' and (not info['colony'] or not re.fullmatch(r'[0-9]{5}',info['postal_code'])):raise ValueError('En México se requiere colonia y código postal de 5 dígitos.')
   if country=='Ecuador' and info['postal_code'] and not re.fullmatch(r'[0-9]{6}',info['postal_code']):raise ValueError('El código postal de Ecuador debe tener 6 dígitos si se indica.')
  elif info['delivery']=='pickup':
   if info['province'] and info['province'] not in REGIONS[country]:raise ValueError('Región inválida.')
  else:raise ValueError('Método de entrega inválido.')
  return info
 @bp.route('/checkout',methods=['GET','POST'])
 def checkout():
  if not user():return go_login()
  cart=session.get('shop_cart',{});s=cfg();d=load();items=[(p,cart[str(p['id'])]) for p in d['products'] if str(p['id']) in cart];info={};q=None
  if not cart:flash('Selecciona productos primero.');return redirect('/')
  if request.method=='POST':
   try:
    info=form_info()
    with db() as c:q=quote(c,cart,info)
    nonce=secrets.token_hex(16);session['order_nonce']=nonce
    return render_template('confirm.html',q=q,info=info,nonce=nonce,s=s)
   except (ValueError,ArithmeticError) as e:flash(str(e))
  return render_template('checkout.html',s=s,shipping_available=any(p in s['shipping'] for p in ALL_REGIONS),items=items,info=info,subtotal=sum(cents(p['price'])*n for p,n in items))
 @bp.post('/checkout/place')
 def place():
  if not user():return go_login()
  nonce=request.form.get('nonce','');cart=session.get('shop_cart',{})
  if not re.fullmatch('[0-9a-f]{32}',nonce) or not secrets.compare_digest(nonce,session.get('order_nonce','')):flash('Vuelve a confirmar tu pedido.');return redirect('/checkout')
  try:
   info=form_info()
   with db() as c:
    c.execute('BEGIN IMMEDIATE');existing=c.execute('SELECT customer_id FROM orders WHERE id=?',(nonce,)).fetchone()
    if existing:
     if existing['customer_id']!=user():abort(409)
     return redirect('/cuenta/pedido/'+nonce)
    if c.execute("SELECT count(*) FROM orders WHERE customer_id=? AND status='pending'",(user(),)).fetchone()[0]>=3:raise ValueError('Tienes tres pedidos pendientes. Solicita ayuda a la tienda antes de crear otro.')
    q=quote(c,cart,info)
    if str(q['total'])!=request.form.get('expected_total') or str(q['shipping'])!=request.form.get('expected_shipping') or str(q['discount'])!=request.form.get('expected_discount'):raise ValueError('Los precios cambiaron. Confirma nuevamente.')
    d=load(c);qty={i['id']:i['qty'] for i in q['items']}
    for p in d['products']:
     if p['id'] in qty:p['stock']-=qty[p['id']]
    write(c,d)
    if q['coupon']:c.execute('UPDATE coupons SET remaining=remaining-1 WHERE code=?',(q['coupon'],))
    now=int(time.time());c.execute('INSERT INTO orders(id,customer_id,created,status,method,items,subtotal,discount,shipping,total,coupon,shipping_info,events) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(nonce,user(),now,'pending',q['method'],json.dumps(q['items'],ensure_ascii=False),q['subtotal'],q['discount'],q['shipping'],q['total'],q['coupon'],json.dumps({k:v for k,v in info.items() if k not in ('coupon','method')},ensure_ascii=False),json.dumps([{'status':'pending','at':now}])))
   session.pop('shop_cart',None);session.pop('order_nonce',None);return redirect('/cuenta/pedido/'+nonce+'?created=1')
  except (ValueError,ArithmeticError) as e:flash(str(e));return redirect('/checkout')
 @bp.get('/cuenta/pedido/<oid>')
 def order_detail(oid):
  if not user():return go_login()
  return render_template('order.html',o=owned(oid),s=cfg(),created=request.args.get('created')=='1')
 @bp.post('/cuenta/pedido/<oid>/reference')
 def reference(oid):
  if not user():return go_login()
  owned(oid)
  try:
   ref=req('reference',140)
   with db() as c:c.execute("UPDATE orders SET bank_ref=? WHERE id=? AND customer_id=? AND status='pending' AND method='transfer'",(ref,oid,user()))
   flash('Referencia registrada. La tienda verificará el depósito.')
  except ValueError as e:flash(str(e))
  return redirect('/cuenta/pedido/'+oid)
 @bp.route('/producto/<int:pid>/resenas',methods=['GET','POST'])
 def review(pid):
  p=next((x for x in load()['products'] if x['id']==pid),None)
  if not p:abort(404)
  with db() as c:
   eligible=bool(user() and any(any(i['id']==pid for i in json.loads(o['items'])) for o in c.execute("SELECT items FROM orders WHERE customer_id=? AND status='delivered'",(user(),))))
   if request.method=='POST':
    if not eligible:abort(403)
    try:
     stars=int(req('stars',1));body=req('body',800)
     if not 1<=stars<=5:raise ValueError('Puntuación inválida.')
     c.execute("INSERT INTO reviews(customer_id,product_id,stars,body,created) VALUES(?,?,?,?,?) ON CONFLICT(customer_id,product_id) DO UPDATE SET stars=excluded.stars,body=excluded.body,state='pending',created=excluded.created",(user(),pid,stars,body,int(time.time())));flash('Reseña enviada a moderación.');return redirect(request.path)
    except ValueError as e:flash(str(e))
   reviews=c.execute("SELECT r.*,c.name FROM reviews r JOIN customers c ON c.id=r.customer_id WHERE product_id=? AND state='approved' ORDER BY r.created DESC",(pid,)).fetchall()
  return render_template('reviews.html',p=p,reviews=reviews,eligible=eligible)
 @bp.get('/admin/commerce')
 def management():
  tab=request.args.get('tab','dashboard');s=cfg();d=load()
  with db() as c:
   orders=[parsed(o) for o in c.execute('SELECT * FROM orders ORDER BY created DESC')];customers=c.execute('SELECT id,name,email,created FROM customers ORDER BY created DESC').fetchall();coupons=c.execute('SELECT * FROM coupons ORDER BY code').fetchall();reviews=c.execute('SELECT r.*,c.name FROM reviews r JOIN customers c ON r.customer_id=c.id ORDER BY r.created DESC').fetchall()
  paid=[o for o in orders if o['status'] in ('paid','packing','shipped','delivered')];complete=[o for o in paid if all(i['cost'] is not None for i in o['items'])];sales=sum(o['total'] for o in paid);profit=sum(o['total']-o['fees']-o['shipping_cost']-sum(i['cost']*i['qty'] for i in o['items']) for o in complete)
  return render_template('management.html',tab=tab,s=s,d=d,orders=orders,customers=customers,coupons=coupons,reviews=reviews,sales=sales,profit=profit,complete=len(complete),paid=len(paid),pending=sum(o['status']=='pending' for o in orders))
 @bp.post('/admin/commerce/order/<oid>')
 def manage_order(oid):
  try:
   action=req('action',24)
   with db() as c:
    c.execute('BEGIN IMMEDIATE');o=c.execute('SELECT * FROM orders WHERE id=?',(oid,)).fetchone()
    if not o:abort(404)
    if action=='link':
     if o['status']!='pending' or o['method']!='card':raise ValueError('El pedido no admite un enlace de pago.')
     link=req('pay_link',1500);u=urlparse(link);allowed={x.strip().lower() for x in cfg(c)['card_hosts'].split(',')}
     if re.search(r'[\x00-\x20\x7f\\]',link) or u.scheme!='https' or u.hostname not in allowed or u.username or u.password or u.port not in (None,443):raise ValueError('Usa un enlace HTTPS de un dominio autorizado.')
     c.execute('UPDATE orders SET pay_link=? WHERE id=?',(link,oid))
    elif action=='details':
     c.execute('UPDATE orders SET carrier=?,tracking=?,fees=?,shipping_cost=?,note=? WHERE id=?',(req('carrier',80,False),req('tracking',120,False),cents(req('fees',20,False) or '0'),cents(req('shipping_cost',20,False) or '0'),req('note',500,False),oid))
    else:
     allowed={'pending':('paid','cancelled'),'paid':('packing',),'packing':('shipped',),'shipped':('delivered',)}
     if action not in allowed.get(o['status'],()):raise ValueError('Transición de estado no permitida.')
     if action=='paid' and not request.form.get('verified'):raise ValueError('Verifica el abono real antes de confirmar.')
     if action=='cancelled':
      if not request.form.get('verified'):raise ValueError('Confirma que no se ha cobrado y que el enlace de pago está desactivado.')
      d=load(c);byid={p['id']:p for p in d['products']}
      for i in json.loads(o['items']):
       if i['id'] in byid:byid[i['id']]['stock']+=i['qty']
      write(c,d)
      if o['coupon']:c.execute('UPDATE coupons SET remaining=remaining+1 WHERE code=?',(o['coupon'],))
     c.execute('UPDATE orders SET status=?,events=?,paid_at=? WHERE id=?',(action,history(o,action),int(time.time()) if action=='paid' else o['paid_at'],oid))
   flash('Pedido actualizado.')
  except (ValueError,ArithmeticError) as e:flash(str(e))
  return redirect('/admin/commerce?tab=orders#'+oid)
 @bp.post('/admin/commerce/currency')
 def currency_config():
  try:
   raw=req('mxn_rate',24,False)
   rate=Decimal(raw) if raw else None
   if rate is not None and (not rate.is_finite() or not Decimal('0.0001')<=rate<=Decimal('10000')):raise ValueError('Tipo de cambio inválido.')
   with db() as c:
    c.execute('BEGIN IMMEDIATE');s=cfg(c);s['mxn_rate']=str(rate.quantize(Decimal('0.0001'),rounding=ROUND_HALF_UP)) if rate is not None else '';savecfg(c,s)
   flash('Tipo de cambio guardado.' if rate is not None else 'Visualización en MXN desactivada.')
  except (ValueError,ArithmeticError) as e:flash('No se guardó: '+str(e))
  return redirect('/admin/commerce?tab=config')
 @bp.post('/admin/commerce/config')
 def config():
  try:
   with db() as c:
    c.execute('BEGIN IMMEDIATE');s=cfg(c);s.update(bank=req('bank',1500,False),bank_ec=req('bank_ec',1500,False),bank_mx=req('bank_mx',1500,False),pickup_country=req('pickup_country',20,False),card_enabled=bool(request.form.get('card_enabled')),pickup=bool(request.form.get('pickup')),pickup_text=req('pickup_text',500,False),terms=req('terms',6000,False),privacy=req('privacy',6000,False),card_hosts=req('card_hosts',500,False));shipping={k:v for k,v in s['shipping'].items() if k not in ALL_REGIONS}
    for p in ALL_REGIONS:
     x=req('ship_'+p,20,False)
     if x:shipping[p]=cents(x)
    
    if s['pickup_country'] not in ('',*REGIONS):raise ValueError('País de retiro inválido.')
    if s['pickup'] and not s['pickup_country']:raise ValueError('Selecciona el país del retiro.')
    s['shipping']=shipping;savecfg(c,s)
   flash('Configuración comercial guardada.')
  except (ValueError,ArithmeticError) as e:flash(str(e))
  return redirect('/admin/commerce?tab=config')
 @bp.post('/admin/commerce/design')
 def design():
  try:
   paper=req('paper',7);ink=req('ink',7);radius=int(req('radius',2));hero=req('hero_image',1000,False)
   if not all(re.fullmatch(r'#[0-9A-Fa-f]{6}',x) for x in (paper,ink)) or not 0<=radius<=24:raise ValueError('Colores o radio inválidos.')
   if hero and (urlparse(hero).scheme!='https' or not urlparse(hero).hostname or re.search(r'["\'()\\\s]',hero)):raise ValueError('URL HTTPS inválida.')
   with db() as c:c.execute('BEGIN IMMEDIATE');s=cfg(c);s.update(paper=paper,ink=ink,radius=radius,hero_image=hero);savecfg(c,s)
   flash('Apariencia guardada.')
  except ValueError as e:flash(str(e))
  return redirect('/admin/commerce?tab=design')
 @bp.post('/admin/commerce/cost')
 def cost():
  try:
   pid=req('pid',12);v=req('cost',20,False)
   with db() as c:
    c.execute('BEGIN IMMEDIATE');s=cfg(c)
    if not any(str(p['id'])==pid for p in load(c)['products']):raise ValueError('Producto inexistente.')
    if v:s['costs'][pid]=cents(v)
    else:s['costs'].pop(pid,None)
    savecfg(c,s)
   flash('Costo guardado.')
  except (ValueError,ArithmeticError) as e:flash(str(e))
  return redirect('/admin/commerce?tab=costs')
 @bp.post('/admin/commerce/coupon')
 def coupon():
  try:
   code=req('code',32).upper();pct=int(req('percent',3));remaining=int(req('remaining',6));expires=req('expires',10,False)
   if not re.fullmatch(r'[A-Z0-9_-]{2,32}',code) or not 1<=pct<=90 or not 0<=remaining<=999999:raise ValueError('Cupón inválido.')
   if expires:time.strptime(expires,'%Y-%m-%d')
   with db() as c:c.execute('INSERT INTO coupons VALUES(?,?,?,?,?) ON CONFLICT(code) DO UPDATE SET percent=excluded.percent,remaining=excluded.remaining,expires=excluded.expires,active=excluded.active',(code,pct,remaining,expires,int(bool(request.form.get('active')))))
   flash('Cupón guardado.')
  except ValueError as e:flash(str(e))
  return redirect('/admin/commerce?tab=coupons')
 @bp.post('/admin/commerce/review/<int:rid>')
 def moderate(rid):
  state=request.form.get('state');
  if state not in ('approved','rejected'):abort(400)
  with db() as c:c.execute('UPDATE reviews SET state=? WHERE id=?',(state,rid))
  return redirect('/admin/commerce?tab=reviews')
 app.register_blueprint(bp)
 return public_config
