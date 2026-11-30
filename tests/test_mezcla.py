import struct
from pathlib import Path

import pytest

from montage_sonidos.dpfm import ubicar_arpegios, ubicar_curvas, ubicar_referencias
from montage_sonidos.entradas import datos_de, entradas
from montage_sonidos.mezcla import ErrorMezcla, Seleccion, construir_mezcla, revisar
from montage_sonidos.referencias import referencias_waveform
from montage_sonidos.waveforms import waveforms
from montage_sonidos.ysfc import abrir_indices, leer_ysfc

from conftest import archivo_real, libreria_real


def escribir(tmp_path, nombre, datos):
    p = tmp_path / nombre
    p.write_bytes(datos)
    return p


def leer(ruta):
    """[(nombre, cola [(b, n)], elementos [(b, n)])], {(b, n): (nombre_wf, tam)}, ids de bloque."""
    a = leer_ysfc(Path(ruta).read_bytes())  # sin mmap: el archivo no queda bloqueado
    perfs = entradas(next(b for b in a.bloques if b.id == "EPFM"), a.version)
    sonidos = []
    for e in perfs:
        carga = bytes(datos_de(a, "PFM", e))
        sonidos.append((e.nombre, [(r.banco, r.numero) for r in referencias_waveform(e)],
                        [(r.banco, r.numero) for r in ubicar_referencias(carga, a.version)]))
    wfs = {(w.entrada.id >> 16, w.numero): (w.nombre, w.tam_muestras) for w in waveforms(a)}
    ids = [b.id for b in a.bloques]
    return sonidos, wfs, ids


@pytest.fixture
def dos_libs(tmp_path):
    a = escribir(tmp_path, "a.X7L", libreria_real(
        [("Piano A", [(1, 1), (0, 2085)]), ("Pad A", [(1, 2)])],
        [(0x10001, "pianoA", 10), (0x10002, "padA", 20)]))
    b = escribir(tmp_path, "b.X7L", libreria_real(
        [("Bajo B", [(1, 1)])], [(0x10001, "bajoB", 30)]))
    return a, b


def test_mezcla_dos_librerias_renumera_sin_choques(tmp_path, dos_libs):
    a, b = dos_libs
    destino = tmp_path / "mia.X7L"
    inf = construir_mezcla([Seleccion(a, 0), Seleccion(b, 0)], destino)
    sonidos, wfs, _ = leer(destino)
    assert [s[0] for s in sonidos] == ["Piano A", "Bajo B"]
    piano, bajo = sonidos
    assert piano[1] == [(1, 1)] and piano[2] == [(1, 1)]          # conserva su número
    assert bajo[1] == [(1, 2)] and bajo[2] == [(1, 2)]            # renumerado sin chocar
    assert wfs == {(1, 1): ("pianoA", 10), (1, 2): ("bajoB", 30)}
    assert inf.tam_bytes == 40 and inf.performances == ["Piano A", "Bajo B"]


def test_waveform_compartida_se_copia_una_vez(tmp_path):
    a = escribir(tmp_path, "a.X7L", libreria_real(
        [("Uno", [(1, 1)]), ("Dos", [(1, 1)])], [(0x10001, "comun", 10)]))
    destino = tmp_path / "mia.X7L"
    inf = construir_mezcla([Seleccion(a, 0), Seleccion(a, 1)], destino)
    _, wfs, _ = leer(destino)
    assert wfs == {(1, 1): ("comun", 10)} and inf.tam_bytes == 10


def test_copia_identica_x7u_cuenta_como_mismo_origen(tmp_path):
    datos = libreria_real([("Uno", [(1, 1)]), ("Dos", [(1, 1)])], [(0x10001, "comun", 10)])
    a = escribir(tmp_path, "a.X7L", datos)
    u = escribir(tmp_path, "a.X7U", datos)
    destino = tmp_path / "mia.X7L"
    construir_mezcla([Seleccion(a, 0), Seleccion(u, 1)], destino)
    sonidos, wfs, _ = leer(destino)
    assert len(wfs) == 1 and sonidos[1][1] == [(1, 1)]


