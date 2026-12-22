"""Check migration from forced strict legacy reference projects, and Auto completion UI."""
from pathlib import Path
import json,sys,os
root=Path(__file__).resolve().parents[1];os.chdir(root);sys.path[:0]=[str(root),str(root/'tests')]
from unittest.mock import patch
from playwright.sync_api import sync_playwright
from test_review_dialog721 import ReviewDialogTests
import studio_server as server
x=ReviewDialogTests();x.setUp()
settings=server.state(x.p)['settings'];settings['review_policy']='manual';settings.pop('review_policy_version',None);settings['strict']=True
server.update(x.p,size='fixture',stage='Có kịch bản',updated=1,settings=settings)
html=Path('web/index.html').read_text();js=Path('web/studio.js').read_text();css=Path('web/studio.css').read_text()
html=html.replace('<link rel="stylesheet" href="/web/studio.css?v=722" />','<style>'+css+'</style>')
bridge_js='''<script>window.fetch=async function(url,init={}){const r=await window.apiBridge(String(url),init.method||'GET',typeof init.body==='string'?init.body:null);return new Response(r.body,{status:r.status,headers:{'Content-Type':r.type||'application/json'}});};window.confirm=()=>true;window.scrollTo=()=>{};</script>'''
html=html.replace('<script src="/web/studio.js?v=723"></script>',bridge_js+'<script>'+js+'</script>');requests=[]
def bridge(url,method,body):
    requests.append((url,method,body))
    if url=='/api/run/auto':
        opts=json.loads(body);assert opts['resume'] and opts['ids']==[x.pid] and opts['review_policy']=='automatic' and opts['review_policy_version']==23 and opts['strict'] is False,opts
        return dict(body='{"detail":"AUTO_RESUME_REQUEST_CONFIRMED"}',status=400)
    if url=='/api/system/deps':return dict(body='{"items":[]}',status=200)
    if url.startswith('/api/'):
        r=x.client.request(method,url,content=body,headers={'content-type':'application/json'} if body else {});return dict(body=r.text,status=r.status_code,type=r.headers.get('content-type','application/json'))
    return dict(body='{}',status=404)
try:
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None),args=['--no-sandbox','--disable-dev-shm-usage']);page=browser.new_page(viewport={'width':1280,'height':900});errors=[];page.on('pageerror',lambda error:errors.append(str(error)));page.expose_function('apiBridge',bridge);page.set_content(html,wait_until='domcontentloaded');page.wait_for_function('typeof data !== "undefined" && data && data.projects && typeof reviewPanels !== "undefined"',timeout=10000)
  page.evaluate('(id)=>{queue=[data.projects.find(p=>p.id===id)];return openProject(id,true)}',x.pid)
  assert not page.locator('#strict').is_checked() and page.locator('#strict').is_enabled()
  assert page.locator('#edit_profile option:checked').inner_text()=='Mẫu review anime TikTok'
  assert page.evaluate('settings().duration')==0
  assert page.evaluate('settings().review_policy_version')==23
  page.evaluate('()=>{$("writer_key").value="mock-only";$("resumeJob").click()}');page.wait_for_function('document.querySelector("#error").textContent.includes("AUTO_RESUME_REQUEST_CONFIRMED")',timeout=10000)
  assert not page.locator('#manualReviewModal').evaluate('x=>x.open')
  assert any(url=='/api/run/auto' for url,_,_ in requests)
  page.evaluate('()=>{showDoneModal({action:"auto"},{name:"Test",message:"Đã xuất"},{film:"Test_nhap.mp4",draft:true,automatic_review:true,hint:"Đã xuất bản nháp; không cần duyệt từng cảnh"})}')
  assert page.locator('#doneReviewBox').evaluate('x=>x.hidden');assert 'Đã xuất bản nháp' in page.locator('#doneTag').inner_text();page.locator('#doneClose').click()
  page.evaluate('()=>{$("strict").checked=true}');assert page.evaluate('settings().review_policy')=='manual';page.evaluate('()=>{$("resumeJob").click()}');assert page.locator('#manualReviewModal').evaluate('x=>x.open');page.locator('#mrClose').click()
  assert not errors,errors;print('CHROMIUM PASS: old forced strict migrated to Auto, resume sends automatic policy, no forced approval modal, draft completion shown, manual mode still opens review, no JS page errors');browser.close()
finally:x.doCleanups()
