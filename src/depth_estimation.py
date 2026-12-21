import cv2
import torch
import numpy as np

from depth_anything_v2.dpt import DepthAnythingV2

# Path: PYTHONPATH=$HOME/UNI/Depth-Anything-V2 python depth_estimation.py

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

cap = cv2.VideoCapture(0)

if not cap.isOpened():
    raise RuntimeError('Could not open webcam')

try:
    while True:
        ret, frame = cap.read()
        if not ret:
            break

        # Optional: shrink video for real time performance
        frame_small = cv2.resize(frame,(640,480))

        depth = model.infer_image(frame,input_size=input_size)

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
    cap.release()
    cv2.destroyAllWindows()
