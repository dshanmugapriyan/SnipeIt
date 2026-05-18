@echo off
REM Start the Flask app using the project virtual environment
if exist ".venv\Scripts\python.exe" (
    .venv\Scripts\python.exe app.py
) else (
    echo Virtual environment not found. Please create it first.
)
