"""Fuente de video no bloqueante con reconexión (spec 001).

Un hilo dedicado lee la captura y conserva solo el último fotograma; el bucle
principal lo consume con read() sin bloquearse (constitución P2).
"""
import threading
import time

import cv2

OPEN_TIMEOUT_MS = 5000
READ_TIMEOUT_MS = 3000


def _default_capture_factory(source):
    if isinstance(source, int):
        return cv2.VideoCapture(source)
    params = [
        cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, OPEN_TIMEOUT_MS,
        cv2.CAP_PROP_READ_TIMEOUT_MSEC, READ_TIMEOUT_MS,
    ]
    try:
        return cv2.VideoCapture(source, cv2.CAP_FFMPEG, params)
    except (TypeError, cv2.error):
        # Builds de OpenCV sin soporte de parámetros de apertura.
        return cv2.VideoCapture(source, cv2.CAP_FFMPEG)


class VideoSource:
    def __init__(self, source, reconnect_max_seconds, capture_factory=_default_capture_factory):
        self._source = source
        self._reconnect_max = reconnect_max_seconds
        self._capture_factory = capture_factory

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread = None

        self._frame = None
        self._frame_id = 0
        self._timestamp = 0.0
        self._connected = False

    def start(self):
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="video-source", daemon=True)
        self._thread.start()

    def read(self):
        """Devuelve (último frame | None, frame_id, timestamp monotónico). No bloquea."""
        with self._lock:
            return self._frame, self._frame_id, self._timestamp

    @property
    def is_connected(self):
        return self._connected

    def stop(self):
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)

    def _open(self):
        try:
            cap = self._capture_factory(self._source)
        except Exception as exc:
            print(f"[video] Error al abrir la fuente: {exc}")
            return None
        if cap is None or not cap.isOpened():
            if cap is not None:
                cap.release()
            return None
        try:
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        except Exception:
            pass
        return cap

    def _run(self):
        cap = None
        backoff = 1.0
        announced_failure = False
        try:
            while not self._stop_event.is_set():
                if cap is None:
                    cap = self._open()
                    if cap is None:
                        self._connected = False
                        if not announced_failure:
                            print(f"[video] No se pudo conectar a {self._source!r}.")
                            announced_failure = True
                        print(f"[video] Reintento en {backoff:.0f} s.")
                        self._stop_event.wait(backoff)
                        backoff = min(backoff * 2, self._reconnect_max)
                        continue
                    backoff = 1.0
                    announced_failure = False
                    self._connected = True
                    print(f"[video] Cámara conectada ({self._source!r}).")

                ok, frame = cap.read()
                if ok and frame is not None:
                    with self._lock:
                        self._frame = frame
                        self._frame_id += 1
                        self._timestamp = time.monotonic()
                else:
                    print("[video] Señal perdida.")
                    cap.release()
                    cap = None
                    self._connected = False
        finally:
            if cap is not None:
                cap.release()
            self._connected = False
