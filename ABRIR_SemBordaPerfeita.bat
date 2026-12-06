@echo off
chcp 65001 >nul
python -c "import PIL,numpy,pypdf,reportlab,pypdfium2" 2>nul
if errorlevel 1 (
  echo Instalando o que falta, so na primeira vez...
  python -m pip install --quiet pillow numpy pypdf reportlab pypdfium2 docx2pdf
)
python "%~dp0SemBordaPerfeita.py" %*
