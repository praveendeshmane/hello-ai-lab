import base64,hashlib,io,json,os,re,runpy,secrets,subprocess as sp,sys,tarfile,tempfile,textwrap
from pathlib import Path as P
import yaml
base=P('deploy/phase-a')
remote={'guard.py': 'security/api_guard.py', 'external.yaml': 'security/external.yaml', 'tls.yaml': 'ingress/tls.yaml', 'hpa.yaml': 'autoscaling/hpa.yaml', 'monitor.py': 'monitoring/monitor.py', 'features.sh': 'scripts/features.sh', 'forward.sh': 'scripts/forward.sh', 'setup.sh': 'scripts/setup.sh', 'verify.py': 'tests/verify.py', 'documents.json': 'tests/documents.json'}
lib=runpy.run_path(str(base/'scripts/deploy.py'))
tf=['terraform','-chdir=infra/phase-a/environments/dev']
def read(*a):return sp.check_output(a).decode('utf-8-sig').strip()
def run(*a,**kw):sp.run(a,check=True,**kw)
def need(ok,msg):
    if not ok:raise SystemExit(msg)
def payload(image):
    data={n:'---\n'.join((base/p).read_text(encoding='utf-8').rstrip()+'\n' for p in paths) for n,paths in lib['files'].items()}
    for p in [base/'security/access.yaml',base/'backup/backup.sh',base/'backup/export.py',base/'scripts/retry.sh']:
        if p.is_file():data[p.name]=p.read_text(encoding='utf-8')
    for name,path in remote.items():
        data[name]=(base/path).read_text(encoding='utf-8')
    start,sep,_=data['node.sh'].partition("echo 'A12 - API and smoke test'")
    need(sep,'Installer changed')
    data['node.sh']=start.replace(' --disable metrics-server','')+'retry login\n'
    dep,svc=yaml.safe_load_all(data['api.yaml'])
    spec=dep['spec']['template']['spec']
    c=spec['containers'][0]
    config={e['name']:e['value'] for e in c.pop('env')}
    config.update(HOME='/tmp',LANGCHAIN_TRACING_V2='false',PYTHONDONTWRITEBYTECODE='1')
    c['envFrom'].append(dict(configMapRef=dict(name='ext-settings')))
    c['env']=[dict(name='EXT_'+n,valueFrom=dict(secretKeyRef=dict(name=s,key=k))) for n,s,k in [('ADMIN','phase-keys','admin'),('READER','phase-keys','reader'),('DOCS','ext-docs','password'),('METRICS','ext-metrics','token')]]
    c['image']=image
    c['command']='python -m uvicorn guard:app --app-dir /guard --host 0.0.0.0 --port 8000 --no-access-log'.split()
    c['securityContext']['readOnlyRootFilesystem']=True
    c['volumeMounts']=[dict(name='guard',mountPath='/guard',readOnly=True),dict(name='tmp',mountPath='/tmp')]
    spec.update(serviceAccountName='phase-api',volumes=[dict(name='guard',configMap=dict(name='ext-guard')),dict(name='tmp',emptyDir={'sizeLimit':'128Mi'})])
    data['api.yaml']=yaml.safe_dump_all([dict(apiVersion='v1',kind='ConfigMap',metadata=dict(name='ext-settings'),data=config),dep,svc])
    data['image']=image
    buf=io.BytesIO()
    with tarfile.open(fileobj=buf,mode='w:gz') as t:
        for n,v in data.items():
            b=v.encode();h=tarfile.TarInfo(n);h.size=len(b);t.addfile(h,io.BytesIO(b))
    return buf.getvalue()
