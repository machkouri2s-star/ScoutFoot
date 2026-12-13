@echo off
echo === ScoutFoot : installation (partie plateforme) ===
py -3.12 -m venv venv
if errorlevel 1 (
  echo.
  echo ERREUR : Python 3.12 est introuvable. Installez-le depuis python.org puis relancez ce fichier.
  pause
  exit /b 1
)
call venv\Scripts\activate
pip install --default-timeout=200 --retries 10 streamlit pandas numpy plotly scipy matplotlib opencv-python
echo.
echo Installation terminee. Double-cliquez maintenant sur lancer.bat
pause
