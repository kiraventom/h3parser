"""Minimal stub of wxPython: everything is a permissive dummy."""
import sys as _sys

class _Dummy(object):
    def __init__(self, *a, **kw):
        pass
    def __getattr__(self, item):
        return _Dummy()
    def __call__(self, *a, **kw):
        return _Dummy()
    def __iter__(self):
        return iter((_Dummy(), _Dummy()))

def __getattr__(name):
    if name.startswith('__'):
        raise AttributeError(name)
    return type(name, (_Dummy,), {})


class _Finder(object):
    def find_module(self, fullname, path=None):
        return self if fullname.startswith('wx.') else None
    def find_spec(self, fullname, path=None, target=None):
        if not fullname.startswith('wx.'):
            return None
        import importlib.machinery as _m
        return _m.ModuleSpec(fullname, self)
    def create_module(self, spec):
        import types
        mod = types.ModuleType(spec.name)
        mod.__path__ = []
        mod.__getattr__ = lambda name: (type(name, (_Dummy,), {}) if not name.startswith('__') else (_ for _ in ()).throw(AttributeError(name)))
        return mod
    def exec_module(self, module):
        pass

_sys.meta_path.insert(0, _Finder())
