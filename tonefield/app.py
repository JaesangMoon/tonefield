"""Tonefield — same-origin web app and FastAPI service."""
import argparse
import getpass
import hashlib
import hmac
import io
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response, UploadFile, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field, field_validator
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / '.env', override=False)
configured_data = Path(os.environ.get('DATA_DIR', 'data'))
DATA = (configured_data if configured_data.is_absolute() else ROOT / configured_data).resolve()
DATA.mkdir(parents=True, exist_ok=True)
(DATA / 'images').mkdir(exist_ok=True)
ORIGIN = os.environ.get('APP_ORIGIN', 'http://localhost:8000').rstrip('/')
PRODUCTION = os.environ.get('APP_ENV') == 'production'
if PRODUCTION and not ORIGIN.startswith('https://'):
    raise RuntimeError('Production requires an HTTPS APP_ORIGIN')


@contextmanager
def db():
    conn = sqlite3.connect(DATA / 'tonefield.sqlite3', timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    try:
        with conn:
            yield conn
    finally:
        conn.close()


with db() as conn:
    conn.execute('PRAGMA journal_mode=WAL')
    conn.executescript('''
    CREATE TABLE IF NOT EXISTS users (
      id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL,
      role TEXT NOT NULL CHECK(role IN ('customer','owner','admin')));
    CREATE TABLE IF NOT EXISTS sessions (
      token TEXT PRIMARY KEY, user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
      expires INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS attempts (key TEXT PRIMARY KEY, count INTEGER, expires INTEGER);
    CREATE TABLE IF NOT EXISTS stores (
      id INTEGER PRIMARY KEY, owner_id INTEGER UNIQUE REFERENCES users(id),
      name TEXT NOT NULL, address TEXT NOT NULL, phone TEXT NOT NULL, hours TEXT NOT NULL,
      description TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', note TEXT NOT NULL DEFAULT '');
    CREATE TABLE IF NOT EXISTS images (
      id TEXT PRIMARY KEY, owner_id INTEGER REFERENCES users(id));
    CREATE TABLE IF NOT EXISTS products (
      id INTEGER PRIMARY KEY, store_id INTEGER REFERENCES stores(id),
      name TEXT NOT NULL, description TEXT NOT NULL, price INTEGER NOT NULL CHECK(price >= 0),
      category TEXT NOT NULL, gender TEXT NOT NULL, color TEXT NOT NULL, color_hex TEXT NOT NULL,
      style TEXT NOT NULL, mood TEXT NOT NULL, texture TEXT NOT NULL, sizes TEXT NOT NULL,
      image_id TEXT NOT NULL REFERENCES images(id), stock INTEGER NOT NULL CHECK(stock >= 0),
      active INTEGER NOT NULL DEFAULT 1, updated_at INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS favorites (
      user_id INTEGER REFERENCES users(id), product_id INTEGER REFERENCES products(id) ON DELETE CASCADE,
      PRIMARY KEY(user_id,product_id));
    CREATE TABLE IF NOT EXISTS audit (
      id INTEGER PRIMARY KEY, actor_id INTEGER REFERENCES users(id), store_id INTEGER REFERENCES stores(id),
      status TEXT, note TEXT, created_at INTEGER);
    CREATE TABLE IF NOT EXISTS measurements (
      id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id),
      event TEXT NOT NULL, product_id INTEGER REFERENCES products(id) ON DELETE SET NULL,
      created_at INTEGER NOT NULL);
    CREATE INDEX IF NOT EXISTS measurement_cohort ON measurements(event,created_at,user_id);
    ''')

app = FastAPI(title='Tonefield', docs_url=None if PRODUCTION else '/docs', redoc_url=None)


@app.middleware('http')
async def guard(request: Request, call_next):
    if request.url.path.startswith('/api/') and request.method not in ('GET', 'HEAD', 'OPTIONS'):
        if request.headers.get('origin') != ORIGIN or request.headers.get('x-tonefield') != '1':
            return JSONResponse({'detail': '허용되지 않은 요청 출처입니다.'}, status_code=403)
        try:
            length = int(request.headers.get('content-length', '0'))
        except ValueError:
            return JSONResponse({'detail': '잘못된 요청 크기입니다.'}, status_code=400)
        if length > 9 * 1024 * 1024:
            return JSONResponse({'detail': '파일이 너무 큽니다.'}, status_code=413)
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Content-Security-Policy'] = "default-src 'self'; img-src 'self' blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'"
    if request.url.path.startswith('/api/'):
        response.headers['Cache-Control'] = 'no-store'
    return response


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
    return salt + ':' + digest


def current_user(request: Request):
    token = hashlib.sha256(request.cookies.get('session', '').encode()).hexdigest()
    with db() as conn:
        user = conn.execute('SELECT u.id,u.email,u.role FROM users u JOIN sessions s ON u.id=s.user_id WHERE s.token=? AND s.expires>?', (token, int(time.time()))).fetchone()
    if not user:
        raise HTTPException(401, '로그인이 필요합니다.')
    return dict(user)


def owner(user=Depends(current_user)):
    if user['role'] != 'owner':
        raise HTTPException(403, '점주 계정이 필요합니다.')
    return user


def admin(user=Depends(current_user)):
    if user['role'] != 'admin':
        raise HTTPException(403, '관리자 권한이 필요합니다.')
    return user


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=10, max_length=128)

    @field_validator('email')
    @classmethod
    def email_format(cls, value):
        value = value.strip().lower()
        if value.count('@') != 1 or '.' not in value.split('@')[1] or any(c.isspace() for c in value):
            raise ValueError('이메일 주소를 확인해 주세요.')
        return value


