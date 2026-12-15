"""Verify v7.19 files and run its exact bundled regression suite.
Does not delete, move, or replace existing project files or tests.
"""
from pathlib import Path
import argparse
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import traceback
import unittest

BASE = Path(__file__).resolve().parent


def out(message):
    print(message, flush=True)


def load_exact(path, loader):
    name = path.stem
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(str(path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return loader.loadTestsFromModule(module)


def main():
    parser = argparse.ArgumentParser(description="Verify the original Review Studio 7.19 package.")
    parser.add_argument("--check-only", action="store_true", help="Check package hashes; do not execute tests.")
    args = parser.parse_args()
    os.chdir(BASE)
    manifest = json.loads((BASE / "manifest_719.json").read_text(encoding="utf-8"))
    wanted = manifest["test_files"]
    hashes = manifest["sha256_normalized_text"]
    missing, changed = [], []
    for name, wanted_digest in hashes.items():
        path = BASE / name
        if not path.is_file():
            missing.append(name)
            continue
        actual = hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
        if actual != wanted_digest:
            changed.append(name)
    extra = sorted(p.name for p in (BASE / "tests").glob("test_*.py") if p.name not in wanted)
    out("=== REVIEW STUDIO 7.19 - ORIGINAL PACKAGE CHECK ===")
    out(f"Folder: {BASE}")
    out(f"Package files matching: {len(hashes)-len(missing)-len(changed)}/{len(hashes)}")
    if missing:
        out("MISSING: " + ", ".join(missing))
    if changed:
        out("CHANGED: " + ", ".join(changed))
    if extra:
        out(f"EXTRA / LEGACY TEST MODULES ({len(extra)}): " + ", ".join(extra))
        out("These are NOT part of this 7.19-specific run. They are NOT removed or marked as passed.")
        out("To run all tests including old modules, use the existing test_studio.bat.")
    else:
        out("No additional test_*.py modules found in tests/.")
    if missing or changed:
        out("PACKAGE MISMATCH: Stop. Compare these files with the original 7.19 ZIP, or use a clean folder.")
        return 2
    if args.check_only:
        out("CHECK ONLY: file comparison passed. No tests were executed.")
        return 0
    # The bundled suite uses mocks. Keep the user's .env and project directory out of its run.
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    os.environ["GRADIO_ANALYTICS_ENABLED"] = "False"
    os.environ["OMNIVOICE_MODE"] = "local"
    for key in list(os.environ):
        if key.upper().endswith(("_API_KEY", "_API_KEYS", "_TOKEN", "_SECRET", "_PASSWORD")) or key.upper() in {"LLM_PROVIDER", "LLM_MODEL", "LLM_VISION_MODEL", "LLM_BASE_URL", "LLM_API_KEY", "AZURE_SPEECH_KEY"}:
            os.environ.pop(key, None)
    sys.dont_write_bytecode = True
    with tempfile.TemporaryDirectory(prefix="review_studio_719_tests_") as temp:
        os.environ["REVIEW_PROJECTS"] = str(Path(temp) / "projects")
        sys.path.insert(0, str(BASE))
        sys.path.insert(0, str(BASE / "tests"))
        loader = unittest.TestLoader()
        suite = unittest.TestSuite()
        try:
            for name in wanted:
                suite.addTests(load_exact(BASE / "tests" / name, loader))
        except Exception:
            traceback.print_exc()
            out("IMPORT ERROR: the 7.19 suite could not be loaded.")
            return 1
        count = suite.countTestCases()
        expected = manifest["expected_tests"]
        out(f"Running {count} original tests in {len(wanted)} modules (expected {expected}).")
        if count != expected:
            out("TEST COUNT MISMATCH: the run is incomplete or different from the original suite.")
            return 2
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        out(f"Original suite: ran {result.testsRun}/{expected}, failures={len(result.failures)}, errors={len(result.errors)}, skipped={len(result.skipped)}, expected_failures={len(result.expectedFailures)}.")
        passed = (result.wasSuccessful() and result.testsRun == expected and not result.skipped and not result.expectedFailures)
        out("7.19 ORIGINAL SUITE: PASS" if passed else "7.19 ORIGINAL SUITE: NOT PASS")
        if extra:
            out("Legacy/custom modules are still unverified by this run. See warning above.")
        return 0 if passed else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError) as error:
        print(f"CHECK ERROR: {error}", file=sys.stderr)
        sys.exit(2)
