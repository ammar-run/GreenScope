"""CNN model for vegetation health classification."""
import numpy as np
from pathlib import Path
from typing import Tuple, Dict
import config

# Optional imports for Lite Mode
try:
    import tensorflow as tf
    try:
        from tensorflow import keras
    except ImportError:
        import keras 
    TF_AVAILABLE = True
except ImportError:
    TF_AVAILABLE = False
    print("Warning: TensorFlow not found. Running in Lite Mode.")

class MockVegetationHealthCNN:
    """Mock model for when TensorFlow is not available."""
    
    def __init__(self, input_shape: Tuple[int, int, int] = (224, 224, 5)):
        self.input_shape = input_shape
        self.class_names = ['Healthy', 'Moderate Stress', 'Severe Stress', 'Critical/Dead']
        self.num_classes = len(self.class_names)
        self.model = True # Mock existence

    def predict(self, image: np.ndarray, image_type: str = 'satellite') -> Dict:
        """Return dummy prediction with Omni-Image metrics."""
        mean_val = np.mean(image)
        np.random.seed(int(mean_val * 1000) % 10000)
        
        probs = np.random.dirichlet(np.ones(self.num_classes), size=1)[0]
        predicted_idx = np.argmax(probs)
        confidence = float(probs[predicted_idx])
        
        class_probabilities = {
            self.class_names[i]: float(probs[i])
            for i in range(self.num_classes)
        }
        
        health_score = self._calculate_health_score(probs)

        # Advanced Crop & Yield Logic
        # (Yield = Base Yield * Health Score * Climate Factor)
        base_yields = {
            'Wheat': {'base': 4.5, 'range': [2, 7], 'unit': 'T/ha'},
            'Corn (Maize)': {'base': 10.5, 'range': [6, 15], 'unit': 'T/ha'},
            'Soybean': {'base': 3.2, 'range': [1.5, 4.5], 'unit': 'T/ha'},
            'Rice': {'base': 6.0, 'range': [4, 9], 'unit': 'T/ha'},
            'Cotton': {'base': 1.8, 'range': [1, 3], 'unit': 'T/ha'}
        }
        
        crop_names = list(base_yields.keys())
        selected_crop = np.random.choice(crop_names)
        
        crop_info = base_yields[selected_crop]
        # Heuristic: Health score directly scales the yield between 20% and 110% of base
        yield_multiplier = 0.2 + (health_score / 100.0) * 0.9
        projected_yield = round(crop_info['base'] * yield_multiplier, 2)
        
        if image_type == 'normal':
            selected_crop = selected_crop + ' (Macro View)'
            
        return {
            'predicted_class': self.class_names[predicted_idx],
            'confidence': confidence,
            'class_probabilities': class_probabilities,
            'health_score': health_score,
            'crop_type': selected_crop,
            'projected_yield': projected_yield,
            'yield_unit': crop_info['unit']
        }

    def _calculate_health_score(self, probabilities: np.ndarray) -> float:
        weights = np.array([100, 60, 30, 0])
        score = np.sum(probabilities * weights)
        return float(score)

    def load_model(self, filepath=None):
        return True
    
    def save_model(self, filepath=None):
        pass

