import cv2
import numpy as np
import time
import os
from datetime import datetime
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

# Módulos de red y persistencia local
from database import init_db
from api_client import send_drowsiness_event, start_sync_worker
from datetime import datetime, timezone

# Fuente de video con reconexión (spec 001)
from video_source import VideoSource

# --- CONFIGURACIÓN DE AUDIO (WINDOWS) ---
try:
    import winsound
    def play_alarm_beep():
        winsound.Beep(2500, 300)
except ImportError:
    def play_alarm_beep():
        print('\a', end='', flush=True)

# --- INICIALIZAR BASE DE DATOS Y WORKER DE RED ---
init_db()
start_sync_worker()

# --- CARGAR EL MODELO DE MEDIAPIPE ---
MODEL_PATH = "face_landmarker.task"
if not os.path.exists(MODEL_PATH):
    raise FileNotFoundError(f"No se encontró '{MODEL_PATH}'. Descárgalo en la misma carpeta.")

base_options = python.BaseOptions(model_asset_path=MODEL_PATH)
options = vision.FaceLandmarkerOptions(
    base_options=base_options,
    output_face_blendshapes=False,
    output_facial_transformation_matrixes=False,
    num_faces=1
)
detector = vision.FaceLandmarker.create_from_options(options)

# --- ÍNDICES Y CÁLCULO DE EAR ---
LEFT_EYE = [362, 385, 387, 263, 373, 380]
RIGHT_EYE = [33, 160, 158, 133, 153, 144]

def calculate_ear(landmarks, eye_indices, w, h):
    coords = [np.array([landmarks[idx].x * w, landmarks[idx].y * h]) for idx in eye_indices]
    v1 = np.linalg.norm(coords[1] - coords[5])
    v2 = np.linalg.norm(coords[2] - coords[4])
    h_dist = np.linalg.norm(coords[0] - coords[3])
    return 0.0 if h_dist == 0 else (v1 + v2) / (2.0 * h_dist)

# --- CONFIGURACIÓN DEL SISTEMA ---
EAR_THRESHOLD = 0.21
TIME_THRESHOLD = 1
VEHICLE_ID = "BUS-104"
DRIVER_ID = "DRIVER-882"

# --- FUENTE DE VIDEO (spec 001) ---
VIDEO_SOURCE = "http://192.168.1.101:81/stream"                # int → webcam; str → URL, p. ej. "http://192.168.1.71:81/stream"
FLIP_FRAME = True               # espejar la imagen horizontalmente
STALE_FRAME_SECONDS = 2.0       # segundos sin fotogramas nuevos → "SIN SEÑAL"
RECONNECT_MAX_SECONDS = 10      # tope de espera entre reintentos

COUNTER_START_TIME = None
ALERT_TRIGGERED = False

WINDOW_NAME = f"Monitoring Unit - {VEHICLE_ID}"

source = VideoSource(VIDEO_SOURCE, RECONNECT_MAX_SECONDS)
source.start()

last_frame_id = 0
last_shown = None

try:
    while True:
        raw_frame, frame_id, frame_ts = source.read()

        # --- SIN SEÑAL: fuente caída o sin fotogramas nuevos ---
        if raw_frame is None or time.monotonic() - frame_ts > STALE_FRAME_SECONDS:
            COUNTER_START_TIME = None
            ALERT_TRIGGERED = False
            canvas = last_shown.copy() if last_shown is not None else np.zeros((480, 640, 3), dtype=np.uint8)
            cv2.putText(canvas, "SIN SENAL", (30, 50),
                        cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 255), 3)
            cv2.imshow(WINDOW_NAME, canvas)
            if cv2.waitKey(30) & 0xFF == ord('q'):
                break
            continue

        # --- MISMO FOTOGRAMA: no recalcular el EAR ---
        if frame_id == last_frame_id:
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
            continue
        last_frame_id = frame_id

        frame = cv2.flip(raw_frame, 1) if FLIP_FRAME else raw_frame.copy()
        h, w, _ = frame.shape
        
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)

        detection_result = detector.detect(mp_image)

        if detection_result.face_landmarks:
            landmarks = detection_result.face_landmarks[0]
            left_ear = calculate_ear(landmarks, LEFT_EYE, w, h)
            right_ear = calculate_ear(landmarks, RIGHT_EYE, w, h)
            avg_ear = (left_ear + right_ear) / 2.0

            cv2.putText(frame, f"EAR: {avg_ear:.2f}", (30, 50),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)

            if avg_ear < EAR_THRESHOLD:
                if COUNTER_START_TIME is None:
                    COUNTER_START_TIME = time.time()
                else:
                    elapsed_time = time.time() - COUNTER_START_TIME
                    if elapsed_time >= TIME_THRESHOLD:
                        cv2.putText(frame, "¡ALERTA! CONDUCTOR DORMIDO", (30, 100),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 255), 3)
                        play_alarm_beep()

                        # Disparar evento de red solo 1 vez por incidente
                        if not ALERT_TRIGGERED:
                            payload = {
                                "vehicleId": VEHICLE_ID,
                                "driverId": DRIVER_ID,
                                "earValue": round(avg_ear, 3),
                                "durationSeconds": round(elapsed_time, 2),
                               "timestamp": datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
                            }
                            send_drowsiness_event(payload)
                            ALERT_TRIGGERED = True
            else:
                COUNTER_START_TIME = None
                ALERT_TRIGGERED = False
        else:
            COUNTER_START_TIME = None
            ALERT_TRIGGERED = False

        last_shown = frame
        cv2.imshow(WINDOW_NAME, frame)

        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

finally:
    source.stop()
    cv2.destroyAllWindows()