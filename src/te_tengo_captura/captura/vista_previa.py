"""The local preview of the «Cámaras» tab (CA-29.8: «La vista previa solo se ve en esta PC»).

The window asks for the newest frame of a camera a few times per second while it shows it. Only
then does ``VistaPreviaLocal`` keep a reference to the newest webcam frame (``ofrecer``, from the
capture thread, before the detection sampling), and only in memory; the frame is downscaled and
compressed to a small JPEG when asked (``jpeg``). Nothing is written to disk or sent anywhere.
When the window stops asking for ``ACTIVA_S`` seconds the frame is dropped. The capture loop only
reads the webcam while capture is allowed, so a camera without consent or paused has no preview.

«Qué se ve» (Video · Esqueleto, as the app's live view): for a camera in use the capture loop also
hands over each estimated pose (``anotar_pose``), kept only while the preview is asked for, and
``jpeg`` draws it with the live view's own drawing (``postura.componer``): the frame, the frame
with the skeleton, or the skeleton alone on the brand purple. A pose older than ``POSE_FRESCA_S``
(nobody in the picture any more) is not drawn. Nothing is estimated again.

Smooth view (``fotograma``): the window does not ask for a picture per request any more. It asks
for «what changed since the frame / pose I already have» and the call waits a moment for it (a
long poll), so a new webcam frame reaches the window as soon as it exists and nothing piles up.
The frame travels as a plain video JPEG, cached per frame; the skeleton travels apart, as a few
normalised points, and the window draws (and eases) it over a ``<canvas>``. In «Esqueleto» only
mode no picture of the room is sent at all.
"""

import threading
import time
from collections.abc import Callable
from typing import Any

from te_tengo_captura.backend.modelos import ModoVista
from te_tengo_captura.captura.fuentes import Imagen
from te_tengo_captura.captura.postura import ARTICULACIONES, VISIBILIDAD_MIN
from te_tengo_deteccion.pose.schemas import Pose

ACTIVA_S = 2.0  # how long a request keeps frames coming (the window polls every 0.25 s)
FRESCURA_S = 1.0  # an older frame is not shown as «live»
ANCHO = 480
CALIDAD_JPEG = 70
POSE_FRESCA_S = 1.0  # the capture loop estimates 8 times per second
ANCHO_GRANDE = 960  # the full-screen view asks for a sharper frame
ESPERA_S = 0.08  # how long ``fotograma`` waits for something new before answering «nothing»
INTERVALO_MIN_S = 1 / 24  # frames are not sent faster than this (CPU and bridge cost)