def test_sonido_del_respaldo_lleva_su_waveform_de_ranura(tmp_path):
    r = escribir(tmp_path, "Backup.X7A", libreria_real(
        [("SX Uno", [(2, 10), (0, 5)]), ("SX Dos", [(1, 3)])],
        [(0x20000 | 10, "deRanura", 50), (0x10003, "propia", 7)], grupo=0x3F2, version="4.0.5"))
    destino = tmp_path / "sx.X7L"
    construir_mezcla([Seleccion(r, 0), Seleccion(r, 1)], destino)
    sonidos, wfs, _ = leer(destino)
    uno, dos = sonidos
    assert uno[1] == uno[2] and uno[1][0][0] == 1                 # ahora es propia del archivo
    assert wfs[uno[1][0]] == ("deRanura", 50)
    assert wfs[dos[1][0]] == ("propia", 7)
    assert leer_ysfc(destino.read_bytes()).version == "4.0.5"


def test_ranura_sin_muestras_es_motivo(tmp_path):
    r = escribir(tmp_path, "Backup.X7A", libreria_real(
        [("SX Roto", [(9, 1)])], [(0x10003, "propia", 7)], grupo=0x3F2, version="4.0.5"))
    motivos = revisar([Seleccion(r, 0)])
    assert motivos and "SX Roto" in motivos[0] and "ranura 8" in motivos[0]
    with pytest.raises(ErrorMezcla):
        construir_mezcla([Seleccion(r, 0)], tmp_path / "x.X7L")
    assert not (tmp_path / "x.X7L").exists()


def extras(ruta, tipo):
    """{id: carga} de las entradas de usuario de un tipo (ARP, MSQ, CRV)."""
    a = leer_ysfc(Path(ruta).read_bytes())
    b = next((x for x in a.bloques if x.id == "E" + tipo), None)
    return {e.id: bytes(datos_de(a, tipo, e)) for e in entradas(b, a.version)} if b else {}


def refs_de(ruta, f):
    a = leer_ysfc(Path(ruta).read_bytes())
    es = entradas(next(b for b in a.bloques if b.id == "EPFM"), a.version)
    return [[(r.banco, r.numero) for r in f(bytes(datos_de(a, "PFM", e)))] for e in es]


def test_dos_origenes_con_motion_sequences_es_motivo(tmp_path):
    a = escribir(tmp_path, "a.X7L", libreria_real([("A", [(1, 1)])], [(0x10001, "x", 1)], extras=[("MSQ", 2)]))
    b = escribir(tmp_path, "b.X7L", libreria_real([("B", [(1, 1)])], [(0x10001, "y", 1)], extras=[("MSQ", 1)]))
    m = " ".join(revisar([Seleccion(a, 0), Seleccion(b, 0)]))
    assert "a.X7L" in m and "b.X7L" in m


def test_arpegios_de_dos_origenes_se_copian_los_usados_y_se_renumeran(tmp_path):
    a = escribir(tmp_path, "a.X7L", libreria_real(
        [("A", [(1, 1)], {"arps": [[0x2801, 0x1763]]})], [(0x10001, "x", 1)], extras=[("ARP", 3)], etiqueta="a"))
    b = escribir(tmp_path, "b.X7L", libreria_real(
        [("B", [(1, 1)], {"arps": [[0x2800, 0x2800]]})], [(0x10001, "y", 1)], extras=[("ARP", 1)], etiqueta="b"))
    destino = tmp_path / "mia.X7L"
    construir_mezcla([Seleccion(a, 0), Seleccion(b, 0)], destino)
    assert extras(destino, "ARP") == {0x10000: b"aARP10001", 0x10001: b"bARP10000"}
    assert refs_de(destino, ubicar_arpegios) == [[(1, 0)], [(1, 1), (1, 1)]]


