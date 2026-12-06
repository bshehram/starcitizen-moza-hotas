"""Arms the browser tripwire (../browser_gate.py, T347) in every Python process whose PYTHONPATH
names this folder: browser_gate.install() puts it there for the processes a test starts, and
run_parallel.py for its units. Python imports `sitecustomize` at start-up, from the first folder of
sys.path that has one; any other sitecustomize this one hides is run after it. Nothing else may
live in this folder: it is on those processes' sys.path."""


def _load():
    import importlib.machinery
    import importlib.util
    import os
    import sys
    here = os.path.dirname(os.path.abspath(__file__))
    if "browser_gate" not in sys.modules:
        spec = importlib.util.spec_from_file_location("browser_gate", os.path.join(os.path.dirname(here),
                                                                                   "browser_gate.py"))
        mod = importlib.util.module_from_spec(spec)
        sys.modules["browser_gate"] = mod
        try:
            spec.loader.exec_module(mod)          # installs the tripwire (R19: with the gate on, the helper's starts pass)
        except BaseException:
            sys.modules.pop("browser_gate", None)
            raise
    rest = [p for p in sys.path if os.path.normcase(os.path.abspath(p or os.curdir)) != os.path.normcase(here)]
    other = importlib.machinery.PathFinder.find_spec("sitecustomize", rest)
    if other is not None and other.loader is not None:
        mod = importlib.util.module_from_spec(other)
        other.loader.exec_module(mod)


_load()
