from conftest import armar_ysfc, bloque_registros, registro_data, registro_entr
from montage_sonidos.cli import main
from montage_sonidos.inventario import duplicados, resumen


def _escribir(tmp_path, nombre, bloques):
    ruta = tmp_path / nombre
    ruta.write_bytes(armar_ysfc(bloques))
    return ruta


def _libreria(tmp_path, nombre="lib.X7L", nombre_perf="Mi Piano"):
    return _escribir(tmp_path, nombre, [
        ("EPFM", bloque_registros("EPFM", [registro_entr(3, 0x0c, 0x3f1000, f"1:{nombre_perf}", nombre_perf,
                                                         cola=b"\x00\x01\x00\x01")])),
        ("EWIM", bloque_registros("EWIM", [registro_entr(4, 0x0c, 0x10001, "256:a.wav", "")])),
        ("DPFM", bloque_registros("DPFM", [registro_data(b"abc")])),
        ("DWIM", bloque_registros("DWIM", [registro_data(b"wave")])),
    ])


def test_inspeccionar_muestra_bloques(tmp_path, capsys):
    assert main(["inspeccionar", str(_libreria(tmp_path))]) == 0
    salida = capsys.readouterr().out
    assert "Versión: 4.0.3" in salida
    assert "EPFM" in salida


def test_inspeccionar_lista_entradas(tmp_path, capsys):
    assert main(["inspeccionar", str(_libreria(tmp_path)), "--entradas", "PFM"]) == 0
    salida = capsys.readouterr().out
    assert "Mi Piano" in salida
    assert "1:1" in salida  # waveform (banco 1, nº 1) de la cola


def test_inspeccionar_archivo_invalido(tmp_path, capsys):
    malo = tmp_path / "malo.X7L"
    malo.write_bytes(b"RIFF" + b"\x00" * 100)
    assert main(["inspeccionar", str(malo)]) == 2
    err = capsys.readouterr().err
    assert "no es un archivo YSFC" in err
    assert "Traceback" not in err


def test_resumen_tipo_y_waveforms(tmp_path):
    r = resumen(_libreria(tmp_path))
    assert r["tipo_real"] == "Con sonidos"
    assert r["con_waveforms"] is True
    assert r["bloques"]["EPFM"] == 1


def test_duplicados_por_contenido(tmp_path):
    a = _libreria(tmp_path, "a.X7L")
    b = _libreria(tmp_path, "b.X7U")
    c = _libreria(tmp_path, "c.X7L", nombre_perf="Otro")
    grupos = duplicados([resumen(a), resumen(b), resumen(c)])
    assert grupos == [[str(a), str(b)]]


def test_inventario_pide_confirmacion(tmp_path, capsys, monkeypatch):
    _libreria(tmp_path)
    monkeypatch.setattr("builtins.input", lambda _: "n")
    assert main(["inventario", str(tmp_path)]) == 1
    salida = capsys.readouterr().out
    assert "MB" in salida
    assert "Cancelado" in salida


def test_inventario_escribe_csv(tmp_path, capsys):
    _libreria(tmp_path)
    csv = tmp_path / "inv.csv"
    assert main(["inventario", str(tmp_path), "--csv", str(csv), "--si"]) == 0
    texto = csv.read_text(encoding="utf-8")
    assert "lib.X7L" in texto and "ida_y_vuelta" in texto


def test_inspeccionar_marca_waveforms_faltantes(tmp_path, capsys):
    # la librería sintética no tiene EWFM, así que la waveform 1:1 falta
    assert main(["inspeccionar", str(_libreria(tmp_path)), "--entradas", "PFM"]) == 0
    assert "FALTAN: 1:1" in capsys.readouterr().out
