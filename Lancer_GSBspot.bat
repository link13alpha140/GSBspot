@echo off
cd /d A:\GSBspot
echo Lancement de GSBspot sur http://localhost:8000 ...
start "" http://localhost:8000
A:\GSBspot\.venv\Scripts\uvicorn.exe server:app --host 0.0.0.0 --port 8000
