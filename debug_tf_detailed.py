import sys
print(f"Python executable: {sys.executable}")
try:
    import tensorflow as tf
    print("import tensorflow as tf: SUCCESS")
    try:
        from tensorflow import keras
        print("from tensorflow import keras: SUCCESS")
    except Exception as e:
        print(f"from tensorflow import keras: FAILED - {e}")

    try:
        from tensorflow.keras import layers, models
        print("from tensorflow.keras import layers, models: SUCCESS")
    except Exception as e:
        print(f"from tensorflow.keras import layers, models: FAILED - {e}")
        
except ImportError as e:
    print(f"import tensorflow: FAILED - {e}")
except Exception as e:
    print(f"General Error: {e}")
