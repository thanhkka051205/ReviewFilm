"""ReviewFilm 7.44. Run from the local Git checkout. Never edits working files."""
from pathlib import Path
import os, subprocess, tempfile, sys

BASE = '65fe6a30d75f1e772a9a140ecd32b1915aeae129'
BRANCH = 'cleanup/studio-744'
REMOVE = """BACKUP.bat
CHANGELOG.md
DOC_TRUOC.txt
INSTALL.bat
README_V7.md
README_V7_1.md
REPAIR.bat
START.bat
STOP.bat
TEST.bat
UPDATE.bat
backend/__init__.py
backend/app.py
backend/backtesting/__init__.py
backend/backtesting/calibration.py
backend/backtesting/engine.py
backend/backtesting/replay.py
backend/config.py
backend/core/__init__.py
backend/core/data_quality.py
backend/core/history.py
backend/core/identity.py
backend/core/markets.py
backend/core/recovery.py
backend/core/state_machine.py
backend/database/__init__.py
backend/database/db.py
backend/database/migration.py
backend/database/picks.py
backend/monitoring/__init__.py
backend/monitoring/logger.py
backend/providers/__init__.py
backend/providers/api_football.py
backend/providers/base.py
backend/providers/feeds.py
backend/providers/flashscore_provider.py
backend/providers/football_csv.py
backend/providers/football_data_provider.py
backend/providers/google_news_provider.py
backend/providers/issues.py
backend/providers/live_api.py
backend/providers/live_public.py
backend/providers/odds_api.py
backend/providers/openfootball_github.py
backend/providers/openliga.py
backend/providers/scoreboard.py
backend/providers/sync.py
backend/security/__init__.py
backend/security/auth.py
backend/settlement/__init__.py
backend/settlement/reconciler.py
data/database/pitchmind.db
docs/KIEM_DINH.md
docs/KIEM_DINH_V6.json
docs/README_V6_2.md
docs/TEST_V7.txt
docs/TEST_V7_1.txt
docs/V5_ARCHIVE.md
launch.py
start_windows.bat
tests/test_api_and_security.py
tests/test_core_and_models.py
tests/test_github_provider.py
tests/test_settlement_and_db.py
tests/test_v6.py
tests/test_v61.py
tests/test_v7.py
tests/test_v71_recovery.py
Mau_clone_CPU/Loi_thu.txt
Mau_clone_CPU/fast.wav
Mau_clone_CPU/turbo.wav
giọng clone.mp3
jobs_history.json
logs/studio.log
packaging/android/.gradle/9.6.1/checksums/checksums.lock
packaging/android/.gradle/9.6.1/fileChanges/last-build.bin
packaging/android/.gradle/9.6.1/fileHashes/fileHashes.bin
packaging/android/.gradle/9.6.1/fileHashes/fileHashes.lock
packaging/android/.gradle/9.6.1/gc.properties
packaging/android/.gradle/9.7.1/checksums/checksums.lock
packaging/android/.gradle/9.7.1/executionHistory/executionHistory.lock
packaging/android/.gradle/9.7.1/fileChanges/last-build.bin
packaging/android/.gradle/9.7.1/fileHashes/fileHashes.lock
packaging/android/.gradle/9.7.1/gc.properties
packaging/android/.gradle/9.8.1/checksums/checksums.lock
packaging/android/.gradle/9.8.1/fileChanges/last-build.bin
packaging/android/.gradle/9.8.1/fileHashes/fileHashes.bin
packaging/android/.gradle/9.8.1/fileHashes/fileHashes.lock
packaging/android/.gradle/9.8.1/gc.properties
packaging/android/.gradle/9.9.4/checksums/checksums.lock
packaging/android/.gradle/9.9.4/executionHistory/executionHistory.lock
packaging/android/.gradle/9.9.4/fileChanges/last-build.bin
packaging/android/.gradle/9.9.4/fileHashes/fileHashes.lock
packaging/android/.gradle/9.9.4/gc.properties
packaging/android/.gradle/buildOutputCleanup/buildOutputCleanup.lock
packaging/android/.gradle/buildOutputCleanup/cache.properties
packaging/android/.gradle/nb-cache/android-794124821/project-info.ser
packaging/android/.gradle/nb-cache/app-489618608/project-info.ser
packaging/android/.gradle/nb-cache/subprojects.ser
packaging/android/.gradle/nb-cache/trust/505CAA9FB887C14B82A1D24F69B0E56EFAE1C85A89D78DE6E3E8137CAD6D1DF1
packaging/android/.gradle/vcs-1/gc.properties
packaging/android/build/reports/problems/problems-report.html
pipe_1
vendor/translation739/.install.lock
vendor/vse732
voicebox_local/data/voicebox.db-shm
voicebox_local/data/voicebox.db-wal
voices/narrator.pt""".splitlines()
IGNORE = """# Python
.venv/
.venv_*/
.venv-*/
venv/
venv_*/
env/
__pycache__/
*.py[cod]
*.egg-info/
.pytest_cache/
.mypy_cache/
.ruff_cache/

# SECURITY
.env
.env.*
!.env.example
credentials.json
api_keys.json
secrets.json
*.pem
*.key

# OFFLINE AI MODELS AND CACHE
vendor/translation739/.install.lock
/vendor/vse732/
vendor/translation739/m2m100_418M/
vendor/music740/win312/
vendor/music740/*.onnx
vendor/ocr742/win/*.whl
**/download_cache/
**/.cache/
**/huggingface/
**/torch_cache/
*.onnx
*.safetensors
*.gguf
*.ckpt
*.pth
*.pt
*.tflite
*.whl
pytorch_model.bin
model.bin

# VOICEBOX OFFLINE
voicebox_local/data/
voicebox_local/runtime/
voicebox_local/cache/
voicebox_local/models/
voicebox_local/logs/
voicebox_local/downloads/

# PROJECT DATA
/jobs_history.json
/pipe_1
/Mau_clone_CPU/
du_an/
uploads/
outputs/
renders/
temp/
tmp/
cache/
logs/
*.log
*.sqlite
*.sqlite3
*.db
*.db-shm
*.db-wal
*.sqlite-wal
*.sqlite-shm

# VIDEO AND AUDIO
*.mp4
*.mkv
*.avi
*.mov
*.webm
*.mp3
*.wav
*.flac
*.m4a
*.aac

# PACKAGES
*.zip
*.rar
*.7z
*.tar.gz
*.msi

# DEVELOPMENT
.gradle/
packaging/android/local.properties
packaging/windows/stage/
node_modules/
build/
dist/
.vscode/
.idea/
Thumbs.db
.DS_Store

# Bundled Studio assets
!/vendor/vieneu-3.3.0-py3-none-any.whl
!/web/mau_*.mp3
!/web/edge_vn.mp3
!/web/vi_VN-vais1000-medium.mp3
""".encode("utf-8")

