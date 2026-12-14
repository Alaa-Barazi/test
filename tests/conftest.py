"""Test harness for Cloud_Ex1.ipynb.

The notebook is never modified. Each test loads a cell's source from the
notebook JSON, strips IPython-only syntax (``!shell`` and ``%magic`` lines),
and executes it in an isolated namespace where every external dependency is
replaced with a fake:

* ``ipywidgets``            -> minimal in-memory widget implementation
* ``IPython`` / ``display`` -> MagicMocks
* ``google.colab``          -> MagicMock for ``_publish``
* Google Drive file paths   -> redirected into pytest's ``tmp_path``
"""
import builtins
import json
import sys
import types
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

NOTEBOOK = Path(__file__).resolve().parent.parent / "Cloud_Ex1.ipynb"
DRIVE_DIR = "/content/drive/MyDrive/Colab Notebooks/"


def load_cell_source(index):
    """Return the runnable Python source of notebook cell ``index``."""
    nb = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
    cell = nb["cells"][index]
    assert cell["cell_type"] == "code", f"cell {index} is not a code cell"
    lines = "".join(cell["source"]).splitlines()
    return "\n".join(l for l in lines if not l.lstrip().startswith(("!", "%")))


# --------------------------------------------------------------------------
# Fake ipywidgets
# --------------------------------------------------------------------------
class _Widget:
    def __init__(self, value="", description="", options=None,
                 button_style="", **kwargs):
        self._observers = []
        self._value = value
        self.description = description
        self.options = list(options) if options is not None else []
        self.button_style = button_style
        self.disabled = False
        self.layout = SimpleNamespace(display=None)

    def observe(self, handler, names=None):
        if isinstance(names, str):
            names = [names]
        self._observers.append((handler, names))

    @property
    def value(self):
        return self._value

    @value.setter
    def value(self, new):
        old, self._value = self._value, new
        if old == new:
            return
        change = {"type": "change", "name": "value",
                  "old": old, "new": new, "owner": self}
        for handler, names in list(self._observers):
            if names is None or "value" in names:
                handler(change)


class Text(_Widget):
    pass


class Textarea(_Widget):
    pass


class Dropdown(_Widget):
    pass


class Button(_Widget):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._click_handlers = []

    def on_click(self, handler):
        self._click_handlers.append(handler)

    def click(self):
        for handler in self._click_handlers:
            handler(self)


class Output(_Widget):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.clear_count = 0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def clear_output(self, *args, **kwargs):
        self.clear_count += 1


class VBox(_Widget):
    def __init__(self, children=(), **kwargs):
        super().__init__(**kwargs)
        self.children = list(children)


def _make_ipywidgets_module():
    mod = types.ModuleType("ipywidgets")
    for cls in (Text, Textarea, Dropdown, Button, Output, VBox):
        setattr(mod, cls.__name__, cls)
    mod.widgets = mod  # supports `from ipywidgets import widgets`
    return mod


# --------------------------------------------------------------------------
# Fixtures
# --------------------------------------------------------------------------
@pytest.fixture
def fakes(monkeypatch):
    """Install fake external modules into sys.modules for one test."""
    display = MagicMock(name="display")
    display_html = MagicMock(name="display_html")
    publish = MagicMock(name="_publish")

    ipy = types.ModuleType("IPython")
    ipy_display = types.ModuleType("IPython.display")
    ipy_display.display = display
    ipy_display.display_html = display_html
    ipy_display.HTML = MagicMock(name="HTML")
    ipy_core = types.ModuleType("IPython.core")
    ipy_core_display = types.ModuleType("IPython.core.display")
    ipy_core_display.display_html = display_html
    ipy.display = ipy_display
    ipy.core = ipy_core
    ipy_core.display = ipy_core_display

    google = types.ModuleType("google")
    colab = types.ModuleType("google.colab")
    colab_output = types.ModuleType("google.colab.output")
    colab_output._publish = publish
    google.colab = colab
    colab.output = colab_output

    modules = {
        "ipywidgets": _make_ipywidgets_module(),
        "IPython": ipy,
        "IPython.display": ipy_display,
        "IPython.core": ipy_core,
        "IPython.core.display": ipy_core_display,
        "google": google,
        "google.colab": colab,
        "google.colab.output": colab_output,
    }
    for name, mod in modules.items():
        monkeypatch.setitem(sys.modules, name, mod)

    return SimpleNamespace(display=display, display_html=display_html,
                           publish=publish)


@pytest.fixture
def drive(tmp_path):
    """A temp directory standing in for the Colab Google Drive folder."""
    return tmp_path


@pytest.fixture
def run_cell(fakes, drive):
    """Execute a notebook cell and return its resulting namespace."""

    def fake_open(path, *args, **kwargs):
        path = str(path)
        if path.startswith(DRIVE_DIR):
            path = str(drive / path[len(DRIVE_DIR):])
        return builtins.open(path, *args, **kwargs)

    def _run(index, **preset):
        ns = {"__name__": "__notebook__", "open": fake_open,
              "display": fakes.display}  # Colab provides display() globally
        ns.update(preset)
        exec(compile(load_cell_source(index), f"<cell {index}>", "exec"), ns)
        return ns

    return _run