def test_arpegio_y_curva_de_ranura_del_respaldo_quedan_propios(tmp_path):
    r = escribir(tmp_path, "Backup.X7A", libreria_real(
        [("SX Uno", [(1, 3)], {"arps": [[0x2905, 0x2800]], "curvas": [(0, 6, 6, 1)]})],
        [(0x10003, "propia", 7)], grupo=0x3F2, version="4.0.5",
        extras=[("ARP", [0x10000, 0x20005]), ("CRV", [0x10000, 0x60001])]))
    destino = tmp_path / "sx.X7L"
    inf = construir_mezcla([Seleccion(r, 0)], destino)
    assert "Se copiaron 2 arpegios de usuario." in inf.avisos
    assert "Se copió 1 curva de usuario." in inf.avisos
    assert extras(destino, "ARP") == {0x10000: b"ARP20005", 0x10001: b"ARP10000"}
    assert extras(destino, "CRV") == {0x10000: b"CRV60001"}
    assert refs_de(destino, ubicar_arpegios) == [[(1, 0), (1, 1)]]
    assert refs_de(destino, ubicar_curvas) == [[(1, 0)]]


def test_sin_arpegios_de_usuario_no_se_copia_el_bloque(tmp_path):
    a = escribir(tmp_path, "a.X7L", libreria_real(
        [("A", [(1, 1)], {"arps": [[0x1763]]})], [(0x10001, "x", 1)], extras=[("ARP", 2)]))
    destino = tmp_path / "mia.X7L"
    construir_mezcla([Seleccion(a, 0)], destino)
    _, _, ids = leer(destino)
    assert "EARP" not in ids


def test_arpegio_o_curva_que_falta_es_motivo(tmp_path):
    r = escribir(tmp_path, "Backup.X7A", libreria_real(
        [("SX Arp", [(1, 3)], {"arps": [[0x2A02]]}), ("SX Curva", [(1, 3)], {"curvas": [(0, 0, 4, 0)]})],
        [(0x10003, "propia", 7)], grupo=0x3F2, version="4.0.5"))
    m = revisar([Seleccion(r, 0), Seleccion(r, 1)])
    assert len(m) == 2
    assert "SX Arp" in m[0] and "arpegio" in m[0] and "ranura 2" in m[0]
    assert "SX Curva" in m[1] and "curva" in m[1] and "ranura 3" in m[1]


def test_estructura_desconocida_es_motivo(tmp_path, monkeypatch):
    a = escribir(tmp_path, "a.X7L", libreria_real([("A", [(1, 1)])], [(0x10001, "x", 1)]))
    import montage_sonidos.mezcla as mezcla
    from montage_sonidos.dpfm import NoSoportado

    def falla(carga):
        raise NoSoportado("forma desconocida")
    monkeypatch.setattr(mezcla, "ubicar_arpegios", falla)
    m = revisar([Seleccion(a, 0)])
    assert len(m) == 1 and "«A»" in m[0]


def test_versiones_distintas_es_motivo(tmp_path):
    a = escribir(tmp_path, "a.X7L", libreria_real([("A", [(1, 1)])], [(0x10001, "x", 1)], version="4.0.2"))
    b = escribir(tmp_path, "b.X7L", libreria_real([("B", [(1, 1)])], [(0x10001, "y", 1)], version="4.0.3"))
    m = " ".join(revisar([Seleccion(a, 0), Seleccion(b, 0)]))
    assert "4.0.2" in m and "4.0.3" in m


def test_no_soportado_que_hay_que_renumerar_es_motivo(tmp_path, dos_libs, monkeypatch):
    a, b = dos_libs
    import montage_sonidos.mezcla as mezcla
    from montage_sonidos.dpfm import NoSoportado

    def falla(carga, version, esperadas=None):
        raise NoSoportado("diseño desconocido")
    monkeypatch.setattr(mezcla, "ubicar_referencias", falla)
    m = revisar([Seleccion(a, 0), Seleccion(b, 0)])  # "Bajo B" debe pasar de nº 1 a nº 2
    assert len(m) == 1 and "Bajo B" in m[0]
    assert revisar([Seleccion(a, 0), Seleccion(a, 1)]) == []      # sin renumerar no hace falta entenderla


