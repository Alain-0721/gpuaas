import collections
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import threading
import tempfile
import time
import uuid
from importlib import resources
from pathlib import Path

from flask import Flask, jsonify, request, session, send_from_directory
from werkzeug.exceptions import HTTPException

import providers as cloud
from catalog import GPUS, choices, recommended, CACHED
from providers import Problem

app=Flask(__name__,static_folder=None)
app.config.update(SECRET_KEY=(cloud.CRED/'cookie.key').read_bytes(),SESSION_COOKIE_NAME='gpuass_session',
    SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SECURE=True,SESSION_COOKIE_SAMESITE='Strict',
    SESSION_COOKIE_PATH='/colab-control/',PERMANENT_SESSION_LIFETIME=86400*7,MAX_CONTENT_LENGTH=8192)
lock=threading.RLock()
attempts=collections.deque(maxlen=60)
auth_flows={}
busy=set()
db=sqlite3.connect(cloud.STATE/'control.sqlite',isolation_level=None,check_same_thread=False)
db.execute('PRAGMA journal_mode=WAL')
db.execute('CREATE TABLE IF NOT EXISTS jobs (provider TEXT PRIMARY KEY, value TEXT NOT NULL)')

def read(p):
    with lock:
        row=db.execute('SELECT value FROM jobs WHERE provider=?',(p,)).fetchone()
    return json.loads(row[0]) if row else None

def save(j):
    j['revision']=j.get('revision',0)+1
    db.execute('INSERT OR REPLACE INTO jobs VALUES (?,?)',(j['provider'],json.dumps(j,ensure_ascii=False)))

def change(p,ident,**kw):
    with lock:
        j=read(p)
        if j and j['id']==ident:
            j.update(kw);save(j)
        return j

def public_job(j):
    if not j:return None
    result={k:v for k,v in j.items() if k not in ('endpoint','alias')}
    result['canRelease']=bool(j.get('endpoint'))
    if j.get('hw') and j['phase'] in ('select','launch','ready','model_error'):
        result['models']=choices(j['provider'],j['hw'])
        if j['provider']=='amd':
            result['models']=[m for m in result['models'] if m['id']!=CACHED or CACHED in j['hw']['cached']]
        result['recommend']=recommended(j['provider'],j['hw'])
    return result

def available(p,id):
    j=read(p)
    return bool(j and j['id']==id and not j.get('cancelled'))

def task(p,fn,error_phase):
    if p in busy:raise Problem('已有操作正在进行。')
    busy.add(p)
    job=read(p)
    def work():
        try:fn(job)
        except Exception as e:
            msg=str(e) if isinstance(e,Problem) else '云端操作未完成（'+type(e).__name__+'）。可重新检测当前实例。'
            change(p,job['id'],phase=error_phase,note=msg)
        finally:
            with lock:busy.discard(p)
    threading.Thread(target=work,daemon=True).start()

def acquire(job):
    p=job['provider'];id=job['id']
    def update(**kw):return change(p,id,**kw)
    delays=[0,60,180,300] if job.get('retry_capacity') and not job.get('reuse_only') and p=='colab' else [0]
    for attempt,delay in enumerate(delays):
        if delay:
            update(note=f'GPU 暂时不可用，等待 {delay//60} 分钟后重试。')
            for _ in range(delay):
                if not available(p,id):
                    update(phase='stopped',note='已取消后续申请。')
                    return
                time.sleep(1)
        try:
            cloud.allocate(job,update,lambda:available(p,id))
            break
        except cloud.Capacity:
            if attempt==len(delays)-1:raise
    current=read(p)
    if current.get('cancelled'):
        if current['owned']:release(current)
        else:update(phase='paused',note='已停止等待，原有实例保留。')
        return
    update(note='正在核对实际 GPU 和可用显存')
    hw=cloud.probe(current)
    with lock:
        current=read(p)
        if not current.get('cancelled'):
            update(hw=hw,phase='confirm',expires=int(time.time())+600,note='请确认实际分配的 GPU。')
            return
    if current['owned']:release(current)
    else:update(phase='paused',note='已停止等待，原有实例保留。')

def recheck(job):
    p=job['provider'];id=job['id']
    if job.get('endpoint') and cloud.identity(job)!=job['endpoint']:
        change(p,id,phase='stopped',endpoint='',owned=False,hw=None,model='',served='',
               note='此前的实例已结束或被替换，可重新选择 GPU。')
        return
    if not job.get('endpoint'):
        # Never create a second allocation while reconciling a previous request.
        found=cloud.identity(job)
        if not found:raise Problem('云端暂无可识别的实例，可以重新申请。')
        job=change(p,id,endpoint=found,owned=False)
    hw=cloud.probe(job)
    change(p,id,hw=hw,phase='confirm',expires=int(time.time())+600,note='已重新读取实际 GPU。')

