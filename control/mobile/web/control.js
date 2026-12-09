'use strict';
const $ = id => document.getElementById(id);
let platform='colab', state=null, csrf='', pending=false, snapshot='', selectedModel='', confirmFn=null, timer=null;
let retryCapacity=false;
const preferences={colab:[],amd:['W7900D']};
const labels={T4:'T4',L4:'L4',A100:'A100', 'A100-80':'A100 · 优先 80 GB',H100:'H100',G4:'G4',W7900D:'W7900D'};
const phases={allocating:'申请中',probing:'检测中',confirm:'待确认',select:'待选模型',launch:'启动中',ready:'已就绪',releasing:'释放中',stopped:'已结束',model_error:'模型未就绪',resource_error:'需要检查',paused:'已暂停'};
function node(tag,text,cls){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;}
function msg(text=''){$('message').textContent=text;$('message').hidden=!text;}
function fmtGpu(x){return labels[x]||x;}
async function api(path,data){
 const res=await fetch('./api/'+path,{method:data===undefined?'GET':'POST',credentials:'same-origin',cache:'no-store',
    headers:data===undefined?{}:{'Content-Type':'application/json','X-CSRF':csrf},body:data===undefined?undefined:JSON.stringify(data)});
 const val=await res.json();
 if(!res.ok){if(res.status===401 && path!=='login')screen(false);throw Error(val.error||'服务暂时无法访问');}
 return val;
}
function screen(on){$('login').hidden=on;$('console').hidden=!on;$('logout').hidden=!on;if(!on){clearInterval(timer);timer=null;state=null;snapshot='';}}
async function refresh(force=false){if(!csrf)return;const value=await api('state');const sig=JSON.stringify(value)+platform;
 state=value;if(force||sig!==snapshot){snapshot=sig;render();}}
async function guard(fn){if(pending)return;pending=true;msg();try{await fn();}catch(e){msg(e.message);}
 finally{pending=false;if(state)await refresh().catch(e=>msg(e.message));}}
function button(title,cb,cls='secondary',disabled=false){const e=node('button',title,cls);e.disabled=disabled;e.onclick=cb;return e;}
function card(title){const box=node('section',undefined,'card');box.append(node('h2',title));$('cards').append(box);return box;}
function action(a,extra={}){const p=platform,j=state.jobs[p];return guard(async()=>{await api(p+'/action',{job:j?.id||'',revision:j?.revision||0,action:a,...extra});await refresh(true);});}
function confirmRelease(retry=false){const atOpen=state.jobs[platform],onPlatform=platform;$('confirmTitle').textContent=platform==='amd'?'销毁 AMD 实例？':'释放 Colab GPU？';
 $('confirmText').textContent=(platform==='amd'?'实例和临时系统盘将被销毁。持久卷中的文件保留。':'会话将终止，运行时临时文件会丢失。')+(retry?' 随后将按原选择重新申请。':'');
 $('go').textContent=retry?'释放并重试':'确认释放';confirmFn=()=>{
 if(platform!==onPlatform||state.jobs[platform]?.id!==atOpen.id||state.jobs[platform]?.revision!==atOpen.revision){msg('实例状态已变化，请重新确认。');return;}
 return action(retry?'retry':'stop',{confirm:true});};$('confirm').showModal();}
