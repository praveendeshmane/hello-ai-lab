"""Phase A local runner. AWS CLI v2, Terraform and Rancher Desktop."""
import argparse,base64,hashlib,io,json,os,pathlib,re,shutil,subprocess,sys,tarfile,tempfile,time
P=pathlib.Path
here=P(__file__).resolve().parent
root=P.cwd()
dev=root/'infra/phase-a/environments/dev'
region='ap-south-1'
def check(ok,msg):
    if not ok: raise RuntimeError(msg)
def run(*args,capture=False,env=None,data=None):
    r=subprocess.run(list(map(str,args)),check=True,env=env,input=data,stdout=subprocess.PIPE if capture else None)
    if capture: return r.stdout.decode('utf-8-sig').strip()
def aws(*args):
    return json.loads(run('aws',*args,'--output','json','--no-cli-pager',capture=True))
def tf(*args,capture=False):
    return run('terraform',f'-chdir={dev}',*args,capture=capture)
files={
    "api.yaml": [
        "fastapi/deployment.yaml",
        "fastapi/service.yaml"
    ],
    "db.yaml": [
        "mongodb/configmap.yaml",
        "postgres/configmap.yaml",
        "postgres/pvc.yaml",
        "mongodb/pvc.yaml",
        "postgres/deployment.yaml",
        "postgres/service.yaml",
        "mongodb/deployment.yaml",
        "mongodb/service.yaml"
    ],
    "ollama.yaml": [
        "ollama/pvc.yaml",
        "ollama/deployment.yaml",
        "ollama/service.yaml"
    ],
    "node.sh": [
        "scripts/node.sh"
    ],
    "tunnel.sh": [
        "scripts/tunnel.sh"
    ],
    "smoke.py": [
        "tests/smoke.py"
    ],
    "namespace.yaml": [
        "namespace/namespace.yaml"
    ]
}
def payload(image):
    buf=io.BytesIO()
    with tarfile.open(fileobj=buf,mode='w:gz') as t:
        for filename, sources in files.items():
            blob=b'---\n'.join((here.parent/f).read_bytes().replace(b'\r\n',b'\n') for f in sources)
            entry=tarfile.TarInfo(filename);entry.size=len(blob)
            t.addfile(entry,io.BytesIO(blob))
    b64=base64.b64encode(buf.getvalue()).decode()
    check(re.fullmatch(r'[0-9]{12}\.dkr\.ecr\.ap-south-1\.amazonaws\.com/[a-z0-9-]+@sha256:[0-9a-f]{64}',image),'Unexpected image URI')
    return f"""set -eu
umask 077
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
echo '{b64}' | base64 -d | tar xz
export IMAGE='{image}'
bash node.sh
bash tunnel.sh
echo 'A8-A12 complete'
"""
def send(node,image,tmp):
    doc=dict(DocumentName="AWS-RunShellScript",InstanceIds=[node],Comment="Hello AI A8-A12",Parameters=dict(commands=[payload(image)],executionTimeout=["5400"]))
    f=tmp/'command.json';f.write_text(json.dumps(doc),encoding='ascii')
    cid=aws('ssm','send-command','--cli-input-json','file://'+f.as_posix())['Command']['CommandId']
    print('SSM command',cid,'- check Systems Manager Run Command if interrupted.',flush=True)
    prev=''
    for i in range(375):
        time.sleep(15 if i else 5)
        items=aws('ssm','list-command-invocations','--command-id',cid,'--instance-id',node)['CommandInvocations']
        if not items: continue
        status=items[0]['Status']
        if status!=prev or i%4==0: print(status,flush=True);prev=status
        if status in ['Pending','InProgress','Delayed','Cancelling']: continue
        x=aws('ssm','get-command-invocation','--command-id',cid,'--instance-id',node)
        print(x['StandardOutputContent'])
        if x['StandardErrorContent']:print(x['StandardErrorContent'][-2000:])
        check(status=='Success' and 'A8-A12 complete' in x['StandardOutputContent'],'Inspect SSM output. No automatic deletion.')
        return
    raise RuntimeError('Check SSM command status before retrying.')
def build_context(tmp):
    ctx=tmp/'ctx';ctx.mkdir()
    for f in [here.parent/'fastapi/Dockerfile',root/'requirements.txt']:
        shutil.copyfile(f,ctx/f.name)
    for f in (root/'app').rglob('*.py'):
        if '__pycache__' in f.parts: continue
        check(not f.is_symlink(),'Unexpected symlink')
        dest=ctx/f.relative_to(root);dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(f,dest)
    for mod in ['main','rag','llm','rag_merge','shared_generation','query_decomposer']:
        check((ctx/'app'/f'{mod}.py').exists(),f'Missing app/{mod}.py')
    h=hashlib.sha256()
    for f in sorted(ctx.rglob('*')):
        if f.is_file():
            h.update(f.relative_to(ctx).as_posix().encode()+b'\0'+hashlib.sha256(f.read_bytes()).digest())
    return ctx,'a-'+h.hexdigest()[:20]
