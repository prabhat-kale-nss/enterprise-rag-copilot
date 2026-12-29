# Creates all datasets and knowledge-base documents again. The result is identical every time.
Set-Location $PSScriptRoot
.\.venv\Scripts\python.exe -m datagen.generate