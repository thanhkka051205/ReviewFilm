@echo off
setlocal
cd /d "%~dp0"
if not defined REVIEW_VULKAN_ASR set "REVIEW_VULKAN_ASR=1"
if not defined REVIEW_VULKAN_GPU_NAME set "REVIEW_VULKAN_GPU_NAME=AMD Radeon RX 6550M"
if not defined GGML_VK_VISIBLE_DEVICES set "GGML_VK_VISIBLE_DEVICES=2"
call CHAY_STUDIO.bat
exit /b %errorlevel%
