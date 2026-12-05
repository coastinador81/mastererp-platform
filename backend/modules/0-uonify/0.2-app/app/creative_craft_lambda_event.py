"""Constructor del evento «montaje» para la Lambda (F3.1), en app/.

Pieza PURA e inerte: solo biblioteca estándar; no se importa en el arranque, en settings, en workers ni en
rutas; sin boto3, sin red, sin AWS y sin gasto. Toma el documento de control que ya arma el lanzador
(_control_document(), creative_craft_launcher_postgres.py), las entradas, las tres salidas esperadas y los
límites, y devuelve el evento «montaje» que la Lambda uonify-dev-montaje-medida espera.

Recalcula controlSha256 a partir del documento de control (nunca lo recibe del llamador) y, antes de
devolver nada, valida el evento entero con el contrato gemelo creative_craft_lambda_contrato.validar(). Así
el único juez de la forma es ese contrato (el mismo que corre en la Lambda), sin una segunda validación que
pueda desviarse: las dataclases de aquí solo guardan los campos y los vuelcan a su dict.

Lo que NO hace, y queda para F3 (aún bloqueado): firmar las URLs getUrl/putUrl (las da la capa de staging),
traducir los límites del lanzador a plazoSegundos/salidaBytes/…, invocar la Lambda o tocar AWS. El llamador
le pasa esas piezas ya resueltas.
"""

import copy
from dataclasses import dataclass

from . import creative_craft_lambda_contrato as contrato


@dataclass(frozen=True)
class EntradaMontaje:
    """Una entrada del evento. El contrato (validar) es el único juez de su forma."""

    relative_path: str
    expected_sha256: str
    expected_bytes: int
    get_url: str
    asset_id: str

    def canonical(self) -> dict:
        return {
            "relativePath": self.relative_path,
            "expectedSha256": self.expected_sha256,
            "expectedBytes": self.expected_bytes,
            "getUrl": self.get_url,
            "assetId": self.asset_id,
        }


@dataclass(frozen=True)
class SalidaMontaje:
    """Una salida esperada: el .fcproj, el MP4 o recibo.json, con su putUrl."""

    relative_path: str
    put_url: str

    def canonical(self) -> dict:
        return {"relativePath": self.relative_path, "putUrl": self.put_url}


@dataclass(frozen=True)
class LimitesMontaje:
    """Los límites del evento. nucleos es opcional (1 a 6)."""

    plazo_segundos: int
    salida_bytes: int
    ficheros: int
    hilos: int
    nucleos: int | None = None

    def canonical(self) -> dict:
        valor = {
            "plazoSegundos": self.plazo_segundos,
            "salidaBytes": self.salida_bytes,
            "ficheros": self.ficheros,
            "hilos": self.hilos,
        }
        if self.nucleos is not None:
            valor["nucleos"] = self.nucleos
        return valor


def _fila(fila: object, donde: str) -> dict:
    """El dict de una fila (dataclase de este módulo o un dict tal cual)."""
    if hasattr(fila, "canonical"):
        return fila.canonical()
    if isinstance(fila, dict):
        return dict(fila)
    raise contrato.ErrorContrato(f"{donde}: no es una fila del evento")


def control_sha256(control_document: dict) -> str:
    """El sha256 del documento de control, tal como lo recalcula y comprueba la Lambda."""
    try:
        return contrato.huella(control_document)
    except (TypeError, ValueError):
        raise contrato.ErrorContrato("controlDocument: no es canónico") from None


def construir_evento_montaje(
    *,
    dispatch_id: str,
    attempt_id: str,
    control_document: dict,
    inputs,
    expected_outputs,
    limites,
    cancel_url: str | None = None,
) -> dict:
    """Arma y valida el evento «montaje». Devuelve el evento si cumple; si no, contrato.ErrorContrato.

    inputs y expected_outputs son listas de EntradaMontaje/SalidaMontaje (o dicts); limites, un
    LimitesMontaje (o dict). controlSha256 se calcula aquí a partir de control_document: no se recibe.
    """
    if not isinstance(control_document, dict):
        raise contrato.ErrorContrato("controlDocument: no es un objeto")
    if not isinstance(inputs, (list, tuple)):
        raise contrato.ErrorContrato("inputs: no es una lista")
    if not isinstance(expected_outputs, (list, tuple)):
        raise contrato.ErrorContrato("expectedOutputs: no es una lista")
    # Copia propia: el evento no comparte el dict del llamador, así una mutación posterior suya no
    # desincroniza controlSha256 (calculado aquí sobre esta misma copia).
    documento = copy.deepcopy(control_document)
    evento = {
        "evento": "montaje",
        "dispatchId": dispatch_id,
        "attemptId": attempt_id,
        "controlDocument": documento,
        "controlSha256": control_sha256(documento),
        "inputs": [_fila(fila, f"inputs[{indice}]") for indice, fila in enumerate(inputs)],
        "expectedOutputs": [_fila(fila, f"expectedOutputs[{indice}]")
                            for indice, fila in enumerate(expected_outputs)],
        "limites": _fila(limites, "limites"),
    }
    if cancel_url is not None:
        evento["cancelUrl"] = cancel_url
    return contrato.validar(evento)
