import json
items=[]
def add(kind,name,version='v1',**kw):
    items.append(dict(kind=kind,apiVersion=version,metadata=dict(name=name),**kw))
def selector(app):return dict(matchLabels=dict(app=app))
def allow(target,source=None,port=None):
    rules=[{'from':[dict(podSelector=selector(source))],'ports':[dict(port=port)]}] if source else []
    add('NetworkPolicy','ext-'+target,'networking.k8s.io/v1',spec=dict(podSelector=selector(target),policyTypes=['Ingress'],ingress=rules))
allow('hello-ai','prometheus',8000)
allow('prometheus','grafana',9090)
allow('grafana')
add('Service','ext-targets',spec=dict(clusterIP='None',selector=dict(app='hello-ai'),ports=[dict(port=8000)]))
add('ConfigMap','ext-prom',data={'prometheus.yml':"""global:
  scrape_interval: 15s
scrape_configs:
- job_name: hello-ai
  authorization:
    credentials_file: /token/token
  dns_sd_configs:
  - names: [ext-targets.hello-ai-a.svc.cluster.local]
    type: A
    port: 8000
"""})
add('ConfigMap','ext-source',data={'source.yaml':"""apiVersion: 1
datasources:
- name: Prometheus
  uid: hello
  type: prometheus
  url: http://prometheus:9090
  access: proxy
  isDefault: true
"""})
add('ConfigMap','ext-provider',data={'provider.yaml':"""apiVersion: 1
providers:
- name: Lab
  type: file
  options:
    path: /boards
"""})
panels=[dict(id=i+1,title=t,type='timeseries',datasource=dict(type='prometheus',uid='hello'),gridPos=dict(x=0,y=i*9,w=24,h=9),targets=[dict(refId='A',expr=q)]) for i,(t,q) in enumerate([('Reachable API pods','sum(up{job="hello-ai"})'),('Scraped samples per target','scrape_samples_scraped{job="hello-ai"}'),('Scrape duration in seconds','scrape_duration_seconds{job="hello-ai"}')])]
add('ConfigMap','ext-board',data={'hello.json':json.dumps(dict(title='Hello AI',uid='hello-ai',schemaVersion=39,panels=panels,refresh='15s'))})
for app,port,image,mem,paths in [('prometheus',9090,'prom/prometheus:v3.5.0','512Mi',{'ext-prom':'/config','ext-metrics':'/token'}),('grafana',3000,'grafana/grafana:12.1.0','384Mi',{'ext-source':'/etc/grafana/provisioning/datasources','ext-provider':'/etc/grafana/provisioning/dashboards','ext-board':'/boards'})]:
    c=dict(name=app,image=image,resources=dict(requests=dict(cpu='50m',memory='128Mi'),limits=dict(cpu='500m',memory=mem)),volumeMounts=[dict(name=n,mountPath=p,readOnly=True) for n,p in paths.items()])
    if port==9090:c['args']=['--config.file=/config/prometheus.yml','--storage.tsdb.path=/prometheus','--storage.tsdb.retention.time=1h','--storage.tsdb.retention.size=256MB']
    else:c['env']=[dict(name='GF_SECURITY_ADMIN_PASSWORD',valueFrom=dict(secretKeyRef=dict(name='ext-grafana',key='password'))),dict(name='GF_ANALYTICS_REPORTING_ENABLED',value='false')]
    vols=[dict(name=n,secret=dict(secretName=n)) if n=='ext-metrics' else dict(name=n,configMap=dict(name=n)) for n in paths]
    add('Deployment',app,'apps/v1',spec=dict(replicas=1,selector=selector(app),template=dict(metadata=dict(labels=dict(app=app)),spec=dict(automountServiceAccountToken=False,containers=[c],volumes=vols))))
    add('Service',app,spec=dict(selector=dict(app=app),ports=[dict(port=port)]))
print(json.dumps(dict(apiVersion='v1',kind='List',items=items)))
