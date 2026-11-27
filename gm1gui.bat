@echo off
rem Запуск окна-плеера таймлапса (tools\gm1gui.py) двойным кликом по этому файлу.
rem
rem Что делает:
rem   1. ищет Python 3.9+ (сначала .venv рядом с репозиторием, потом py/python);
rem   2. если PySide6/Pillow нет — создаёт .venv и ставит их туда;
rem   3. запускает окно через pythonw.exe, чтобы не висела чёрная консоль.
rem
rem Папку с сейвами можно просто перетащить мышью на этот файл — путь уйдёт
rem в программу первым аргументом.
rem
rem Если окно не появилось: лог лежит в %TEMP%\gm1gui.log, а этот файл можно
rem запустить из командной строки (cmd) — тогда все сообщения будут на экране.
setlocal EnableExtensions EnableDelayedExpansion
title gm1gui
cd /d "%~dp0"

set "APP=tools\gm1gui.py"
set "VENV=%CD%\.venv"
set "VPY=%VENV%\Scripts\python.exe"
if defined TEMP (set "LOGFILE=%TEMP%\gm1gui.log") else (set "LOGFILE=%CD%\gm1gui.log")

if not exist "%APP%" (
    echo Не найден %APP%.
    echo Файл должен лежать в корне репозитория h3parser, рядом с папкой tools.
    echo.
    pause
    exit /b 1
)

rem --- 1. чем запускать: сначала готовый .venv, потом системный Python -------
set "PY="
if exist "%VPY%" (
    "%VPY%" -c "import PIL, PySide6" >nul 2>&1 && set "PY=%VPY%"
)

if not defined PY (
    for %%P in (py python) do (
        if not defined PY (
            %%P -c "import sys" >nul 2>&1 && (
                %%P -c "import PIL, PySide6" >nul 2>&1 && set "PY=%%P"
            )
        )
    )
)

rem --- 2. нет зависимостей — ставим в .venv ----------------------------------
if not defined PY (
    set "BASE="
    for %%P in (py python python3) do (
        if not defined BASE (
            %%P -c "import sys" >nul 2>&1 && set "BASE=%%P"
        )
    )
    if not defined BASE goto :nopython

    echo Зависимостей нет — создаю .venv и ставлю Pillow + PySide6.
    echo Это делается один раз и может занять пару минут.
    echo.
    if not exist "%VPY%" (
        %BASE% -m venv "%VENV%"
        if errorlevel 1 goto :venvfail
    )
    "%VPY%" -m pip install --upgrade pip >nul 2>&1
    rem PySide6-Essentials — только QtCore/QtGui/QtWidgets/QtTest (вдвое
    rem меньше полного PySide6 с WebEngine), для окна и тестов хватает
    "%VPY%" -m pip install pillow PySide6-Essentials
    if errorlevel 1 goto :pipfail
    set "PY=%VPY%"
)

rem --- 3. быстрая проверка, что модуль вообще импортируется -------------------
"%PY%" -c "import sys; sys.path.insert(0, 'tools'); import gm1gui" 2>>"%LOGFILE%"
if errorlevel 1 (
    echo.
    echo Python не смог импортировать gm1gui. Подробности ниже и в %LOGFILE%:
    echo.
    type "%LOGFILE%"
    echo.
    pause
    exit /b 1
)

rem --- 4. запуск без консоли --------------------------------------------------
set "PYW="
if /i "%PY%"=="%VPY%" (
    if exist "%VENV%\Scripts\pythonw.exe" set "PYW=%VENV%\Scripts\pythonw.exe"
)
if not defined PYW (
    for %%P in (py python) do (
        if not defined PYW (
            %%P -c "import sys" >nul 2>&1 && (
                %%P -c "import sys; print(sys.executable)" >"%TEMP%\gm1py.txt" 2>nul
                for /f "usebackq delims=" %%E in ("%TEMP%\gm1py.txt") do (
                    if exist "%%~dpEpythonw.exe" set "PYW=%%~dpEpythonw.exe"
                )
            )
        )
    )
)

if defined PYW (
    rem pythonw — процесс с графической подсистемой: cmd его не ждёт,
    rem поэтому консоль закрывается сразу, а окно остаётся
    "%PYW%" "%APP%" %* >>"%LOGFILE%" 2>&1
) else (
    rem запасной путь: тот же питон, но с консолью (видно ошибки)
    "%PY%" "%APP%" %*
    if errorlevel 1 (
        echo.
        echo gm1gui завершился с ошибкой. Лог: %LOGFILE%
        pause
    )
)
exit /b 0

:nopython
echo.
echo Не найден Python 3.9+.
echo Поставь его с https://www.python.org/downloads/windows/
echo При установке отметь галочку "Add python.exe to PATH".
echo.
pause
exit /b 1

:venvfail
echo.
echo Не удалось создать .venv рядом с репозиторием.
echo Проверь, что путь не слишком длинный и есть права на запись.
echo.
pause
exit /b 1

:pipfail
echo.
echo pip не смог поставить Pillow и PySide6 (нужен интернет).
echo Можно поставить вручную:
echo     %BASE% -m venv .venv
echo     .venv\Scripts\pip install pillow PySide6-Essentials
echo.
pause
exit /b 1
