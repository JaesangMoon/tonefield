const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money = value => Number(value).toLocaleString('ko-KR') + '원';
const statuses = {pending:'승인 대기',approved:'승인 완료',rejected:'보완 필요',suspended:'공개 중단'};
const groups = {
  category:['옷 종류',['상의','하의','아우터','원피스']], gender:['성별',['여성','남성','공용']],
  color:['색상',[]], style:['스타일',['캐주얼','심플','스트릿','클래식','트렌디','스포티','댄디','빈티지']],
  mood:['분위기',['화사한','부드러운','차분한','내추럴','선명한','시크한','묵직한','깔끔한']],
  texture:['질감',['매트한','광택 있는','포근한','탄탄한','가벼운','거친 질감']],
  sizes:['사이즈',[]], price:['가격대',['1만 원 미만','1만 원대','2만 원대','3만 원대','4만 원 이상']]
};
const palettes = {
  '봄 웜':['#efaa8b','#edcf84','#a6bd83','#8dc9ba'],
  '여름 쿨':['#d6b6c9','#b9c5de','#b9add0','#9fc6cc'],
  '가을 웜':['#b2815b','#988c59','#9a715d','#757d55'],
  '겨울 쿨':['#ba3056','#3a50a2','#51364a','#2a3446']
};
let user = null, catalog = [], favorites = [], filters = {}, activeFilter = 'category', search = '', renderSequence = 0;
let tone = localStorage.getItem('tonefield.tone') || '';
if (!palettes[tone]) tone = '';

