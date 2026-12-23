#!/usr/bin/env python3
"""Read the iris_with_gimbal camera from Gazebo Harmonic as OpenCV frames.

Usage (with the simulation running):
    python drone_camera.py                 # auto-detects the camera topic
    python drone_camera.py --topic /my/topic
"""
import argparse
import subprocess
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np
import torch

# Depth-Anything-V2 is a cloned repo, not an installed package
sys.path.insert(0, str(Path.home() / "UNI" / "Depth-Anything-V2"))

from depth_anything_v2.dpt import DepthAnythingV2
from gz.msgs10.image_pb2 import Image
from gz.transport13 import Node

DEFAULT_TOPIC = "/world/warehouse/model/iris/model/gimbal/link/pitch_link/sensor/camera/image"

DEVICE = 'cuda' if torch.cuda.is_available() else 'mps' if torch.backends.mps.is_available() else 'cpu'

model_configs = {
    'vits': {'encoder': 'vits', 'features': 64, 'out_channels': [48, 96, 192, 384]},
    'vitb': {'encoder': 'vitb', 'features': 128, 'out_channels': [96, 192, 384, 768]},
    'vitl': {'encoder': 'vitl', 'features': 256, 'out_channels': [256, 512, 1024, 1024]},
    'vitg': {'encoder': 'vitg', 'features': 384, 'out_channels': [1536, 1536, 1536, 1536]}
}

encoder = 'vits' # or 'vits', 'vitb', 'vitg'
input_size = 392 # Smaller values run faster, the default is 518

model = DepthAnythingV2(**model_configs[encoder])
model.load_state_dict(torch.load(f'checkpoints/depth_anything_v2_{encoder}.pth', map_location='cpu'))
model = model.to(DEVICE).eval()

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

    try:
        while True:
            ret, frame = cam.read()
            if not ret:  # no frame has arrived yet
                time.sleep(0.01)
                continue

            # Optional: shrink video for real time performance
            frame_small = cv2.resize(frame,(640,480))

            depth = model.infer_image(frame_small,input_size=input_size)

            # Normalize values to 0-255 and apply a colormap for live viewing
            denom = depth.max() - depth.min()
            if denom > 1e-6:
                depth_norm = ((depth - depth.min()) / denom * 255.0).astype(np.uint8)
            else:
                depth_norm = np.zeros_like(depth,dtype=np.uint8)

            depth_color  = cv2.applyColorMap(depth_norm,cv2.COLORMAP_INFERNO)
            combined = np.hstack((frame_small, depth_color))

            cv2.imshow('Real time depth anything V2- fast' ,combined)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
            
    finally:
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
