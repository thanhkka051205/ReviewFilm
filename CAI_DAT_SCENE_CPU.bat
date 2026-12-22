@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"
echo === Cai dat bo tach canh CPU (PySceneDetect + OpenCLIP + TransNetV2 tuy chon) ===
pip install --upgrade scenedetect opencv-python pillow numpy
echo.
echo [Tuy chon] Neu muon gom canh bang AI OpenCLIP ViT-B-32 (nhe, chay CPU):
echo   pip install open_clip_torch
echo [Tuy chon] Neu muon tinh chinh fade/dissolve bang TransNetV2:
echo   pip install transnetv2-pytorch
echo.
echo Chay thu script doc lap:
echo   python cpu_scene_pipeline.py "ten_phim.mp4" --srt "phu_de.srt" --glossary "glossary_tien_nghich.json" --min-block-sec 6 --max-block-sec 8
pause
