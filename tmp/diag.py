import os
import sys
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(project_root)

from config import SENTINEL_HUB_CLIENT_ID, SENTINEL_HUB_CLIENT_SECRET

print(f"CLIENT_ID: {SENTINEL_HUB_CLIENT_ID}")
print(f"CLIENT_SECRET: {SENTINEL_HUB_CLIENT_SECRET}")

try:
    import requests
    print("requests: OK")
except ImportError:
    print("requests: MISSING")

try:
    import cv2
    print(f"opencv: OK ({cv2.__version__})")
except ImportError:
    print("opencv: MISSING")
