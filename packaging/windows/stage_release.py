"""Stage exact release allowlist; never discover user files from the install tree."""
from pathlib import Path
import shutil

root=Path(__file__).resolve().parents[2]
stage=root/'packaging'/'windows'/'stage'
manifest=Path(__file__).with_name('release_manifest.txt')
files=[]
for name in manifest.read_text(encoding='utf-8').splitlines():
    if not name.strip(): continue
    rel=Path(name)
    p=root/rel
    if rel.is_absolute() or '..' in rel.parts or not p.resolve().is_relative_to(root) or not p.is_file() or any(q.is_symlink() for q in [p,*p.parents] if q!=root and q.is_relative_to(root)):
        raise SystemExit(f'Invalid or missing release file: {name}')
    files.append((p,rel))
exe=root/'ReviewStudio.exe'
if not exe.is_file(): raise SystemExit('Build ReviewStudio.exe first.')
if stage.exists(): shutil.rmtree(stage)
stage.mkdir()
for p,rel in files:
    dest=stage/rel
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(p,dest)
shutil.copy2(exe,stage/exe.name)
print(f'Stage: {stage} ({len(files)+1} files)')