async function api(path, options = {}) {
  const headers = {'X-Tonefield':'1', ...options.headers};
  if (options.body && !(options.body instanceof FormData)) {
    headers['Content-Type'] = 'application/json';
    options.body = JSON.stringify(options.body);
  }
  const response = await fetch('/api'+path,{...options,headers,credentials:'same-origin'});
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : '입력값을 확인해 주세요.');
  return data;
}
let noticeTimer;
function notify(text) { $('notice').textContent = text; clearTimeout(noticeTimer); noticeTimer = setTimeout(() => $('notice').textContent = '',5000); }
function modal(body) { $('dialogBody').innerHTML = body; if (!$('dialog').open) $('dialog').showModal(); }
$('closeDialog').addEventListener('click', () => $('dialog').close());
function swatch(hex) { return '<i class="swatch" style="background:'+esc(hex)+'" aria-hidden="true"></i>'; }
function nav() {
  $('nav').innerHTML = '<a href="#home">옷 찾기</a><a href="#favorites">찜한 옷</a>' +
    (user?.role === 'owner' ? '<a href="#owner">내 매장</a>' : '') +
    (user?.role === 'admin' ? '<a href="#admin">매장 관리</a>' : '') +
    (user ? '<button data-action="logout">로그아웃</button>' : '<a href="#login">로그인 / 가입</a>');
}
function card(p, edit = false) {
  return '<article class="card"><a href="#'+(edit ? 'edit/' : 'product/')+p.id+'"><img loading="lazy" src="'+esc(p.image_url)+'" alt="'+esc(p.name)+'"><h3>'+esc(p.name)+'</h3></a><small>'+esc(p.store_name)+' · '+esc(p.gender)+'</small><strong>'+money(p.price)+'</strong><div class="row">'+swatch(p.color_hex)+'<small>'+esc(p.color)+' · '+esc(p.texture)+'</small></div>'+(edit ? '<p class="stock">재고 '+p.stock+' · '+(p.active ? '공개 설정':'숨김')+'</p><a class="badge" href="#edit/'+p.id+'">수정</a>' : '')+'</article>';
}
function empty(text) { return '<div class="empty">'+text+'</div>'; }
function distance(p) {
  if (!tone) return 0;
  const rgb = hex => [1,3,5].map(i => parseInt(hex.slice(i,i+2),16));
  const source = rgb(p.color_hex);
  return Math.min(...palettes[tone].map(c => rgb(c).reduce((sum,n,i) => sum+(n-source[i])**2,0)));
}
function filtered() {
  return catalog.filter(p => (!search || [p.name,p.store_name,p.color,p.style,p.mood].join(' ').toLowerCase().includes(search.toLowerCase())) &&
    Object.entries(filters).every(([key,values]) => {
      if (!values.length) return true;
      if (key === 'sizes') return p.sizes.split(/[\s,/]+/).some(size => values.includes(size));
      if (key === 'price') return values.includes(groups.price[1][Math.min(4,Math.floor(p.price/10000))]);
      return values.includes(p[key]);
    }))
    .sort((a,b) => distance(a)-distance(b));
}
function filterArea() {
  const entries = Object.entries(groups);
  $('filterTabs').innerHTML = entries.map(([key,[label]]) => '<button data-action="tab" data-key="'+key+'" aria-pressed="'+(activeFilter === key)+'">'+label+(filters[key]?.length ? ' · '+filters[key].length:'')+'</button>').join('');
  $('selected').innerHTML = Object.entries(filters).flatMap(([key,values]) => values.map(value => '<button data-action="filter" data-key="'+key+'" data-value="'+esc(value)+'">'+groups[key][0]+' · '+esc(value)+' ×</button>')).join('');
  $('filterOptions').innerHTML = groups[activeFilter][1].map(value => '<button data-action="filter" data-key="'+activeFilter+'" data-value="'+esc(value)+'" aria-pressed="'+!!filters[activeFilter]?.includes(value)+'">'+(activeFilter === 'color' ? swatch(catalog.find(p => p.color===value).color_hex):'')+esc(value)+'</button>').join('') || '<small>등록된 색상이 없습니다.</small>';
  const items = filtered();
  $('resultCount').textContent = items.length+'개의 옷';
  $('results').innerHTML = items.length ? '<div class="grid">'+items.map(p => card(p)).join('')+'</div>' : empty(catalog.length ? '선택한 조건에 맞는 옷이 없습니다. 다른 색이나 스타일을 골라보세요.' : '홍대의 옷가게를 기다리고 있어요.<br>매장 등록과 승인이 완료되면 이곳에서 옷을 만나볼 수 있습니다.<br><a href="#register">점주로 매장 등록 시작하기 →</a>');
}
function home() {
  return `<section class="hero landing-hero">
    <div class="hero-copy">
      <div class="eyebrow">HONGDAE / FIND YOUR COLOR</div>
      <h1>내 <em>퍼스널컬러</em>에 맞는 옷,<br>홍대에서 빠르게.</h1>
      <div class="problem-note">
        <p><span class="explain-label">고민</span><strong>내 색에 맞는 옷, 어느 매장에 있을까요?</strong></p>
        <p><span class="explain-label">이유</span>가게마다 상품·색상·재고 정보가 흩어져 있어,<br class="desktop-break">직접 돌아다니기 전에는 비교하기 어려워요.</p>
      </div>
      <p class="solution-line">톤필드에서 <strong>내 색의 옷을 먼저 고르고,</strong><br>그 옷이 있는 매장으로 향하세요.</p>
      <button class="primary" data-action="tone">${tone ? esc(tone)+' · 컬러 바꾸기' : '내 컬러로 옷 찾기'} →</button>
      ${tone ? '<p><small>상품의 등록 색상과 계절 팔레트가 가까운 순서로 보여드려요.</small></p>' : ''}
    </div>
    <figure class="journey">
      <img src="/static/shopping-journey.svg" alt="가게마다 상품 정보를 몰라 여러 매장을 돌아다니는 과정과, 톤필드에서 색상과 옷을 확인한 뒤 매장을 선택하는 과정을 비교한 그림" width="560" height="360">
      <figcaption>방문 전에 색과 상품을 확인하면, 찾아갈 매장이 보여요.</figcaption>
    </figure>
  </section>
  <div class="between"><h2>홍대거리 옷장</h2><span id="resultCount"></span></div>
  <input id="search" class="search" type="search" aria-label="상품과 매장 검색" placeholder="상품, 매장, 색상 검색" value="${esc(search)}">
  <div class="tabs" id="filterTabs" aria-label="필터 카테고리"></div>
  <div class="selections" id="selected"></div><div class="options" id="filterOptions"></div>
  <button data-action="reset">필터 초기화</button><div id="results"></div>`;
}
function field(name,label,value='',type='text',required=true) {
  return '<label>'+label+'<input name="'+name+'" type="'+type+'" value="'+esc(value)+'" '+(required?'required':'')+(name==='password'?' minlength="10" maxlength="128" autocomplete="current-password"':'')+(type==='number'?' min="0" step="1"':'')+'></label>';
}
function select(name,label,values,value) { return '<label>'+label+'<select name="'+name+'">'+values.map(v => '<option '+(v===value?'selected':'')+'>'+esc(v)+'</option>').join('')+'</select></label>'; }
function authForm(register=false) {
  return '<section class="account panel"><div class="eyebrow">WELCOME TO TONEFIELD</div><h1>'+(register?'회원가입':'다시 만나 반가워요')+'</h1><form id="authForm" data-register="'+register+'">'+field('email','이메일','','email')+field('password','비밀번호 · 10자 이상','','password')+(register?'<label>이용 유형<select name="role"><option value="customer">손님 · 옷과 매장 둘러보기</option><option value="owner">점주 · 매장과 상품 관리하기</option></select></label>':'')+'<p class="error" role="alert"></p><button class="primary">'+(register?'가입하기':'로그인')+'</button></form><p><a href="#'+(register?'login':'register')+'">'+(register?'이미 계정이 있어요':'처음이세요? 회원가입')+'</a></p></section>';
}
function storeForm(store) {
  const s=store||{};
  return '<h1>내 매장</h1><div class="panel"><h2>매장 정보</h2>'+(s.status?'<p class="status-'+s.status+'">'+statuses[s.status]+'</p><p>'+esc(s.note)+'</p>':'')+'<p class="muted">매장 정보를 저장하면 관리자가 확인합니다. 승인 후 판매 중인 상품이 공개됩니다. 정보를 변경하면 재검토가 진행됩니다.</p><form id="storeForm"><div class="formgrid">'+field('name','매장명',s.name)+field('phone','매장 전화번호',s.phone,'tel')+field('address','도로명 주소 · 층수 포함',s.address)+field('hours','영업시간 · 휴무일',s.hours)+'</div><label>매장 소개<textarea name="description" maxlength="2000">'+esc(s.description)+'</textarea></label><p class="error" role="alert"></p><button class="primary">매장 정보 저장 · 승인 요청</button></form></div><div class="between"><h2>등록한 상품</h2>'+(s.id?'<a class="badge" href="#new">+ 상품 등록</a>':'')+'</div><div id="ownerProducts"></div>';
}
function productForm(p={}) {
  return '<section class="product-edit"><a href="#owner">← 내 매장</a><h1>'+(p.id?'상품 수정':'상품 등록')+'</h1><form id="productForm" class="panel" data-id="'+(p.id||'')+'" data-image="'+esc(p.image_id||'')+'"><p>직접 촬영했거나 사용 권한이 있는 실제 상품 사진을 올려 주세요.</p><label>상품 사진 · 최대 8MB<input type="file" name="photo" accept="image/jpeg,image/png,image/webp" '+(p.id?'':'required')+'></label>'+(p.id?'<img src="'+esc(p.image_url)+'" width="130" alt="현재 상품 사진">':'')+'<div class="formgrid">'+field('name','상품명',p.name)+field('price','가격 (원)',p.price,'number')+select('category','옷 종류',groups.category[1],p.category)+select('gender','성별',groups.gender[1],p.gender)+field('color','색상 이름',p.color)+field('color_hex','색상 견본',p.color_hex||'#b7c2b0','color')+select('style','스타일',groups.style[1],p.style)+select('mood','분위기',groups.mood[1],p.mood)+select('texture','질감',groups.texture[1],p.texture)+field('sizes','사이즈 · 예 S M L',p.sizes)+field('stock','판매 가능 수량',p.stock??0,'number')+'</div><label>상품 설명<textarea name="description" maxlength="3000">'+esc(p.description)+'</textarea></label><label><input name="active" type="checkbox" '+(p.active!==0?'checked':'')+'>상품 공개 · 수량 0이면 목록에서 자동으로 숨겨집니다.</label><p class="error" role="alert"></p><button class="primary">상품 저장</button>'+(p.id?'<button class="danger" type="button" data-action="delete" data-id="'+p.id+'">상품 삭제</button>':'')+'</form></section>';
}
function detail(p) {
  const saved = favorites.some(f => f.id===p.id);
  const map = 'https://map.naver.com/p/search/'+encodeURIComponent(p.address+' '+p.store_name);
  return '<a href="#home">← 옷 찾기</a><section class="detail panel"><img src="'+esc(p.image_url)+'" alt="'+esc(p.name)+'"><div><div class="eyebrow">'+esc(p.store_name)+'</div><h1>'+esc(p.name)+'</h1><h2>'+money(p.price)+'</h2><div class="row">'+swatch(p.color_hex)+esc(p.color)+'</div><p>'+esc([p.gender,p.style,p.mood,p.texture].join(' · '))+'</p><p>사이즈 '+esc(p.sizes)+'</p><p class="subtitle">'+esc(p.description)+'</p><p class="muted">등록 재고 '+p.stock+'개 · 업데이트 '+new Date(p.updated_at*1000).toLocaleString('ko-KR')+'<br>방문 전 매장에 현재 재고를 확인해 주세요.</p><button data-action="favorite" data-id="'+p.id+'" data-saved="'+saved+'">'+(saved?'♥ 찜 해제':'♡ 찜하기')+'</button><hr><h2>'+esc(p.store_name)+'</h2><p>'+esc(p.address)+'</p><p class="subtitle">'+esc(p.hours)+'</p><div class="row"><a data-contact="'+p.id+'" class="primary badge" href="'+map+'" target="_blank" rel="noopener noreferrer">지도에서 매장 찾기 ↗</a><a data-contact="'+p.id+'" class="badge" href="tel:'+esc(p.phone.replace(/[^+0-9]/g,''))+'">매장 전화</a></div></div></section>';
}
function adminView(stores) {
  return '<div class="eyebrow">ADMINISTRATION</div><h1>매장 승인 관리</h1><section class="panel"><h2>방문 연결 지표</h2><p>공개 상품을 열람한 로그인 손님 계정을 기준으로, 같은 기간에 지도·전화 링크를 누른 계정 수를 집계합니다. 날짜는 한국시간 기준입니다.</p><form id="metricsForm"><div class="formgrid">'+field('start','시작일','','date')+field('end','종료일 · 해당 날짜 포함','','date')+'</div><p class="error" role="alert"></p><button class="primary">공유용 집계 CSV 다운로드</button></form></section><p>주소, 연락처와 실제 운영 여부를 확인한 뒤 승인해 주세요.</p>'+ (stores.map(s => '<section class="panel"><div class="between"><h2>'+esc(s.name)+'</h2><span class="status-'+s.status+'">'+statuses[s.status]+'</span></div><p>'+esc(s.email)+' · '+esc(s.phone)+'</p><p>'+esc(s.address)+'</p><p>'+esc(s.hours)+'</p><p class="subtitle">'+esc(s.description)+'</p><form class="reviewForm" data-id="'+s.id+'"><label>검토 결과<select name="status"><option value="approved">승인</option><option value="rejected">보완 요청</option><option value="suspended">공개 중단</option></select></label><label>점주에게 전달할 검토 사유<textarea name="note" required maxlength="1000">'+esc(s.note)+'</textarea></label><p class="error" role="alert"></p><button class="primary">검토 결과 저장</button></form></section>').join('') || empty('등록된 매장이 없습니다.'));
}
async function render() {
  const sequence = ++renderSequence;
  const [route,id] = (location.hash.slice(1)||'home').split('/');
  nav();
  $('main').innerHTML = '<p class="empty">불러오는 중입니다.</p>';
  try {
    let html;
    if (route === 'login' || route === 'register') html=authForm(route==='register');
    else if (route === 'owner') {
      if (user?.role !== 'owner') throw new Error('점주 계정으로 로그인해 주세요.');
      const [store,items] = await Promise.all([api('/owner/store'),api('/owner/products')]);
      html=storeForm(store);
      if (sequence !== renderSequence) return;
      $('main').innerHTML=html;
      $('ownerProducts').innerHTML=items.length?'<div class="grid">'+items.map(p => card(p,true)).join('')+'</div>':empty('등록한 상품이 없습니다.');
      return;
    } else if (route==='new' || route==='edit') {
      if (user?.role!=='owner') throw new Error('점주 계정으로 로그인해 주세요.');
      const p=route==='edit'?(await api('/owner/products')).find(p=>p.id===Number(id)):{};
      if (!p) throw new Error('상품을 찾을 수 없습니다.');
      html=productForm(p);
    } else if (route==='admin') html=adminView(await api('/admin/stores'));
    else if (route==='favorites') {
      if (!user) html=authForm();
      else { favorites=await api('/favorites'); html='<h1>찜한 옷</h1>'+(favorites.length?'<div class="grid">'+favorites.map(p=>card(p)).join('')+'</div>':empty('마음에 드는 옷을 찜해 보세요.')); }
    } else if (route==='product') {
      const p=await api('/products/'+encodeURIComponent(id));
      if (user) favorites=await api('/favorites');
      html=detail(p);
    } else {
      catalog=await api('/products');
      groups.color[1]=[...new Set(catalog.map(p=>p.color))];
      groups.sizes[1]=[...new Set(catalog.flatMap(p=>p.sizes.split(/[\s,/]+/).filter(Boolean)))];
      html=home();
    }
    if (sequence!==renderSequence) return;
    $('main').innerHTML=html;
    if ($('filterTabs')) filterArea();
    if ($('filterTabs') && catalog.length && user?.role==='customer') {
      await recordMeasurement('catalog_view');
    }
  } catch(error) {
    if (sequence===renderSequence) $('main').innerHTML=empty(esc(error.message)+'<br><a href="#login">로그인</a> · <a href="#home">홈으로</a>');
  }
}
document.addEventListener('input', e => { if(e.target.id==='search') { search=e.target.value; filterArea(); } });
async function recordMeasurement(event, productId=null) {
  if (user?.role !== 'customer') return;
  try { await api('/measurements',{method:'POST',body:{event,product_id:productId},keepalive:true}); }
  catch (error) { console.warn('Measurement failed:',error.message); }
}
document.addEventListener('click',async e => {
  const contact=e.target.closest('[data-contact]');
  if (contact) recordMeasurement('store_contact',Number(contact.dataset.contact));
  const button=e.target.closest('[data-action]'); if(!button) return;
  const {action,key,value,id,saved}=button.dataset;
  try {
    if(action==='tab'){activeFilter=key;filterArea();}
    if(action==='filter'){const values=filters[key]||[];filters[key]=values.includes(value)?values.filter(v=>v!==value):[...values,value];filterArea();}
    if(action==='reset'){filters={};filterArea();}
    if(action==='logout'){await api('/logout',{method:'POST'});user=null;favorites=[];location.hash='home';await render();}
    if(action==='tone') modal('<h2>내 컬러 선택하기</h2><p>알고 있는 퍼스널컬러를 골라 주세요.</p><div class="options">'+Object.entries(palettes).map(([name,colors])=>'<button data-action="chooseTone" data-value="'+name+'">'+name+'<span>'+colors.map(swatch).join('')+'</span></button>').join('')+'</div><button data-action="chooseTone" data-value="">잘 모르겠어요 · 모든 색 보기</button>');
    if(action==='chooseTone'){tone=value;localStorage.setItem('tonefield.tone',tone);$('dialog').close();await render();}
    if(action==='favorite'){
      if(!user){location.hash='login';return;}
      await api('/favorites/'+id,{method:saved==='true'?'DELETE':'PUT'});await render();
    }
    if(action==='delete' && confirm('이 상품을 삭제할까요?')){await api('/owner/products/'+id,{method:'DELETE'});location.hash='owner';}
  }catch(error){notify(error.message);}
});
document.addEventListener('submit',async e => {
  e.preventDefault(); const form=e.target, data=Object.fromEntries(new FormData(form));
  const button=form.querySelector('button[type=submit],button.primary'), error=form.querySelector('.error');
  if(button.disabled) return;
  button.disabled=true;error.textContent='';
  try {
    if(form.id==='metricsForm') {
      const start=Date.parse(data.start+'T00:00:00+09:00')/1000;
      const end=Date.parse(data.end+'T00:00:00+09:00')/1000+86400;
      if (!Number.isFinite(start) || !Number.isFinite(end) || end<=start) throw new Error('날짜 범위를 확인해 주세요.');
      const response=await fetch('/api/admin/metrics.csv?'+new URLSearchParams({start,end}),{credentials:'same-origin'});
      if (!response.ok) throw new Error('집계를 내려받지 못했습니다. 로그인 상태를 확인해 주세요.');
      const url=URL.createObjectURL(await response.blob());
      const link=document.createElement('a');link.href=url;link.download='tonefield-metrics.csv';link.click();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
    } else if(form.id==='authForm'){
      user=await api(form.dataset.register==='true'?'/register':'/login',{method:'POST',body:data});
      location.hash=user.role==='owner'?'owner':user.role==='admin'?'admin':'home';
    } else if(form.id==='storeForm') {
      await api('/owner/store',{method:'PUT',body:data});notify('매장 정보를 저장했습니다. 관리자 검토를 기다려 주세요.');await render();
    } else if(form.id==='productForm') {
      let imageId=form.dataset.image;
      if(data.photo.size){const upload=new FormData();upload.append('file',data.photo);imageId=(await api('/owner/images',{method:'POST',body:upload})).id;form.dataset.image=imageId;}
      delete data.photo;data.image_id=imageId;data.price=Number(data.price);data.stock=Number(data.stock);data.active=form.elements.active.checked;
      await api('/owner/products'+(form.dataset.id?'/'+form.dataset.id:''),{method:form.dataset.id?'PUT':'POST',body:data});
      notify('상품을 저장했습니다.');location.hash='owner';
    } else if(form.classList.contains('reviewForm')) {
      await api('/admin/stores/'+form.dataset.id,{method:'PATCH',body:data});notify('검토 결과를 저장했습니다.');await render();
    }
  }catch(err){error.textContent=err.message;}finally{button.disabled=false;}
});
window.addEventListener('hashchange',()=>{ $('dialog').close();render();window.scrollTo(0,0); });
(async()=>{try{user=await api('/me');}catch{}await render();})();
