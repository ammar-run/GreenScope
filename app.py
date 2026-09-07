from flask import Flask, request, jsonify, render_template, send_from_directory, session, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import sqlite3
import random
import string
from flask_cors import CORS
from werkzeug.utils import secure_filename
import numpy as np
from PIL import Image
import io
import base64
import cv2
import socket
from pathlib import Path
import traceback
from datetime import datetime

# Import GreenScope modules
import config
from models import initialize_model
from utils import VegetationIndices, SatelliteProcessor, StressDetector

# Initialize Flask app
app = Flask(__name__)
app.config['SECRET_KEY'] = config.SECRET_KEY or 'super_secret_agritech_key_2026'
app.config['UPLOAD_FOLDER'] = config.UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = config.MAX_UPLOAD_SIZE
CORS(app)

@app.context_processor
def inject_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('8.8.8.8', 80))
        ip = s.getsockname()[0]
        s.close()
        return dict(local_ip=ip)
    except Exception:
        return dict(local_ip='127.0.0.1')

# Database Setup
def get_db():
    conn = sqlite3.connect('users.db')
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS users (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        username TEXT UNIQUE NOT NULL,
                        password_hash TEXT NOT NULL,
                        otp_secret TEXT,
                        phone_number TEXT
                      )''')
        db.execute('''CREATE TABLE IF NOT EXISTS history 
                     (id INTEGER PRIMARY KEY AUTOINCREMENT, 
                      user_id INTEGER, 
                      filename TEXT, 
                      health_score REAL, 
                      timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                      FOREIGN KEY(user_id) REFERENCES users(id))''')
        
        # New Time-Series Table
        db.execute('''CREATE TABLE IF NOT EXISTS ndvi_history 
                     (id INTEGER PRIMARY KEY AUTOINCREMENT, 
                      user_id INTEGER, 
                      lat REAL, 
                      lon REAL, 
                      date TEXT, 
                      ndvi_value REAL, 
                      source TEXT,
                      timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                      FOREIGN KEY(user_id) REFERENCES users(id))''')

        # New Field Management Table
        db.execute('''CREATE TABLE IF NOT EXISTS fields 
                     (id INTEGER PRIMARY KEY AUTOINCREMENT, 
                      user_id INTEGER, 
                      name TEXT NOT NULL, 
                      lat REAL NOT NULL, 
                      lon REAL NOT NULL, 
                      crop_type TEXT,
                      area_ha REAL,
                      last_analysis_date TEXT,
                      last_health_score REAL,
                      created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                      FOREIGN KEY(user_id) REFERENCES users(id))''')
        
        # Performance Indices
        db.execute('CREATE INDEX IF NOT EXISTS idx_ndvi_coords ON ndvi_history(lat, lon)')
        db.execute('CREATE INDEX IF NOT EXISTS idx_fields_user ON fields(user_id)')
init_db()

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session or not session.get('otp_verified'):
            return redirect(url_for('login_page'))
        return f(*args, **kwargs)
    return decorated_function

# Initialize CNN model
print("Initializing vegetation health CNN model...")
cnn_model = initialize_model()
# Warm up model/mock
try:
    dummy = np.zeros((224, 224, 5), dtype=np.float32)
    cnn_model.predict(dummy)
    print("Model warmed up successfully.")
except Exception as e:
    print(f"Model warming failed: {e}")
print("Model ready!")

def generate_recommendations(health_score, cnn_prediction, stress_alerts, region="Unknown"):
    """Generate actionable agricultural advice based on analysis."""
    feedback = ""
    measures = []
    
    # Base assessment
    if health_score > 0.6:
        feedback = f"The vegetation in {region} shows robust health and optimal photosynthetic activity."
        measures = ["Maintain current irrigation schedule.", "Monitor for early signs of seasonal pests.", "Consider precision harvesting schedule."]
    elif health_score > 0.4:
        feedback = f"Moderate stress detected in {region}. Initial signs of nutrient deficiency or water irregularity."
        measures = ["Verify soil moisture levels in stressed zones.", "Apply balanced NPK fertilizer if last application was >30 days ago.", "Inspect for localized pest clusters."]
    else:
        feedback = f"CRITICAL: Severe vitality loss detected in {region}. Immediate intervention required to prevent crop failure."
        measures = ["Immediate deep-soil moisture assessment.", "Urgently apply targeted fungicides or pest-control if biotic stress is confirmed.", "Adjust irrigation to maximum capacity for 48 hours."]

    # CNN Specifics
    crop_type = cnn_prediction.get('label', 'Unknown')
    if crop_type != 'Unknown':
        feedback += f" Identification confirmed: {crop_type}."
        
    return {
        'feedback': feedback,
        'measures': measures,
        'summary': "Stable" if health_score > 0.6 else "Stressed" if health_score > 0.4 else "Critical",
        'region': region
    }

def allowed_file(filename):
    """Check if file extension is allowed."""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in config.ALLOWED_EXTENSIONS

def array_to_base64(img_array: np.ndarray) -> str:
    """Convert numpy array to base64 encoded image with optimized buffer management."""
    try:
        if img_array is None: return ""
        
        # Fast-track check for non-displayable content
        if np.mean(img_array) == 0 and np.std(img_array) == 0:
            return ""

        # Efficient normalization
        if img_array.dtype != np.uint8:
            if np.max(img_array) <= 1.01:
                img_array = (img_array * 255).astype(np.uint8)
            else:
                img_array = img_array.astype(np.uint8)
        
        if len(img_array.shape) == 2:
            img_array = cv2.cvtColor(img_array, cv2.COLOR_GRAY2RGB)
            
        # Optimize PNG encoding (Compression 1 for speed vs file size)
        is_success, buffer = cv2.imencode(".png", cv2.cvtColor(img_array, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_PNG_COMPRESSION, 1])
        if not is_success: return ""
        
        return base64.b64encode(buffer).decode()
    except Exception as e:
        print(f"Base64 encoding failed: {e}")
        return ""

def run_core_analysis(image, image_type='satellite', region='Global Explorer Zone', lat=None, lon=None, acquisition_date=None):
    """Unified analysis pipeline for all image sources with persistence."""
    if image is None:
        raise ValueError("Invalid image buffer provided to analysis core.")

    # Extract bands
    bands = SatelliteProcessor.extract_rgb_nir_from_image(image)
    
    # Calculate vegetation indices
    indices = VegetationIndices.calculate_all(bands)
    
    # Get statistics for each index
    index_stats = {}
    for idx_name, idx_array in indices.items():
        stats = VegetationIndices.get_statistics(idx_array)
        health_status, color = VegetationIndices.classify_health(stats['mean'], idx_name)
        index_stats[idx_name] = {
            **stats,
            'health_status': health_status,
            'color': color
        }
    
    # Fetch previous NDVI for trend-based alerts
    previous_ndvi = None
    if lat is not None and lon is not None:
        try:
            with get_db() as db:
                result = db.execute('''SELECT ndvi_value FROM ndvi_history 
                                       WHERE lat BETWEEN ? AND ? 
                                       AND lon BETWEEN ? AND ?
                                       ORDER BY id DESC LIMIT 1''', 
                                    (lat - 0.01, lat + 0.01, lon - 0.01, lon + 0.01)).fetchone()
                if result:
                    previous_ndvi = result['ndvi_value']
        except Exception as e:
            print(f"Failed to fetch previous NDVI: {e}")

    # Global Persistence (if lat/lon available)
    if lat is not None and lon is not None and 'ndvi' in index_stats:
        try:
            val = index_stats['ndvi']['mean']
            date_str = acquisition_date if acquisition_date else datetime.now().strftime('%Y-%m-%d')
            with get_db() as db:
                db.execute('''INSERT INTO ndvi_history (user_id, lat, lon, date, ndvi_value, source) 
                            VALUES (?, ?, ?, ?, ?, ?)''',
                           (session.get('user_id'), lat, lon, date_str, val, image_type))
        except Exception as e:
            print(f"Time-series penetration failed: {e}")

    # Synchronize health score back to Field Management (Cross-Table Sync)
    if lat is not None and lon is not None:
        try:
            date_str = datetime.now().strftime('%Y-%m-%d %H:%M')
            health_score = index_stats.get('ndvi', {}).get('mean', 0.5) * 100
            with get_db() as db:
                # Update any field that encompasses this coordinate (approximate match)
                db.execute('''UPDATE fields 
                            SET last_analysis_date = ?, last_health_score = ?
                            WHERE lat BETWEEN ? AND ? 
                            AND lon BETWEEN ? AND ?''',
                           (date_str, health_score, lat - 0.001, lat + 0.001, lon - 0.001, lon + 0.001))
        except Exception as e:
            print(f"Field health synchronization failed: {e}")

    # Prepare image for CNN
    cnn_input = SatelliteProcessor.prepare_for_cnn(bands, target_size=(224, 224))
    
    # CNN prediction
    cnn_prediction = cnn_model.predict(cnn_input, image_type=image_type)
    
    # Stress detection
    stress_alerts = StressDetector.generate_stress_alerts(indices, previous_ndvi=previous_ndvi)
    
    # Create visualizations
    visualizations = {}
    
    # NDVI
    if 'ndvi' in indices:
        ndvi_colored = cv2.applyColorMap(
            ((indices['ndvi'] + 1) / 2 * 255).astype(np.uint8),
            2  # JET
        )
        visualizations['ndvi'] = array_to_base64(cv2.cvtColor(ndvi_colored, cv2.COLOR_BGR2RGB))
    
    # Stress Heatmap
    if 'ndvi' in indices:
        stress_map = StressDetector.create_stress_heatmap(indices['ndvi'])
        stress_colored = cv2.applyColorMap((stress_map * 255).astype(np.uint8), 21)
        visualizations['stress_heatmap'] = array_to_base64(cv2.cvtColor(stress_colored, cv2.COLOR_BGR2RGB))
    
    # False Color
    visualizations['false_color'] = array_to_base64(SatelliteProcessor.create_false_color_composite(bands, 'nir_red_green'))
    
    # Original
    if len(image.shape) == 3 and image.shape[2] >= 3:
        rgb = image[:, :, :3]
        if rgb.dtype != np.uint8:
            rgb = (SatelliteProcessor.normalize_bands(rgb) * 255).astype(np.uint8)
        visualizations['original'] = array_to_base64(rgb)
    
    # AI Recommendations
    health_score = index_stats.get('ndvi', {}).get('mean', 0.5)
    ai_report = generate_recommendations(health_score, cnn_prediction, stress_alerts, region)

    return {
        'success': True,
        'indices': index_stats,
        'cnn_prediction': cnn_prediction,
        'stress_alerts': stress_alerts,
        'visualizations': visualizations,
        'ai_report': ai_report,
        'timestamp': datetime.now().isoformat(),
        'summary': {
            'overall_health': cnn_prediction['predicted_class'],
            'health_score': cnn_prediction['health_score'],
            'confidence': cnn_prediction['confidence'],
            'primary_index': index_stats.get('ndvi', {}).get('health_status', 'Unknown'),
            'alert_count': len(stress_alerts),
            'crop_type': cnn_prediction.get('crop_type', 'Unknown'),
            'projected_yield': cnn_prediction.get('projected_yield', 0.0)
        }
    }

@app.route('/login')
def login_page():
    if 'user_id' in session and session.get('otp_verified'):
        return redirect(url_for('index'))
    return render_template('login.html')

@app.route('/api/auth/register', methods=['POST'])
def register():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')
    if not username or not password: 
        return jsonify({'success': False, 'error': 'Missing credentials'}), 400
    try:
        with get_db() as db:
            db.execute('INSERT INTO users (username, password_hash) VALUES (?, ?)', 
                       (username, generate_password_hash(password)))
        return jsonify({'success': True})
    except sqlite3.IntegrityError:
        return jsonify({'success': False, 'error': 'Account already exists'}), 400

@app.route('/api/auth/login', methods=['POST'])
def login():
    data = request.get_json()
    username, password = data.get('username'), data.get('password')
    with get_db() as db:
        user = db.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
    if user and check_password_hash(user['password_hash'], password):
        session['user_id'] = user['id']
        session['otp_verified'] = True # Bypass legacy MFA flag
        return jsonify({'success': True})
    return jsonify({'success': False, 'error': 'Invalid email or password'}), 401

@app.route('/api/auth/google', methods=['POST'])
def google_auth():
    # Simulated Google OAuth callback logic 
    data = request.get_json()
    email = data.get('email')
    if not email: return jsonify({'success': False, 'error': 'No Google email provided'}), 400
    
    with get_db() as db:
        user = db.execute('SELECT * FROM users WHERE username = ?', (email,)).fetchone()
        if not user:
            # Auto-register external Google OAuth user dynamically
            cursor = db.execute('INSERT INTO users (username, password_hash) VALUES (?, ?)', 
                       (email, "OAUTH_LOGIN_NOPASSWORD"))
            user_id = cursor.lastrowid
        else:
            user_id = user['id']
            
    session['user_id'] = user_id
    session['otp_verified'] = True
    return jsonify({'success': True})

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login_page'))

@app.route('/')
@login_required
def index():
    """Serve main application page."""
    return render_template('index.html')

@app.route('/about')
@login_required
def about_page():
    """Serve the project info / manifesto page."""
    return render_template('about.html')

@app.route('/map')
@login_required
def map_page():
    """Serve global Map explorer."""
    return render_template('map.html')

@app.route('/history')
@login_required
def history_page():
    """Serve historical analysis ledger."""
    with get_db() as db:
        history = db.execute('''SELECT * FROM history 
                                WHERE user_id = ? 
                                ORDER BY timestamp DESC''', (session['user_id'],)).fetchall()
    return render_template('history.html', history=history)

@app.route('/api/analyze', methods=['POST'])
@login_required
def analyze_image():
    """Analyze uploaded imagery."""
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No file uploaded'}), 400
        
        file = request.files['file']
        image_type = request.form.get('image_type', 'satellite')
        region = request.form.get('region', 'Global Explorer Zone')
        
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400
        
        image_bytes = file.read()
        image = SatelliteProcessor.load_image(image_bytes, is_bytes=True)
        
        response_data = run_core_analysis(image, image_type, region)
        
        # History Logging
        if 'user_id' in session:
            try:
                score = float(str(response_data['summary']['health_score']).replace('%', ''))
                with get_db() as db:
                    db.execute('INSERT INTO history (user_id, filename, health_score) VALUES (?, ?, ?)',
                               (session['user_id'], file.filename, score))
            except Exception as e:
                print(f"History log failed: {e}")

        return jsonify(response_data)
        
    except Exception as e:
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/fetch-satellite', methods=['POST'])
@login_required
def fetch_satellite():
    """Fetch and analyze Sentinel-2 imagery via coordinates."""
    try:
        data = request.get_json()
        lat = float(data.get('lat'))
        lon = float(data.get('lon'))
        start_date = data.get('start_date')
        end_date = data.get('end_date', datetime.now().strftime('%Y-%m-%d'))
        
        # Fetch from Sentinel Hub
        image = SatelliteProcessor.fetch_sentinel_image(lat, lon, start_date, end_date)
        
        # Analyze
        region = f"Coordinates ({lat}, {lon})"
        response_data = run_core_analysis(image, 'satellite', region, lat=lat, lon=lon, acquisition_date=start_date)
        
        # History Logging (API Source)
        if 'user_id' in session:
            try:
                score = float(str(response_data['summary']['health_score']).replace('%', ''))
                with get_db() as db:
                    db.execute('INSERT INTO history (user_id, filename, health_score) VALUES (?, ?, ?)',
                               (session['user_id'], f"API_{lat}_{lon}", score))
            except Exception as e:
                print(f"History log failed: {e}")

        return jsonify(response_data)
        
    except Exception as e:
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/calculate-index', methods=['POST'])
def calculate_single_index():
    """Calculate a specific vegetation index."""
    try:
        data = request.get_json()
        index_type = data.get('index_type', 'ndvi')
        
        # This would work with uploaded image data
        # For now, return sample data
        return jsonify({
            'success': True,
            'index_type': index_type,
            'message': 'Upload an image to calculate indices'
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/health-check', methods=['GET'])
def health_check():
    """API health check endpoint."""
    return jsonify({
        'status': 'healthy',
        'model_loaded': cnn_model.model is not None,
        'version': '1.0.0'
    })

@app.route('/api/demo-data', methods=['GET'])
def get_demo_data():
    """Get demo data for testing."""
    try:
        # Generate sample vegetation index data
        demo_indices = {
            'ndvi': {
                'mean': 0.65,
                'median': 0.67,
                'std': 0.12,
                'min': 0.21,
                'max': 0.89,
                'health_status': 'Healthy',
                'color': '#22c55e'
            },
            'evi': {
                'mean': 0.52,
                'median': 0.54,
                'std': 0.15,
                'min': 0.18,
                'max': 0.78,
                'health_status': 'Healthy',
                'color': '#22c55e'
            },
            'ndmi': {
                'mean': 0.35,
                'median': 0.37,
                'std': 0.18,
                'min': -0.12,
                'max': 0.68,
                'health_status': 'Healthy',
                'color': '#22c55e'
            }
        }
        
        demo_prediction = {
            'predicted_class': 'Healthy',
            'confidence': 0.87,
            'health_score': 85.3,
            'class_probabilities': {
                'Healthy': 0.87,
                'Moderate Stress': 0.10,
                'Severe Stress': 0.02,
                'Critical/Dead': 0.01
            }
        }
        
        demo_alerts = []
        
        return jsonify({
            'success': True,
            'indices': demo_indices,
            'cnn_prediction': demo_prediction,
            'stress_alerts': demo_alerts,
            'summary': {
                'overall_health': 'Healthy',
                'health_score': 85.3,
                'confidence': 0.87,
                'primary_index': 'Healthy',
                'alert_count': 0
            }
        })
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/samples', methods=['GET'])
@login_required
def get_samples():
    """Get list of available sample images."""
    samples_dir = Path('data/samples')
    if not samples_dir.exists():
        return jsonify({'success': False, 'message': 'No samples directory found'})
    
    samples = [f.name for f in samples_dir.glob('*.png')]
    return jsonify({
        'success': True,
        'samples': samples
    })

@app.route('/api/analyze-sample', methods=['POST'])
@login_required
def analyze_sample():
    """Analyze a selected sample image."""
    try:
        data = request.get_json()
        filename = data.get('filename')
        if not filename:
            return jsonify({'success': False, 'error': 'No filename provided'}), 400
            
        filepath = Path('data/samples') / filename
        if not filepath.exists():
            return jsonify({'success': False, 'error': 'Sample file not found'}), 404
            
        # Load image
        image_bytes = filepath.read_bytes()
        image = SatelliteProcessor.load_image(image_bytes, is_bytes=True)
        
        # Use unified pipeline (Samples are at static demo coords for trend testing)
        response_data = run_core_analysis(image, 'manual', f"Sample: {filename}", lat=28.61, lon=77.23)
        
        return jsonify(response_data)
    except Exception as e:
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/ndvi-trend', methods=['GET'])
@login_required
def get_ndvi_trend():
    """Get NDVI history for specific coordinates."""
    try:
        lat = request.args.get('lat', type=float)
        lon = request.args.get('lon', type=float)
        
        if lat is None or lon is None:
            return jsonify({'error': 'Missing coordinates'}), 400
            
        with get_db() as db:
            # Range scan for index efficiency
            results = db.execute('''SELECT date, ndvi_value 
                                   FROM ndvi_history 
                                   WHERE lat BETWEEN ? AND ? 
                                   AND lon BETWEEN ? AND ?
                                   ORDER BY date ASC''', 
                                 (lat - 0.001, lat + 0.001, lon - 0.001, lon + 0.001)).fetchall()
            
        return jsonify({
            'success': True,
            'location': {'lat': lat, 'lon': lon},
            'trend': [{'date': r['date'], 'value': r['ndvi_value']} for r in results]
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/fields', methods=['GET'])
@login_required
def get_fields():
    """Retrieve all fields for the current user."""
    try:
        with get_db() as db:
            fields = db.execute('''SELECT * FROM fields 
                                  WHERE user_id = ? 
                                  ORDER BY created_at DESC''', (session['user_id'],)).fetchall()
        return jsonify({
            'success': True,
            'fields': [dict(f) for f in fields]
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/fields', methods=['POST'])
@login_required
def save_field():
    """Save a new plot/field to the management system."""
    try:
        data = request.get_json()
        name = data.get('name')
        lat = data.get('lat')
        lon = data.get('lon')
        crop_type = data.get('crop_type', 'Unknown')
        area_ha = data.get('area_ha', 1.0)
        
        if not name or lat is None or lon is None:
            return jsonify({'success': False, 'error': 'Missing field data'}), 400
            
        with get_db() as db:
            db.execute('''INSERT INTO fields (user_id, name, lat, lon, crop_type, area_ha) 
                        VALUES (?, ?, ?, ?, ?, ?)''', 
                       (session['user_id'], name, lat, lon, crop_type, area_ha))
        return jsonify({'success': True, 'message': 'Field saved successfully'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/api/fields/<int:field_id>', methods=['DELETE'])
@login_required
def delete_field(field_id):
    """Remove a field from the management system."""
    try:
        with get_db() as db:
            db.execute('DELETE FROM fields WHERE id = ? AND user_id = ?', (field_id, session['user_id']))
        return jsonify({'success': True, 'message': 'Field deleted'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@app.route('/fields')
@login_required
def fields_page():
    """Render the Field Management dashboard."""
    return render_template('fields.html')

@app.route('/sample-image/<path:filename>')
def serve_sample_image(filename):
    """Serve sample images."""
    return send_from_directory('data/samples', filename)

if __name__ == '__main__':
    print("\n" + "="*60)
    print("GreenScope - Vegetation Health Monitoring System")
    print("="*60)
    print(f"Starting server at http://localhost:5000")
    print("Press Ctrl+C to stop")
    print("="*60 + "\n")
    
    app.run(debug=config.DEBUG, host='0.0.0.0', port=5000)