def test_destino_existente_no_se_toca_sin_sobrescribir(tmp_path, dos_libs):
    a, _ = dos_libs
    destino = escribir(tmp_path, "mia.X7L", b"previo")
    with pytest.raises(FileExistsError):
        construir_mezcla([Seleccion(a, 0)], destino)
    assert destino.read_bytes() == b"previo"
    construir_mezcla([Seleccion(a, 0)], destino, sobrescribir=True)
    assert destino.read_bytes() != b"previo"


def test_falla_de_verificacion_deja_destino_previo(tmp_path, dos_libs, monkeypatch):
    a, _ = dos_libs
    destino = escribir(tmp_path, "mia.X7L", b"previo")
    import montage_sonidos.mezcla as mezcla

    def roto(*args, **kwargs):
        raise ErrorMezcla("verificación: falló")
    monkeypatch.setattr(mezcla, "_verificar", roto)
    with pytest.raises(ErrorMezcla):
        construir_mezcla([Seleccion(a, 0)], destino, sobrescribir=True)
    assert destino.read_bytes() == b"previo"
    assert list(tmp_path.glob("*.tmp")) == []


def test_mezcla_real_cf_y_olszak(tmp_path):
    cf = archivo_real("Sounds/CF CP1 Montage.X7L")
    ol = archivo_real("Sounds/Olszak Pack.X7L")
    destino = tmp_path / "real.X7L"
    inf = construir_mezcla([Seleccion(cf, 0), Seleccion(cf, 1), Seleccion(ol, 0), Seleccion(ol, 1)], destino)
    sonidos, wfs, _ = leer(destino)
    assert len(sonidos) == 4
    for nombre, cola, elementos in sonidos:
        assert set(cola) == set(elementos)
        assert all(b == 1 and (b, n) in wfs for b, n in cola)
    assert inf.tam_bytes == sum(t for _, t in wfs.values())
    abrir_indices(destino)


def test_cli_mezclar(tmp_path, dos_libs, capsys):
    from montage_sonidos.cli import main
    a, b = dos_libs
    destino = tmp_path / "cli.X7L"
    assert main(["mezclar", str(destino), f"{a}:0,1", f"{b}:0"]) == 0
    assert "Sonidos (3)" in capsys.readouterr().out
    assert main(["mezclar", str(destino), f"{a}:0"]) == 2          # ya existe
    assert main(["mezclar", str(tmp_path / "y.X7L"), str(a)]) == 2  # sin índices


def test_sonidos_reales_del_respaldo_conservan_sus_arpegios(tmp_path):
    """Con el respaldo real: cada arpegio de usuario o de ranura que usa un sonido llega a la librería
    con su contenido original, y la referencia apunta a él."""
    respaldo = Path(__file__).parents[1] / "salida" / "MontageBackup.X7A"
    if not respaldo.exists():
        pytest.skip("no está el respaldo")
    a = leer_ysfc(respaldo.read_bytes())
    perfs = entradas(next(b for b in a.bloques if b.id == "EPFM"), a.version)
    origen_arps = extras(respaldo, "ARP")
    candidatos = []
    for i, e in enumerate(perfs):
        if (e.id >> 12) != 0x3F2:                                    # banco User
            continue
        usados = ubicar_arpegios(bytes(datos_de(a, "PFM", e)))
        if usados:
            candidatos.append((-max(r.banco for r in usados), i, [((r.banco << 16) | r.numero) for r in usados]))
    elegidos = [(i, ids) for _, i, ids in sorted(candidatos) if not revisar([Seleccion(respaldo, i)])][:4]
    assert any(x >> 16 >= 2 for _, ids in elegidos for x in ids), "ninguno usa arpegios de ranura"
    destino = tmp_path / "sx.X7L"
    construir_mezcla([Seleccion(respaldo, i) for i, _ in elegidos], destino)
    nuevos = extras(destino, "ARP")
    for (i, ids_viejos), refs in zip(elegidos, refs_de(destino, ubicar_arpegios)):
        assert all(b == 1 for b, _ in refs)                          # en una librería todo es propio
        assert [nuevos[(b << 16) | n] for b, n in refs] == [origen_arps[x] for x in ids_viejos]


