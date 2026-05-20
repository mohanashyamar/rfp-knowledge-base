@echo off
echo ============================================================
echo  HuggingFace ^> E2E Model Manager
echo ============================================================
echo.
echo  Installing dependencies...
call ..\..\venv\Scripts\activate.bat 2>nul || call ..\..\.venv\Scripts\activate.bat 2>nul
pip install fastapi uvicorn boto3 huggingface_hub requests -q
echo.
echo  Starting server at http://localhost:7860
echo.
python server.py
pause
