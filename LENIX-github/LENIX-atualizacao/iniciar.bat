@echo off
rem Abre a LENIX neste computador Windows. Precisa de Python 3.11 ou mais novo (python.org).
cd /d "%~dp0"
if not exist .venv py -3 -m venv .venv || goto erro
call .venv\Scripts\activate.bat
python -m pip install -q -r backend\requirements.txt || goto erro
if not exist frontend\dist\index.html (cd frontend ^&^& call npm install ^&^& call npm run build ^&^& cd ..)
start "" http://localhost:8000
echo LENIX em http://localhost:8000  (feche esta janela para encerrar)
cd backend
python -m uvicorn app.main:app --port 8000
goto fim
:erro
echo Nao foi possivel preparar o ambiente. Confira se o Python esta instalado e se ha internet.
:fim
pause
