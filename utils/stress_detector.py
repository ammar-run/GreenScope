"""Early stress pattern detection for vegetation health monitoring."""
import numpy as np
from typing import Dict, List, Tuple
from scipy import ndimage
from sklearn.cluster import DBSCAN

class StressDetector:
    """Detect early stress patterns in vegetation."""
    
    @staticmethod
    def detect_spatial_anomalies(index_array: np.ndarray, 
                                threshold_std: float = 2.0) -> np.ndarray:
        """
        Detect spatial anomalies using statistical methods.
        
        Args:
            index_array: Vegetation index array
            threshold_std: Number of standard deviations for anomaly threshold
            
        Returns:
            Binary mask of anomalous regions
        """
        # Calculate local statistics using sliding window
        mean_val = np.nanmean(index_array)
        std_val = np.nanstd(index_array)
        
        # Identify anomalies
        anomaly_mask = np.abs(index_array - mean_val) > (threshold_std * std_val)
        
        # Focus on low values (stress)
        stress_mask = (index_array < mean_val) & anomaly_mask
        
        return stress_mask.astype(np.uint8)
    
    @staticmethod
    def detect_declining_patterns(index_array: np.ndarray,
                                 window_size: int = 5) -> np.ndarray:
        """
        Detect areas with declining health using gradient analysis.
        
        Args:
            index_array: Vegetation index array
            window_size: Size of analysis window
            
        Returns:
            Declining pattern intensity map
        """
        # Calculate gradients
        grad_y, grad_x = np.gradient(index_array)
        gradient_magnitude = np.sqrt(grad_x**2 + grad_y**2)
        
        # Apply smoothing
        smoothed = ndimage.gaussian_filter(gradient_magnitude, sigma=window_size/3)
        
        # Normalize
        if np.max(smoothed) > 0:
            smoothed = smoothed / np.max(smoothed)
        
        return smoothed
    
    @staticmethod
    def cluster_stress_regions(stress_mask: np.ndarray, 
                              min_cluster_size: int = 10) -> Tuple[np.ndarray, int]:
        """
        Cluster stressed regions using DBSCAN.
        
        Args:
            stress_mask: Binary mask of stressed areas
            min_cluster_size: Minimum pixels for a cluster
            
        Returns:
            Tuple of (labeled clusters, number of clusters)
        """
        # Get coordinates of stressed pixels
        coords = np.column_stack(np.where(stress_mask > 0))
        
        if len(coords) == 0:
            return np.zeros_like(stress_mask), 0
        
        # Cluster using DBSCAN
        clustering = DBSCAN(eps=3, min_samples=min_cluster_size).fit(coords)
        labels = clustering.labels_
        
        # Create labeled image with vectorized assignment
        labeled_image = np.zeros_like(stress_mask, dtype=np.int32)
        valid_mask = labels >= 0
        if np.any(valid_mask):
            labeled_image[coords[valid_mask, 0], coords[valid_mask, 1]] = labels[valid_mask] + 1
        
        n_clusters = len(set(labels)) - (1 if -1 in labels else 0)
        
        return labeled_image, n_clusters
    
    @staticmethod
    def calculate_stress_severity(index_array: np.ndarray,
                                 stress_mask: np.ndarray) -> Dict[str, float]:
        """
        Calculate stress severity metrics.
        
        Args:
            index_array: Vegetation index array
            stress_mask: Binary mask of stressed areas
            
        Returns:
            Dictionary of severity metrics
        """
        total_pixels = stress_mask.size
        stressed_pixels = np.sum(stress_mask > 0)
        
        if stressed_pixels == 0:
            return {
                'affected_percentage': 0.0,
                'mean_stress_value': 0.0,
                'severity_score': 0.0
            }
        
        stressed_values = index_array[stress_mask > 0]
        mean_stress = np.nanmean(stressed_values)
        
        # Calculate severity score (0-100)
        affected_pct = (stressed_pixels / total_pixels) * 100
        value_severity = (1 - mean_stress) * 100  # Lower index = higher severity
        severity_score = (affected_pct * 0.5 + value_severity * 0.5)
        
        return {
            'affected_percentage': float(affected_pct),
            'mean_stress_value': float(mean_stress),
            'severity_score': float(np.clip(severity_score, 0, 100))
        }
    
    @staticmethod
    def classify_stress_type(stress_mask: np.ndarray, index_array: np.ndarray) -> str:
        """
        Classify stress as Biotic (pests/disease) or Abiotic (environmental).
        Logic: 
        - Biotic stress is usually clumpy, localized, and follows non-uniform patterns.
        - Abiotic stress (drought, soil) is typically more uniform or follows topography.
        """
        labeled, n_clusters = StressDetector.cluster_stress_regions(stress_mask)
        
        if n_clusters == 0:
            return "No Stress"
            
        total_stressed = np.sum(stress_mask > 0)
        if total_stressed == 0: return "None"
        
        # Calculate cluster density and distribution
        # High number of small clusters often indicates biotic stress (pest outbreaks)
        # One or two massive clusters often indicates abiotic stress (drought)
        
        cluster_sizes = [np.sum(labeled == i + 1) for i in range(n_clusters)]
        avg_cluster_size = np.mean(cluster_sizes)
        
        # Heuristic classification
        if n_clusters > 5 and avg_cluster_size < (total_stressed / 4):
            return "Probable Biotic Stress (Localized Clusters Detected)"
        elif n_clusters <= 3 and avg_cluster_size > (total_stressed / 2):
            return "Probable Abiotic Stress (Regional Pattern Detected)"
        else:
            return "Mixed Stress Profile"

    @staticmethod
    def generate_stress_alerts(indices: Dict[str, np.ndarray],
                             thresholds: Dict[str, float] = None,
                             previous_ndvi: float = None) -> List[Dict]:
        """
        Generate stress alerts based on multiple indices and historical context.
        """
        if thresholds is None:
            thresholds = {'ndvi': 0.4, 'evi': 0.3, 'ndmi': 0.1, 'gli': 0.2, 'vari': 0.15}
        
        alerts = []
        
        for index_name, index_array in indices.items():
            if index_name not in thresholds: continue
            
            mean_value = np.nanmean(index_array)
            threshold = thresholds[index_name]
            
            if mean_value < threshold:
                stress_mask = StressDetector.detect_spatial_anomalies(index_array)
                severity = StressDetector.calculate_stress_severity(index_array, stress_mask)
                stress_type = StressDetector.classify_stress_type(stress_mask, index_array)
                
                alert_level = 'CRITICAL' if mean_value < threshold * 0.7 else 'WARNING'
                
                # Contextual messages
                if index_name == 'ndmi':
                    message = f"Hydration deficit. {stress_type}."
                elif index_name == 'ndvi':
                    message = f"Photosynthetic vitality loss. {stress_type}."
                else:
                    message = f"{index_name.upper()} stress detected via neural analysis. {stress_type}."
                
                alerts.append({
                    'index': index_name.upper(),
                    'level': alert_level,
                    'mean_value': float(mean_value),
                    'threshold': float(threshold),
                    'affected_area': severity['affected_percentage'],
                    'severity_score': severity['severity_score'],
                    'stress_type': stress_type,
                    'message': message
                })
        
        # Check for rapid NDVI decline
        if previous_ndvi is not None and 'ndvi' in indices:
            current_ndvi = np.nanmean(indices['ndvi'])
            drop = previous_ndvi - current_ndvi
            if drop >= 0.1:
                alert_level = 'CRITICAL' if drop >= 0.2 else 'WARNING'
                alerts.append({
                    'index': 'NDVI_TREND',
                    'level': alert_level,
                    'mean_value': float(current_ndvi),
                    'threshold': float(previous_ndvi),
                    'affected_area': 100.0,
                    'severity_score': float(min(100.0, drop * 500)),
                    'message': f"Detection of rapid regression from baseline. Delta: -{drop:.3f}."
                })
        
        return sorted(alerts, key=lambda x: x['severity_score'], reverse=True)
    
    @staticmethod
    def create_stress_heatmap(index_array: np.ndarray) -> np.ndarray:
        """
        Create stress intensity heatmap.
        
        Args:
            index_array: Vegetation index array
            
        Returns:
            Stress heatmap (0-1, higher = more stress)
        """
        # Invert index (lower vegetation index = higher stress)
        stress_map = 1 - ((index_array + 1) / 2)  # Normalize -1,1 to 0,1 then invert
        
        # Apply smoothing for better visualization
        stress_map = ndimage.gaussian_filter(stress_map, sigma=2)
        
        return np.clip(stress_map, 0, 1)
    
    @staticmethod
    def analyze_temporal_trend(index_series: List[np.ndarray],
                              timestamps: List[str] = None) -> Dict:
        """
        Analyze temporal trends in vegetation health.
        
        Args:
            index_series: List of index arrays over time
            timestamps: Optional list of timestamp strings
            
        Returns:
            Trend analysis results
        """
        if len(index_series) < 2:
            return {'trend': 'insufficient_data', 'change_rate': 0.0}
        
        # Calculate mean values over time
        mean_values = [np.nanmean(idx) for idx in index_series]
        
        # Calculate trend
        time_points = np.arange(len(mean_values))
        coefficients = np.polyfit(time_points, mean_values, 1)
        trend_slope = coefficients[0]
        
        # Determine trend direction
        if abs(trend_slope) < 0.01:
            trend = 'stable'
        elif trend_slope > 0:
            trend = 'improving'
        else:
            trend = 'declining'
        
        # Calculate percentage change
        if mean_values[0] != 0:
            pct_change = ((mean_values[-1] - mean_values[0]) / abs(mean_values[0])) * 100
        else:
            pct_change = 0.0
        
        return {
            'trend': trend,
            'change_rate': float(trend_slope),
            'percentage_change': float(pct_change),
            'mean_values': [float(v) for v in mean_values],
            'timestamps': timestamps if timestamps else [f"T{i}" for i in range(len(mean_values))]
        }
