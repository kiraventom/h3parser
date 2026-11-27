"""Заглушка polib.

h3sed импортирует polib на верхнем уровне (модуль i18n) для чтения .po/.mo
переводов интерфейса. Нам переводы не нужны — метаданные существ и артефактов
берутся по английским именам. Заглушка нужна только чтобы пакет импортировался
в окружении без polib.

Если настоящий polib установлен, он имеет приоритет: путь к этой заглушке
добавляется в конец sys.path.
"""


class _EmptyPOFile(list):
    """Пустой .po-файл: ноль записей."""

    def __init__(self, *args, **kwargs):
        super().__init__()
        self.metadata = {}

    def translated_entries(self):
        return iter(())

    def untranslated_entries(self):
        return iter(())


def pofile(*args, **kwargs):
    return _EmptyPOFile()


def mofile(*args, **kwargs):
    return _EmptyPOFile()


def detect_encoding(*args, **kwargs):
    return "utf-8"


def _pofile_or_mofile(fpath, *args, **kwargs):
    return _EmptyPOFile()
