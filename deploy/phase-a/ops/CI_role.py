"""Create a dedicated publisher using the exact GitHub environment subject."""
import subprocess,json,os,sys,re
os.environ.update(AWS_PROFILE='hello-ai',AWS_REGION='ap-south-1',AWS_PAGER='')
account='534545247213'
name='hello-ai-dev-phase-a-ci'
policy='phase-a-publish'
provider='arn:aws:iam::'+account+':oidc-provider/token.actions.githubusercontent.com'
def aws(*args):
    return json.loads(subprocess.check_output(['aws',*args,'--output','json']).decode().strip() or '{}')
if aws('sts','get-caller-identity')['Account']!=account:sys.exit('Wrong account')
def iam(action,*args):return aws('iam',action,'--role-name',name,*args)
if sys.argv[1]=='remove':
    tags=iam('get-role')['Role'].get('Tags',[])
    if {'Key':'Owner','Value':'HelloAI-A17'} not in tags or input('Type REMOVE CI ROLE: ')!='REMOVE CI ROLE':sys.exit('Stopped')
    if policy in iam('list-role-policies')['PolicyNames']:iam('delete-role-policy','--policy-name',policy)
    iam('delete-role')
else:
    subject=sys.argv[1]
    if not re.fullmatch(r'repo:praveendeshmane(?:@[0-9]+)?/hello-ai-lab(?:@[0-9]+)?:environment:phase-a',subject,re.I):sys.exit('Unexpected environment subject. Check GitHub OIDC settings.')
    aws('iam','get-open-id-connect-provider','--open-id-connect-provider-arn',provider)
    trust=dict(Version='2012-10-17',Statement=[dict(Effect='Allow',Principal=dict(Federated=provider),Action='sts:AssumeRoleWithWebIdentity',Condition={'StringEquals':{'token.actions.githubusercontent.com:aud':'sts.amazonaws.com','token.actions.githubusercontent.com:sub':subject}})])
    access=dict(Version='2012-10-17',Statement=[dict(Effect='Allow',Action='ecr:GetAuthorizationToken',Resource='*'),dict(Effect='Allow',Action=['ecr:'+a for a in 'GetDownloadUrlForLayer BatchGetImage BatchCheckLayerAvailability InitiateLayerUpload UploadLayerPart CompleteLayerUpload PutImage DescribeImages'.split()],Resource='arn:aws:ecr:ap-south-1:'+account+':repository/hello-ai-dev-phase-a-api')])
    print(json.dumps(trust,indent=2),json.dumps(access,indent=2))
    if input('Type CREATE CI ROLE: ')!='CREATE CI ROLE':sys.exit('Stopped')
    arn=iam('create-role','--tags','Key=Owner,Value=HelloAI-A17','--assume-role-policy-document',json.dumps(trust))['Role']['Arn']
    iam('put-role-policy','--policy-name',policy,'--policy-document',json.dumps(access))
    print('PHASE_A_ROLE',arn)
