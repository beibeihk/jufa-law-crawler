@echo off
setlocal

python -m pip install --upgrade pip
python -m pip install -r requirements.txt

python -m PyInstaller ^
  --noconfirm ^
  --clean ^
  --windowed ^
  --name JufaLawCrawler ^
  main.py

echo Build complete. EXE path: dist\JufaLawCrawler\JufaLawCrawler.exe
endlocal
