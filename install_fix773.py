"""Apply the 7.73 overlay to an existing Studio snapshot after a local backup."""
import hashlib, json, os, shutil, subprocess, sys, time
from pathlib import Path
from tempfile import TemporaryDirectory

def install(root,src):
    if not all((root/n).is_file() for n in ("app_ui.py","batch741.py","providers742.py","script_generator.py","web/app741.js","speed772.py")):
        raise ValueError("Khong dung thu muc Studio v770 LITE. Hay dung ban Full 7.73 rieng.")
    manifest=json.loads((src/"patch.json").read_text(encoding="utf8"))
    payload=src/"files"
    changes=[]
    for name,checksum in manifest.items():
        dest=root/name
        if not dest.resolve().is_relative_to(root.resolve()) or not (payload/name).resolve().is_relative_to(payload.resolve()):
            raise ValueError(name)
        data=(payload/name).read_bytes()
        if hashlib.sha256(data).hexdigest()!=checksum:raise ValueError("Sai checksum "+name)
        if name.endswith(".py"): compile(data,name,"exec")
        if not dest.is_file() or dest.read_bytes()!=data:changes.append(name)
    if not changes:
        print("Studio 7.73 da duoc cap nhat.")
        return
    backup=root/"backup773"/str(time.time_ns())
    backup.mkdir(parents=True)
    added=[]
    for name in changes:
        if (root/name).is_file():
            (backup/name).parent.mkdir(exist_ok=True,parents=True)
            shutil.copy2(root/name,backup/name)
        else:added.append(name)
    (backup/"added.json").write_text(json.dumps(added),encoding="utf8")
    print("Backup:",backup)
    with TemporaryDirectory(dir=root) as temp:
        done=[]
        try:
            for name in changes:
                dest=root/name
                dest.parent.mkdir(exist_ok=True,parents=True)
                tmp=Path(temp)/"incoming"
                shutil.copy2(payload/name,tmp)
                os.replace(tmp,dest)
                done.append(name)
            result=subprocess.run([sys.executable,"-c","import asr773, studio_server, batch741, quick768; assert hasattr(asr773,'probe')"],cwd=root,timeout=120)
            if result.returncode: raise RuntimeError("Thieu thu vien trong .venv. Da tra lai phien ban cu.")
        except BaseException:
            for name in reversed(done):
                if (backup/name).is_file():shutil.copy2(backup/name,root/name)
                else:(root/name).unlink(missing_ok=True)
            raise
    print("OK - Studio 7.73 -",len(changes),"files")

if __name__=="__main__":
    install(Path(sys.argv[1]).resolve(),Path(__file__).resolve().parent)