def engine():
    for name in ['docker','nerdctl']:
        if not shutil.which(name):continue
        if name=='docker':
            try:
                host=run('docker','context','inspect','--format','{{.Endpoints.docker.Host}}',capture=True)
                if not os.getenv('DOCKER_HOST',host).startswith(('npipe://','unix://')):continue
            except subprocess.CalledProcessError:continue
        if subprocess.run([name,'info'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0:return name
    raise RuntimeError('Start Rancher Desktop and check docker info or nerdctl info.')
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--check',action='store_true')
    args=p.parse_args()
    os.environ.update(AWS_PROFILE='hello-ai',AWS_REGION=region,AWS_DEFAULT_REGION=region,AWS_PAGER='',AWS_CLI_OUTPUT_ENCODING='UTF-8')
    check(run('git','branch','--show-current',capture=True)=='phase-a/self-hosted-llm','Wrong Git branch')
    cli=engine()
    node=tf('output','-raw','phase_a_node_id',capture=True)
    check(re.fullmatch('i-[a-f0-9]+',node),'Missing A7 instance')
    identity=aws('sts','get-caller-identity')['Account']
    info=aws('ec2','describe-instances','--instance-ids',node)['Reservations'][0]['Instances'][0]
    check(info['State']['Name']=='running' and info['InstanceType']=='m7i-flex.large' and any(t['Key']=='Name' and t['Value']=='hello-ai-dev-phase-a-node' for t in info['Tags']),'Unexpected EC2 node')
    ssm=aws('ssm','describe-instance-information','--filters','Key=InstanceIds,Values='+node)['InstanceInformationList']
    check(ssm and ssm[0]['PingStatus']=='Online','SSM offline. Verify node role, agent and HTTPS first.')
    check((dev/'registry.tf').is_file(),'Missing environment registry module call')
    with tempfile.TemporaryDirectory() as temp:
        tmp=P(temp);ctx,tag=build_context(tmp)
        print('Target',identity,region,node,'engine',cli,'image tag',tag,flush=True)
        tf('init','-input=false','-lockfile=readonly')
        tf('validate')
        plan=tmp/'registry.tfplan'
        tf('plan','-input=false','-out='+str(plan))
        state=json.loads(tf('show','-json',plan,capture=True))
        allowed={'module.ecr.aws_ecr_repository.phase_a','module.ecr.aws_iam_role_policy.phase_a_pull'}
        for r in state.get('resource_changes',[]):
            if r['mode']!='managed' or r['change']['actions']==['no-op']:continue
            check(r['address'] in allowed and r['change']['actions']==['create'],'Unexpected change: '+r['address'])
        out=state['planned_values']['outputs']
        check(out['phase_a_node_id']['value']==node and out['aws_region']['value']==region,'Wrong Terraform target')
        if args.check:print('Preflight passed. No AWS changes.');return
        if input('Check account and plan. Type DEPLOY to create registry/pull access, publish and install on this node: ')!='DEPLOY':return
        tf('apply','-input=false',plan)
        repo=tf('output','-raw','phase_a_registry',capture=True)
        registry,short=repo.split('/',1)
        check(registry==identity+'.dkr.ecr.'+region+'.amazonaws.com' and short=='hello-ai-dev-phase-a-api','Unexpected repository')
        def digest():
            items=aws('ecr','list-images','--repository-name',short)['imageIds']
            return next((x['imageDigest'] for x in items if x.get('imageTag')==tag),None)
        sha=digest()
        if not sha:
            uri=repo+':'+tag
            run(cli,'build','--platform','linux/amd64','-t',uri,ctx)
            cfg=tmp/'auth';cfg.mkdir()
            env=dict(os.environ,DOCKER_CONFIG=str(cfg))
            if cli=='docker':
                env.pop('DOCKER_CONTEXT',None)
                env.setdefault('DOCKER_HOST',run('docker','context','inspect','--format','{{.Endpoints.docker.Host}}',capture=True))
            pwd=run('aws','ecr','get-login-password',capture=True)
            run(cli,'login','--username','AWS','--password-stdin',registry,env=env,data=(pwd+'\n').encode())
            try:run(cli,'push',uri,env=env)
            finally:subprocess.run([cli,'logout',registry],env=env)
            sha=digest()
        check(sha,'No ECR digest found')
        print('Deploying',repo+'@'+sha,flush=True)
        send(node,repo+'@'+sha,tmp)
if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1] in ('deploy','forward','shell','export','plan','destroy'):
        sys.path.insert(0,str(here.parent/'ops'))
        import cloud
        cloud.main()
        sys.exit(0)
    try:main()
    except Exception as e:sys.exit('Stopped: '+str(e))