def launch(job):
    p=job['provider'];id=job['id']
    hw=cloud.probe(job)
    if hw['name']!=job['hw']['name'] or abs(hw['total']-job['hw']['total'])>.25:
        change(p,id,phase='confirm',model='',hw=hw,expires=int(time.time())+600,note='GPU 已变化，请重新接受。')
        return
    model=job['model']
    if not any(m['id']==model and m['fits'] for m in choices(p,hw)):
        change(p,id,phase='select',hw=hw,note='可用显存已变化，请重新选模型。')
        return
    change(p,id,note='正在检查模型、加载权重并验证固定 API。首次运行可能较久。')
    real=cloud.start_model(job,model)
    change(p,id,phase='ready',served=real,hw=hw,verified=int(time.time()),note='固定 API 已返回本次真实推理回复。')

def release(job):
    cloud.release(job)
    change(job['provider'],job['id'],phase='stopped',endpoint='',owned=False,model='',served='',hw=None,note='云端已确认实例释放。')

def retry_release(job):
    cloud.release(job)
    fresh=change(job['provider'],job['id'],phase='allocating',endpoint='',owned=False,hw=None,
                 allocation_key=uuid.uuid4().hex,cancelled=False,note='原实例已释放，正在重新申请。')
    acquire(fresh)

def expire_pending():
    with lock:
        for p in ('amd','colab'):
            j=read(p)
            if j and p not in busy and j['phase']=='confirm' and j.get('expires',0)<=time.time():
                if j['owned']:
                    change(p,j['id'],phase='releasing',note='确认超时，正在释放本次新建实例。')
                    task(p,release,'resource_error')
                else:
                    change(p,j['id'],phase='paused',note='确认已超时，已保留原有实例。')

def expire_loop():
    while True:
        expire_pending()
        time.sleep(5)

@app.before_request
def protect():
    if request.method=='POST':
        if request.headers.get('Origin')!=cloud.PUBLIC or not request.is_json:
            return jsonify(error='请求来源无效。'),403
    if request.path.startswith('/colab-control/api/') and request.path not in ('/colab-control/api/login','/colab-control/api/who'):
        if not session.get('auth'):return jsonify(error='请先登录。'),401
        if request.method=='POST' and not hmac.compare_digest(str(request.headers.get('X-CSRF','')),str(session.get('csrf'))):
            return jsonify(error='页面凭据已过期，请刷新。'),403
@app.after_request
def secure(r):
    r.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer',
      'Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"})
    return r
@app.errorhandler(Problem)
def problem(e):return jsonify(error=str(e)),409
@app.errorhandler(Exception)
def error(e):
    return jsonify(error='请求无效。' if isinstance(e,(ValueError,TypeError,HTTPException)) else '操作失败，请检查服务状态。'),(e.code if isinstance(e,HTTPException) else 400 if isinstance(e,(TypeError,ValueError)) else 500)

@app.get('/colab-control/')
def page():return send_from_directory(cloud.APP/'web','index.html')
@app.get('/colab-control/assets/<name>')
def assets(name):return send_from_directory(cloud.APP/'web',name)
@app.get('/colab-control/api/who')
def who():return jsonify(auth=bool(session.get('auth')),csrf=session.get('csrf',''))
@app.post('/colab-control/api/login')
def login():
    now=time.monotonic()
    with lock:
        while attempts and attempts[0]<now-60:attempts.popleft()
        if len(attempts)>=10:return jsonify(error='尝试过多，请一分钟后再试。'),429
        val=request.json.get('password','')
        if not isinstance(val,str) or not hmac.compare_digest(hashlib.sha256(val.encode()).hexdigest(),(cloud.CRED/'login.sha256').read_text().strip()):
            attempts.append(now);return jsonify(error='管理密码不正确。'),401
        session.clear();session.permanent=True;session.update(auth=True,csrf=secrets.token_urlsafe(24))
    return who()
@app.post('/colab-control/api/logout')
def logout():session.clear();return jsonify(ok=True)

@app.get('/colab-control/api/state')
def state():
    return jsonify(jobs={p:public_job(read(p)) for p in ('colab','amd')},google=cloud.ADC.is_file(),gpus=GPUS)
