"""Generate reproducible n8n workflow export JSON."""
import json,uuid
from pathlib import Path
out=Path(__file__).resolve().parents[1]/'workflows'
def node(name,kind,params,pos,version=1,**extra):return dict(name=name,id=str(uuid.uuid5(uuid.NAMESPACE_URL,name+str(params))),type='n8n-nodes-base.'+kind,typeVersion=version,parameters=params,position=pos,**extra)
def http(name,method,path,x,y,body=None,retry=True):
    p={"method":method,"url":"="+path if path.startswith("{{") else "http://api:8000"+path,"sendHeaders":True,"headerParameters":{"parameters":[{"name":"X-App-Token","value":"={{ $env.APP_TOKEN }}"}]},"options":{"timeout":60000}}
    if body is not None:p.update(sendBody=True,specifyBody="json",jsonBody=body)
    return node(name,"httpRequest",p,[x,y],4.2,**({"retryOnFail":True,"maxTries":3,"waitBetweenTries":2000} if retry else {}))
def workflow(filename,name,nodes,edges):
    connections={}
    for a,b in edges:connections.setdefault(a,{"main":[[]]})["main"][0].append({"node":b,"type":"main","index":0})
    d=dict(name=name,nodes=nodes,connections=connections,settings={"executionOrder":"v1"},active=False,pinData={},tags=[])
    (out/filename).write_text(json.dumps(d,indent=2)+"\n")
manual=node("Run manually","manualTrigger",{},[0,0])
schedule=node("Every six hours","scheduleTrigger",{"rule":{"interval":[{"field":"hours","hoursInterval":6}]}},[0,200],1.2)
fetch=http("Discover and prepare","POST","/discover",280,100,retry=False)
workflow("01-discovery.json","CareerFlow · Discover jobs", [manual,schedule,fetch],[(manual["name"],fetch["name"]),(schedule["name"],fetch["name"])])
trig=node("Weekly review queue","scheduleTrigger",{"rule":{"interval":[{"field":"days","daysInterval":1,"triggerAtHour":9}]}},[0,200],1.2)
queue=http("Get due follow-ups","GET","/followups",280,100)
workflow("02-followups.json","CareerFlow · Follow-up queue",[manual,trig,queue],[(manual["name"],queue["name"]),(trig["name"],queue["name"])])
metrics=http("Pipeline metrics","GET","/metrics",280,100)
workflow("03-monitoring.json","CareerFlow · Monitor pipeline",[manual,metrics],[(manual["name"],metrics["name"])])
# A local operator opens the dashboard to approve and send. This separate n8n workflow
# accepts an operator-supplied job id via editable Set node, not an external webhook.
setnode=node("Select approved job ID","set",{"assignments":{"assignments":[{"id":"job-id","name":"job_id","value":"","type":"string"}]},"options":{}},[220,0],3.4)
guard=node("Validate explicit selection","code",{"jsCode":"const id=$json.job_id; if(!/^[a-f0-9]{32}$/.test(id)) throw new Error('Enter approved job id in Select approved job ID'); return [{json:{job_id:id}}];"},[440,0],2)
send=http("Dispatch once","POST","{{ 'http://api:8000/jobs/' + $json.job_id + '/send' }}",660,0,retry=False)
workflow("04-approved-dispatch.json","CareerFlow · Dispatch approved application",[manual,setnode,guard,send],[(manual["name"],setnode["name"]),(setnode["name"],guard["name"]),(guard["name"],send["name"])])
