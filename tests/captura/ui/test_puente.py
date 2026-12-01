import json
import re
import shutil
import subprocess
from collections.abc import Callable
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import pytest

from te_tengo_captura.ui.puente import Puente
from te_tengo_captura.ui.ventana import WEB, script_actualizar

PRUEBA_JS = Path(__file__).with_name("app.test.js")


class Llamadas:
    def __init__(self) -> None:
        self.ocultar = 0

    def ocultado(self) -> None:
        self.ocultar += 1


def test_el_puente_expone_solo_los_metodos_del_contrato() -> None:
    llamadas = Llamadas()
    puente = Puente(
        lambda: {"situacion": "cuidando"},
        llamadas.ocultado,
        lambda: False,
        lambda: True,
        lambda clave: b"\xff\xd8jpeg" if clave == "sala" else None,
    )
    publicos = {n for n in dir(puente) if not n.startswith("_")}
    assert publicos == {
        "estado",
        "minimizar",
        "cerrar",
        "buscarWebcam",
        "reintentarAhora",
        "vistaPrevia",
        "vistaPreviaFotograma",
        "vistaPreviaModo",
        "otroCodigo",
        "vincularDeNuevo",
        "irAEstado",
        "desvincular",
        "ambientes",
        "usarAqui",
        "dejarDeUsar",
        "modoAvanzado",
        "registro",
        "medidores",
        "actividad",
        "nombreDiagnostico",
        "exportarDiagnostico",
        "mostrarEnCarpeta",
        "cambiarAlmacenamiento",
        "cambiarCarpeta",
        "borrarMovimientos",
        "conservarMovimientos",
        "repeticion",
        "repeticionVentana",
        "repeticionPoses",
        "repeticionVideo",
        "cerrarRepeticion",
        "buscarActualizaciones",
        "descargarActualizacion",
        "cancelarActualizacion",
        "irALaDescarga",
        "actualizarAutomaticamente",
        "cambiarIdioma",
        "salir",
        "restablecer",
        "desinstalar",
    }
    assert puente.estado() == {"situacion": "cuidando"}
    assert puente.vistaPrevia("sala") == {"jpeg": "/9hqcGVn"}
    assert puente.vistaPrevia("otra") == {"jpeg": None}
    assert puente.vistaPreviaModo(True, False) == {"video": True, "skel": False}  # the default
    # The smooth preview: nobody to show -> «not live», nothing else, and the window's numbers back.
    assert puente.vistaPreviaFotograma("sala", 3, 4) == {
        "cuadro": 3,
        "pose_n": 4,
        "vivo": False,
        "jpeg": None,
        "pose": None,
    }
    puente.minimizar()
    puente.cerrar()
    assert llamadas.ocultar == 2  # both hide to the tray, neither stops the agent
    assert puente.buscarWebcam() == {"ok": False}
    assert puente.reintentarAhora() == {"ok": True}


def test_salir_restablecer_y_desinstalar_van_a_sus_acciones() -> None:
    from te_tengo_captura.ui.puente import Acciones

    hechas: list[str] = []

    def hecha(nombre: str, resultado: dict[str, Any]) -> Callable[[], dict[str, Any]]:
        def accion() -> dict[str, Any]:
            hechas.append(nombre)
            return resultado

        return accion

    puente = Puente(
        dict,
        lambda: None,
        lambda: False,
        lambda: True,
        acciones=Acciones(
            salir=lambda: hechas.append("salir"),
            restablecer=hecha("restablecer", {"ok": True, "avisada": True}),
            desinstalar=hecha("desinstalar", {"ok": True, "papelera": False}),
        ),
    )
    puente.salir()
    assert puente.restablecer() == {"ok": True, "avisada": True}
    assert puente.desinstalar() == {"ok": True, "papelera": False}
    assert hechas == ["salir", "restablecer", "desinstalar"]
    vacio = Puente(dict, lambda: None, lambda: False, lambda: True)
    vacio.salir()
    assert vacio.restablecer() == {"ok": False}
    assert vacio.desinstalar() == {"ok": False}


