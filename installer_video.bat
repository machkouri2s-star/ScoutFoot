@echo off
echo === ScoutFoot : installation du module video (long, 10 a 30 minutes) ===
call venv\Scripts\activate
pip install --default-timeout=200 --retries 10 ultralytics
python -c "import ultralytics; print('VIDEO OK')"
pause