@app.post('/colab-control/api/<p>/action')
def action(p):
    if p not in ('amd','colab'):return jsonify(error='未知平台'),404
    data=request.json;act=data.get('action')
    with lock:
        j=read(p)
        if data.get('job','')!=(j['id'] if j else ''):raise Problem('页面状态已更新，请刷新后重试。')
        if data.get('revision',0)!=(j.get('revision',0) if j else 0):raise Problem('云端状态已变化，请刷新后重试。')
        if p in busy:
            if act=='cancel_wait' and j and j['phase']=='allocating':
                change(p,j['id'],cancelled=True,note='正在确认最近一次申请结果；如已新建实例将释放。')
                return jsonify(job=public_job(read(p)))
            raise Problem('上一项操作正在进行，请等待。')
        if act=='request':
            if j and j['phase'] not in ('stopped','resource_error','paused'):raise Problem('请先完成当前流程。')
            if j and j.get('endpoint') and j['phase']=='resource_error':raise Problem('请先重新检测或确认释放当前实例。')
            preferences=data.get('preferences',[])
            if not isinstance(preferences,list) or not preferences or any(not isinstance(x,str) or x not in (GPUS if p=='colab' else ('W7900D',)) for x in preferences) or len(set(preferences))!=len(preferences):
                raise Problem('请选择 GPU，选中的顺序也是申请顺序。')
            id=uuid.uuid4().hex
            j={'id':id,'provider':p,'alias':'gpuass-mobile','phase':'allocating','preferences':preferences,'attempt':preferences[0],
                'endpoint':'','owned':False,'hw':None,'model':'','served':'','reuse_only':data.get('reuse_only') is True,
                'retry_capacity':data.get('retry_capacity') is True,'note':'正在查询云端资源。'}
            save(j);task(p,acquire,'resource_error')
        else:
            if not j:raise Problem('请先申请 GPU。')
            id=j['id'];phase=j['phase']
            if act=='accept' and phase=='confirm':
                if time.time()>j['expires']:raise Problem('确认窗口已过期，请重新检测。')
                change(p,id,phase='select',note='请选择模型，再点启动。')
            elif act=='start' and phase in ('select','model_error','ready'):
                opts=public_job(j);m=data.get('model')
                if m=='auto':m=opts['recommend']
                if not any(o['id']==m and o['fits'] for o in opts['models']):raise Problem('该模型不适合当前 GPU。')
                change(p,id,phase='launch',model=m,note='正在重新核对实例。');task(p,launch,'model_error')
            elif act=='check' and phase in ('confirm','resource_error','model_error','ready','paused','select'):
                change(p,id,phase='probing',note='正在读取云端实例。');task(p,recheck,'resource_error')
            elif act in ('stop','retry') and j['endpoint'] and data.get('confirm') is True:
                if act=='retry' and not j['owned']:raise Problem('请先明确释放已有实例，再重新申请。')
                change(p,id,phase='releasing',note='正在等待云端释放确认。')
                task(p,retry_release if act=='retry' else release,'resource_error')
            elif act=='dismiss' and phase in ('confirm','paused','resource_error') and not j['owned']:
                change(p,id,phase='stopped',endpoint='',hw=None,note='已取消当前选择，原有实例保留。')
            else:raise Problem('当前步骤无法执行这个操作。')
        return jsonify(job=public_job(read(p)))

@app.post('/colab-control/api/google/begin')
def begin():
    from google_auth_oauthlib.flow import InstalledAppFlow
    from colab_cli.auth import PUBLIC_SCOPES,REMOTE_REDIRECT_URI
    if not cloud.google_net():raise Problem('阿里云暂时无法连接 Google 令牌服务器。请配置服务器的 COLAB_HTTPS_PROXY 后重试。')
    config=json.loads(resources.files('colab_cli').joinpath('oauth_config.json').read_text())
    flow=InstalledAppFlow.from_client_config(config,PUBLIC_SCOPES,autogenerate_code_verifier=True)
    flow.redirect_uri=REMOTE_REDIRECT_URI
    addr,_=flow.authorization_url(prompt='consent',access_type='offline',token_usage='remote')
    with lock:
        for k in list(auth_flows):
            if auth_flows[k][0]<time.time():del auth_flows[k]
        auth_flows[session['csrf']]=(time.time()+600,flow)
    return jsonify(url=addr)

@app.post('/colab-control/api/google/finish')
def finish():
    code=request.json.get('code','').strip()
    if not 8<=len(code)<=4096:raise Problem('授权码格式不正确。')
    with lock:item=auth_flows.pop(session['csrf'],None)
    if not item or item[0]<time.time():raise Problem('授权会话已过期，请重新开始。')
    flow=item[1];flow.oauth2session.scope=None
    proxies={'https':os.environ['COLAB_HTTPS_PROXY']} if os.environ.get('COLAB_HTTPS_PROXY') else {}
    try:
        token=flow.fetch_token(code=code,timeout=20,proxies=proxies)
        creds=flow.credentials
        if not creds.refresh_token:raise ValueError('missing refresh token')
        data=json.loads(creds.to_json());data['type']='authorized_user'
        with tempfile.NamedTemporaryFile(mode='w',dir=cloud.STATE,delete=False) as f:
            json.dump(data,f);f.flush();os.fsync(f.fileno())
        os.replace(f.name,cloud.ADC)
    except Exception:raise Problem('Google 授权码交换失败，请重新授权或检查服务器网络。') from None
    return jsonify(ok=True)

if __name__=='__main__':
    from waitress import serve
    with lock:
        for p in ('colab','amd'):
            j=read(p)
            if j and j['phase'] in ('allocating','launch','probing','releasing'):
                change(p,j['id'],phase='resource_error',note='服务已重启，请先核对原有实例。')
    threading.Thread(target=expire_loop,daemon=True).start()
    serve(app,host='127.0.0.1',port=18002,threads=8,expose_tracebacks=False)
