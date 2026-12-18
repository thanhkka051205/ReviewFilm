from pathlib import Path
import json,sys,os
root=Path(__file__).resolve().parents[1]
os.chdir(root)
from unittest.mock import patch
from playwright.sync_api import sync_playwright
sys.path.insert(0,str(Path.cwd()/'tests'));sys.path.insert(0,str(Path.cwd()))
from test_review_dialog721 import ReviewDialogTests
import studio_server as server
x=ReviewDialogTests();x.setUp()
server.update(x.p,size='fixture',stage='Có kịch bản',updated=1)
html=Path('web/index.html').read_text(); js=Path('web/studio.js').read_text(); css=Path('web/studio.css').read_text()
# Load real HTML/JS in Chromium without navigating to a blocked localhost URL.
html=html.replace('<link rel="stylesheet" href="/web/studio.css?v=722" />','<style>'+css+'</style>')
bootstrap='''<script>window.fetch=async function(url,init={}){const r=await window.apiBridge(String(url),init.method||'GET',typeof init.body==='string'?init.body:null);return new Response(r.body,{status:r.status,headers:{'Content-Type':r.type||'application/json'}});};window.confirm=()=>true;window.scrollTo=()=>{};</script>'''
html=html.replace('<script src="/web/studio.js?v=723"></script>',bootstrap+'<script>'+js+'</script>')
requests=[]

def bridge(url,method,body):
    requests.append((url,method,body));
    if url=='/api/run/auto':
        opts=json.loads(body); assert opts['resume'] and opts['ids']==[x.pid],opts
        return dict(body='{"detail":"MOCK_RESUME_CONFIRMED"}',status=400)
    if url=='/api/system/deps':return dict(body='{"items":[]}',status=200)
    if url.startswith('/api/'):
        r=x.client.request(method,url,content=body,headers={'content-type':'application/json'} if body else {}); return dict(body=r.text,status=r.status_code,type=r.headers.get('content-type','application/json'))
    return dict(body='{}',status=404)
try:
 with patch('script_generator._call_llm_json',return_value={'reviews':[{'id':41,'ok':False,'reason':'Rõ hơn','replacement':'An lập tức nhìn về phía cửa.'}]}):
  with sync_playwright() as p:
   browser=p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH') or ('/usr/bin/chromium' if Path('/usr/bin/chromium').exists() else None),args=['--no-sandbox','--disable-dev-shm-usage']); page=browser.new_page(viewport={'width':1280,'height':900});errors=[];page.on('pageerror',lambda error:errors.append(str(error)));page.expose_function('apiBridge',bridge);page.set_content(html,wait_until='domcontentloaded');page.wait_for_function('typeof data !== "undefined" && data && data.projects && typeof reviewPanels !== "undefined"',timeout=10000)
   page.evaluate('(id)=>{queue=[data.projects.find(p=>p.id===id)];return openProject(id,true)}',x.pid)
   page.evaluate('()=>{$("writer_key").value="mock-only";openManualReviewModal("script",55)}')
   page.locator('#mrClose').click(); assert not page.locator('#manualReviewModal').evaluate('x=>x.open')
   page.evaluate('openManualReviewModal("script",55)');page.locator('#mrText').fill('');page.locator('#mrApproveOne').click();assert 'trống' in page.locator('#mrFeedback').inner_text()
   page.locator('#mrText').fill('Cả nhóm bước vào đại điện.');page.locator('#mrApproveOne').click();page.wait_for_function('document.querySelector("#mrProgressBadge").textContent.includes("còn 2")',timeout=10000);assert 'Câu 41' in page.locator('#mrPills').inner_text();assert 'Câu 17' not in page.locator('#mrPills').inner_text()
   page.locator('#mrRegenOne').click();page.wait_for_function('document.querySelector("#mrText").value === "An lập tức nhìn về phía cửa."',timeout=10000);assert 'Đã lưu câu mới' in page.locator('#mrFeedback').inner_text();page.screenshot(path=str(Path(os.environ.get('TEMP', '/tmp'))/'review_dialog_721.png'))
   page.locator('#mrClose').click()
   page.evaluate('()=>{renderDoneReviewBox({},{});$("doneModal").showModal()}');page.locator('#doneMrText').fill('An nhìn về phía cửa lớn.');page.locator('#doneMrApproveAll').click();page.wait_for_function('!document.querySelector("#doneModal").open',timeout=10000);page.wait_for_function('document.querySelector("#error").textContent.includes("MOCK_RESUME_CONFIRMED")',timeout=10000)
   assert server.state(x.p)['script_review_pending'] is False; assert x.read()['segments'][1]['narration_text']=='An nhìn về phía cửa lớn.';assert any(url=='/api/run/auto' for url,_,_ in requests);assert not errors,errors
   print('CHROMIUM PASS: close, empty error, single approval, actual API regen (mock AI), done modal bulk approval, correct resume request; no JS page errors');browser.close()
finally:x.doCleanups()