function startForm(j){
 const c=card('选择要申请的 GPU'),choices=platform==='amd'?['W7900D']:state.gpus,list=preferences[platform];
 if(platform==='colab')c.append(node('p','可以多选。按点选顺序申请，再点一次可移除。'));
 const g=node('div',undefined,'gpu-grid');
 for(const gpu of choices){const i=list.indexOf(gpu);const btn=button((i>=0?(i+1)+' · ':'')+fmtGpu(gpu),()=>{
    if(i>=0)list.splice(i,1);else list.push(gpu);render();});btn.setAttribute('aria-pressed',String(i>=0));g.append(btn);}
 c.append(g);
 if(platform==='colab'){const row=node('label',undefined,'check');const ck=node('input');ck.type='checkbox';ck.checked=retryCapacity;ck.onchange=()=>{retryCapacity=ck.checked;};row.append(ck,document.createTextNode('容量不足时，间隔 1、3、5 分钟再试'));c.append(row);}
 const actions=node('div',undefined,'buttons');
 actions.append(button('申请 GPU',()=>action('request',{preferences:[...list],retry_capacity:retryCapacity}),'primary',!list.length||pending));
 actions.append(button('仅检测已有实例',()=>action('request',{preferences:list.length?[...list]:(platform==='amd'?['W7900D']:['T4']),reuse_only:true})));
 c.append(actions);
}
function hwPanel(j){
 const c=card(j.phase==='confirm'?'确认实际 GPU':'已选 GPU');
 c.append(node('p',(j.reuse_only?'仅检测已有实例':'申请 '+(j.preferences||[]).map(fmtGpu).join(' → '))+' · '+(j.owned?'本次新建':'复用已有实例')));
 c.append(node('strong',j.hw.name+(j.hw.architecture?' · '+j.hw.architecture:'')));
 const g=node('div',undefined,'metrics');
 for(const [title,val] of [['显存总量',j.hw.total],['当前空闲',j.hw.free]]){const e=node('div',undefined,'metric');e.append(node('small',title),node('strong',val+' GiB'));g.append(e);}
 c.append(g);if(j.phase==='confirm'){c.append(node('p',j.owned?'十分钟内未确认会释放本次新建实例。':'取消选择会保留原有实例。','foot'));
 const a=node('div',undefined,'buttons');a.append(button('接受这张 GPU',()=>action('accept'),'primary'));
 if(j.owned)a.append(button('释放并重试',()=>confirmRelease(true)),button('释放并取消',()=>confirmRelease(),'quiet'));
 else a.append(button('取消选择',()=>action('dismiss')));
 c.append(a);}
}
function models(j){
 const c=card('选择模型');const label=node('label','运行模型');label.htmlFor='model';const sel=node('select');sel.id='model';
 for(const [value,text,off] of [['','请选择模型',false],['auto','自动推荐',!j.recommend],...j.models.map(m=>[m.id,m.id+(m.fits?'':' · 显存不足'),!m.fits])]){
   const o=node('option',text);o.value=value;o.disabled=off;sel.append(o);}
 if([...sel.options].some(o=>o.value===selectedModel&&!o.disabled))sel.value=selectedModel;
 c.append(label,sel);const info=node('p','','foot'),btn=button('启动模型',()=>action('start',{model:sel.value}),'primary');
 const change=()=>{selectedModel=sel.value;btn.disabled=!sel.value;
 info.textContent=sel.value==='auto'?'本次推荐 '+(j.recommend||'无适配模型'):sel.value?'按当前选择加载，模型就绪后会验证固定 API。':'';};
 sel.onchange=change;change();c.append(info,btn);
}
function render(){
 if(!state)return;
 const j=state.jobs[platform];$('cards').replaceChildren();
 for(const b of document.querySelectorAll('[data-platform]'))b.setAttribute('aria-pressed',String(b.dataset.platform===platform));
 $('title').textContent=platform==='amd'?'AMD Radeon':'Google Colab';
 $('status').textContent=phases[j?.phase]||'待申请';
 $('note').textContent=j?.note||'申请 GPU 后，先确认实际硬件，再选择模型。';
 $('google').hidden=platform!=='colab';$('googleState').textContent=state.google?'已保存凭据':'待授权';
 let index=!j?0:j.phase==='confirm'?1:['select','launch','ready','model_error'].includes(j.phase)?2:0;
 [...$('progress').children].forEach((s,i)=>s.classList.toggle('active',i<=index));
 if(!j||['stopped','paused'].includes(j.phase)){startForm(j);return;}
 if(j.phase==='allocating'&&!j.cancelled){const c=card('云端申请');c.append(button('取消等待',()=>action('cancel_wait')));}
 if(j.hw)hwPanel(j);
 if(['select','model_error'].includes(j.phase))models(j);
 if(j.phase==='ready'){
    const c=card('API 已就绪');c.append(node('p',j.served,'mono'));if(j.verified)c.append(node('p','上次验证 '+new Date(j.verified*1000).toLocaleString(),'foot'));
    for(const route of ['rp','agent'])c.append(node('div',location.origin+(platform==='amd'?'/amd':'')+'/'+route+'/v1','mono'));
    models(j);
 }
 if(['resource_error','ready','model_error','select'].includes(j.phase)){
    const c=card('实例操作'),a=node('div',undefined,'buttons');a.append(button('重新检测',()=>action('check')));
    if(j.canRelease)a.append(button(platform==='amd'?'销毁 AMD 实例':'释放 GPU',()=>confirmRelease(),'quiet'));
    if(j.phase==='resource_error'&&!j.owned)a.append(button('返回选择',()=>action('dismiss')));
    c.append(a);
 }
}
async function enter(){screen(true);await refresh(true);clearInterval(timer);timer=setInterval(()=>{if(!pending)refresh().catch(e=>msg(e.message));},4000);}
document.querySelectorAll('[data-platform]').forEach(b=>b.onclick=()=>{platform=b.dataset.platform;selectedModel='';msg();render();});
$('loginForm').onsubmit=e=>{e.preventDefault();guard(async()=>{const a=await api('login',{password:$('password').value});$('password').value='';csrf=a.csrf;await enter();});};
$('logout').onclick=()=>guard(async()=>{await api('logout',{});csrf='';screen(false);});
$('beginGoogle').onclick=()=>guard(async()=>{const r=await api('google/begin',{});$('oauthLink').href=r.url;$('oauth').hidden=false;});
$('finishGoogle').onclick=()=>guard(async()=>{await api('google/finish',{code:$('oauthCode').value});$('oauthCode').value='';$('oauth').hidden=true;await refresh(true);});
$('back').onclick=()=>$('confirm').close();$('go').onclick=()=>{$('confirm').close();confirmFn?.();};
api('who').then(async r=>{csrf=r.csrf;if(r.auth)await enter();else screen(false);}).catch(e=>{msg(e.message);screen(false);});