class Signup(Credentials):
    role: Literal['customer', 'owner'] = 'customer'


def throttle(request, email):
    # Use the direct peer, not a spoofable forwarded header. Configure a trusted proxy at deployment.
    keys = [hashlib.sha256(email.encode()).hexdigest(), 'peer:' + (request.client.host if request.client else 'unknown')]
    now = int(time.time())
    with db() as conn:
        conn.execute('DELETE FROM attempts WHERE expires < ?', (now,))
        for key, limit in zip(keys, [12, 120]):
            row = conn.execute('SELECT count FROM attempts WHERE key=?', (key,)).fetchone()
            if row and row['count'] >= limit:
                raise HTTPException(429, '요청이 많습니다. 15분 후 다시 시도해 주세요.')
        for key in keys:
            conn.execute('INSERT INTO attempts VALUES (?,1,?) ON CONFLICT(key) DO UPDATE SET count=count+1', (key, now+900))


def issue_session(response, user_id):
    token = secrets.token_urlsafe(32)
    with db() as conn:
        conn.execute('DELETE FROM sessions WHERE expires < ?', (int(time.time()),))
        conn.execute('INSERT INTO sessions VALUES (?,?,?)', (hashlib.sha256(token.encode()).hexdigest(), user_id, int(time.time())+604800))
    response.set_cookie('session', token, httponly=True, secure=PRODUCTION, samesite='lax', max_age=604800)


@app.post('/api/register', status_code=201)
def register(body: Signup, request: Request, response: Response):
    throttle(request, body.email)
    try:
        with db() as conn:
            user_id = conn.execute('INSERT INTO users(email,password,role) VALUES (?,?,?)', (body.email, password_hash(body.password), body.role)).lastrowid
    except sqlite3.IntegrityError:
        raise HTTPException(409, '이미 가입된 이메일입니다.')
    issue_session(response, user_id)
    return {'id': user_id, 'email': body.email, 'role': body.role}


