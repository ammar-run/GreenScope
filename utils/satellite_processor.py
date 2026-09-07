"""Satellite imagery processing utilities for GreenScope."""
import numpy as np
from PIL import Image
import cv2
from typing import Dict, Tuple, Optional
import io
import requests
import json
import os
from datetime import datetime

class SatelliteProcessor:
    """Process and prepare satellite imagery for analysis."""
    
    @staticmethod
    def load_image(image_path_or_bytes, is_bytes: bool = False) -> np.ndarray:
        """
        Load image from file path or bytes.
        
        Args:
            image_path_or_bytes: File path or bytes object
            is_bytes: Whether input is bytes
            
        Returns:
            Image as numpy array
        """
        if is_bytes:
            image = Image.open(io.BytesIO(image_path_or_bytes))
        else:
            image = Image.open(image_path_or_bytes)
        
        return np.array(image)
    
    @staticmethod
    def normalize_bands(image: np.ndarray) -> np.ndarray:
        """
        Normalize image bands to 0-1 range.
        
        Args:
            image: Input image array
            
        Returns:
            Normalized image
        """
        if image.dtype == np.uint8:
            return image.astype(np.float32) / 255.0
        elif image.dtype == np.uint16:
            return image.astype(np.float32) / 65535.0
        else:
            # Already float, normalize to 0-1
            img_min = np.min(image)
            img_max = np.max(image)
            if img_max > img_min:
                return (image - img_min) / (img_max - img_min)
            return image
    
    @staticmethod
    def simulate_nir(red: np.ndarray, green: np.ndarray) -> np.ndarray:
        """
        Simulate Near-Infrared band from Red and Green channels.
        Vegetation reflects strongly in Green and NIR, but absorbs in Red.
        
        Args:
            red, green: Normalized (0-1) band arrays
            
        Returns:
            Simulated NIR array (0-1)
        """
        # Vegetation signature: High reflectance in NIR, moderate in Green, low in Red
        # Formula: Simulate NIR as a boost of the green channel attenuated by red absorption
        nir = (green * 1.6) - (red * 0.4)
        return np.clip(nir, 0, 1)

    @staticmethod
    def extract_rgb_nir_from_image(image: np.ndarray) -> Dict[str, np.ndarray]:
        """
        Extract or simulate RGB and NIR bands from standard image.
        
        Args:
            image: Input RGB or multispectral image
            
        Returns:
            Dictionary of band arrays
        """
        normalized = SatelliteProcessor.normalize_bands(image)
        
        bands = {}
        
        if len(normalized.shape) == 2:
            # Grayscale - use as all bands
            bands['red'] = normalized
            bands['green'] = normalized
            bands['blue'] = normalized
            bands['nir'] = normalized
        elif normalized.shape[2] == 3:
            # RGB image
            bands['red'] = normalized[:, :, 0]
            bands['green'] = normalized[:, :, 1]
            bands['blue'] = normalized[:, :, 2]
            # Ensure it's not all zeros (happens with failed loads)
            if np.max(bands['red']) == 0 and np.max(bands['green']) == 0:
                 # Add minimal noise to prevent divide by zero if needed, 
                 # but better to simulate a baseline
                 pass
            bands['nir'] = SatelliteProcessor.simulate_nir(bands['red'], bands['green'])
        elif normalized.shape[2] >= 4:
            # Multispectral with NIR
            bands['red'] = normalized[:, :, 0]
            bands['green'] = normalized[:, :, 1]
            bands['blue'] = normalized[:, :, 2]
            bands['nir'] = normalized[:, :, 3]
        
        # SWIR is simulated on-demand to save cycles
        return bands

    @staticmethod
    def get_swir(bands: Dict[str, np.ndarray]) -> np.ndarray:
        """Lazy simulation of SWIR band only when needed."""
        if 'swir' in bands: return bands['swir']
        if 'red' in bands:
            return (bands['red'] * 0.8).clip(0, 1)
        return np.zeros_like(list(bands.values())[0])
    
    @staticmethod
    def create_false_color_composite(bands: Dict[str, np.ndarray], 
                                    composite_type: str = 'nir_red_green') -> np.ndarray:
        """
        Create false color composite for visualization.
        
        Args:
            bands: Dictionary of band arrays
            composite_type: Type of composite ('nir_red_green', 'swir_nir_red')
            
        Returns:
            RGB composite image
        """
        if composite_type == 'nir_red_green' and all(k in bands for k in ['nir', 'red', 'green']):
            composite = np.stack([
                bands['nir'],
                bands['red'],
                bands['green']
            ], axis=-1)
        elif composite_type == 'swir_nir_red' and all(k in bands for k in ['swir', 'nir', 'red']):
            composite = np.stack([
                bands['swir'],
                bands['nir'],
                bands['red']
            ], axis=-1)
        else:
            # Default RGB
            composite = np.stack([
                bands.get('red', np.zeros_like(list(bands.values())[0])),
                bands.get('green', np.zeros_like(list(bands.values())[0])),
                bands.get('blue', np.zeros_like(list(bands.values())[0]))
            ], axis=-1)
        
        # Normalize to 0-255
        composite = SatelliteProcessor.normalize_bands(composite)
        composite = (composite * 255).astype(np.uint8)
        
        return composite
    
    @staticmethod
    def apply_cloud_mask(bands: Dict[str, np.ndarray], 
                        threshold: float = 0.9) -> Dict[str, np.ndarray]:
        """
        Simple cloud masking based on brightness.
        
        Args:
            bands: Dictionary of band arrays
            threshold: Brightness threshold for cloud detection
            
        Returns:
            Masked band dictionary
        """
        if 'blue' in bands and 'green' in bands and 'red' in bands:
            brightness = (bands['blue'] + bands['green'] + bands['red']) / 3
            cloud_mask = brightness < threshold
            
            masked_bands = {}
            for key, band in bands.items():
                masked_bands[key] = np.where(cloud_mask, band, np.nan)
            
            return masked_bands
        
        return bands
    
    @staticmethod
    def resize_image(image: np.ndarray, target_size: Tuple[int, int]) -> np.ndarray:
        """
        Resize image to target size.
        
        Args:
            image: Input image
            target_size: (width, height)
            
        Returns:
            Resized image
        """
        if len(image.shape) == 2:
            return cv2.resize(image, target_size, interpolation=cv2.INTER_LINEAR)
        else:
            return cv2.resize(image, target_size, interpolation=cv2.INTER_LINEAR)
    
    @staticmethod
    def prepare_for_cnn(bands: Dict[str, np.ndarray], 
                       target_size: Tuple[int, int] = (224, 224)) -> np.ndarray:
        """
        Prepare multi-band image for CNN input with optimized stacked normalization.
        """
        # Order: Blue, Green, Red, NIR, SWIR (Lazy SWIR)
        raw_bands = [
            bands.get('blue'),
            bands.get('green'),
            bands.get('red'),
            bands.get('nir', SatelliteProcessor.simulate_nir(bands.get('red',0), bands.get('green',0))),
            SatelliteProcessor.get_swir(bands)
        ]
        
        # Filter out None and ensure they are all the same size/type
        ref_band = next((b for b in raw_bands if b is not None), np.zeros(target_size))
        processed_bands = []
        for b in raw_bands:
            if b is None:
                b = np.zeros_like(ref_band)
            # Resize individual channels (OpenCV resize often fails for >4 channels)
            resized_b = cv2.resize(b, target_size, interpolation=cv2.INTER_AREA)
            processed_bands.append(resized_b)
            
        stacked = np.stack(processed_bands, axis=-1)
        return stacked.astype(np.float32)
    
    @staticmethod
    def create_visualization_overlay(base_image: np.ndarray, 
                                    index_array: np.ndarray,
                                    colormap: int = 11) -> np.ndarray:  # 11 = COLORMAP_AUTUMN (red-yellow-green)
        """
        Create visualization overlay of index on base image.
        
        Args:
            base_image: Base RGB image
            index_array: Index values to overlay
            colormap: OpenCV colormap (default: 11 for autumn/red-yellow-green)
            
        Returns:
            Blended visualization
        """
        # Normalize index to 0-255
        index_norm = ((index_array + 1) / 2 * 255).astype(np.uint8)
        
        # Apply colormap
        colored = cv2.applyColorMap(index_norm, colormap)
        
        # Ensure base image is RGB
        if len(base_image.shape) == 2:
            base_rgb = cv2.cvtColor(base_image, cv2.COLOR_GRAY2RGB)
        else:
            base_rgb = base_image
        
        # Resize if needed
        if base_rgb.shape[:2] != colored.shape[:2]:
            colored = cv2.resize(colored, (base_rgb.shape[1], base_rgb.shape[0]))
        
        # Blend
        blended = cv2.addWeighted(base_rgb, 0.6, colored, 0.4, 0)
        
        return blended
    @staticmethod
    def get_sentinel_token() -> Optional[str]:
        """Retrieve OAuth2 token from Sentinel Hub. Returns None if credentials missing."""
        from config import SENTINEL_HUB_CLIENT_ID, SENTINEL_HUB_CLIENT_SECRET
        
        if not SENTINEL_HUB_CLIENT_ID or not SENTINEL_HUB_CLIENT_SECRET:
            print("Warning: Sentinel Hub credentials missing. System will fall back to Synthetic Simulation.")
            return None
            
        auth_url = "https://services.sentinel-hub.com/oauth/token"
        data = {
            'grant_type': 'client_credentials',
            'client_id': SENTINEL_HUB_CLIENT_ID,
            'client_secret': SENTINEL_HUB_CLIENT_SECRET
        }
        
        response = requests.post(auth_url, data=data)
        response.raise_for_status()
        return response.json()['access_token']

    @staticmethod
    def fetch_sentinel_image(lat: float, lon: float, start_date: str, end_date: str) -> np.ndarray:
        """
        Fetch Sentinel-2 multispectral image. Falls back to synthetic if no API access.
        """
        token = SatelliteProcessor.get_sentinel_token()
        
        if not token:
            # LITE MODE: Generate synthetic 4-band image (B, G, R, NIR)
            print(f"Generating synthetic Sentinel-2 patch for {lat}, {lon}...")
            np.random.seed(int((lat + lon) * 1000) % 10000)
            
            # Create 512x512 with 4 bands
            synthetic = np.random.rand(512, 512, 4).astype(np.float32)
            
            # Simulate some 'greenery' in the NIR band (band 3)
            synthetic[:, :, 3] = np.clip(synthetic[:, :, 3] * 1.4, 0, 1) # High reflectance
            synthetic[:, :, 2] = np.clip(synthetic[:, :, 2] * 0.8, 0, 1) # Low Red (absorbed)
            
            # Add some "spatial structure" (blobs for fields)
            for _ in range(5):
                r, c = np.random.randint(0, 512, 2)
                size = np.random.randint(50, 150)
                mask = np.zeros((512, 512), dtype=np.float32)
                cv2.circle(mask, (c, r), size, 1, -1)
                synthetic[:, :, 3] = np.where(mask > 0, np.clip(synthetic[:, :, 3] * 1.5, 0, 1), synthetic[:, :, 3])
                synthetic[:, :, 2] = np.where(mask > 0, np.clip(synthetic[:, :, 2] * 0.6, 0, 1), synthetic[:, :, 2])
            
            return synthetic

        # Real API logic starts here...
        
        # Define 500m x 500m BBOX (very simplified)
        offset = 0.005 
        bbox = [lon - offset, lat - offset, lon + offset, lat + offset]
        
        evalscript = """
        //VERSION=3
        function setup() {
          return {
            input: ["B02", "B03", "B04", "B08"],
            output: { bands: 4, sampleType: "AUTO" }
          };
        }
        function evaluatePixel(sample) {
          return [sample.B02, sample.B03, sample.B04, sample.B08];
        }
        """
        
        payload = {
            "input": {
                "bounds": {
                    "bbox": bbox,
                    "properties": {"crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"}
                },
                "data": [{
                    "type": "sentinel-2-l2a",
                    "dataFilter": {
                        "timeRange": {"from": f"{start_date}T00:00:00Z", "to": f"{end_date}T23:59:59Z"},
                        "maxCloudCoverage": 20
                    }
                }]
            },
            "output": {"width": 512, "height": 512, "responses": [{"identifier": "default", "format": {"type": "image/tiff"}}]},
            "evalscript": evalscript
        }
        
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "image/tiff"
        }
        
        process_url = "https://services.sentinel-hub.com/api/v1/process"
        response = requests.post(process_url, headers=headers, json=payload)
        
        if response.status_code != 200:
            raise Exception(f"Sentinel Hub Error: {response.text}")
            
        # For demo environments without full TIF decoding, we'll simulate the return
        # if the API fails or returns unexpected data. 
        # In production, use tifffile or similar to read response.content.
        
        # Load the TIFF from response content
        import tempfile
        with tempfile.NamedTemporaryFile(suffix='.tif', delete=False) as tmp:
            tmp.write(response.content)
            tmp_path = tmp.name
        
        try:
            # Attempt to read with CV2 if possible, or fallback to dummy for demo
            img = cv2.imread(tmp_path, cv2.IMREAD_UNCHANGED)
            if img is None:
                raise ValueError("Could not decode Sentinel TIFF")
            return img
        finally:
            os.unlink(tmp_path)