def git(*args, data=None):
    return subprocess.run(["git",*args],input=data,stdout=subprocess.PIPE,check=True).stdout.strip().decode("utf-8")

def clean():
    if len(sys.argv)>1 and sys.argv[1:] != ['--push']:
        raise ValueError("Usage: python clean744.py [--push]")
    os.chdir(git("rev-parse","--show-toplevel"))
    git("fetch","--no-tags","origin","refs/heads/main")
    parent=git("rev-parse","FETCH_HEAD")
    if git("rev-parse",parent+"^{tree}")!=BASE:
        raise ValueError("origin/main da thay doi. Dung de tranh xoa nham.")
    ref="refs/heads/"+BRANCH
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["GIT_INDEX_FILE"]=str(Path(tmp)/"isolated-index")
        git("read-tree",parent)
        git("update-index","--force-remove","-z","--stdin",data=("\0".join(REMOVE)+"\0").encode())
        blob=git("hash-object","-w","--stdin",data=IGNORE)
        git("update-index","--add","--cacheinfo","100644,"+blob+",.gitignore")
        tree=git("write-tree")
        def changed(flag):
            return set(git("diff-tree","--no-commit-id","-r","--no-renames","--name-only","-z","--diff-filter="+flag,parent,tree).strip("\0").split("\0"))
        if changed("D")!=set(REMOVE) or changed("d")!={".gitignore"}:
            raise ValueError("Unexpected diff")
        if git("branch","--list",BRANCH):
            commit=git("rev-parse",ref)
            if git("rev-parse",commit+"^{tree}")!=tree or git("rev-parse",commit+"^")!=parent:
                raise ValueError("Nhanh da co thay doi rieng. Khong ghi de.")
        else:
            commit=git("commit-tree",tree,"-p",parent,"-m","chore(repo): remove PitchMind files, generated caches and local Studio data","-m","Keep the pinned VSE installer and ignore its local checkout. Consolidate ignore rules for runtime data and packaged assets.")
            git("update-ref",ref,commit,"0"*40)
        print(BRANCH,commit,flush=True)
        print(git("diff","--shortstat",parent,commit),flush=True)
        if sys.argv[1:]==["--push"]:
            git("push","origin",ref+":"+ref)
            print("https://github.com/thanhkka051205/ReviewFilm/compare/main...cleanup/studio-744")
        else:
            print("Da tao nhanh cuc bo. Chua push. Thu muc lam viec giu nguyen.")

if __name__=="__main__":
    try: clean()
    except (OSError,ValueError,subprocess.CalledProcessError) as e:
        sys.exit("Dung: "+str(e))

