"""Offline UI-flow regression tests using a Streamlit test double, not a browser."""
from contextlib import nullcontext
from pathlib import Path
import runpy
import sys
import types

import pytest
from src import gis, legends


class StopRun(Exception):
    pass


class FakeStreamlit(types.ModuleType):
    def __init__(self):
        super().__init__('streamlit')
        self.sidebar = self
        self.session_state = {}
        self.values = {}
        self.clicked = set()
        self.buttons = {}
        self.plots = 0
        self.errors = []
        self.downloads = []

    def cache_data(self, **kw): return lambda f: f
    def checkbox(self, label, value=False, **kw): return self.values.get(label, value)
    def text_input(self, label, value='', **kw): return self.values.get(label, value)
    def selectbox(self, label, options, index=0, **kw): return list(options)[index]
    def multiselect(self, label, options, default=None, **kw): return default or []
    def select_slider(self, label, options, value, **kw): return self.values.get(label, value)
    def number_input(self, label, *args, **kw): return kw.get('value', args[2] if len(args)>2 else 0)
    def slider(self, label, minimum, maximum, value, **kw): return self.values.get(label, value)
    def radio(self, label, options, **kw): return self.values.get(label, options[0])
    def button(self, label, disabled=False, **kw):
        self.buttons[label] = disabled
        return not disabled and label in self.clicked
    def status(self, *args, **kw): return nullcontext(self)
    def update(self, **kw): pass
    def expander(self, *args, **kw): return nullcontext(self)
    def spinner(self, *args, **kw): return nullcontext(self)
    def columns(self, spec): return [self for _ in spec]
    def pyplot(self, *args, **kw): self.plots += 1
    def error(self, msg): self.errors.append(msg)
    def stop(self): raise StopRun
    def download_button(self, label, *args, **kw): self.downloads.append(label)
    def __getattr__(self, name):
        if name.startswith('__'): raise AttributeError(name)
        return lambda *args, **kw: None


@pytest.fixture
def fake(monkeypatch):
    st = FakeStreamlit()
    monkeypatch.setitem(sys.modules, 'streamlit', st)
    def forbidden(*args, **kw):
        raise AssertionError('No network is allowed in this test')
    monkeypatch.setattr(gis.requests, 'get', forbidden)
    return st


def run_app():
    try:
        runpy.run_path(str(Path(__file__).resolve().parents[1] / 'app.py'))
    except StopRun:
        pass


def test_initial_page_does_not_query_or_render(fake):
    run_app()
    assert 'result' not in fake.session_state
    assert fake.plots == 0
    assert fake.buttons['Consultar mapa'] is True
    assert fake.buttons['Calcular / actualizar leyendas'] is True


def test_map_and_legend_independent(fake, monkeypatch):
    fake.values['Modo de demostración sin internet (datos sintéticos)'] = True
    fake.clicked = {'Consultar mapa'}
    run_app()
    initial = fake.session_state['result']
    assert initial['legends'] == {}
    assert initial['legend_filter'] is None
    assert fake.plots == 1
    assert fake.buttons['Calcular / actualizar leyendas'] is False
    fake.values['Vista'] = 'Documentación de salida'
    fake.clicked = set()
    run_app()
    assert fake.buttons['Preparar PDF y paquete GIS'] is True
    fake.values['Vista'] = 'Leyendas y atributos'
    fake.clicked = {'Calcular / actualizar leyendas'}
    run_app()
    result = fake.session_state['result']
    assert result['images'] is initial['images']
    assert result['legend_filter'] is True
    assert len(result['legends']['0_8']['records']) == 2
    assert fake.plots == 1
    # An opacity or section change in map view must not recompute the legend.
    def forbidden(*args, **kw): raise AssertionError('Unexpected legend calculation')
    monkeypatch.setattr(legends, 'compose_legends', forbidden)
    fake.values['Vista'] = 'Mapa UTM'
    fake.clicked = set()
    run_app()
    assert fake.plots == 2
    assert fake.session_state['result'] is result


def test_combined_mode(fake):
    fake.values['Modo de demostración sin internet (datos sintéticos)'] = True
    fake.values['Calcular también las leyendas al consultar'] = True
    fake.clicked = {'Consultar mapa'}
    run_app()
    result = fake.session_state['result']
    assert result['legend_filter'] is True
    assert len(result['legends']['0_8']['records']) == 2
    assert 'legend_seconds' in result
