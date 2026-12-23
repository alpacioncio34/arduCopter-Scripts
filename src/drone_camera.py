#!/usr/bin/env python3
"""Read the iris_with_gimbal camera from Gazebo Harmonic as OpenCV frames.

Usage (with the simulation running):
    python drone_camera.py                 # auto-detects the camera topic
    python drone_camera.py --topic /my/topic
"""
import argparse
import subprocess
import threading
import time

import cv2
import numpy as np
from gz.msgs10.image_pb2 import Image
from gz.transport13 import Node

DEFAULT_TOPIC = "/world/warehouse/model/iris/model/gimbal/link/pitch_link/sensor/camera/image"


class GzCamera:
    """Works like cv2.VideoCapture: cam.read() -> (ok, frame_bgr)."""

    def __init__(self, topic):
        self._lock = threading.Lock()
        self._frame = None
        self._stamp = 0.0
        self._node = Node()
        if not self._node.subscribe(Image, topic, self._on_image):
            raise RuntimeError(f"Could not subscribe to {topic}")

    def _on_image(self, msg: Image):
        buf = np.frombuffer(msg.data, dtype=np.uint8)
        img = buf.reshape(msg.height, msg.width, -1)  # channels inferred
        if img.shape[2] == 3:      # RGB_INT8 -> BGR for OpenCV
            img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
        elif img.shape[2] == 4:    # RGBA
            img = cv2.cvtColor(img, cv2.COLOR_RGBA2BGR)
        with self._lock:
            self._frame = img
            self._stamp = time.time()



    def read(self):
        with self._lock:
            if self._frame is None:
                return False, None
            return True, self._frame.copy()


def find_camera_topic():
    try:
        out = subprocess.run(["gz", "topic", "-l"], capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return None
    topics = [t for t in out.split() if t.endswith("/image") and "camera" in t]
    return topics[0] if topics else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", default=None)
    args = ap.parse_args()

    topic = args.topic or find_camera_topic() or DEFAULT_TOPIC
    print(f"Subscribing to: {topic}")
    cam = GzCamera(topic)

    while True:
        ok, frame = cam.read()
        if ok:
            # ---- your OpenCV processing goes here ----
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            edges = cv2.Canny(gray, 80, 160)
            # -------------------------------------------
            cv2.imshow("drone camera", frame)
            cv2.imshow("edges", edges)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
        time.sleep(0.005)

    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
