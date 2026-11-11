import io
import json
import time
import urllib.request
import zipfile

BASE='http://127.0.0.1:8000/api'
def request(path, method='GET', data=None):
    req=urllib.request.Request(BASE+path,method=method,
        data=json.dumps(data).encode() if data is not None else None,
        headers={'Content-Type':'application/json'} if data is not None else {})
    with urllib.request.urlopen(req,timeout=90) as response:
        return json.loads(response.read())

def wait(job):
    deadline=time.monotonic()+90
    while time.monotonic()<deadline:
        state=request('/jobs/'+job['id'])
        if state['status'] in ('succeeded','failed','cancelled','interrupted'):
            assert state['status']=='succeeded',state
            return state
        time.sleep(0.2)
    raise TimeoutError('Background job did not complete')

sample=request('/examples')['rental']
p=request('/projects','POST',{'brief':sample['brief'],'mode':'sample','sample':'rental'})
pid=p['id']
wait(request(f'/projects/{pid}/analysis','POST'))
p=request(f'/projects/{pid}')
p['draft']['questions'][0]['answer']='Staff manage reservations. Customers may view only their own reservations.'
p['draft']['assumptions'][0]['status']='accepted'
p=request(f'/projects/{pid}/requirements','PUT',{'revision':p['revision'],'draft':p['draft']})
p=request(f'/projects/{pid}/requirements/confirm','POST',{'revision':p['revision']})
j=wait(request(f'/projects/{pid}/generations','POST',{'requirements_version':1}))
a=request(f'/projects/{pid}/artifacts/{j["artifact_version"]}')
assert a['valid']
request(f'/projects/{pid}/mock','POST',{'version':a['version']})
try:
    for status in ('200','409'):
        response=request(f'/projects/{pid}/mock/request','POST',{'path':'/reservations','method':'get','status':status})
        assert response['status']==int(status),response
finally:
    request(f'/projects/{pid}/mock','DELETE')
with urllib.request.urlopen(BASE+f'/projects/{pid}/artifacts/1/download') as response:
    with zipfile.ZipFile(io.BytesIO(response.read())) as z:
        assert json.loads(z.read('openapi.json'))==a['openapi']
print(json.dumps({'status':'passed','project_id':pid,'artifact_version':a['version'],
    'checks':['asynchronous analysis','confirmation','asynchronous generation','OpenAPI/Spectral',
        'Prism 200','Prism 409','mock shutdown','ZIP contents'],'browser_opened':False},indent=2))
