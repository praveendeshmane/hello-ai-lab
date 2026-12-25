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
need(sys.argv[1:]==['start'],'Use start. Terraform owns creation and removal.')
expected=dict(node=node,group=group,stream='probe',alarm=alarm)
need(json.loads(read(*tf,'output','-json','phase_a_monitoring'))==expected,'Monitoring target mismatch')
need(input('Send five readiness labels to CloudWatch? Type WATCH ')=='WATCH','Cancelled')
for i in range(5):
    try:
        with urllib.request.urlopen('http://127.0.0.1:18080/api/v1/rag/readiness',timeout=12) as r:
            state='ready' if json.load(r)['status']=='ready' else 'unready'
    except Exception:state='probe_failed'
    print(state,flush=True)
    aws('logs','put-log-events','--log-group-name',group,'--log-stream-name','probe','--log-events',f'timestamp={int(time.time()*1000)},message={state}')
    if i<4:time.sleep(15)