def test_desde_un_respaldo_sale_con_la_cabecera_de_una_libreria(tmp_path):
    """El área de relleno de un respaldo trae la tabla de ranuras y los nombres de las librerías
    cargadas; una librería lleva 0x50 bytes FF y un 00 (como todas las librerías reales)."""
    r = escribir(tmp_path, "Backup.X7A", libreria_real(
        [("SX Uno", [(1, 3)])], [(0x10003, "propia", 7)], grupo=0x3F2, version="4.0.5",
        relleno=bytes([0, 2, 1, 2]) + b"MONTAGE_Expanded" + bytes(15000)))
    destino = tmp_path / "sx.X7L"
    construir_mezcla([Seleccion(r, 0)], destino)
    datos = destino.read_bytes()
    cat = struct.unpack_from(">I", datos, 0x20)[0]
    assert struct.unpack_from(">I", datos, 0x30)[0] == 0x51
    assert datos[0x40 + cat:0x40 + cat + 0x51] == b"\xff" * 0x50 + b"\x00"
    assert b"MONTAGE_Expanded" not in datos


def ids_perf(ruta):
    a = leer_ysfc(Path(ruta).read_bytes())
    return [e.id for e in entradas(next(b for b in a.bloques if b.id == "EPFM"), a.version)]


@pytest.mark.parametrize("version, grupo", [("4.0.2", 0x3F1), ("4.0.3", 0x3F1), ("4.0.4", 0x3F2), ("4.0.5", 0x3F2)])
def test_grupo_de_las_performances_segun_la_version(tmp_path, version, grupo):
    """Las librerías hasta 4.0.3 numeran sus Performances 0x3F1000+k; KApro CS80 (4.0.4), 0x3F2000+k.
    Con 0x3F1 en 4.0.5 el teclado carga la librería pero no muestra ningún sonido."""
    a = escribir(tmp_path, "a.X7L", libreria_real(
        [("Uno", [(1, 1)]), ("Dos", [(1, 1)])], [(0x10001, "x", 1)], grupo=0x3F2, version=version))
    destino = tmp_path / "mia.X7L"
    construir_mezcla([Seleccion(a, 0), Seleccion(a, 1)], destino)
    assert ids_perf(destino) == [(grupo << 12), (grupo << 12) + 1]


def test_renombrar_al_mezclar(tmp_path, dos_libs):
    a, b = dos_libs
    original = a.read_bytes()
    destino = tmp_path / "mia.X7L"
    inf = construir_mezcla([Seleccion(a, 0, nombre="Mi Piano"), Seleccion(b, 0)], destino)
    assert inf.performances == ["Mi Piano", "Bajo B"]
    l = leer_ysfc(destino.read_bytes())
    es = entradas(next(x for x in l.bloques if x.id == "EPFM"), l.version)
    assert [e.nombre for e in es] == ["Mi Piano", "Bajo B"]
    assert bytes(datos_de(l, "PFM", es[0]))[4:24] == b"Mi Piano" + bytes(12)
    assert a.read_bytes() == original


def test_nombre_invalido_al_mezclar_es_motivo(tmp_path, dos_libs):
    a, _ = dos_libs
    m = revisar([Seleccion(a, 0, nombre="Más de veinte caracteres")])
    assert len(m) == 1 and "Piano A" in m[0] and "nombre" in m[0]
