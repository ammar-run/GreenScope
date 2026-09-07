import sys
print(f"Python executable: {sys.executable}")
print(f"Python version: {sys.version}")
try:
    import tensorflow as tf
    print("TensorFlow imported successfully!")
    print(f"Version: {tf.__version__}")
except ImportError as e:
    print(f"ImportError: {e}")
except Exception as e:
    print(f"An error occurred: {e}")