class VistaPreviaLocal:
    def __init__(self, reloj: Callable[[], float] = time.monotonic) -> None:
        self._reloj = reloj
        self._candado = threading.Lock()
        self._pedida_hasta = 0.0
        self._imagen: Imagen | None = None
        self._recibida = 0.0
        self._pose: Pose | None = None
        self._pose_recibida = 0.0
        self._cuadro = 0  # counts the frames offered; the window compares it with its own
        self._numero_pose = 0
        self._cambio = threading.Condition(self._candado)
        self._cache: tuple[int, int, bytes | None] | None = None  # (frame, width, JPEG)
        self._ultimo_envio = 0.0

    @property
    def pedida(self) -> bool:
        return self._reloj() < self._pedida_hasta

    def ofrecer(self, instante: float, imagen: Imagen) -> None:
        """A frame as the webcam delivered it (capture thread): only a reference is kept."""
        if not self.pedida:
            if self._imagen is not None or self._pose is not None:
                with self._candado:
                    self._imagen = self._pose = self._cache = None
            return
        with self._cambio:
            self._imagen, self._recibida = imagen, self._reloj()
            self._cuadro += 1
            self._cambio.notify_all()

    def anotar_pose(self, pose: Pose | None) -> None:
        """The pose the capture loop estimated for its newest frame (``None``: nobody)."""
        if not self.pedida:
            return
        with self._cambio:
            self._pose, self._pose_recibida = pose, self._reloj()
            self._numero_pose += 1
            self._cambio.notify_all()

    def jpeg(self, modo: ModoVista = ModoVista.VIDEO) -> bytes | None:
        """The newest frame as a small JPEG, or ``None`` if there is no fresh one yet; with
        ``modo`` the skeleton of the latest pose is drawn as the live view does."""
        ahora = self._reloj()
        with self._candado:
            self._pedida_hasta = ahora + ACTIVA_S
            imagen, recibida = self._imagen, self._recibida
            pose, pose_recibida = self._pose, self._pose_recibida
        if imagen is None or ahora - recibida > FRESCURA_S:
            return None
        if modo is not ModoVista.VIDEO:
            from te_tengo_captura.captura.postura import componer

            fresca = pose if ahora - pose_recibida <= POSE_FRESCA_S else None
            imagen = componer(imagen, fresca, modo)
        return codificar(imagen)

    def fotograma(
        self,
        cuadro: int = -1,
        pose: int = -1,
        video: bool = True,
        esqueleto: bool = False,
        grande: bool = False,
        espera_s: float = 0.0,
    ) -> dict[str, Any]:
        """What changed since the window's frame number ``cuadro`` and pose number ``pose``.

        Waits up to ``espera_s`` for a new frame (when ``video``) or a new pose (when
        ``esqueleto``). ``jpeg`` is only the video frame when it is new, never the skeleton;
        ``pose`` maps a joint's index to its normalised ``[x, y]`` (only the visible ones) and
        is ``None`` when there is nobody. ``vivo`` tells whether the frame is fresh enough."""
        if espera_s > 0 and video:
            falta = INTERVALO_MIN_S - (self._reloj() - self._ultimo_envio)
            if 0 < falta <= INTERVALO_MIN_S:
                time.sleep(falta)  # not faster than ``INTERVALO_MIN_S`` between frames
        limite = time.monotonic() + espera_s
        with self._cambio:
            self._pedida_hasta = self._reloj() + ACTIVA_S
            while True:
                nuevo = (video and self._cuadro != cuadro) or (
                    esqueleto and self._numero_pose != pose
                )
                resto = limite - time.monotonic()
                if nuevo or resto <= 0:
                    break
                self._cambio.wait(resto)
            ahora = self._reloj()
            numero, imagen, recibida = self._cuadro, self._imagen, self._recibida
            vivo = imagen is not None and ahora - recibida <= FRESCURA_S
            alto_imagen, ancho_imagen = imagen.shape[:2] if imagen is not None else (0, 0)
            numero_pose = self._numero_pose
            puntos = None
            if (
                esqueleto
                and self._pose is not None
                and ahora - self._pose_recibida <= POSE_FRESCA_S
            ):
                puntos = puntos_visibles(self._pose)
            enviar = vivo and video and numero != cuadro
            if enviar:
                self._ultimo_envio = self._reloj()
            ancho = ANCHO_GRANDE if grande else ANCHO
            cache = self._cache
        jpeg = None
        if enviar and imagen is not None:
            if cache is not None and cache[0] == numero and cache[1] == ancho:
                jpeg = cache[2]
            else:
                jpeg = codificar(imagen, ancho)
                with self._candado:
                    self._cache = (numero, ancho, jpeg)
        return {
            "cuadro": numero,
            "pose_n": numero_pose,
            "vivo": vivo,
            "ancho": ancho_imagen,
            "alto": alto_imagen,
            "jpeg": jpeg,
            "pose": puntos,
        }


def puntos_visibles(pose: Pose) -> dict[str, list[float]]:
    """The joints the window draws that the model is sure about, as ``{index: [x, y]}``."""
    return {
        str(i): [round(pose.landmarks[i].x, 4), round(pose.landmarks[i].y, 4)]
        for i in ARTICULACIONES
        if pose.landmarks[i].visibilidad >= VISIBILIDAD_MIN
    }


def codificar(imagen: Imagen, ancho: int = ANCHO) -> bytes | None:
    import cv2

    alto_original, ancho_original = imagen.shape[:2]
    pequena: Any = imagen
    if ancho_original > ancho:
        pequena = cv2.resize(imagen, (ancho, round(alto_original * ancho / ancho_original)))
    ok, datos = cv2.imencode(".jpg", pequena, [cv2.IMWRITE_JPEG_QUALITY, CALIDAD_JPEG])
    return datos.tobytes() if ok else None