def main():
    op=sys.argv[1]
    account=os.getenv('HELLO_ACCOUNT','')
    os.environ.update(AWS_PROFILE='hello-ai',AWS_REGION='ap-south-1',AWS_DEFAULT_REGION='ap-south-1',AWS_PAGER='')
    need(re.fullmatch('[0-9]{12}',account) and read('aws','sts','get-caller-identity','--query','Account','--output','text')==account,'Check HELLO_ACCOUNT')
    out=lambda key:read(*tf,'output','-raw',key)
    node=out('phase_a_node_id');repo=out('phase_a_registry')
    need(re.fullmatch('i-[a-f0-9]{17}',node) and repo==account+'.dkr.ecr.ap-south-1.amazonaws.com/hello-ai-dev-phase-a-api','Target mismatch')
    info=json.loads(read('aws','ec2','describe-instances','--instance-ids',node,'--output','json'))['Reservations'][0]['Instances'][0]
    need(any(t['Key']=='Name' and t['Value']=='hello-ai-dev-phase-a-node' for t in info['Tags']),'Wrong node')
    print(account,node,repo,flush=True)
    if op in ['export','plan','destroy']:
        code=(base/'ops/Finish.py').read_text()
        code=re.sub(r'\b[0-9]{12}\b',account,code)
        code=re.sub(r'i-[0-9a-f]{17}',node,code)
        exec(compile(code,'Finish.py','exec'),{'__name__':'__main__'})
        return
    need(info['State']['Name']=='running','Node stopped')
    session=['aws','ssm','start-session','--target',node]
    if op=='shell':return run(*session)
    if op=='forward':
        port=sys.argv[2];need(port in ['18080','18443','19090','13000'],'Unknown port')
        return run(*session,'--document-name','AWS-StartPortForwardingSession','--parameters',f'portNumber={port},localPortNumber={port}')
    need(op=='deploy' and input('Build, push and install on this node? Type DEPLOY ')=='DEPLOY','Cancelled')
    payload('dryrun')
    registry,name=repo.split('/')
    with tempfile.TemporaryDirectory() as tmp:
        ctx,_=lib['build_context'](P(tmp))
        tag='ext-'+secrets.token_hex(8)
        uri=repo+':'+tag
        run('docker','build','--platform','linux/amd64','-t',uri,str(ctx))
        host=read('docker','context','inspect','--format','{{.Endpoints.docker.Host}}')
        need(host.startswith(('npipe://','unix://')),'Select local Docker engine')
        env=dict(os.environ,DOCKER_CONFIG=tmp,DOCKER_HOST=host)
        env.pop('DOCKER_CONTEXT',None)
        (P(tmp)/'config.json').write_text('{"auths":{}}')
        token=sp.check_output(['aws','ecr','get-login-password']).strip()
        auth=base64.b64encode(b'AWS:'+token).decode()
        (P(tmp)/'config.json').write_text(json.dumps({'auths':{registry:{'auth':auth}}}))
        run('docker','push',uri,env=env)
        digest=read('aws','ecr','describe-images','--repository-name',name,'--image-ids','imageTag='+tag,'--query','imageDetails[0].imageDigest','--output','text')
    need(re.fullmatch('sha256:[0-9a-f]{64}',digest),'Digest missing')
    blob=payload(repo+'@'+digest)
    script="""sudo -n bash -s <<'END_EXT'
set -eu
umask 077
install -d -m700 /var/lib/hello-extended
cd /var/lib/hello-extended
base64 -d >bundle.tgz <<'DATA'
%s
DATA
echo '%s  bundle.tgz' | sha256sum -c -
tar xzf bundle.tgz
systemd-run --collect --unit=hello-extended --property=WorkingDirectory=$PWD /bin/bash setup.sh
END_EXT
"""%(textwrap.fill(base64.b64encode(blob).decode(),96),hashlib.sha256(blob).hexdigest())
    run('powershell.exe','-NoProfile','-Command','Set-Clipboard -Value ([Console]::In.ReadToEnd())',input=script.encode())
    print('Paste clipboard once at the remote $ prompt.',flush=True)
    run(*session)
if __name__=='__main__':main()
