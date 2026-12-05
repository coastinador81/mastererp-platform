"""Pruebas OFFLINE del constructor del evento «montaje» (F3.1).

Red interna, no evidencia para el dueño. Solo biblioteca estándar + pytest; no ejecutan el motor, ni la
Lambda, ni B1, ni R2, ni AWS: solo arman y validan el evento en memoria con el contrato gemelo.
"""

import copy

import pytest

from app import creative_craft_lambda_contrato as contrato
from app.creative_craft_lambda_event import (EntradaMontaje, LimitesMontaje, SalidaMontaje,
                                             construir_evento_montaje, control_sha256)


JOB = "11111111-1111-1111-1111-111111111111"
ASSET = "22222222-2222-2222-2222-222222222222"
DISPATCH = "33333333-3333-3333-3333-333333333333"
ATTEMPT = "44444444-4444-4444-4444-444444444444"
BIND = "b" * 64
PLAN = "c" * 64
INSHA = "d" * 64
RUTA = "/work/inputs/clip.mp4"
BASE = "https://" + contrato.HOST_CUBO + "/"
GET = BASE + "entradas/clip.mp4?X=1"
PUT_PROYECTO = BASE + "salidas/timeline.fcproj?X=1"
PUT_SALIDA = BASE + "salidas/final.mp4?X=1"
PUT_RECIBO = BASE + "salidas/recibo.json?X=1"
CANCEL = BASE + "cancel/marca?X=1"


def comandos():
    return [
        {"id": "file.newSequence", "params": {
            "name": "UonifyCraft", "width": 1280, "height": 720, "fps": 30.0,
            "sampleRate": 48000, "video": 2, "audio": 2}},
        {"id": "media_import", "params": {"paths": [RUTA]}},
        {"id": "timeline.place", "params": {
            "item": "asset:" + ASSET, "track": "V1", "seconds": 0.0,
            "duration": 1_000_000, "video": True, "audio": False}},
        {"id": "file.saveAs", "params": {"path": "/work/out/filmcraft/timeline.fcproj"}},
        {"id": "file.exportMedia", "params": {
            "path": "/work/out/filmcraft/final.mp4", "format": "h264", "width": 1280,
            "height": 720, "fps": 30.0, "audio": True, "hardwareEncoding": "off", "wait": True}},
    ]


def documento():
    return {
        "schemaVersion": 1,
        "jobId": JOB,
        "jobBindingSha256": BIND,
        "adapterPlanSha256": PLAN,
        "commands": comandos(),
        "nativeProjectRelativePath": "out/filmcraft/timeline.fcproj",
        "outputRelativePath": "out/filmcraft/final.mp4",
    }


def entradas():
    return [EntradaMontaje(relative_path="clip.mp4", expected_sha256=INSHA,
                           expected_bytes=1024, get_url=GET, asset_id=ASSET)]


def salidas():
    return [
        SalidaMontaje("out/filmcraft/timeline.fcproj", PUT_PROYECTO),
        SalidaMontaje("out/filmcraft/final.mp4", PUT_SALIDA),
        SalidaMontaje("recibo.json", PUT_RECIBO),
    ]


def limites():
    return LimitesMontaje(plazo_segundos=600, salida_bytes=200 * 1024 * 1024,
                          ficheros=256, hilos=4, nucleos=2)


def construir(**cambios):
    datos = {
        "dispatch_id": DISPATCH, "attempt_id": ATTEMPT, "control_document": documento(),
        "inputs": entradas(), "expected_outputs": salidas(), "limites": limites(),
    }
    datos.update(cambios)
    return construir_evento_montaje(**datos)


def test_evento_bien_formado_valida():
    evento = construir()
    assert evento["evento"] == "montaje"
    assert evento["dispatchId"] == DISPATCH and evento["attemptId"] == ATTEMPT
    assert evento["controlDocument"] == documento()
    assert evento["controlSha256"] == contrato.huella(documento())
    assert [e["assetId"] for e in evento["inputs"]] == [ASSET]
    assert len(evento["expectedOutputs"]) == 3
    assert "cancelUrl" not in evento
    # Idempotente: revalidar el evento ya armado no lo cambia.
    assert contrato.validar(copy.deepcopy(evento)) == evento


def test_cancel_url_opcional_se_incluye_y_valida():
    evento = construir(cancel_url=CANCEL)
    assert evento["cancelUrl"] == CANCEL


def test_control_sha256_se_recalcula_y_no_se_recibe():
    assert construir()["controlSha256"] == control_sha256(documento())
    otro = documento()
    otro["adapterPlanSha256"] = "e" * 64
    evento = construir(control_document=otro)
    assert evento["controlSha256"] == contrato.huella(otro)
    assert evento["controlSha256"] != contrato.huella(documento())


def test_rechaza_clave_de_mas_en_entrada():
    fila = dict(entradas()[0].canonical(), extra=1)
    with pytest.raises(contrato.ErrorContrato):
        construir(inputs=[fila])


def test_rechaza_limites_fuera_del_margen_de_subida():
    apretado = LimitesMontaje(plazo_segundos=1700, salida_bytes=4 * 1024 ** 3,
                              ficheros=256, hilos=4)
    with pytest.raises(contrato.ErrorContrato) as excinfo:
        construir(limites=apretado)
    assert "margen" in str(excinfo.value)


def test_rechaza_url_de_host_ajeno():
    malas = salidas()
    malas[1] = SalidaMontaje("out/filmcraft/final.mp4", "https://evil.example.com/x?A=1")
    with pytest.raises(contrato.ErrorContrato):
        construir(expected_outputs=malas)


def test_rechaza_asset_repetido():
    with pytest.raises(contrato.ErrorContrato):
        construir(inputs=[entradas()[0], entradas()[0]])


def test_rechaza_salidas_que_no_son_tres():
    with pytest.raises(contrato.ErrorContrato):
        construir(expected_outputs=salidas()[:2])


def test_rechaza_documento_no_canonico():
    with pytest.raises(contrato.ErrorContrato) as excinfo:
        construir(control_document=dict(documento(), commands=set()))
    assert "no es canónico" in str(excinfo.value)


def test_rechaza_inputs_que_no_son_lista():
    with pytest.raises(contrato.ErrorContrato):
        construir(inputs={"relativePath": "clip.mp4"})


def test_contrato_rechaza_sha_manual_alterado():
    evento = construir()
    alterado = copy.deepcopy(evento)
    alterado["controlSha256"] = "0" * 64
    with pytest.raises(contrato.ErrorContrato):
        contrato.validar(alterado)


def test_camino_feliz_con_dicts_y_host_regional():
    regional = ("https://" + contrato.HOST_REGIONAL + "/" + contrato.CUBO
                + "/salidas/final.mp4?X=1")
    salidas_dict = [s.canonical() for s in salidas()]
    salidas_dict[1]["putUrl"] = regional
    evento = construir(inputs=[entradas()[0].canonical()],
                       expected_outputs=salidas_dict, limites=limites().canonical())
    assert evento["expectedOutputs"][1]["putUrl"] == regional
    assert [e["assetId"] for e in evento["inputs"]] == [ASSET]


def test_el_evento_no_comparte_el_documento_del_llamador():
    fuente = documento()
    evento = construir(control_document=fuente)
    huella_antes = evento["controlSha256"]
    fuente["commands"].append({"id": "x", "params": {}})  # mutación posterior del llamador
    assert evento["controlDocument"] != fuente
    assert evento["controlSha256"] == huella_antes
