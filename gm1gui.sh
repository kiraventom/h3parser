#!/usr/bin/env bash
# Запуск окна-плеера таймлапса (tools/gm1gui.py) двойным кликом.
#
# Что делает:
#   1. ищет Python 3.9+ (сначала .venv рядом с репозиторием, потом системный);
#   2. если PySide6/Pillow нет — создаёт .venv и ставит их туда
#      (системный pip не трогаем: в Debian/Ubuntu он внешне-управляемый);
#   3. запускает окно; аргументы прокидываются дальше, поэтому можно
#      перетащить папку с сейвами прямо на этот файл.
#
# Запуск из терминала:  ./gm1gui.sh [ПАПКА] [--fps N]
# Двойной клик: файл должен быть исполняемым (chmod +x gm1gui.sh) — в
# большинстве файловых менеджеров после этого появляется «Запустить».
#
# Если что-то пошло не так — текст ошибки уходит и в терминал, и в
# ~/.cache/gm1gui-launch.log, а при запуске без терминала ещё и всплывающим
# окном (zenity/kdialog/xmessage), чтобы ошибка не потерялась.
set -u

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE" || exit 1

APP="tools/gm1gui.py"
VENV="$HERE/.venv"
LOG_DIR="${XDG_CACHE_HOME:-$HOME/.cache}"
LOG="$LOG_DIR/gm1gui-launch.log"

mkdir -p "$LOG_DIR" 2>/dev/null || true

say() {
    printf '%s\n' "$*"
    printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" >>"$LOG" 2>/dev/null || true
}

fail() {
    say "ОШИБКА: $*"
    # без терминала (двойной клик) — показать окно, иначе ошибку никто не увидит
    if [ ! -t 1 ]; then
        if command -v zenity >/dev/null 2>&1; then
            zenity --error --no-wrap --title="gm1gui" --text="$*" 2>/dev/null && return
        elif command -v kdialog >/dev/null 2>&1; then
            kdialog --title "gm1gui" --error "$*" 2>/dev/null && return
        elif command -v xmessage >/dev/null 2>&1; then
            xmessage -center "gm1gui: $*" 2>/dev/null && return
        elif command -v notify-send >/dev/null 2>&1; then
            notify-send -a gm1gui "gm1gui" "$*" 2>/dev/null && return
        fi
    fi
    exit 1
}

py_ok() {
    "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' \
        >/dev/null 2>&1
}

deps_ok() {
    "$1" -c 'import PIL, PySide6' >/dev/null 2>&1
}

# --- 1. чем запускать -------------------------------------------------------
PY=""
if [ -x "$VENV/bin/python" ] && py_ok "$VENV/bin/python" \
        && deps_ok "$VENV/bin/python"; then
    PY="$VENV/bin/python"
else
    for cand in python3 python; do
        if command -v "$cand" >/dev/null 2>&1 && py_ok "$cand" \
                && deps_ok "$cand"; then
            PY="$cand"
            break
        fi
    done
fi

# --- 2. если зависимостей нет — поставить в .venv ---------------------------
if [ -z "$PY" ]; then
    BASE=""
    for cand in python3 python; do
        if command -v "$cand" >/dev/null 2>&1 && py_ok "$cand"; then
            BASE="$cand"
            break
        fi
    done
    [ -n "$BASE" ] || fail "не найден Python 3.9+. Поставь его: sudo apt install python3 python3-venv"

    say "Зависимостей нет — создаю .venv и ставлю Pillow + PySide6…"
    if [ ! -x "$VENV/bin/python" ]; then
        "$BASE" -m venv "$VENV" 2>>"$LOG" \
            || fail "не удалось создать .venv (в Debian нужен пакет python3-venv: sudo apt install python3-venv)"
    fi
    "$VENV/bin/python" -m pip install --upgrade pip >>"$LOG" 2>&1 || true
    # PySide6-Essentials — только QtCore/QtGui/QtWidgets/QtTest (281 МБ вместо
    # 710 у полного PySide6 с WebEngine); для окна и тестов хватает
    if ! "$VENV/bin/python" -m pip install pillow PySide6-Essentials >>"$LOG" 2>&1; then
        fail "pip не смог поставить Pillow/PySide6. Поставь вручную:
    $BASE -m venv .venv
    .venv/bin/pip install pillow PySide6-Essentials
Подробности: $LOG"
    fi
    PY="$VENV/bin/python"
fi

[ -f "$APP" ] || fail "нет файла $APP — скрипт должен лежать в корне репозитория h3parser"

# --- 3. запуск --------------------------------------------------------------
say "Запускаю $APP ${*:-<без аргументов>}"
# stderr идёт и на экран, и в лог: при двойном клике терминала нет, и без
# этого traceback терялся бы полностью
"$PY" "$APP" "$@" 2> >(tee -a "$LOG" >&2)
rc=$?
if [ "$rc" -ne 0 ]; then
    fail "gm1gui завершился с кодом $rc. Лог: $LOG"
fi
exit 0
