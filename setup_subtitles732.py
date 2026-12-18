"""Install pinned upstream VSE in its own Python 3.12 environment (Windows).
Does not alter the Studio, TTS, or system Python environments.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys

BASE=Path(__file__).resolve().parent
VSE_COMMIT='49983ecd4e8f27bbaec0ed34039cabab8bae87c1'
URL='https://github.com/YaoFANGUK/video-subtitle-extractor.git'


def install():
    if os.name!='nt':raise RuntimeError('Use the Windows installer, or follow upstream Linux/macOS instructions.')
    if not shutil.which('git'):raise RuntimeError('Install Git for Windows from https://git-scm.com/download/win first.')
    if not shutil.which('py'):raise RuntimeError('Install Python 3.12 x64 from python.org and enable the py launcher.')
    if not str(BASE).isascii() or any(c.isspace() for c in str(BASE)):
        raise RuntimeError('VSE requires an ASCII path without spaces, e.g. D:\\auto_movie_review.')
    env=BASE/'.venv_vse'; repo=BASE/'vendor'/'vse732'; repo.mkdir(parents=True,exist_ok=True)
    marker=env/'studio_vse.ready'; marker.unlink(missing_ok=True)
    def run(args,cwd=BASE):
        print('>>', ' '.join(map(str,args)),flush=True)
        subprocess.run(list(map(str,args)),cwd=cwd,check=True,stdin=subprocess.DEVNULL)
    run(['py','-3.12','-c','import struct; assert struct.calcsize("P")==8'])
    if not (repo/'.git').is_dir():run(['git','init'],repo);run(['git','remote','add','origin',URL],repo)
    else:
        remote=subprocess.check_output(['git','remote','get-url','origin'],cwd=repo,text=True).strip()
        if remote!=URL:raise RuntimeError('Dedicated VSE checkout has unexpected remote; inspect vendor/vse732.')
    run(['git','fetch','--depth=1','origin',VSE_COMMIT],repo)
    # Dedicated checkout. No reset/clean of any user repository.
    run(['git','checkout','--detach',VSE_COMMIT],repo)
    if subprocess.check_output(['git','rev-parse','HEAD'],cwd=repo,text=True).strip()!=VSE_COMMIT:
        raise RuntimeError('Unexpected VSE commit')
    if not (env/'Scripts'/'python.exe').is_file():run(['py','-3.12','-m','venv',env])
    py=env/'Scripts'/'python.exe'
    run([py,'-m','pip','install','--upgrade','pip'])
    run([py,'-m','pip','install','-r',repo/'requirements.txt'])
    run([py,'-m','pip','check'])
    run([py,'-c','import paddle,cv2; from backend.main import SubtitleExtractor; print("VSE import OK")'],repo)
    # All OCR weights are upstream local files; check Vietnamese detector/recognizer.
    for name in ['PP-OCRv5_mobile_det_infer','PP-OCRv5_server_det_infer','latin_PP-OCRv5_mobile_rec_infer']:
        f=repo/'backend'/'models'/'V5'/name/'inference.pdiparams'
        if not f.is_file() or f.stat().st_size<10000:raise RuntimeError(f'Missing model weights: {name}')
    marker.write_text(VSE_COMMIT,encoding='ascii')
    print('VSE installed. OCR runs locally; first run still needs a real video test.',flush=True)

if __name__=='__main__':
    try:install()
    except Exception as exc:
        print(f'Installation failed: {exc}',file=sys.stderr,flush=True);sys.exit(1)
