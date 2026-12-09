import base64
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests
from amd_kernel import kernel
from catalog import AMD, CACHED

APP=Path(__file__).resolve().parent
STATE=Path(os.environ.get('CONTROL_STATE','/var/lib/gpuaas-control'))
CRED=Path(os.environ.get('CREDENTIALS_DIRECTORY','/run/credentials/gpuaas-control.service'))
PUBLIC=os.environ['CONTROL_ORIGIN'].rstrip('/')
if not re.fullmatch(r'https://[a-zA-Z0-9.-]+(?::[0-9]+)?',PUBLIC):
    raise ValueError('CONTROL_ORIGIN must be an HTTPS origin')
COLAB=APP/'venv/bin/colab'
ADC=STATE/'google.json'
GPU_PROBE=(APP/'hardware_probe.py').read_text()
sys.path.insert(0,'/opt/amd-gpu-discovery')

class Problem(Exception):
    pass

class Capacity(Problem):
    pass

def cli_env():
    env=dict(os.environ,HOME=str(STATE),GOOGLE_APPLICATION_CREDENTIALS=str(ADC),
             COLAB_CLI_REQUEST_TIMEOUT='90',NO_COLOR='1',TERM='dumb',COLUMNS='240')
    if env.get('COLAB_HTTPS_PROXY'):
        env.update(HTTPS_PROXY=env['COLAB_HTTPS_PROXY'],HTTP_PROXY=env['COLAB_HTTPS_PROXY'])
    return env

def google_net():
    proxies={'https':os.environ['COLAB_HTTPS_PROXY']} if os.environ.get('COLAB_HTTPS_PROXY') else {}
    try:
        with requests.get('https://oauth2.googleapis.com/token',timeout=(4,6),proxies=proxies,allow_redirects=False) as r:
            return r.status_code in (400,404,405)
    except requests.RequestException:
        return False

def colab(args, *, data=None, timeout=100):
    if not ADC.is_file():raise Problem('请先完成 Google 账号授权。')
    try:
        result=subprocess.run([str(COLAB),'--auth','adc',*args],input=data or '',capture_output=True,
                              text=True,errors='replace',timeout=timeout,env=cli_env())
    except subprocess.TimeoutExpired:
        raise Problem('Colab 请求超时。请重新核对会话，避免重复申请。') from None
    if result.returncode:
        msg=(result.stderr+' '+result.stdout).lower()
        if '503' in msg or 'capacity' in msg or 'allocation refused' in msg or 'temporarily unavailable' in msg:
            raise Capacity('当前 GPU 未分配，可能是容量或会话上限。')
        if any(k in msg for k in ('invalid_grant','reauth','unauthorized','authentication','sign in')):
            raise Problem('Google 登录失效或授权不足，请重新授权。')
        if any(k in msg for k in ('gpuass_model_failed','traceback','execution failed')):
            raise Problem('Colab 模型部署失败。请查看 Notebook 的运行记录和当前 GPU 容量。')
        raise Problem('Colab CLI 未完成操作，请检查账号额度、会话状态及 Google 连通性。')
    return result.stdout

def assignments():
    out=colab(['sessions'])
    rows=re.findall(r'^\[([^\]\n]+)\]\s+(\S+)\s+\|\s+Hardware:',out,re.M)
    if not rows and 'No active sessions' not in out:
        raise Problem('无法识别官方 CLI 的会话列表，已停止申请。')
    return dict((name,endpoint) for name,endpoint in rows if name!='?'),len(rows)

def radeon():
    import discovery
    return discovery

def amd_status():
    j=radeon().rcc('instance','status')
    return str(j.get('instance_id') or ''), bool(j.get('ready')),str(j.get('phase') or j.get('status') or '')

def amd_current():
    return radeon().Notebook()

def run_amd(code,timeout=100):
    n=amd_current()
    try:
        with kernel(n) as execute:return execute(code,timeout)
    finally:n.session.close()

def parse_hw(out):
    lines=[l.split('GPUAAS_HW=',1)[1] for l in out.splitlines() if l.startswith('GPUAAS_HW=')]
    if not lines:raise Problem('无法读取真实卡型，请重新检测。')
    hw=json.loads(lines[-1])
    if not (isinstance(hw['name'],str) and 0<hw['total']<4096 and 0<=hw['free']<=hw['total']+.1):
        raise Problem('GPU 探测结果无效。')
    return hw

def identity(job):
    if job['provider']=='amd':return amd_status()[0]
    return assignments()[0].get(job['alias'],'')

def verify_identity(job):
    if not job.get('endpoint') or identity(job)!=job['endpoint']:
        raise Problem('云端实例已经变化，请重新申请并确认实际 GPU。')

