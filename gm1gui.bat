@echo off
rem ---------------------------------------------------------------------------
rem  Запуск окна-плеера таймлапса (tools\gm1gui.py) — двойной клик по этому файлу.
rem
rem  ВАЖНО при правке файла: он должен остаться в UTF-8 (без BOM) и с CRLF.
rem  Строка "chcp 65001" ниже переключает консоль на UTF-8: без неё cmd.exe
rem  читает русский текст в OEM-кодировке (866) и печатает вместо слов кашу.
rem  Переводы строк LF ломают в cmd.exe разбор многострочных блоков "if (...)" —
rem  переменные внутри блока оказываются пустыми, и вместо "py -m venv" летит
rem  "-m не является внутренней или внешней командой". Поэтому вся логика здесь
rem  собрана БЕЗ блоков в скобках: только goto, метки и подпрограммы call.
rem
rem  Что делает:
rem    1. ищет Python 3.9+ с Pillow и PySide6: сначала .venv рядом с репозиторием,
rem       потом py / python / python3 из PATH;
rem    2. если зависимостей нет — создаёт .venv и ставит Pillow + PySide6-Essentials;
rem    3. проверяет, что gm1gui импортируется, и запускает окно через pythonw.exe,
rem       чтобы не висела чёрная консоль.
rem
rem  Папку с сейвами можно перетащить мышью на этот файл — путь уйдёт программе
rem  первым аргументом. Лог: %TEMP%\gm1gui.log
rem ---------------------------------------------------------------------------
chcp 65001 >nul 2>&1
setlocal EnableExtensions
title gm1gui
cd /d "%~dp0"

set "APP=tools\gm1gui.py"
set "VENV=%CD%\.venv"
set "VPY=%VENV%\Scripts\python.exe"

set "LOGFILE=%CD%\gm1gui.log"
if defined TEMP set "LOGFILE=%TEMP%\gm1gui.log"

if not exist "%APP%" goto :noapp

rem --- 1. чем запускать: сначала готовый .venv --------------------------------
set "PY="
if not exist "%VPY%" goto :no_venv
"%VPY%" -c "import PIL, PySide6" >nul 2>&1
if not errorlevel 1 set "PY=%VPY%"
:no_venv

rem --- 1b. потом системный Python, в котором уже есть зависимости -------------
if defined PY goto :have_py
call :probe py
if defined PY goto :have_py
call :probe python
if defined PY goto :have_py
call :probe python3
:have_py

if defined PY goto :run

rem --- 2. зависимостей нет — ставим их в .venv --------------------------------
set "BASE="
call :probe_base py
if not defined BASE call :probe_base python
if not defined BASE call :probe_base python3
if not defined BASE goto :nopython

echo.
echo Зависимостей нет — создаю .venv и ставлю Pillow + PySide6-Essentials.
echo Это делается один раз и может занять пару минут.
echo.

if exist "%VPY%" goto :venv_ready
echo Создаю .venv интерпретатором "%BASE%" ...
"%BASE%" -m venv "%VENV%"
if not exist "%VPY%" goto :venvfail
:venv_ready

"%VPY%" -m pip install --upgrade pip >>"%LOGFILE%" 2>&1
echo Ставлю зависимости, прогресс пишется в "%LOGFILE%" ...
"%VPY%" -m pip install pillow PySide6-Essentials >>"%LOGFILE%" 2>&1
if errorlevel 1 goto :pipfail
set "PY=%VPY%"

rem --- 3. быстрая проверка, что модуль вообще импортируется -------------------
:run
"%PY%" -c "import sys; sys.path.insert(0, 'tools'); import gm1gui" 2>>"%LOGFILE%"
if errorlevel 1 goto :importfail

rem --- 4. запуск без консоли ---------------------------------------------------
set "PYW="
call :find_pythonw "%PY%"
echo %DATE% %TIME%  запуск: "%PY%"  %APP% %*>>"%LOGFILE%"
if not defined PYW goto :run_console

rem start — чтобы cmd не ждал закрытия окна и консоль убиралась сразу;
rem pythonw.exe — GUI-подсистема, поэтому stderr всё равно уходит в лог
start "" "%PYW%" "%APP%" %* >>"%LOGFILE%" 2>&1
exit /b 0

:run_console
rem pythonw рядом с интерпретатором не нашёлся — запускаем с консолью,
rem чтобы ошибки было видно
"%PY%" "%APP%" %*
if errorlevel 1 goto :appfail
exit /b 0

rem ===========================================================================
rem  подпрограммы
rem ===========================================================================

:probe
rem  %1 — имя лаунчера (py / python / python3): он есть И в нём есть PIL+PySide6?
"%~1" -c "import sys" >nul 2>&1
if errorlevel 1 goto :eof
"%~1" -c "import PIL, PySide6" >nul 2>&1
if errorlevel 1 goto :eof
set "PY=%~1"
goto :eof

:probe_base
rem  %1 — имя интерпретатора, которым можно создать venv (пакеты не проверяем)
"%~1" -c "import sys" >nul 2>&1
if errorlevel 1 goto :eof
set "BASE=%~1"
goto :eof

:find_pythonw
rem  %1 — интерпретатор; ищем pythonw.exe рядом с его sys.executable
set "PYEXE=%CD%\gm1pyexe.txt"
if defined TEMP set "PYEXE=%TEMP%\gm1pyexe.txt"
"%~1" -c "import sys; print(sys.executable)" >"%PYEXE%" 2>nul
if errorlevel 1 goto :eof
set "EXE="
for /f "usebackq delims=" %%E in ("%PYEXE%") do set "EXE=%%E"
if not defined EXE goto :eof
for %%E in ("%EXE%") do if exist "%%~dpEpythonw.exe" set "PYW=%%~dpEpythonw.exe"
goto :eof

rem ===========================================================================
rem  ошибки и диагностика
rem ===========================================================================

:noapp
echo.
echo Не найден "%APP%".
echo Файл должен лежать в корне репозитория h3parser, рядом с папкой tools.
goto :diag

:nopython
echo.
echo Не найден Python 3.9+ (ни py, ни python, ни python3).
echo Поставь его с https://www.python.org/downloads/windows/
echo При установке отметь галочку "Add python.exe to PATH".
goto :diag

:venvfail
echo.
echo Не удалось создать .venv рядом с репозиторием.
echo Проверь, что в пути нет слишком длинных имён и что есть права на запись.
goto :diag

:pipfail
echo.
echo pip не смог поставить Pillow и PySide6-Essentials (нужен интернет).
echo Можно поставить вручную:
echo     "%BASE%" -m venv .venv
echo     .venv\Scripts\python.exe -m pip install pillow PySide6-Essentials
echo Подробности: "%LOGFILE%"
goto :diag

:importfail
echo.
echo Python не смог импортировать gm1gui. Подробности ниже и в "%LOGFILE%":
echo.
type "%LOGFILE%"
goto :diag

:appfail
echo.
echo gm1gui завершился с ошибкой. Лог: "%LOGFILE%"
goto :diag

:diag
echo.
echo --- диагностика -----------------------------------------------------------
echo   каталог : "%CD%"
echo   python  : "%PY%"
echo   venv    : "%VENV%"
where py 2>nul
where python 2>nul
where python3 2>nul
echo.
echo Нажми любую клавишу, чтобы закрыть окно.
pause >nul
exit /b 1
