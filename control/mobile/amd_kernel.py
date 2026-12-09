from contextlib import contextmanager
import datetime,json,time,uuid
from urllib.parse import urlsplit
import requests,websocket

@contextmanager
def kernel(notebook):
    session=notebook.session
    base=notebook.base
    create=session.post(base+'api/kernels',json={'name':'python3'},timeout=30,allow_redirects=False)
    create.raise_for_status()
    ident=create.json()['id']
    path=base+'api/kernels/'+ident
    sid=uuid.uuid4().hex
    addr=path+'/channels?session_id='+sid
    prepared=session.prepare_request(requests.Request('GET',addr))
    ws=None
    try:
        ws=websocket.create_connection('wss:'+addr.split(':',1)[1],cookie=prepared.headers.get('Cookie',''),
                    origin='https://'+urlsplit(base).netloc,timeout=15)
        def execute(code,timeout=90):
            mid=uuid.uuid4().hex
            header={'msg_id':mid,'username':'gpuass','session':sid,'date':datetime.datetime.now(datetime.timezone.utc).isoformat(),'msg_type':'execute_request','version':'5.3'}
            ws.send(json.dumps({'header':header,'parent_header':{},'metadata':{},'channel':'shell','buffers':[],
                        'content':{'code':code,'silent':False,'store_history':False,'user_expressions':{},'allow_stdin':False,'stop_on_error':True}}))
            deadline=time.monotonic()+timeout
            output=''
            while time.monotonic()<deadline:
                try:msg=json.loads(ws.recv())
                except websocket.WebSocketTimeoutException:continue
                if msg.get('parent_header',{}).get('msg_id')!=mid:continue
                typ=msg['header']['msg_type']
                if typ=='error':raise RuntimeError('AMD Notebook 执行失败：'+msg['content']['ename'])
                if typ=='stream':output=(output+msg['content']['text'])[-16000:]
                if typ=='status' and msg['content']['execution_state']=='idle':return output
            raise TimeoutError('AMD Notebook 运行超时')
        yield execute
    finally:
        if ws:ws.close()
        session.delete(path,timeout=15,allow_redirects=False)