def probe(job):
    verify_identity(job)
    out=run_amd(GPU_PROBE) if job['provider']=='amd' else colab(['exec','-s',job['alias'],'--timeout','80'],data=GPU_PROBE,timeout=110)
    return parse_hw(out)

def allocate(job,update,active):
    if job['provider']=='amd':
        if not active():return
        rid,ready,phase=amd_status()
        if not rid:
            if job.get('reuse_only'):raise Problem('当前没有可复用的 AMD 实例。')
            catalog=radeon().rcc('catalog','list')['items']
            environment=next((x['id'] for x in catalog if x.get('kind')=='environment' and '/rc/base@' in x['id']),None)
            pools=[x['id'] for x in catalog if x.get('kind')=='resource_pool']
            templates=[x['id'] for x in catalog if x.get('kind')=='resource_template']
            if not environment or 'one-click' not in pools or 'resource-16c55g1u' not in templates:
                raise Problem('AMD 目录没有已配置的 ROCm 环境和 GPU 规格。')
            j=radeon().rcc('instance','create','--env',environment,'--pod-type','one-click','--resource-template','resource-16c55g1u',
                           '--use-pvc','--no-ssh','--no-wait','--idempotency-key',job.get('allocation_key',job['id']))
            rid=str(j.get('instance_id') or j.get('data',{}).get('instance_id') or '')
            if not rid:raise Problem('AMD 创建结果待确认，请使用重新检测。')
            update(endpoint=rid,owned=True)
        else:
            update(endpoint=rid,owned=job.get('owned',False) and job.get('endpoint')==rid)
        for _ in range(180):
            if not active():return
            current,ready,phase=amd_status()
            if current and current!=rid:raise Problem('AMD 实例已被替换。')
            if current==rid and ready:return
            if phase in ('failed','error'):raise Problem('AMD 实例启动失败。')
            time.sleep(8)
        raise Problem('AMD 仍在排队，可稍后重新检测。')
    sessions,count=assignments()
    alias=job['alias']
    if alias in sessions:
        update(endpoint=sessions[alias],owned=bool(job['owned'] and job['endpoint']==sessions[alias]))
        return
    if count:raise Problem('账号已有其他 Colab 会话，请先在 Colab 管理该会话，避免重复占用。')
    if job.get('reuse_only'):raise Problem('当前没有可复用的控制台 Colab 会话。')
    for turn,gpu in enumerate(job['preferences']):
        if not active():return
        update(attempt=gpu,note='正在申请 '+gpu)
        args=['new','-s',alias,'--gpu',gpu.split('-')[0]]
        if gpu=='A100-80':args.append('--high-mem')
        try:
            colab(args,timeout=160)
        except Capacity:
            existing,total=assignments()
            if alias in existing:
                update(endpoint=existing[alias],owned=True)
                return
            if total or turn+1==len(job['preferences']):raise
            continue
        except Problem:
            # The VM may already exist even if the assignment reply was lost.
            tracked,_=assignments()
            if alias not in tracked:raise
            update(endpoint=tracked[alias],owned=True)
            return
        existing,_=assignments()
        if alias not in existing:raise Problem('分配结果待确认，请重新检测。')
        update(endpoint=existing[alias],owned=True)
        return

def release(job):
    verify_identity(job)
    if job['provider']=='colab':
        colab(['stop','-s',job['alias']],timeout=65)
    else:
        radeon().rcc('instance','delete','--yes')
    for _ in range(45):
        if identity(job)!=job['endpoint']:return
        time.sleep(2)
    raise Problem('云端尚未确认释放，请重新检测。')

def model_test(provider,name):
    prefix=PUBLIC+('/amd' if provider=='amd' else '')
    hdr={'Authorization':'Bearer '+(CRED/'client.key').read_text().strip()}
    def canon(n):return n.lower().removesuffix(':latest')
    models=requests.get(prefix+'/agent/v1/models',headers=hdr,timeout=18,allow_redirects=False)
    models.raise_for_status()
    real=next((i['id'] for i in models.json()['data'] if canon(i['id'])==canon(name)),None)
    if not real:raise Problem('固定入口尚未发布所选模型。')
    tag='OK'+secrets.token_hex(3).upper()
    response=requests.post(prefix+'/rp/v1/chat/completions',headers=hdr,json={'model':real,'messages':[{'role':'user','content':'Reply with exactly '+tag}],
                    'temperature':0,'max_tokens':96,'think':False,'stream':False},timeout=140,allow_redirects=False)
    response.raise_for_status()
    if tag not in (response.json()['choices'][0]['message'].get('content') or ''):raise Problem('固定入口的测试回复未通过。')
    return real

def notebook_cells(path):
    return json.loads(path.read_text(encoding='utf8'))['cells']

