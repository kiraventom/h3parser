"""Распаковка архива с сейвами и разбор даты из имени файла.

Поддерживаются: каталог с .GM1/.GM2, .tar/.tar.gz/.tgz/.tar.bz2/.tar.xz, .zip,
одиночный .gz (внутри tar). Имена сейвов HotA — <месяц><неделя><день>,
например 111.GM1 ... 342.GM1 (или те же имена с .GM2 — сейвы мультиплеера);
допускаются варианты с разделителями.
"""
import gzip
import os
import re
import shutil
import tarfile
import tempfile
import zipfile

SAVE_SUFFIXES = (".gm1", ".gm2", ".h3m", ".sav")

_DAY_PATTERNS = (
    re.compile(r"^(\d)(\d)(\d)$"),                       # 111
    re.compile(r"^(\d{1,2})[_\-.](\d{1,2})[_\-.](\d{1,2})$"),  # 1_1_1, 1.1.1
    re.compile(r"^(\d{1,2})[_\-.](\d{1,2})[_\-.](\d{1,2})[_\-.]", re.I),  # 1_1_1_autosave
)


def parse_day(filename):
    """Имя файла -> (месяц, неделя, день) или None."""
    stem = os.path.basename(filename)
    low = stem.lower()
    for suf in SAVE_SUFFIXES:
        if low.endswith(suf):
            stem = stem[: -len(suf)]
            break
    stem = stem.strip().strip(".")
    for rgx in _DAY_PATTERNS:
        m = rgx.match(stem)
        if m:
            mm, ww, dd = (int(x) for x in m.groups())
            if 1 <= ww <= 12 and 1 <= dd <= 7:
                return mm, ww, dd
    # последняя попытка: три числа подряд в строке вида "AutoSave 1 2 3"
    nums = re.findall(r"\d{1,2}", stem)
    if len(nums) >= 3:
        mm, ww, dd = (int(x) for x in nums[:3])
        if 1 <= ww <= 12 and 1 <= dd <= 7:
            return mm, ww, dd
    return None


def _looks_like_save(name):
    return name.lower().endswith(SAVE_SUFFIXES)


def unpack(src, workdir):
    """Разложить архив в workdir (если нужно) и вернуть список путей к сейвам."""
    os.makedirs(workdir, exist_ok=True)

    if os.path.isdir(src):
        saves = []
        for root, _dirs, files in os.walk(src):
            saves += [os.path.join(root, f) for f in files if _looks_like_save(f)]
        return sorted(saves)

    if zipfile.is_zipfile(src):
        with zipfile.ZipFile(src) as zf:
            zf.extractall(workdir)
    else:
        try:
            with tarfile.open(src, "r:*") as tf:
                tf.extractall(workdir)
        except tarfile.TarError:
            # одиночный gz: возможно, это gzip-нутый tar
            plain = os.path.join(workdir, "_unpacked.bin")
            with gzip.open(src, "rb") as fin, open(plain, "wb") as fout:
                shutil.copyfileobj(fin, fout)
            try:
                with tarfile.open(plain, "r:") as tf:
                    tf.extractall(workdir)
                os.unlink(plain)
            except tarfile.TarError:
                # просто gzip-нутый одиночный сейв
                target = os.path.join(workdir, "single.GM1")
                shutil.move(plain, target)
                return [target]

    saves = []
    for root, _dirs, files in os.walk(workdir):
        saves += [os.path.join(root, f) for f in files if _looks_like_save(f)]
    return sorted(saves)


def collect(saves):
    """Отсортировать сейвы по (месяц, неделя, день); вернуть [(day, path)].

    Файлы, из имени которых день не читается, отбрасываются (их список
    возвращается вторым элементом).
    """
    known, skipped = [], []
    for path in saves:
        day = parse_day(path)
        if day is None:
            skipped.append(path)
        else:
            known.append((day, path))
    known.sort(key=lambda x: x[0])
    return known, skipped


def staging_dir(base=None):
    return tempfile.mkdtemp(prefix="homm3saves-", dir=base)
