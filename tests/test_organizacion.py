import pytest

from montage_sonidos.organizacion import es_mio, tema, variante


@pytest.mark.parametrize("nombre, esperado", [
    ("SX Jump", True), ("SX-2 Separate Ways", True), ("sx Kay & Lavender", True),
    ("SXR Lead", False), ("Telephone Call", False), ("SX", True), ("SX2 Jump", True),
])
def test_es_mio(nombre, esperado):
    assert es_mio(nombre, "SX") is esperado


@pytest.mark.parametrize("nombre, esperado", [
    ("SX Jump", "Jump"), ("SX-2 Separate Ways", "Separate Ways"),
    ("SX Jrney Dont Stop *", "Jrney Dont Stop"), ("Dark Mini   ", "Dark Mini"),
])
def test_tema_quita_prefijo_variante_y_asterisco(nombre, esperado):
    assert tema(nombre, "SX") == esperado


def test_variante():
    assert variante("SX-2 Separate Ways", "SX") == 2
    assert variante("SX Separate Ways", "SX") == 1


def test_prefijo_configurable():
    assert es_mio("ZZ Hola", "ZZ") and tema("ZZ Hola", "ZZ") == "Hola"
    assert not es_mio("SX Hola", "ZZ")
