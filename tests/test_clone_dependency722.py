import unittest
import os
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from importlib.metadata import PackageNotFoundError
from fastapi.testclient import TestClient
import clone_dependency as dep
import studio_server as server

class CloneDependency722(unittest.TestCase):
    def test_detect_actual_transformers_requirement_conflict(self):
        def dist(name):
            return SimpleNamespace(requires={'omnivoice':['transformers>=5.3.0'],'vibevoice':['transformers>=4.51.3,<5.0.0']}[name])
        with patch.object(dep,'distribution',side_effect=dist),patch.object(dep,'version',return_value='5.6.2'):
            conflicts=dep.transformer_conflicts()
        self.assertEqual(len(conflicts),1);self.assertIn('vibevoice',conflicts[0]);self.assertIn('5.6.2',conflicts[0])
    def test_isolated_omni_requirements_compatible_without_vibevoice(self):
        def dist(name):
            if name=='vibevoice':raise PackageNotFoundError(name)
            return SimpleNamespace(requires=['transformers>=5.3.0'])
        with patch.object(dep,'distribution',side_effect=dist),patch.object(dep,'version',return_value='5.27.1'):
            self.assertEqual(dep.transformer_conflicts(),[])
    @unittest.skipIf(os.name == "nt", "Linux-only rejection; Windows dispatch tested with mock in test_performance727")
    def test_install_api_refuses_windows_scripts_on_other_systems(self):
        with TestClient(server.app,base_url='http://127.0.0.1',headers={'X-Studio':'4'}) as client:
            for target in ['omnivoice','vibevoice']:
                r=client.post('/api/system/install',json={'target':target})
                self.assertEqual(r.status_code,400,r.text);self.assertIn('Windows',r.json()['detail'])
    def test_windows_installer_checks_import_before_ready(self):
        base=Path(server.BASE);install=(base/'setup_clone.bat').read_text();cpu=(base/'setup_clone_cpu.bat').read_text();launch=(base/'CHAY_STUDIO_CLONE.bat').read_text();repair=(base/'KHOI_PHUC_VIBEVOICE.bat').read_text()
        self.assertIn('call setup_clone.bat cpu',cpu);self.assertIn('set "PY=.venv_omnivoice\\Scripts\\python.exe"',install);self.assertIn('pip check',install);self.assertLess(install.index('from omnivoice import OmniVoice,VoiceClonePrompt'),install.index('echo 7.27>"%READY%"'));self.assertIn('.venv_omnivoice\\Scripts\\python.exe',launch);self.assertLess(repair.index('choice /c YN'),repair.index('pip uninstall'));self.assertIn('transformers==4.57.6',repair)

if __name__=='__main__':unittest.main()