def await_amd_registration(job,name):
    verify_identity(job)
    n=amd_current()
    try:
        end=time.monotonic()+125
        while time.monotonic()<end:
            state=json.loads(n.read('endpoint.json',optional=True) or '{}')
            receipt=json.loads(n.read('aliyun-registration.json',optional=True) or '{}')
            if (receipt.get('registered') is True and state.get('model')==name and state.get('registration_id') and
                all(receipt.get(key)==state.get(key) for key in ('registration_id','model','public_url')) and
                radeon().timestamp(state['updated_at'])>=n.started-3):
                return
            time.sleep(4)
        raise Problem('等待本次 AMD 实例的阿里云登记回执超时。')
    finally:n.session.close()

def start_model(job,model):
    verify_identity(job)
    if job['provider']=='amd':
        filename=AMD[model][1]
        if filename is None and CACHED in job['hw'].get('cached',[]):
            n=amd_current()
            try:
                state=json.loads(n.read('endpoint.json',optional=True) or '{}')
                ack=json.loads(n.read('aliyun-registration.json',optional=True) or '{}')
                if (state.get('model')==model and ack.get('registered') is True and
                    state.get('public_url')==ack.get('public_url') and ack.get('model')==model and
                    state.get('registration_id')==ack.get('registration_id') and
                    state.get('updated_at') and radeon().timestamp(state['updated_at'])>=n.started-3):
                    try:
                        served=model_test('amd',model)
                    except (requests.RequestException, Problem):
                        pass
                    else:
                        verify_identity(job)
                        return served
            finally:n.session.close()
        cells={c['id']:''.join(c['source']) for c in notebook_cells(APP/'notebooks'/(filename or 'AMD_Radeon_Cloud_Qwen3.8-27B_Q8_0.ipynb'))}
        code='\n\n'.join(cells[k] for k in ('configure','assets','download','gateway','services','verification'))
        code+='\n'+(APP/'amd_launch.py').read_text()+'\nlaunch_selected('+repr(model)+','+str(filename is None)+')'
        out=run_amd(code,timeout=3700)
        m=re.findall(r'^GPUAAS_MODEL=(.+)$',out,re.M)
        if not m:raise Problem('AMD 模型部署未完成。')
        real=json.loads(m[-1])
        await_amd_registration(job,real)
    else:
        real=model
        filename=next((APP/'notebooks').glob('*日常主力*.ipynb'))
        ident=job['id']
        if not re.fullmatch(r'[0-9a-f]{32}',ident):raise Problem('无效的任务标识。')
        remote_name='.gpuass-input-'+ident+'.json'
        sandbox='.gpuass-'+ident
        marker='check-'+secrets.token_hex(8)
        folder='/content/'+sandbox
        prepare="from pathlib import Path\np=Path("+repr(folder)+")\np.mkdir(mode=0o700,exist_ok=True)\np.chmod(0o700)\n(p/"+repr(marker)+").touch(mode=0o600)"
        colab(['exec','-s',job['alias']],data=prepare)
        remote_path=None
        for candidate in (sandbox,'content/'+sandbox):
            try:
                listing=colab(['ls','-s',job['alias'],candidate],timeout=25)
            except Problem:
                continue
            if marker in listing:
                remote_path=candidate+'/'+remote_name
                break
        if remote_path is None:raise Problem('无法确认远程私有目录，已暂停传输。')
        payload={'model':model,'key':(CRED/'client.key').read_text().strip(),
                 'ssh':base64.b64encode((CRED/'relay-ssh').read_bytes()).decode()}
        # CLI upload history records filenames only; do not pass credentials to exec or argv.
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf8',suffix='.json') as f:
            json.dump(payload,f);f.flush()
            colab(['upload','-s',job['alias'],f.name,remote_path],timeout=60)
        try:
            # colab exec saves an output notebook next to its input. Keep both private and writable.
            notebook=json.loads(filename.read_text(encoding='utf8'))
            first=next(c for c in notebook['cells'] if c['cell_type']=='code')
            first['source']=['import os\n','os.environ["GPUASS_INPUT"] = '+repr(remote_name)+'\n',*first['source']]
            with tempfile.TemporaryDirectory(prefix='gpuass-notebook-') as directory:
                live=Path(directory)/'launch.ipynb'
                live.write_text(json.dumps(notebook,ensure_ascii=False),encoding='utf8')
                colab(['exec','-s',job['alias'],'--timeout','1800','-f',str(live)],timeout=3600)
        finally:
            try:colab(['rm','-s',job['alias'],remote_path],timeout=15)
            except (Problem,OSError):pass
    verify_identity(job)
    return model_test(job['provider'],real)