@app.post('/api/login')
def login(body: Credentials, request: Request, response: Response):
    throttle(request, body.email)
    with db() as conn:
        user = conn.execute('SELECT * FROM users WHERE email=?', (body.email,)).fetchone()
    stored = user['password'] if user else password_hash('dummy-password')
    if not hmac.compare_digest(password_hash(body.password, stored.split(':')[0]), stored) or not user:
        raise HTTPException(401, '이메일 또는 비밀번호를 확인해 주세요.')
    issue_session(response, user['id'])
    return {k: user[k] for k in ('id','email','role')}


@app.post('/api/logout')
def logout(request: Request, response: Response):
    with db() as conn:
        conn.execute('DELETE FROM sessions WHERE token=?', (hashlib.sha256(request.cookies.get('session','').encode()).hexdigest(),))
    response.delete_cookie('session')
    return {'ok': True}


@app.get('/api/me')
def me(user=Depends(current_user)):
    return user


class StoreInput(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    address: str = Field(min_length=5, max_length=250)
    phone: str = Field(min_length=7, max_length=30, pattern=r'^[0-9+() -]+$')
    hours: str = Field(min_length=1, max_length=300)
    description: str = Field(max_length=2000)


@app.get('/api/owner/store')
def my_store(user=Depends(owner)):
    with db() as conn:
        row = conn.execute('SELECT * FROM stores WHERE owner_id=?', (user['id'],)).fetchone()
    return dict(row) if row else None


@app.put('/api/owner/store')
def save_store(body: StoreInput, user=Depends(owner)):
    values = list(body.model_dump().values())
    with db() as conn:
        conn.execute("INSERT INTO stores(owner_id,name,address,phone,hours,description) VALUES (?,?,?,?,?,?) ON CONFLICT(owner_id) DO UPDATE SET name=excluded.name,address=excluded.address,phone=excluded.phone,hours=excluded.hours,description=excluded.description,status='pending',note=''", [user['id'], *values])
    return my_store(user)


@app.get('/api/admin/stores')
def admin_stores(user=Depends(admin)):
    with db() as conn:
        return [dict(r) for r in conn.execute('SELECT s.*,u.email FROM stores s JOIN users u ON u.id=s.owner_id ORDER BY s.id DESC')]


class Review(BaseModel):
    status: Literal['approved','rejected','suspended']
    note: str = Field(min_length=1, max_length=1000)


@app.patch('/api/admin/stores/{store_id}')
def review(store_id: int, body: Review, user=Depends(admin)):
    with db() as conn:
        if not conn.execute('UPDATE stores SET status=?,note=? WHERE id=?', (body.status,body.note,store_id)).rowcount:
            raise HTTPException(404, '매장을 찾을 수 없습니다.')
        conn.execute('INSERT INTO audit(actor_id,store_id,status,note,created_at) VALUES (?,?,?,?,?)', (user['id'],store_id,body.status,body.note,int(time.time())))
    return {'ok': True}


@app.post('/api/owner/images', status_code=201)
async def upload(file: UploadFile, user=Depends(owner)):
    raw = await file.read(8*1024*1024+1)
    await file.close()
    if len(raw) > 8*1024*1024:
        raise HTTPException(413, '사진은 8MB 이하로 올려 주세요.')
    try:
        image = Image.open(io.BytesIO(raw))
        if image.width*image.height > 24000000:
            raise ValueError('Too large')
        image = ImageOps.exif_transpose(image).convert('RGB')
        image.thumbnail((1600,1600))
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(422, '유효한 사진 파일을 올려 주세요. 최대 2,400만 화소입니다.')
    image_id = secrets.token_hex(16)
    destination = DATA / 'images' / (image_id+'.jpg')
    try:
        image.save(destination, 'JPEG', quality=88)
        with db() as conn:
            conn.execute('INSERT INTO images VALUES (?,?)', (image_id,user['id']))
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    return {'id': image_id, 'url': '/media/'+image_id+'.jpg'}


class ProductInput(BaseModel):
    name: str = Field(min_length=1,max_length=120)
    description: str = Field(max_length=3000)
    price: int = Field(ge=0,le=100000000)
    category: Literal['상의','하의','아우터','원피스']
    gender: Literal['여성','남성','공용']
    color: str = Field(min_length=1,max_length=40)
    color_hex: str = Field(pattern=r'^#[0-9a-fA-F]{6}$')
    style: Literal['캐주얼','심플','스트릿','클래식','트렌디','스포티','댄디','빈티지']
    mood: Literal['화사한','부드러운','차분한','내추럴','선명한','시크한','묵직한','깔끔한']
    texture: Literal['매트한','광택 있는','포근한','탄탄한','가벼운','거친 질감']
    sizes: str = Field(min_length=1,max_length=100)
    image_id: str = Field(pattern=r'^[a-f0-9]{32}$')
    stock: int = Field(ge=0,le=1000000)
    active: bool = True


PRODUCT_QUERY = '''SELECT p.*,s.name AS store_name,s.address,s.phone,s.hours
FROM products p JOIN stores s ON s.id=p.store_id'''
VISIBLE = "s.status='approved' AND p.active=1 AND p.stock>0"


def product_dict(row):
    result = dict(row)
    result['image_url'] = '/media/'+row['image_id']+'.jpg'
    return result


@app.get('/api/products')
def products():
    with db() as conn:
        return [product_dict(r) for r in conn.execute(PRODUCT_QUERY+' WHERE '+VISIBLE+' ORDER BY p.updated_at DESC,p.id DESC')]


@app.get('/api/products/{product_id}')
def product(product_id: int):
    with db() as conn:
        row = conn.execute(PRODUCT_QUERY+' WHERE '+VISIBLE+' AND p.id=?', (product_id,)).fetchone()
    if not row:
        raise HTTPException(404, '현재 공개 중인 상품을 찾을 수 없습니다.')
    return product_dict(row)


@app.get('/api/owner/products')
def owner_products(user=Depends(owner)):
    with db() as conn:
        return [product_dict(r) for r in conn.execute(PRODUCT_QUERY+' WHERE s.owner_id=? ORDER BY p.id DESC', (user['id'],))]


def write_product(body, user, product_id=None):
    with db() as conn:
        store = conn.execute('SELECT id FROM stores WHERE owner_id=?', (user['id'],)).fetchone()
        if not store:
            raise HTTPException(409, '매장 정보를 먼저 등록해 주세요.')
        if not conn.execute('SELECT id FROM images WHERE id=? AND owner_id=?', (body.image_id,user['id'])).fetchone():
            raise HTTPException(403, '직접 업로드한 사진을 선택해 주세요.')
        values = body.model_dump()
        values['updated_at'] = int(time.time())
        if product_id is None:
            values['store_id'] = store['id']
            product_id = conn.execute('INSERT INTO products('+','.join(values)+') VALUES ('+','.join('?' for _ in values)+')', list(values.values())).lastrowid
        else:
            changed = conn.execute('UPDATE products SET '+','.join(k+'=?' for k in values)+' WHERE id=? AND store_id=?', [*values.values(),product_id,store['id']]).rowcount
            if not changed:
                raise HTTPException(404, '수정할 상품을 찾을 수 없습니다.')
    return {'id': product_id}


@app.post('/api/owner/products', status_code=201)
def add_product(body: ProductInput,user=Depends(owner)):
    return write_product(body,user)


@app.put('/api/owner/products/{product_id}')
def edit_product(product_id: int,body: ProductInput,user=Depends(owner)):
    return write_product(body,user,product_id)


@app.delete('/api/owner/products/{product_id}')
def delete_product(product_id: int,user=Depends(owner)):
    with db() as conn:
        if not conn.execute('DELETE FROM products WHERE id=? AND store_id IN (SELECT id FROM stores WHERE owner_id=?)', (product_id,user['id'])).rowcount:
            raise HTTPException(404, '삭제할 상품을 찾을 수 없습니다.')
    return {'ok': True}


@app.get('/api/favorites')
def favorites(user=Depends(current_user)):
    with db() as conn:
        return [product_dict(r) for r in conn.execute(PRODUCT_QUERY+' JOIN favorites f ON f.product_id=p.id WHERE '+VISIBLE+' AND f.user_id=?', (user['id'],))]


@app.put('/api/favorites/{product_id}')
def favorite(product_id: int,user=Depends(current_user)):
    product(product_id)
    with db() as conn:
        conn.execute('INSERT OR IGNORE INTO favorites VALUES (?,?)', (user['id'],product_id))
    return {'ok': True}


@app.delete('/api/favorites/{product_id}')
def unfavorite(product_id: int,user=Depends(current_user)):
    with db() as conn:
        conn.execute('DELETE FROM favorites WHERE user_id=? AND product_id=?', (user['id'],product_id))
    return {'ok': True}


@app.get('/health')
def health():
    with db() as conn:
        conn.execute('SELECT 1')
    return {'status':'ok'}


class Measurement(BaseModel):
    event: Literal['catalog_view', 'store_contact']
    product_id: int | None = None


@app.post('/api/measurements', status_code=201)
def measure(body: Measurement, user=Depends(current_user)):
    if user['role'] != 'customer':
        raise HTTPException(403, '손님 계정만 분석 대상입니다.')
    if body.event == 'store_contact':
        if body.product_id is None:
            raise HTTPException(422, '상품 번호가 필요합니다.')
        product(body.product_id)
    elif not products():
        raise HTTPException(409, '공개 상품이 있는 경우에만 카탈로그 노출을 집계합니다.')
    now = int(time.time())
    product_id = body.product_id if body.event == 'store_contact' else None
    with db() as conn:
        # Limit accidental repeat writes; aggregate calculations still deduplicate by account.
        conn.execute('BEGIN IMMEDIATE')
        recent = conn.execute('SELECT 1 FROM measurements WHERE user_id=? AND event=? AND product_id IS ? AND created_at>?', (user['id'],body.event,product_id,now-60)).fetchone()
        if not recent:
            conn.execute('INSERT INTO measurements(user_id,event,product_id,created_at) VALUES (?,?,?,?)', (user['id'],body.event,product_id,now))
    return {'ok': True}


@app.get('/api/admin/metrics.csv')
def export_metrics(start: int = Query(ge=0), end: int = Query(ge=0), user=Depends(admin)):
    if end <= start:
        raise HTTPException(422, '종료 시각은 시작 시각 이후여야 합니다.')
    with db() as conn:
        row = conn.execute('''WITH cohort AS (
          SELECT user_id,MIN(created_at) AS first_seen FROM measurements
          WHERE event='catalog_view' AND created_at>=? AND created_at<? GROUP BY user_id
        ) SELECT COUNT(*) AS visitors,COALESCE(SUM(EXISTS(
          SELECT 1 FROM measurements m WHERE m.user_id=c.user_id AND m.event='store_contact'
          AND m.created_at>=c.first_seen AND m.created_at<?)),0) AS successes FROM cohort c''', (start,end,end)).fetchone()
    csv = 'start_utc_epoch,end_utc_epoch,cohort,visitors,successes\n'+f'{start},{end},authenticated_customers,{row["visitors"]},{row["successes"]}\n'
    return Response(csv,media_type='text/csv',headers={'Content-Disposition':'attachment; filename="tonefield-metrics.csv"'})


app.mount('/media', StaticFiles(directory=DATA/'images'), name='media')
app.mount('/static', StaticFiles(directory=ROOT/'web'), name='static')


@app.get('/')
def index():
    return FileResponse(ROOT/'web'/'index.html')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Create the first administrator')
    parser.add_argument('command', choices=['create-admin'])
    parser.add_argument('email')
    args = parser.parse_args()
    account = Credentials(email=args.email,password=getpass.getpass('Admin password (10+ characters): '))
    with db() as conn:
        conn.execute("INSERT INTO users(email,password,role) VALUES (?,?,'admin')", (account.email,password_hash(account.password)))
    print('Administrator created.')
