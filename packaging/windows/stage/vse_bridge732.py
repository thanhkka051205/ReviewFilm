"""Isolated VSE bridge. Uses pinned upstream VideoSubFinder and OCR models."""
import argparse
import os
from pathlib import Path
import sys
import time
from vse_fast734 import save_json


def main():
    ap=argparse.ArgumentParser()
    for name in ('repo','video','progress','cache','vsf-log','quality-report'):
        ap.add_argument('--'+name,required=True)
    ap.add_argument('--direct',type=int,default=0)
    ap.add_argument('--duration',type=float,default=0)
    ap.add_argument('--lang',choices=['vi','en','japan','ch','chinese_cht','korean'],default='vi')
    ap.add_argument('--mode',choices=['fast','auto','accurate'],default='auto')
    ap.add_argument('--region',choices=['bottom','full'],default='bottom')
    args=ap.parse_args();repo=Path(args.repo).resolve()
    os.chdir(repo);sys.path.insert(0,str(repo))
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    os.environ.setdefault('PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK','True')
    os.environ['FLAGS_use_mkldnn']='0'
    os.environ.setdefault('OMP_NUM_THREADS',str(max(1,min(6,(os.cpu_count() or 4)-2))))
    progress=Path(args.progress);last=[0.0,None]
    def report(pct,phase,done,total,message):
        now=time.monotonic();state=(phase,done,total,message)
        if now-last[0]<.5 and state==last[1] and phase!='done':return
        last[:]=[now,state]
        save_json(progress,dict(percent=pct,phase=phase,done=done,total=total,message=message,finished=phase=='done'))
    report(0,'init',0,0,'Đang nạp thư viện VSE')
    from backend.config import config,qconfig
    for item,value in [(config.language,args.lang),(config.mode,args.mode),(config.wordSegmentation,False),(config.generateTxt,False),(config.checkUpdateOnStartup,False)]:
        qconfig.set(item,value,save=True)
    from vse_fast734 import run
    run(args,report)

if __name__=='__main__':main()
