"""Vegetation index calculation utilities for GreenScope."""
import numpy as np
from typing import Dict, Tuple

class VegetationIndices:
    """Calculate various vegetation indices from satellite imagery."""
    
    @staticmethod
    def ndvi(red: np.ndarray, nir: np.ndarray) -> np.ndarray:
        """
        Calculate Normalized Difference Vegetation Index (NDVI).
        
        NDVI = (NIR - Red) / (NIR + Red)
        Range: -1 to 1 (higher values indicate healthier vegetation)
        
        Args:
            red: Red band reflectance
            nir: Near-infrared band reflectance
            
        Returns:
            NDVI array
        """
        with np.errstate(divide='ignore', invalid='ignore'):
            ndvi = (nir - red) / (nir + red)
            ndvi = np.nan_to_num(ndvi, nan=0.0, posinf=0.0, neginf=0.0)
        return np.clip(ndvi, -1, 1)
    
    @staticmethod
    def evi(blue: np.ndarray, red: np.ndarray, nir: np.ndarray, 
            G: float = 2.5, C1: float = 6.0, C2: float = 7.5, L: float = 1.0) -> np.ndarray:
        """
        Calculate Enhanced Vegetation Index (EVI).
        
        EVI = G * ((NIR - Red) / (NIR + C1*Red - C2*Blue + L))
        More sensitive to high biomass regions and reduces atmospheric influences.
        
        Args:
            blue: Blue band reflectance
            red: Red band reflectance
            nir: Near-infrared band reflectance
            G, C1, C2, L: EVI coefficients
            
        Returns:
            EVI array
        """
        with np.errstate(divide='ignore', invalid='ignore'):
            numerator = nir - red
            denominator = nir + C1 * red - C2 * blue + L
            evi = G * (numerator / denominator)
            evi = np.nan_to_num(evi, nan=0.0, posinf=0.0, neginf=0.0)
        return np.clip(evi, -1, 1)
    
    @staticmethod
    def savi(red: np.ndarray, nir: np.ndarray, L: float = 0.5) -> np.ndarray:
        """
        Calculate Soil Adjusted Vegetation Index (SAVI).
        
        SAVI = ((NIR - Red) / (NIR + Red + L)) * (1 + L)
        Minimizes soil brightness influences.
        
        Args:
            red: Red band reflectance
            nir: Near-infrared band reflectance
            L: Soil brightness correction factor (0.5 for intermediate vegetation)
            
        Returns:
            SAVI array
        """
        with np.errstate(divide='ignore', invalid='ignore'):
            savi = ((nir - red) / (nir + red + L)) * (1 + L)
            savi = np.nan_to_num(savi, nan=0.0, posinf=0.0, neginf=0.0)
        return np.clip(savi, -1, 1)
    
    @staticmethod
    def ndmi(nir: np.ndarray, swir: np.ndarray) -> np.ndarray:
        """
        Calculate Normalized Difference Moisture Index (NDMI).
        
        NDMI = (NIR - SWIR) / (NIR + SWIR)
        Sensitive to vegetation water content and stress.
        
        Args:
            nir: Near-infrared band reflectance
            swir: Short-wave infrared band reflectance
            
        Returns:
            NDMI array
        """
        with np.errstate(divide='ignore', invalid='ignore'):
            ndmi = (nir - swir) / (nir + swir)
            ndmi = np.nan_to_num(ndmi, nan=0.0, posinf=0.0, neginf=0.0)
        return np.clip(ndmi, -1, 1)
    
    @staticmethod
    def gndvi(green: np.ndarray, nir: np.ndarray) -> np.ndarray:
        """
        Calculate Green Normalized Difference Vegetation Index (GNDVI).
        
        GNDVI = (NIR - Green) / (NIR + Green)
        More sensitive to chlorophyll concentration.
        
        Args:
            green: Green band reflectance
            nir: Near-infrared band reflectance
            
        Returns:
            GNDVI array
        """
        with np.errstate(divide='ignore', invalid='ignore'):
            gndvi = (nir - green) / (nir + green)
            gndvi = np.nan_to_num(gndvi, nan=0.0, posinf=0.0, neginf=0.0)
        return np.clip(gndvi, -1, 1)
    
    @staticmethod
    def gli(red: np.ndarray, green: np.ndarray, blue: np.ndarray) -> np.ndarray:
        """
        Calculate Green Leaf Index (GLI).
        GLI = (2*Green - Red - Blue) / (2*Green + Red + Blue)
        Effective for RGB imagery without NIR.
        """
        with np.errstate(divide='ignore', invalid='ignore'):
            numerator = 2 * green - red - blue
            denominator = 2 * green + red + blue
            gli = numerator / denominator
            gli = np.nan_to_num(gli, nan=0.0, posinf=0.0, neginf=0.0)
        return np.clip(gli, -1, 1)

    @staticmethod
    def vari(red: np.ndarray, green: np.ndarray, blue: np.ndarray) -> np.ndarray:
        """
        Calculate Visible Atmospherically Resistant Index (VARI).
        VARI = (Green - Red) / (Green + Red - Blue)
        Good for crop health in the visible spectrum.
        """
        with np.errstate(divide='ignore', invalid='ignore'):
            vari = (green - red) / (green + red - blue)
            vari = np.nan_to_num(vari, nan=0.0, posinf=0.0, neginf=0.0)
        return np.clip(vari, -1, 1)

    @staticmethod
    def calculate_all(bands: Dict[str, np.ndarray]) -> Dict[str, np.ndarray]:
        """
        Calculate all vegetation indices from band dictionary.
        
        Args:
            bands: Dictionary with keys 'blue', 'green', 'red', 'nir', 'swir'
            
        Returns:
            Dictionary of calculated indices
        """
        indices = {}
        
        # Standard RGB based indices (Always calculated)
        if all(k in bands for k in ['red', 'green', 'blue']):
            indices['gli'] = VegetationIndices.gli(bands['red'], bands['green'], bands['blue'])
            indices['vari'] = VegetationIndices.vari(bands['red'], bands['green'], bands['blue'])

        if 'red' in bands and 'nir' in bands:
            indices['ndvi'] = VegetationIndices.ndvi(bands['red'], bands['nir'])
            indices['savi'] = VegetationIndices.savi(bands['red'], bands['nir'])
        
        if 'blue' in bands and 'red' in bands and 'nir' in bands:
            indices['evi'] = VegetationIndices.evi(bands['blue'], bands['red'], bands['nir'])
        
        if 'nir' in bands and 'swir' in bands:
            indices['ndmi'] = VegetationIndices.ndmi(bands['nir'], bands['swir'])
        
        if 'green' in bands and 'nir' in bands:
            indices['gndvi'] = VegetationIndices.gndvi(bands['green'], bands['nir'])
        
        return indices
    
    @staticmethod
    def classify_health(index_value: float, index_type: str = 'ndvi') -> Tuple[str, str]:
        """
        Classify vegetation health based on index value.
        
        Args:
            index_value: Calculated index value
            index_type: Type of index ('ndvi', 'evi', 'ndmi')
            
        Returns:
            Tuple of (health_status, color_code)
        """
        from config import HEALTH_THRESHOLDS
        
        thresholds = HEALTH_THRESHOLDS.get(index_type, HEALTH_THRESHOLDS['ndvi'])
        
        if index_value >= thresholds['healthy']:
            return 'Healthy', '#22c55e'
        elif index_value >= thresholds['stressed']:
            return 'Moderate Stress', '#eab308'
        elif index_value >= thresholds['severely_stressed']:
            return 'Severe Stress', '#f97316'
        else:
            return 'Critical/Dead', '#ef4444'
    
    @staticmethod
    def get_statistics(index_array: np.ndarray) -> Dict[str, float]:
        """
        Calculate statistics for an index array.
        
        Args:
            index_array: 2D array of index values
            
        Returns:
            Dictionary with mean, median, std, min, max
        """
        valid_data = index_array[~np.isnan(index_array)]
        
        if len(valid_data) == 0:
            return {
                'mean': 0.0,
                'median': 0.0,
                'std': 0.0,
                'min': 0.0,
                'max': 0.0
            }
        
        return {
            'mean': float(np.mean(valid_data)),
            'median': float(np.median(valid_data)),
            'std': float(np.std(valid_data)),
            'min': float(np.min(valid_data)),
            'max': float(np.max(valid_data))
        }
