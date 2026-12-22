"""Install pinned Voicebox runtime without executing an unsigned PowerShell script."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.parse import urlparse
from uuid import uuid4
import requests

TAG='v0.7.3'
PREFIX=f'https://github.com/jamiepine/voicebox/releases/download/{TAG}/'


def choose_asset(release):
    assets=[a for a in release['assets'] if re.search(r'x64.*\.msi$', a.get('name',''), re.I)
            and a.get('browser_download_url','').startswith(PREFIX)]
    if len(assets)!=1:
        raise ValueError('Official Windows x64 MSI not uniquely found.')
    a=assets[0]; name=a['name']
    if not re.fullmatch(r'[A-Za-z0-9_.-]+\.msi',name,re.I):
        raise ValueError('Invalid MSI name.')
    digest=re.fullmatch(r'sha256:([0-9a-fA-F]{64})',a.get('digest') or '')
    if not digest:
        raise ValueError('Missing SHA256 in official release metadata; installation refused.')
    return a['browser_download_url'], name, digest[1].lower()


def install(update=False):
    if os.name!='nt':
        raise RuntimeError('Run Voicebox installer on Windows.')
    from voicebox_local import ROOT, executable, stop
    if executable() and not update:
        print('Compatible Voicebox runtime already installed.',flush=True); return
    ROOT.mkdir(parents=True,exist_ok=True)
    runtime=ROOT/'runtime'; backup=ROOT/('runtime-backup-'+uuid4().hex)
    with tempfile.TemporaryDirectory(prefix='stage-',dir=ROOT) as td, requests.Session() as session:
        stage=Path(td)
        session.headers['User-Agent']='ReviewStudio-Voicebox/7.31'
        r=session.get(f'https://api.github.com/repos/jamiepine/voicebox/releases/tags/{TAG}',timeout=40);r.raise_for_status()
        url,name,expected=choose_asset(r.json());msi=stage/name
        print('Downloading official compatible Voicebox '+TAG,flush=True)
        with session.get(url,stream=True,timeout=(20,120)) as response:
            response.raise_for_status()
            if urlparse(response.url).scheme!='https' or not (urlparse(response.url).hostname or '').endswith(('.github.com','.githubusercontent.com')) and urlparse(response.url).hostname!='github.com':
                raise ValueError('Unexpected download host.')
            digest=hashlib.sha256()
            with msi.open('wb') as f:
                for chunk in response.iter_content(1024*1024):
                    f.write(chunk);digest.update(chunk)
        if digest.hexdigest()!=expected:raise ValueError('SHA256 mismatch; installation refused.')
        unpack=stage/'runtime';unpack.mkdir()
        msiexec=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'msiexec.exe'
        code=subprocess.run([str(msiexec),'/a',str(msi),f'TARGETDIR={unpack}','/qn','/norestart','/l*v',str(ROOT/'install.log')],timeout=1800).returncode
        if code not in (0,3010):raise RuntimeError(f'MSI extraction failed: {code}. See install.log.')
        if len(list(unpack.rglob('voicebox-server.exe')))!=1:raise RuntimeError('Voicebox server not found uniquely.')
        stop()
        if runtime.exists():runtime.rename(backup)
        try:unpack.rename(runtime)
        except OSError:
            if backup.exists():backup.rename(runtime)
            raise
    print('Runtime ready. Existing models and profiles preserved.',flush=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--runtime-only',action='store_true');p.add_argument('--update',action='store_true');args=p.parse_args()
    install(args.update)
    if not args.runtime_only:
        from voicebox_local import prepare
        prepare()


if __name__=='__main__':main()
