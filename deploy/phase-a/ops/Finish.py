"""From repository root. export HASH | plan | destroy HASH"""
import hashlib,os,sys,re,json,subprocess,time,urllib.request,tempfile,tarfile
from pathlib import Path
os.environ.update(AWS_PROFILE='hello-ai',AWS_REGION='ap-south-1',AWS_DEFAULT_REGION='ap-south-1',AWS_PAGER='')
tf=['terraform','-chdir=infra/phase-a/environments/dev']
repo='hello-ai-dev-phase-a-api'
node='i-0161fd77c1b7f6ac8'
def need(v,message):
    if not v: raise SystemExit(message)
def read(*args):return subprocess.check_output(args).decode('utf-8-sig').strip()
def aws(*args):return json.loads(read('aws',*args,'--output','json'))
def images():
    return aws('ecr','describe-images','--repository-name',repo)['imageDetails']
def verify(data,digest):
    need(hashlib.sha256(data).hexdigest()==digest,'Backup checksum mismatch')
def main():
    mode=sys.argv[1]
    need(mode in ['export','plan','destroy'],'Choose export, plan or destroy')
    need(aws('sts','get-caller-identity')['Account']=='534545247213','Wrong account')
    need(read(*tf,'output','-raw','phase_a_node_id')==node,'Wrong instance')
    need(read(*tf,'output','-raw','phase_a_registry')=='534545247213.dkr.ecr.ap-south-1.amazonaws.com/'+repo,'Wrong repository')
    if mode!='plan':
        digest=sys.argv[2]
        need(re.fullmatch('[a-f0-9]{64}',digest),'Need SHA256 from latest restore log')
        file=Path.home()/'HelloAI-backups'/(digest+'.tgz')
    if mode=='export':
        file.parent.mkdir(exist_ok=True)
        p=subprocess.Popen(['aws','ssm','start-session','--target',node,'--document-name','AWS-StartPortForwardingSession','--parameters','portNumber=18081,localPortNumber=18181'])
        try:
            for _ in range(45):
                need(p.poll() is None,'SSM tunnel failed')
                try:
                    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open('http://127.0.0.1:18181/'+digest,timeout=10) as f:data=f.read()
                    verify(data,digest)
                    file.write_bytes(data)
                    print('Verified',file)
                    return
                except OSError:time.sleep(1)
            raise SystemExit('Export failed. Check SSM and 20 minute window.')
        finally:
            if p.poll() is None:
                if os.name=='nt':subprocess.run(['taskkill','/PID',str(p.pid),'/T','/F'])
                else:p.terminate()
        return
    if mode=='destroy':
        verify(file.read_bytes(),digest)
        with tarfile.open(file) as archive:
            for n in ['postgres.dump','mongo.jsonl','verified.txt']:need(archive.getmember(n).size>0,'Invalid backup')
    with tempfile.TemporaryDirectory() as d:
        plan=str(Path(d)/'remove.tfplan')
        subprocess.run([*tf,'plan','-destroy','-input=false','-out='+plan],check=True)
        changes=json.loads(read(*tf,'show','-json',plan))['resource_changes']
        expected=set("""module.compute.aws_instance.node module.iam.aws_iam_instance_profile.node module.iam.aws_iam_role.node module.iam.aws_iam_role_policy_attachment.ssm module.networking.aws_internet_gateway.lab module.networking.aws_route.internet module.networking.aws_route_table.private module.networking.aws_route_table.public module.networking.aws_route_table_association.private module.networking.aws_route_table_association.public module.networking.aws_subnet.private module.networking.aws_subnet.public module.networking.aws_vpc.lab module.security.aws_security_group.node module.security.aws_vpc_security_group_egress_rule.https module.ecr.aws_ecr_repository.phase_a module.ecr.aws_iam_role_policy.phase_a_pull""".split())
        managed={r['address']:r['change'] for r in changes if r['mode']=='managed'}
        extras={'module.monitoring[0].aws_cloudwatch_log_group.probe',
                'module.monitoring[0].aws_cloudwatch_log_stream.probe',
                'module.monitoring[0].aws_cloudwatch_metric_alarm.cpu'}
        if extras.intersection(managed):
            need(extras.issubset(managed),'Partial monitoring state. Inspect the plan.')
            group='/hello-ai/extended/'+node
            log,stream,cpu=[managed['module.monitoring[0].'+key]['before'] for key in
                            ['aws_cloudwatch_log_group.probe','aws_cloudwatch_log_stream.probe','aws_cloudwatch_metric_alarm.cpu']]
            need(log['name']==group and stream['log_group_name']==group and stream['name']=='probe'
                 and cpu['alarm_name']=='hello-ext-'+node and cpu['dimensions']['InstanceId']==node,'Unexpected monitoring target')
            expected.update(extras)
        need(set(managed)==expected and all(c['actions']==['delete'] for c in managed.values()),'Unexpected plan, stop for manual review')
        need(managed['module.compute.aws_instance.node']['before']['id']==node and managed['module.ecr.aws_ecr_repository.phase_a']['before']['name']==repo,'Resource mismatch')
        items=images()
        for i in items: print(i['imageDigest'],i.get('imageTags',[]))
        if mode=='plan':return
        need(input('Delete EVERY listed image, EC2 with local data, and all listed Phase A resources including any monitoring logs? Type DESTROY PHASE A: ')=='DESTROY PHASE A','Cancelled')
        pending={i['imageDigest'] for i in items}
        for _ in range(5):
            if not pending:break
            for sha in pending:
                aws('ecr','batch-delete-image','--repository-name',repo,'--image-ids','imageDigest='+sha)
            time.sleep(2)
            current={i['imageDigest'] for i in images()}
            need(current<=pending,'New images detected, stopping')
            pending=current
        need(not pending,'ECR still contains images. Terraform not applied.')
        subprocess.run([*tf,'apply',plan],check=True)
        print('Remaining Terraform state:',read(*tf,'state','list'))
        print('If configured, remove the separate CI role as documented.')
if __name__=='__main__':main()
