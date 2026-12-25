"""Optional short-lived CloudWatch test. Run through the API tunnel."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'ops'))
from cloud import *
import time,urllib.request
account=os.environ['HELLO_ACCOUNT']
os.environ.update(AWS_PROFILE='hello-ai',AWS_REGION='ap-south-1',AWS_DEFAULT_REGION='ap-south-1')
need(read('aws','sts','get-caller-identity','--query','Account','--output','text')==account,'Account mismatch')
node=read(*tf,'output','-raw','phase_a_node_id')
need(re.fullmatch('i-[a-f0-9]{17}',node),'Invalid instance')
alarm='hello-ext-'+node
group='/hello-ai/extended/'+node
def aws(*args):run('aws',*args,'--no-cli-pager')
if sys.argv[1]=='remove':
    need(input('Delete '+alarm+' and '+group+'? Type REMOVE ')=='REMOVE','Cancelled')
    aws('cloudwatch','delete-alarms','--alarm-names',alarm)
    aws('logs','delete-log-group','--log-group-name',group)
    sys.exit()
need(sys.argv[1]=='start' and input('Create chargeable logs and CPU alarm? Type WATCH ')=='WATCH','Cancelled')
aws('logs','create-log-group','--log-group-name',group)
aws('logs','put-retention-policy','--log-group-name',group,'--retention-in-days','1')
aws('logs','create-log-stream','--log-group-name',group,'--log-stream-name','probe')
aws('cloudwatch','put-metric-alarm','--alarm-name',alarm,'--namespace','AWS/EC2','--metric-name','CPUUtilization','--dimensions','Name=InstanceId,Value='+node,'--statistic','Average','--period','300','--evaluation-periods','2','--threshold','80','--comparison-operator','GreaterThanThreshold')
for i in range(5):
    try:
        with urllib.request.urlopen('http://127.0.0.1:18080/api/v1/rag/readiness',timeout=12) as r:
            state='ready' if json.load(r)['status']=='ready' else 'unready'
    except Exception:state='probe_failed'
    print(state,flush=True)
    aws('logs','put-log-events','--log-group-name',group,'--log-stream-name','probe','--log-events',f'timestamp={int(time.time()*1000)},message={state}')
    if i<4:time.sleep(15)