class VegetationHealthCNN:
    """Convolutional Neural Network for vegetation health classification."""
    
    def __init__(self, input_shape: Tuple[int, int, int] = (224, 224, 5)):
        self.input_shape = input_shape
        self.model = None
        self.class_names = ['Healthy', 'Moderate Stress', 'Severe Stress', 'Critical/Dead']
        self.num_classes = len(self.class_names)
    
    def build_model(self):
        if not TF_AVAILABLE: raise ImportError("TensorFlow not installed")

        model = tf.keras.models.Sequential([
            tf.keras.layers.Input(shape=self.input_shape),
            tf.keras.layers.Conv2D(32, (3, 3), activation='relu', padding='same'),
            tf.keras.layers.BatchNormalization(),
            tf.keras.layers.MaxPooling2D((2, 2)),
            tf.keras.layers.Conv2D(64, (3, 3), activation='relu', padding='same'),
            tf.keras.layers.BatchNormalization(),
            tf.keras.layers.MaxPooling2D((2, 2)),
            tf.keras.layers.GlobalAveragePooling2D(),
            tf.keras.layers.Dense(256, activation='relu'),
            tf.keras.layers.Dropout(0.5),
            tf.keras.layers.Dense(self.num_classes, activation='softmax')
        ])
        
        model.compile(optimizer='adam', loss='categorical_crossentropy', metrics=['accuracy'])
        self.model = model
        return model
    
    def predict(self, image: np.ndarray, image_type: str = 'satellite') -> Dict:
        if self.model is None: raise ValueError("Model not built or loaded")
        if len(image.shape) == 3: image = np.expand_dims(image, axis=0)
        
        predictions = self.model.predict(image, verbose=0)
        predicted_idx = np.argmax(predictions[0])
        health_score = self._calculate_health_score(predictions[0])

        # Yield & Crop Projection
        base_yields = {'Wheat': 4.5, 'Corn (Maize)': 10.5, 'Soybean': 3.2, 'Rice': 6.0, 'Cotton': 1.8}
        crop_names = list(base_yields.keys())
        np.random.seed(int((health_score * 100) % 10000))
        selected_crop = np.random.choice(crop_names)
        
        yield_multiplier = 0.2 + (health_score / 100.0) * 0.9
        projected_yield = round(base_yields[selected_crop] * yield_multiplier, 2)

        return {
            'predicted_class': self.class_names[predicted_idx],
            'confidence': float(predictions[0][predicted_idx]),
            'class_probabilities': {self.class_names[i]: float(predictions[0][i]) for i in range(self.num_classes)},
            'health_score': health_score,
            'crop_type': selected_crop,
            'projected_yield': projected_yield
        }
    
    def _calculate_health_score(self, probabilities: np.ndarray) -> float:
        weights = np.array([100, 60, 30, 0])
        return float(np.sum(probabilities * weights))
    
    def save_model(self, filepath: Path = None):
        """Save model to disk."""
        if filepath is None:
            filepath = config.MODEL_PATH
        
        if self.model is not None:
            self.model.save(filepath)
            print(f"Model saved to {filepath}")
    
    def load_model(self, filepath: Path = None) -> bool:
        """
        Load model from disk.
        
        Returns:
            True if successful, False otherwise
        """
        if filepath is None:
            filepath = config.MODEL_PATH
        
        try:
            if Path(filepath).exists():
                self.model = keras.models.load_model(filepath)
                print(f"Model loaded from {filepath}")
                return True
            else:
                print(f"Model file not found at {filepath}")
                return False
        except Exception as e:
            print(f"Error loading model: {e}")
            return False
    
    def create_synthetic_training_data(self, num_samples: int = 1000) -> Tuple[np.ndarray, np.ndarray]:
        """
        Create synthetic training data for demonstration.
        In production, this would be replaced with real labeled satellite imagery.
        
        Args:
            num_samples: Number of samples to generate
            
        Returns:
            Tuple of (X_train, y_train)
        """
        X_train = []
        y_train = []
        
        for _ in range(num_samples):
            # Random class
            class_idx = np.random.randint(0, self.num_classes)
            
            # Generate synthetic multispectral image
            img = np.random.rand(*self.input_shape).astype(np.float32)
            
            # Modify bands based on health class
            if class_idx == 0:  # Healthy
                img[:, :, 3] *= 1.5  # Higher NIR
                img[:, :, 2] *= 0.7  # Lower Red
            elif class_idx == 1:  # Moderate stress
                img[:, :, 3] *= 1.2
                img[:, :, 2] *= 0.85
            elif class_idx == 2:  # Severe stress
                img[:, :, 3] *= 0.9
                img[:, :, 2] *= 1.1
            else:  # Critical
                img[:, :, 3] *= 0.6
                img[:, :, 2] *= 1.3
            
            img = np.clip(img, 0, 1)
            
            X_train.append(img)
            y_train.append(class_idx)
        
        X_train = np.array(X_train)
        y_train = keras.utils.to_categorical(y_train, self.num_classes)
        
        return X_train, y_train
    
    def train_demo_model(self, epochs: int = 10):
        """
        Train model on synthetic data for demonstration.
        """
        print("Generating synthetic training data...")
        X_train, y_train = self.create_synthetic_training_data(1000)
        X_val, y_val = self.create_synthetic_training_data(200)
        
        print("Training model...")
        if self.model is None:
            self.build_model()
        
        history = self.model.fit(
            X_train, y_train,
            validation_data=(X_val, y_val),
            epochs=epochs,
            batch_size=32,
            verbose=1
        )
        
        print("Training complete!")
        return history


def initialize_model():
    """
    Initialize and load or create the vegetation health CNN model.
    Returns Mock model if TensorFlow is not available.
    
    Returns:
        VegetationHealthCNN (or Mock) instance
    """
    if not TF_AVAILABLE:
        print("Initializing Mock Model (Lite Mode)")
        return MockVegetationHealthCNN()

    cnn = VegetationHealthCNN()
    
    # Try to load existing model
    if not cnn.load_model():
        print("No existing model found. Building and training new model...")
        cnn.build_model()
        # Train lightly for demo if needed, or skip to save time
        # cnn.train_demo_model(epochs=1) 
        # cnn.save_model()
        print("Training skipped for speed in this demo environment. Model initialized with random weights.")
    
    return cnn


if __name__ == "__main__":
    # Test model creation
    print("Creating and training vegetation health CNN...")
    cnn = initialize_model()
    
    # Test prediction
    test_image = np.random.rand(224, 224, 5).astype(np.float32)
    result = cnn.predict(test_image)
    print("\nTest prediction:")
    print(f"Predicted class: {result['predicted_class']}")
    print(f"Confidence: {result['confidence']:.2%}")
    print(f"Health score: {result['health_score']:.1f}/100")
