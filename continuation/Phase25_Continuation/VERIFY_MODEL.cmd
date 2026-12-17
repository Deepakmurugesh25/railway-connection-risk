@echo off
cd /d "%~dp0"
py "%~dp0verify_and_score.py" --root "%~dp0..\.." --copy "%~dp0..\Phase 25 - Live Operational Validation\05_MODELS\C_upstream_schedule__Random_Forest.joblib"
pause
