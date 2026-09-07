"""Configuration settings for GreenScope application."""
import os
from pathlib import Path

# Base directory
BASE_DIR = Path(__file__).parent

# Flask settings
SECRET_KEY = os.getenv('SECRET_KEY', 'dev-secret-key-change-in-production')
DEBUG = os.getenv('FLASK_DEBUG', 'True') == 'True'

# Upload settings
UPLOAD_FOLDER = BASE_DIR / 'data' / 'uploads'
UPLOAD_FOLDER.mkdir(parents=True, exist_ok=True)
MAX_UPLOAD_SIZE = 16 * 1024 * 1024  # 16MB
ALLOWED_EXTENSIONS = {'tif', 'tiff', 'jpg', 'jpeg', 'png', 'webp', 'bmp', 'gif', 'heic', 'heif'}

# Model settings
MODEL_DIR = BASE_DIR / 'models' / 'weights'
MODEL_DIR.mkdir(parents=True, exist_ok=True)
MODEL_PATH = MODEL_DIR / 'vegetation_health_model.h5'

# Data directories
DATA_DIR = BASE_DIR / 'data'
SAMPLE_DATA_DIR = DATA_DIR / 'sample_images'
SAMPLE_DATA_DIR.mkdir(parents=True, exist_ok=True)

# Vegetation health thresholds
HEALTH_THRESHOLDS = {
    'ndvi': {
        'healthy': 0.6,
        'stressed': 0.4,
        'severely_stressed': 0.2
    },
    'evi': {
        'healthy': 0.5,
        'stressed': 0.3,
        'severely_stressed': 0.15
    },
    'ndmi': {
        'healthy': 0.3,
        'stressed': 0.1,
        'severely_stressed': -0.1
    }
}

# Satellite imagery settings
SENTINEL_BANDS = {
    'B02': 'Blue',
    'B03': 'Green',
    'B04': 'Red',
    'B08': 'NIR',
    'B11': 'SWIR1',
    'B12': 'SWIR2'
}

# API settings
SENTINEL_HUB_CLIENT_ID = os.getenv('SENTINEL_HUB_CLIENT_ID')
SENTINEL_HUB_CLIENT_SECRET = os.getenv('SENTINEL_HUB_CLIENT_SECRET')
