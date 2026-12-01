"""The smooth local preview: ``VistaPreviaLocal.fotograma`` (CA-29.8, only on this PC)."""

import threading
import time

import numpy as np

from te_tengo_captura.captura import vista_previa as modulo
from te_tengo_captura.captura.vista_previa import VistaPreviaLocal, puntos_visibles
from tests.fabricas import DE_PIE


def imagen(valor: int = 128) -> np.ndarray:
    return np.full((480, 640, 3), valor, dtype=np.uint8)


def pedida() -> VistaPreviaLocal:
    vista = VistaPreviaLocal()
    vista.fotograma()  # the window asks: frames start to be kept
    return vista


def test_sin_pedir_no_se_guarda_nada_y_no_hay_fotograma() -> None:
    vista = VistaPreviaLocal()
    vista.ofrecer(0.0, imagen())
    assert vista._imagen is None
    r = vista.fotograma(-1, -1)
    assert r["vivo"] is False
    assert r["jpeg"] is None
    assert r["pose"] is None


def test_solo_entrega_el_fotograma_nuevo_y_una_vez() -> None:
    vista = pedida()
    vista.ofrecer(0.0, imagen())
    primero = vista.fotograma(-1, -1)
    assert primero["vivo"]
    assert primero["jpeg"]
    assert (primero["ancho"], primero["alto"]) == (640, 480)
    igual = vista.fotograma(primero["cuadro"], primero["pose_n"])
    assert igual["jpeg"] is None
    assert igual["vivo"]
    vista.ofrecer(0.1, imagen(10))
    nuevo = vista.fotograma(primero["cuadro"], primero["pose_n"])
    assert nuevo["jpeg"]
    assert nuevo["cuadro"] == primero["cuadro"] + 1


def test_el_jpeg_es_solo_video_y_el_esqueleto_va_aparte() -> None:
    import cv2

    vista = pedida()
    vista.ofrecer(0.0, imagen())
    vista.anotar_pose(DE_PIE)
    r = vista.fotograma(-1, -1, video=True, esqueleto=True)
    dibujada = cv2.imdecode(np.frombuffer(r["jpeg"], np.uint8), cv2.IMREAD_COLOR)
    assert dibujada is not None
    assert int(np.abs(dibujada.astype(int) - 128).max()) < 8  # no skeleton burned into the JPEG
    assert r["pose"] == puntos_visibles(DE_PIE)
    assert len(r["pose"]) >= 10
    assert all(0.0 <= x <= 1.0 and 0.0 <= y <= 1.0 for x, y in r["pose"].values())
    sin = vista.fotograma(-1, -1, video=True, esqueleto=False)
    assert sin["pose"] is None  # the window did not ask for the skeleton


def test_en_solo_esqueleto_no_sale_ninguna_imagen_del_cuarto() -> None:
    vista = pedida()
    vista.ofrecer(0.0, imagen())
    vista.anotar_pose(DE_PIE)
    r = vista.fotograma(-1, -1, video=False, esqueleto=True)
    assert r["jpeg"] is None
    assert r["pose"]
    assert r["vivo"]


def test_una_pose_vieja_o_sin_persona_no_se_dibuja() -> None:
    reloj = [0.0]
    vista = VistaPreviaLocal(lambda: reloj[0])
    vista.fotograma()
    vista.ofrecer(0.0, imagen())
    vista.anotar_pose(DE_PIE)
    assert vista.fotograma(-1, -1, esqueleto=True)["pose"]
    reloj[0] += modulo.POSE_FRESCA_S + 0.1
    vista.ofrecer(1.0, imagen())
    assert vista.fotograma(-1, -1, esqueleto=True)["pose"] is None
    reloj[0] += 0.05
    vista.anotar_pose(None)  # nobody in the picture
    assert vista.fotograma(-1, -1, esqueleto=True)["pose"] is None


def test_un_fotograma_viejo_ya_no_esta_vivo() -> None:
    reloj = [0.0]
    vista = VistaPreviaLocal(lambda: reloj[0])
    vista.fotograma()
    vista.ofrecer(0.0, imagen())
    reloj[0] += modulo.FRESCURA_S + 0.1
    r = vista.fotograma(-1, -1)
    assert r["vivo"] is False
    assert r["jpeg"] is None


def test_la_espera_termina_en_cuanto_llega_un_fotograma_o_una_pose() -> None:
    vista = pedida()
    vista.ofrecer(0.0, imagen())
    actual = vista.fotograma(-1, -1)

    def llegar() -> None:
        time.sleep(0.05)
        vista.ofrecer(0.5, imagen(9))

    hilo = threading.Thread(target=llegar)
    hilo.start()
    inicio = time.monotonic()
    r = vista.fotograma(actual["cuadro"], actual["pose_n"], espera_s=2.0)
    hilo.join()
    assert r["jpeg"]
    assert time.monotonic() - inicio < 1.0

    inicio = time.monotonic()
    vacio = vista.fotograma(r["cuadro"], r["pose_n"], espera_s=0.1)
    assert vacio["jpeg"] is None
    assert 0.08 <= time.monotonic() - inicio < 1.0

    def llegar_pose() -> None:
        time.sleep(0.05)
        vista.anotar_pose(DE_PIE)

    hilo = threading.Thread(target=llegar_pose)
    hilo.start()
    nueva = vista.fotograma(r["cuadro"], r["pose_n"], video=False, esqueleto=True, espera_s=2.0)
    hilo.join()
    assert nueva["pose"]
    assert nueva["pose_n"] == r["pose_n"] + 1


def test_el_jpeg_se_codifica_una_vez_por_fotograma_y_tamano() -> None:
    vista = pedida()
    vista.ofrecer(0.0, imagen())
    pequeno = vista.fotograma(-1, -1)
    grande = vista.fotograma(-1, -1, grande=True)
    import cv2

    def ancho(jpeg: bytes) -> int:
        decodificada = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
        assert decodificada is not None
        return int(decodificada.shape[1])

    assert ancho(pequeno["jpeg"]) == modulo.ANCHO
    assert ancho(grande["jpeg"]) == min(640, modulo.ANCHO_GRANDE)  # never enlarged
    assert vista.fotograma(-1, -1)["jpeg"] is not None


def test_no_se_envia_mas_rapido_que_el_intervalo_minimo() -> None:
    vista = pedida()
    cuadro, instantes = -1, []
    for i in range(6):
        vista.ofrecer(float(i), imagen(i))
        r = vista.fotograma(cuadro, -1, espera_s=0.2)
        cuadro = r["cuadro"]
        instantes.append(time.monotonic())
    medio = (instantes[-1] - instantes[1]) / 4
    assert medio >= modulo.INTERVALO_MIN_S * 0.9
