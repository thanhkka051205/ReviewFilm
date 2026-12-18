"""Workbench regressions: measured WAV/SRT, real mux, HTTP/locking and mode state.

Synthetic media verifies wiring and integrity, not Vietnamese ASR/translation or
Windows model installation. Those require real installed engines and human data.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
import soundfile as sf

import narration739 as narration
import workflows739 as workflows
from config import RenderCancelledError, check_cancelled


class NarrationTiming(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p = Path(self.tmp.name)

    def part(self, name, frames, rate=24000, channels=1):
        path = self.p / (name+".wav")
        values = np.arange(frames, dtype=np.int16)
        if channels == 2:
            values = np.column_stack([values, values])
        sf.write(path, values, rate, subtype="PCM_16")
        return path

    def test_offsets_follow_pcm_samples_and_text(self):
        segs = [SimpleNamespace(segment_id=1, narration_text="Tiếng Việt, không mất dấu.", audio_path=self.part("a", 24001)),
                SimpleNamespace(segment_id=2, narration_text="Câu thứ hai!", audio_path=self.part("b", 12003))]
        wav, srt, cues, duration = narration.measured_cues(segs, self.p)
        self.assertEqual(sf.info(wav).frames, 36004)
        self.assertEqual(cues[1]["start"], 24001/24000)
        self.assertEqual(duration, 36004/24000)
        self.assertIn("Tiếng Việt, không mất dấu.", srt.read_text())
        self.assertIn("00:00:01,500", srt.read_text())

    def test_wrong_sample_rate_rejected(self):
        seg = SimpleNamespace(segment_id=1, narration_text="Thử.", audio_path=self.part("bad", 8000, 8000))
        with self.assertRaises(ValueError):
            narration.measured_cues([seg], self.p)
        self.assertFalse((self.p / "Thuyet_minh.srt").exists())

    def test_stereo_rejected(self):
        seg = SimpleNamespace(segment_id=1, narration_text="Thử.", audio_path=self.part("bad", 2400, channels=2))
        with self.assertRaises(ValueError):
            narration.measured_cues([seg], self.p)

    def test_cancel_does_not_commit_srt(self):
        e = threading.Event(); e.set()
        seg = SimpleNamespace(segment_id=1, narration_text="Thử.", audio_path=self.part("a", 2400))
        with self.assertRaises(RenderCancelledError):
            narration.measured_cues([seg], self.p, e)
        self.assertFalse((self.p/"Thuyet_minh.srt").exists())

    def test_empty_cues_rejected(self):
        with self.assertRaises(ValueError):
            narration.measured_cues([], self.p)

    def test_unicode_sentence_boundaries(self):
        self.assertEqual(narration.sentences("Anh đã đến. Cô hỏi: tại sao?\nVì lời hứa!"),
                         ["Anh đã đến.", "Cô hỏi: tại sao?", "Vì lời hứa!"])

    def test_no_artificial_word_split(self):
        with self.assertRaisesRegex(ValueError, "1.600"):
            narration.sentences("a"*1601)

    def test_voice_identity_ignores_api_keys(self):
        self.assertEqual(narration.signature("Lời.", {"voice":"a", "writer_key":"secret1"}),
                         narration.signature("Lời.", {"voice":"a", "writer_key":"secret2"}))

    def test_voice_identity_changes_on_speed(self):
        self.assertNotEqual(narration.signature("Lời.", {"speed":1}), narration.signature("Lời.", {"speed":1.1}))

    def test_voice_identity_changes_on_text(self):
        self.assertNotEqual(narration.signature("Một.", {}), narration.signature("Hai.", {}))


class ModeSettings(unittest.TestCase):
    def setUp(self):
        import studio_server as server
        self.host = server
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        patcher = patch.object(server, "ROOT", self.root); patcher.start(); self.addCleanup(patcher.stop)
        self.p = self.root / ("a"*32); self.p.mkdir()
        server.write_json(self.p/"state.json", dict(id=self.p.name,name="Bộ phim",original="film.mp4",seconds=10,
                           target=5, source=f"/media/{self.p.name}/film.mp4",subs="",draft=[],files=[],settings={}))
        (self.p/"film.mp4").write_bytes(b"test identity")
        self.addCleanup(server.locked.discard,self.p.name)

    def test_mode_setup_is_independent(self):
        workflows.save_workspace(self.host,self.p,"vietsub",{"glossary":"Yu = Yu", "subtitle_quality":"accurate"})
        workflows.save_workspace(self.host,self.p,"narration",{"voice":"Riêng", "speed":.9},"Lời đọc riêng.")
        d=workflows.save_workspace(self.host,self.p,"vietsub",{})
        self.assertEqual(d["settings"]["glossary"],"Yu = Yu")
        self.assertNotIn("speed",d["settings"])
        self.assertEqual(d["workspaces739"]["narration"]["script"],"Lời đọc riêng.")

    def test_secrets_never_saved(self):
        d=workflows.save_workspace(self.host,self.p,"review",{"writer_key":"secret", "api_key":"private", "model":"auto"})
        text=(self.p/"state.json").read_text()
        self.assertNotIn("secret",text); self.assertNotIn("private",text)

    def test_old_settings_migrate_without_deletion(self):
        self.host.update(self.p,settings={"style":"storyteller", "duration":8})
        d=workflows.save_workspace(self.host,self.p,"vietsub",{})
        self.assertEqual(d["workspaces739"]["review"]["settings"]["duration"],8)

    def test_classic_changes_survive_workspace_switch(self):
        workflows.save_workspace(self.host,self.p,"vietsub",{"glossary":"Tên cũ"})
        workflows.save_workspace(self.host,self.p,"narration",{},"Lời đọc.")
        d=workflows.save_workspace(self.host,self.p,"vietsub",{})
        self.host.update(self.p,settings={**d["settings"],"glossary":"Tên đã sửa từ classic"})
        workflows.save_workspace(self.host,self.p,"narration",{})
        d=workflows.save_workspace(self.host,self.p,"vietsub",{})
        self.assertEqual(d["settings"]["glossary"],"Tên đã sửa từ classic")
        self.assertEqual(d["workspaces739"]["narration"]["script"],"Lời đọc.")

    def test_locked_save_rejected(self):
        from fastapi import HTTPException
        self.host.locked.add(self.p.name)
        with self.assertRaises(HTTPException):
            workflows.save_workspace(self.host,self.p,"review",{})

    def test_unknown_mode_rejected(self):
        with self.assertRaises(ValueError):workflows.workflow("../secret")

    def test_nonfinite_setting_rejected(self):
        with self.assertRaises(ValueError):workflows.clean_settings(self.host,{"narration_mix":float("nan")})

    def test_bad_mix_rejected(self):
        with self.assertRaises(ValueError):workflows.clean_settings(self.host,{"narration_mix":2})

    def test_target_auto_rejected(self):
        with self.assertRaises(ValueError):workflows.clean_settings(self.host,{"target_language":"auto"})

    def test_language_list_is_rejected_as_input_error(self):
        with self.assertRaises(ValueError):workflows.clean_settings(self.host,{"source_language":["ja"]})

    def test_nested_settings_rejected(self):
        with self.assertRaises(ValueError):workflows.clean_settings(self.host,{"export_srt":[{"writer_key":"secret"}]})

    def test_episode_bounds(self):
        for value in (0,-1,10000,True,"1.5"):
            with self.subTest(value=value),self.assertRaises(ValueError):
                workflows.save_workspace(self.host,self.p,"series",{},episode=value)

    def test_narration_source_srt_independent(self):
        self.host.update(self.p,subs="input.srt")
        (self.p/"input.srt").write_text("source remains",encoding="utf-8")
        workflows.save_workspace(self.host,self.p,"narration",{},"Narration")
        self.assertEqual((self.p/"input.srt").read_text(),"source remains")

    def test_job_locks_and_releases(self):
        import workbench_jobs739 as jobs
        go=threading.Event()
        def fn(cb,stop):
            go.wait(3); check_cancelled(stop); return {"files":[],"message":"ok"}
        result=jobs.submit(self.host,self.p.name,"test",fn)
        self.assertIn(self.p.name,self.host.locked)
        with self.assertRaises(Exception):jobs.submit(self.host,self.p.name,"test",fn)
        go.set()
        for _ in range(100):
            if self.p.name not in self.host.locked:break
            time.sleep(.01)
        self.assertNotIn(self.p.name,self.host.locked)
        self.assertEqual(jobs.public(jobs._JOBS[result["id"]])["percent"],100)

    def test_job_error_does_not_report_success(self):
        import workbench_jobs739 as jobs
        def fn(cb,stop):raise ValueError("expected error")
        result=jobs.submit(self.host,self.p.name,"test",fn)
        for _ in range(100):
            if self.p.name not in self.host.locked:break
            time.sleep(.01)
        job=jobs.public(jobs._JOBS[result["id"]])
        self.assertTrue(job["done"]);self.assertTrue(job["error"]);self.assertLess(job["percent"],100)

    def test_job_cancel_releases_project(self):
        import workbench_jobs739 as jobs
        go=threading.Event()
        def fn(cb,stop):go.wait(2);check_cancelled(stop)
        result=jobs.submit(self.host,self.p.name,"test",fn)
        jobs._JOBS[result["id"]]["stop"].set();go.set()
        for _ in range(100):
            if self.p.name not in self.host.locked:break
            time.sleep(.01)
        self.assertTrue(jobs.public(jobs._JOBS[result["id"]])["cancelled"])
        self.assertNotIn(self.p.name,self.host.locked)

    def test_queued_cancel_releases_immediately_and_once(self):
        from concurrent.futures import ThreadPoolExecutor
        import workbench_jobs739 as jobs
        blocker=self.root/("c"*32);blocker.mkdir()
        self.host.write_json(blocker/"state.json",{"id":blocker.name})
        go=threading.Event();started=threading.Event();calls=[]
        def blocking(cb,stop):
            started.set();go.wait(5);return {}
        pool=ThreadPoolExecutor(max_workers=1)
        try:
            with patch.object(jobs,"_POOL",pool):
                jobs.submit(self.host,blocker.name,"busy",blocking)
                self.assertTrue(started.wait(1))
                queued=jobs.submit(self.host,self.p.name,"queued",lambda cb,stop:calls.append(1))
                result=jobs.cancel(self.host,queued["id"])
                self.assertTrue(result["done"]);self.assertTrue(result["cancelled"])
                self.assertNotIn(self.p.name,self.host.locked)
                self.assertEqual(calls,[])
                self.assertNotIn("future",result);self.assertNotIn("_finalized",result)
                replacement=jobs.submit(self.host,self.p.name,"replacement",lambda cb,stop:{})
                jobs._finish(self.host,jobs._JOBS[queued["id"]])
                self.assertIn(self.p.name,self.host.locked)
                jobs.cancel(self.host,replacement["id"])
        finally:
            go.set();pool.shutdown(wait=True)
            self.host.locked.discard(blocker.name)

    def test_selected_audio_track_reaches_extractor(self):
        (self.p/"input.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nLời gốc.\n",encoding="utf-8")
        with patch.object(self.host,"single",return_value={"srt":"input.srt"}) as extract, \
             patch("subtitle_workbench739.adopt_path",return_value={}) as adopt:
            workflows.extract(self.host,self.p,{"subtitle_audio_track":2,"source_language":"ja"},lambda *a:None,None)
        self.assertEqual(extract.call_args.args[1]["audio_track"],2)
        self.assertEqual(adopt.call_args.kwargs["source_language"],"ja")

    def test_reused_srt_does_not_inherit_old_asr_report(self):
        (self.p/"input.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nLời mới.\n",encoding="utf-8")
        from subtitle732 import fingerprint
        self.host.write_json(self.p/"subtitle_report732.json",{
            "source":fingerprint(self.p/"film.mp4"),"primary":"speech",
            "tracks":{"speech":{"language":"ja","asr_quality":{"uncertain_ids":[1]}}}})
        with patch.object(self.host,"single",return_value={"srt":"input.srt"}), \
             patch("subtitle_workbench739.adopt_path",return_value={}) as adopt:
            workflows.extract(self.host,self.p,{"source_language":"vi"},lambda *a:None,None)
        self.assertEqual(adopt.call_args.kwargs["provenance"]["engine"],"existing")
        self.assertEqual(adopt.call_args.kwargs["provenance"]["asr"],{})

    def test_season_order_and_groups_survive_save(self):
        from fastapi.testclient import TestClient
        other=self.root/("d"*32);other.mkdir()
        separate=self.root/("e"*32);separate.mkdir()
        base=self.host.state(self.p)
        for path,name in ((other,"Tập khác"),(separate,"Bộ khác")):
            self.host.write_json(path/"state.json",{**base,"id":path.name,"name":name})
        with TestClient(self.host.app,base_url="http://127.0.0.1",headers={"X-Studio":"4"}) as client:
            r=client.post("/api/workbench/series/setup",json={"ids":[other.name,self.p.name],"season":"SS1","settings":{"title":"Tên chung","series_title":"Bộ phim A"}})
            self.assertEqual(r.status_code,200,r.text)
            r=client.post("/api/workbench/series/setup",json={"ids":[separate.name],"season":"SS1","settings":{}})
            self.assertEqual(r.status_code,200,r.text)
        a,b,c=self.host.state(other),self.host.state(self.p),self.host.state(separate)
        self.assertEqual((a["episode"],b["episode"]),(1,2))
        self.assertEqual(a["series_group739"],b["series_group739"])
        self.assertNotEqual(a["series_group739"],c["series_group739"])
        self.assertEqual(a["name"],"Tập khác")


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class RealWorkflow(unittest.TestCase):
    def setUp(self):
        ModeSettings.setUp(self)
        subprocess.run(["ffmpeg","-y","-v","error","-f","lavfi","-i","testsrc2=size=128x96:rate=24",
                        "-f","lavfi","-i","sine=frequency=440:sample_rate=24000","-t","2","-c:v","libx264",
                        "-threads","1","-c:a","aac",str(self.p/"film.mp4")],check=True,capture_output=True)
        self.host.update(self.p,seconds=2,media_kind="video")

    def voice(self,duration=1):
        directory=self.p/("narration739_"+"b"*12);directory.mkdir(exist_ok=True)
        sf.write(directory/"Thuyet_minh.wav",np.zeros(round(duration*24000),dtype="float32"),24000)
        (directory/"Thuyet_minh.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nXin chào.\n",encoding="utf-8")
        data={"seconds":duration,"signature":narration.signature("Xin chào.",{})}
        data["fingerprints"]=narration.artifact_fingerprints(directory)
        self.host.write_json(directory/"narration.json",data)
        self.host.update(self.p,narration739={"directory":directory.name})
        return directory

    def test_mux_keeps_video_packets(self):
        directory=self.voice()
        result=narration.render_video(self.host,self.p,{},"Xin chào.",lambda *a:None,None)
        output=directory/"Thuyet_minh.mp4"
        def sha(p):
            return subprocess.run(["ffmpeg","-v","error","-i",str(p),"-map","0:v:0","-c","copy","-f","hash","-hash","sha256","-"],
                                  check=True,capture_output=True).stdout
        self.assertEqual(sha(self.p/"film.mp4"),sha(output))
        self.assertEqual(len(result["files"]),2)

    def test_japanese_embedded_track_avoids_asr_and_keeps_language(self):
        (self.p/"ja.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nこんにちは。\n",encoding="utf-8")
        merged=self.p/"embedded.mp4"
        subprocess.run(["ffmpeg","-y","-v","error","-i",str(self.p/"film.mp4"),"-i",str(self.p/"ja.srt"),
                        "-map","0","-map","1","-c","copy","-c:s","mov_text","-metadata:s:s:0","language=jpn",str(merged)],
                       check=True,capture_output=True)
        merged.replace(self.p/"film.mp4")
        with patch.object(self.host,"extract_accurate_source_srt",side_effect=AssertionError("ASR unnecessary")):
            result=workflows.extract(self.host,self.p,{"source_language":"auto","target_language":"vi","subtitle_screen_lang":"vi","subtitle_mode":"auto"},lambda *a:None,None)
        doc=result["subtitles"]
        self.assertEqual(doc["source_language"],"ja")
        self.assertEqual(doc["cues"][0]["source"],"こんにちは。")
        self.assertEqual(doc["cues"][0]["text"],"")
        report=self.host.read(self.p/"subtitle_report732.json")
        self.assertEqual(report["primary"],"embedded")
        self.assertEqual(report["tracks"]["embedded"]["language"],"ja")

    def test_narration_longer_than_source_rejected(self):
        self.voice(3)
        with self.assertRaisesRegex(ValueError,"không cắt mất lời"):
            narration.render_video(self.host,self.p,{},"Xin chào.",lambda *a:None,None)

    def test_srt_export_reuses_file_without_asr(self):
        self.voice()
        with patch("script_generator.extract_accurate_source_srt",side_effect=AssertionError("ASR called")):
            result=narration.export_srt(self.host,self.p,{},"Xin chào.",lambda *a:None,None)
        self.assertEqual(result["files"][0]["name"],"Thuyet_minh.srt")

    def test_modified_text_cannot_reuse_stale_voice(self):
        self.voice()
        with self.assertRaisesRegex(ValueError,"đã đổi"):
            narration.export_srt(self.host,self.p,{},"Lời mới.",lambda *a:None,None)

    def test_audio_upload_and_mode_http(self):
        from fastapi.testclient import TestClient
        stream=io.BytesIO();sf.write(stream,np.zeros(2400),24000,format="WAV")
        with TestClient(self.host.app,base_url="http://127.0.0.1",headers={"X-Studio":"4"}) as client:
            r=client.post("/api/workbench/media?workflow=transcribe",files={"file":("ban_thu.wav",stream.getvalue(),"audio/wav")})
            self.assertEqual(r.status_code,200,r.text)
            self.assertEqual(r.json()["media_kind"],"audio")
            self.assertEqual(r.json()["workflow"],"transcribe")
            self.assertEqual(client.get(r.json()["source"]).status_code,200)

    def test_wrong_audio_workspace_rejected_http(self):
        from fastapi.testclient import TestClient
        with TestClient(self.host.app,base_url="http://127.0.0.1",headers={"X-Studio":"4"}) as client:
            r=client.post("/api/workbench/media?workflow=review",files={"file":("a.wav",b"not a file","audio/wav")})
            self.assertEqual(r.status_code,400)

    def test_csrf_guard_kept_on_new_routes(self):
        from fastapi.testclient import TestClient
        with TestClient(self.host.app,base_url="http://127.0.0.1") as client:
            self.assertEqual(client.post(f"/api/project/{self.p.name}/workflow",json={"workflow":"vietsub"}).status_code,403)


if __name__ == "__main__":
    unittest.main(verbosity=2)
