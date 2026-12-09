"""Isolated integration checks for the mobile API. No calls to cloud accounts."""
import hashlib
import os
import secrets
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

temp=tempfile.TemporaryDirectory()
fixture=Path(temp.name)
os.environ.update(CREDENTIALS_DIRECTORY=str(fixture),CONTROL_STATE=str(fixture),CONTROL_ORIGIN='https://control.example.test')
secret=secrets.token_urlsafe(24)
(fixture/'cookie.key').write_bytes(secrets.token_bytes(48))
(fixture/'login.sha256').write_text(hashlib.sha256(secret.encode()).hexdigest())
import app as control
from catalog import DEFAULT,SMALL
import providers

class ControllerTests(unittest.TestCase):
    def setUp(self):
        control.db.execute('DELETE FROM jobs')
        self.client=control.app.test_client()
        self.headers={'Origin':providers.PUBLIC}
        res=self.client.post('/colab-control/api/login',json={'password':secret},headers=self.headers)
        self.headers['X-CSRF']=res.json['csrf']
        self.hw={'name':'Tesla T4','total':15.0,'free':14.8,'cached':[],'reclaimable':0}
        self.started=[]
        self.released=[]
        def allocate(j,update,active):update(endpoint='test-runtime',owned=True)
        def launch(j,m):self.started.append(m);return m
        def task(p,f,err):
            j=control.read(p)
            try:f(j)
            except providers.Problem as e:control.change(p,j['id'],phase=err,note=str(e))
        for target,fun in [(control,'task'),(providers,'allocate'),(providers,'probe'),(providers,'start_model'),(providers,'release')]:
            values={'task':task,'allocate':allocate,'probe':lambda j:self.hw,'start_model':launch,'release':lambda j:self.released.append(j['endpoint'])}
            obj=patch.object(target,fun,values[fun]);obj.start();self.addCleanup(obj.stop)
    def act(self,a,**kw):
        j=control.read('colab') or {}
        return self.client.post('/colab-control/api/colab/action',json={'action':a,'job':j.get('id',''),'revision':j.get('revision',0),**kw},headers=self.headers)
    def test_downgrade_and_model_gate(self):
        self.assertEqual(self.act('request',preferences=['H100','L4']).status_code,200)
        j=control.public_job(control.read('colab'));self.assertEqual(j['hw']['name'],'Tesla T4');self.assertNotIn('models',j)
        self.assertEqual(self.act('start',model='auto').status_code,409)
        self.assertEqual(self.started,[])
        self.assertEqual(self.act('accept').json['job']['phase'],'select')
        self.assertEqual(self.act('start',model=DEFAULT).status_code,409)
        self.assertEqual(self.started,[])
        self.assertEqual(self.act('start',model='auto').json['job']['phase'],'ready')
        self.assertEqual(self.started,[SMALL])
        self.assertEqual(self.act('stop',confirm=False).status_code,409)
        self.assertEqual(self.released,[])
        self.assertEqual(self.act('stop',confirm=True).json['job']['phase'],'stopped')
    def test_manual_model_and_stale_client(self):
        self.hw.update(name='NVIDIA H100',total=80,free=79)
        j=self.act('request',preferences=['H100']).json['job'];self.act('accept')
        resp=self.act('start',model=DEFAULT,revision=j['revision'])
        self.assertEqual(resp.status_code,409)
        self.assertEqual(self.act('start',model=DEFAULT).json['job']['served'],DEFAULT)
        self.assertEqual(self.started,[DEFAULT])
    def test_card_replacement_requires_new_consent(self):
        self.act('request',preferences=['L4']);self.act('accept')
        self.hw={'name':'NVIDIA L4','total':22.5,'free':21.9,'cached':[]}
        self.assertEqual(self.act('start',model=SMALL).json['job']['phase'],'confirm')
        self.assertEqual(self.started,[])
    def test_expiry_only_releases_owned_gpu(self):
        for owned in (False,True):
            control.db.execute('DELETE FROM jobs')
            j=self.act('request',preferences=['A100-80']).json['job']
            control.change('colab',j['id'],expires=time.time()-1,owned=owned)
            control.expire_pending()
            self.assertEqual(control.read('colab')['phase'],'stopped' if owned else 'paused')
        self.assertEqual(self.released,['test-runtime'])
    def test_cross_origin_and_secrets(self):
        self.assertEqual(control.app.test_client().get('/colab-control/api/state').status_code,401)
        for headers in ({'Origin':'https://example.invalid','X-CSRF':self.headers['X-CSRF']},{'Origin':providers.PUBLIC}):
            self.assertEqual(self.client.post('/colab-control/api/colab/action',json={},headers=headers).status_code,403)
        j=self.act('request',preferences=['G4']).json['job']
        self.assertNotIn('alias',j);self.assertNotIn('endpoint',j)
        self.assertEqual(self.act('dismiss').status_code,409)

class AllocationTests(unittest.TestCase):
    def test_ordered_choices_no_duplicate_vm(self):
        data={'provider':'colab','id':'fixture','alias':'test','owned':False,'endpoint':'','preferences':['G4','A100-80']}
        attempts=[]
        def cli(args,**kw):
            attempts.append(args)
            if args[args.index('--gpu')+1]=='G4':raise providers.Capacity('unavailable')
        with patch.object(providers,'assignments',side_effect=[({},0),({},0),({'test':'ep'},1)]),patch.object(providers,'colab',side_effect=cli):
            providers.allocate(data,lambda **v:data.update(v),lambda:True)
        self.assertEqual([a[a.index('--gpu')+1] for a in attempts],['G4','A100'])
        self.assertIn('--high-mem',attempts[-1]);self.assertTrue(data['owned'])
    def test_reuse_only_does_not_allocate(self):
        data={'provider':'colab','alias':'mine','reuse_only':True}
        with patch.object(providers,'assignments',return_value=({},0)),patch.object(providers,'colab') as cli:
            with self.assertRaises(providers.Problem):providers.allocate(data,lambda **kw:None,lambda:True)
            cli.assert_not_called()
    def test_recommendation_is_bounded_by_fit(self):
        from catalog import recommended
        for name,total in [('T4',15),('L4',22),('A100',40),('A100',80),('H100',80),('G4',96)]:
            hw={'name':name,'free':total-1,'total':total}
            m=recommended('colab',hw)
            self.assertTrue(any(x['id']==m and x['fits'] for x in control.choices('colab',hw)))
        self.assertIsNone(recommended('colab',{'name':'busy L4','total':22,'free':1}))

if __name__=='__main__':unittest.main()