def test_script_de_actualizacion_es_ascii_y_json() -> None:
    script = script_actualizar({"room": "Habitación </script>", "retry": 8})
    assert script.isascii()
    datos = json.loads(
        script.removeprefix("window.ttg && window.ttg.actualizar(").removesuffix(")")
    )
    assert datos == {"room": "Habitación </script>", "retry": 8}


class _Recursos(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.urls: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.urls += [v for k, v in attrs if k in ("src", "href") and v]


@pytest.mark.parametrize("pagina", sorted(p.name for p in WEB.glob("*.html")))
def test_el_html_solo_usa_recursos_locales(pagina: str) -> None:
    parser = _Recursos()
    parser.feed((WEB / pagina).read_text(encoding="utf-8"))
    assert parser.urls
    for url in parser.urls:
        assert not re.match(r"^([a-z]+:)?//", url), url
        assert (WEB / url).is_file(), url
    css = (WEB / "app.css").read_text(encoding="utf-8")
    for url in re.findall(r"url\(\"?([^\")]+)\"?\)", css):
        if url.startswith("data:"):
            continue  # inline images (the select's chevron): nothing is fetched
        assert not re.match(r"^([a-z]+:)?//", url), url
        assert (WEB / url).is_file(), url
    js = (WEB / "app.js").read_text(encoding="utf-8")
    assert "http://" not in js
    assert "https://" not in js


def test_fuentes_con_su_licencia() -> None:
    assert (WEB / "fonts" / "OFL.txt").is_file()


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js no está instalado")
def test_render_de_la_ventana_en_node() -> None:
    from datetime import UTC, datetime

    from tests.captura.estados import camara, estado

    pausa = datetime(2026, 10, 7, 20, 0, tzinfo=UTC)
    tres = (camara("Sala"), camara("Dormitorio"), camara("Pasillo"))
    variantes = {
        "uno": estado(camara()),
        "tres": estado(*tres),
        "pausa": estado(camara(pausada_hasta=pausa), camara("Dormitorio")),
        "consentimiento": estado(camara(), consentimiento=False),
        "internet": estado(camara(), en_linea=False),
        "perdida": estado(camara(webcam_conectada=False), camara("Dormitorio")),
        "vivo": estado(camara(en_vivo_desde=pausa)),
        "html": estado(camara("Dormitorio <b>")),
        "renombrada": estado(camara(nombre_habitacion="Sala comedor")),
    }
    estados = {nombre: e.a_json() for nombre, e in variantes.items()}
    estados.update(_pantallas_de_vinculacion())
    resultado = subprocess.run(
        ["node", str(PRUEBA_JS), str(WEB / "app.js")],
        input=json.dumps(estados),
        capture_output=True,
        text=True,
        check=False,
    )
    assert resultado.returncode == 0, resultado.stdout + resultado.stderr


def _pantallas_de_vinculacion() -> dict[str, Any]:
    """The PC link's screens as the coordinator builds them (D-28.1, D-28.4, D-28.5, D-31.2)."""
    from te_tengo_captura.estado import DatosPc, Entradas, Webcam, derivar
    from te_tengo_captura.vinculacion.qr import codigo_qr
    from tests.captura.estados import HOGAR

    qr = codigo_qr("https://app.tetengo.reqsai.tech/vincular?codigo=KQWT-MXHD")
    par = {
        "fase": "codigo",
        "code": "KQWT-MXHD",
        "url": "app.tetengo.reqsai.tech/vincular",
        "qr": {"n": qr.modulos, "d": qr.ruta},
        "left": 581,
        "renewed": False,
        "retry": 0,
        "re90": False,
    }
    pc = DatosPc("Sala-Rosa", "Windows 11 Home", "Te Tengo Captura 0.5.0", "Carmen", "23/09/2026")
    webcams = (
        Webcam("id-1", "Webcam USB HD", "id-1", None),
        Webcam("id-2", "Logitech C920", "id-2", None),
        Webcam("id-3", "USB2.0 PC Camera", "id-3", None),
    )
    vinculada = derivar(
        Entradas((), True, False, 8, webcams, vinculada=True, webcams_detectadas=3),
        HOGAR,
        pc,
        "0.5.0",
    ).a_json()
    return {
        "vincular": {"screen": "vincular", "pcname": "Sala-Rosa", "pair": par},
        "renovado": {
            "screen": "vincular",
            "pcname": "Sala-Rosa",
            "pair": {**par, "code": "PJZD-RNCV", "renewed": True, "left": 45},
        },
        "sinInternet": {
            "screen": "vincular",
            "pcname": "Sala-Rosa",
            "pair": {**par, "fase": "sin_internet", "code": None, "qr": None, "retry": 25},
        },
        "noventa": {"screen": "vincular", "pcname": "Sala-Rosa", "pair": {**par, "re90": True}},
        "vinculada": {
            **vinculada,
            "screen": "vinculada",
            "linkedBy": "Carmen",
            "linkedAt": "10:31",
        },
        "pcPrincipal": {**vinculada, "unlink": True, "dataBytes": 3_200_000_000},
        "pcMirando": {
            **vinculada,
            "unlink": True,
            "devices": [{**d, "peek": d["name"] == "Logitech C920"} for d in vinculada["devices"]],
        },
        "pcConSala": {
            **vinculada,
            "unlink": True,
            "devices": [
                {**vinculada["devices"][0], "room": "Sala", "by": "app"},
                *vinculada["devices"][1:],
            ],
        },
        "avanzadoApagado": {**vinculada, "unlink": True, "advanced": False},
        "avanzado": {
            **vinculada,
            "unlink": True,
            "advanced": True,
            "cams": [
                {
                    "id": "c1",
                    "room": "Sala",
                    "device": "Webcam USB HD",
                    "st": {"k": "send", "titulo": "En línea", "detalle_html": "", "icono": "check"},
                    "pause": None,
                    "live": None,
                }
            ],
        },
        "rechazada": {"screen": "rechazada"},
        "quitada": {"screen": "quitada", "who": "Rosa Huamán", "at": "11:20"},
    }


def test_el_puente_entrega_el_fotograma_en_base64_y_con_la_espera_corta() -> None:
    pedidos: list[tuple[str, dict[str, Any]]] = []

    def fotograma(clave: str, **pedido: Any) -> dict[str, Any]:
        pedidos.append((clave, pedido))
        return {
            "cuadro": 7,
            "pose_n": 2,
            "vivo": True,
            "jpeg": b"\xff\xd8jpeg",
            "pose": {"0": [0.5, 0.5]},
        }

    puente = Puente(
        dict, lambda: None, lambda: False, lambda: True, vista_previa_fotograma=fotograma
    )
    r = puente.vistaPreviaFotograma("sala", 6, 2, True, True, True)
    assert r["jpeg"] == "/9hqcGVn"
    assert r["pose"] == {"0": [0.5, 0.5]}
    assert r["cuadro"] == 7
    clave, pedido = pedidos[0]
    assert clave == "sala"
    assert (pedido["cuadro"], pedido["pose"], pedido["grande"]) == (6, 2, True)
    assert 0 < pedido["espera_s"] <= 0.2  # a long poll that never ties the bridge for long


def test_la_ventana_dibuja_los_mismos_huesos_que_el_agente() -> None:
    """The window draws the skeleton on a canvas: its bone list must be ``postura.HUESOS``."""
    from te_tengo_captura.captura.postura import HUESOS

    js = (WEB / "app.js").read_text(encoding="utf-8")
    m = re.search(r"const PV_HUESOS = (\[\[.*?\]\]);", js)
    assert m is not None
    assert tuple(tuple(h) for h in json.loads(m.group(1))) == HUESOS
