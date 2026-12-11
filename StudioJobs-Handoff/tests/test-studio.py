import sys,types,tempfile,pathlib,uuid,base64,time
sys.path.insert(0,'renderer')
sys.modules['runpod']=types.SimpleNamespace()
sys.modules['anthropic']=types.SimpleNamespace(Anthropic=None)
import service as s
with tempfile.TemporaryDirectory() as t:
 s.root=pathlib.Path(t)/'jobs'
 jid=str(uuid.uuid4())
 def act(a,**kw):return s.handler({'input':dict(id=jid,action=a,**kw)})
 assert act('audio',index=0,data='YWJj')['saved']==0
 def quote(job):
  s.update(job,'Choose a render',options={'fast':{'quoted_at':int(time.time()*1000)}})
 s.prepare=quote
 q=act('plan',parts=1)['options']['fast']['quoted_at']
 calls=[]
 def render(job):
  calls.append(job)
  assert (job/'vo_upload.wav').read_bytes()==b'abc'
  (job/'final.mp4').write_bytes(b'123')
  s.update(job,'Ready')
 s.render=render
 act('approve',mode='fast',quoted_at=0)
 assert not calls
 for i in range(2):act('approve',mode='fast',quoted_at=q)
 assert len(calls)==1 and act('video',offset=0)['data']=='MTIz'
 print('Worker mock passed')
