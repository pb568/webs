import base64,hashlib,os,pathlib,tarfile,sys,subprocess
V=pathlib.Path('/runpod-volume')
if not os.path.ismount(V):
    raise RuntimeError('Missing volume')
D=V/'installation'
D.mkdir(exist_ok=True)
H='4fa9a69002a7a2c26e810f424577edd43b93cf34b7ce1a1dbccac32cf351bb07'
A='9cbe1287d97d82e36987330b45f161b8e80b2763c7331721885e1a78a2bf0182'
P=D/H
def digest(f):
    with f.open('rb') as x:
        return hashlib.file_digest(x,'sha256').hexdigest()
def handle(event):
    x=event['input']
    if x.get('action')=='install':
        i=int(x['part'])
        if i not in range(19): raise ValueError()
        if P.exists():return {'saved':i,'ready':True}
        b=base64.b64decode(x['data'],validate=True)
        if i==0 and hashlib.sha256(b).hexdigest()!=H: raise ValueError('Version mismatch')
        if i and len(b)!=min(4194304,74328442-(i-1)*4194304):raise ValueError()
        (D/str(i)).write_bytes(b)
        if i==18:
            T=D/'incoming'
            T.mkdir(exist_ok=True)
            if digest(D/'0')!=H: raise ValueError()
            with tarfile.open(D/'0') as t:t.extractall(T,filter='data')
            f=T/'studio/assets.tgz'
            with f.open('wb') as out:
                for k in range(1,19):out.write((D/str(k)).read_bytes())
            if digest(f)!=A:raise ValueError('Artwork mismatch')
            with tarfile.open(f) as t:t.extractall(T/'studio',filter='data')
            T.rename(P)
            for k in range(19):(D/str(k)).unlink(missing_ok=True)
        return {'saved':i,'ready':P.exists()}
    if not P.exists():raise RuntimeError('Install artwork first')
    sys.path.insert(0,str(P))
    import service
    return service.handler(event)
if __name__=='__main__':
    import runpod
    runpod.serverless.start({'handler':handle})
