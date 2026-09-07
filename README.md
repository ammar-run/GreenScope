# GreenScope - Vegetation Health Monitoring System

GreenScope is a software-based deep learning framework that uses satellite imagery and CNN models to assess vegetation health and detect early stress patterns, supporting sustainable land and food management.

## Features

- 🌿 **Multi-spectral Analysis**: Process Sentinel-2, Landsat, and RGB imagery
- 🧠 **Deep Learning**: CNN-based vegetation health classification
- 📊 **Vegetation Indices**: NDVI, EVI, SAVI, NDMI, GNDVI calculations
- ⚠️ **Early Warning**: Detect stress patterns before visible damage
- 📈 **Real-time Analytics**: Interactive visualizations and dashboards
- 🗺️ **Multiple Views**: Original, false color, NDVI, and stress heatmaps

## Technology Stack

- **Backend**: Python, Flask, TensorFlow/Keras
- **Frontend**: HTML5, CSS3, JavaScript
- **Data Processing**: NumPy, OpenCV, Rasterio, Scikit-learn
- **Satellite Data**: Sentinel-2, Landsat 8/9

## Installation

1. **Clone or navigate to the project directory**:
```bash
cd "C:\Users\priya\OneDrive\Documents\Minor project"
```

2. **Create a virtual environment** (recommended):
```bash
python -m venv venv
venv\Scripts\activate
```

3. **Install dependencies**:
```bash
pip install -r requirements.txt
```

4. **Configure environment** (optional):
```bash
copy .env.example .env
# Edit .env with your API keys if using real satellite data
```

## Usage

1. **Start the application**:
```bash
python app.py
```

2. **Open your browser** and navigate to:
```
http://localhost:5000
```

3. **Upload satellite imagery**:
   - Drag and drop or click to browse
   - Supports JPEG, PNG, TIFF formats
   - Works with Sentinel-2, Landsat, or standard RGB images

4. **View results**:
   - Overall health score and classification
   - Vegetation indices (NDVI, EVI, SAVI, NDMI)
   - Stress pattern alerts
   - Multiple visualizations
   - CNN prediction probabilities

## Project Structure

```
Minor project/
├── app.py                      # Flask application
├── config.py                   # Configuration settings
├── requirements.txt            # Python dependencies
├── models/
│   ├── vegetation_cnn.py      # CNN model architecture
│   └── weights/               # Pre-trained model weights
├── utils/
│   ├── vegetation_indices.py  # Index calculations
│   ├── satellite_processor.py # Image processing
│   └── stress_detector.py     # Stress detection algorithms
├── static/
│   ├── css/
│   │   └── style.css         # Application styles
│   └── js/
│       └── app.js            # Frontend logic
├── templates/
│   └── index.html            # Main UI template
└── data/
    ├── uploads/              # Uploaded images
    └── sample_images/        # Sample data
```

## Vegetation Indices

- **NDVI** (Normalized Difference Vegetation Index): Overall vegetation health
- **EVI** (Enhanced Vegetation Index): High biomass sensitivity
- **SAVI** (Soil Adjusted Vegetation Index): Soil brightness correction
- **NDMI** (Normalized Difference Moisture Index): Water content
- **GNDVI** (Green NDVI): Chlorophyll concentration

## CNN Model

The deep learning model classifies vegetation into four health categories:
- **Healthy**: Thriving vegetation (Score: 70-100)
- **Moderate Stress**: Early stress indicators (Score: 50-69)
- **Severe Stress**: Significant health decline (Score: 30-49)
- **Critical/Dead**: Dying or dead vegetation (Score: 0-29)

## API Endpoints

- `GET /` - Main application interface
- `POST /api/analyze` - Analyze uploaded imagery
- `GET /api/health-check` - System health status
- `GET /api/demo-data` - Sample analysis data

## Requirements

- Python 3.8+
- TensorFlow 2.15+
- Flask 3.0+
- NumPy, OpenCV, Pillow
- Modern web browser

## Future Enhancements

- Time-series analysis for temporal trends
- Integration with live satellite data APIs
- Batch processing for large areas
- Export reports (PDF, CSV)
- Mobile application
- Multi-language support

## Contributing

This is an academic project for vegetation health monitoring research.

## License

Educational/Research Use

## Acknowledgments

- Sentinel-2 satellite data from ESA Copernicus
- TensorFlow/Keras for deep learning framework
- Flask for web application framework
