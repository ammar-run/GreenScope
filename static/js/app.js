/**
 * GreenScope Frontend Application
 * Vegetation Health Monitoring System
 */

// API Configuration
const API_BASE = window.location.origin;

// State
let currentAnalysis = null;
let currentVisualization = 'original';
let isAnalyzing = false; // Lock to prevent redundant requests

// Efficiency Utilities
const debounce = (fn, delay) => {
    let timeout;
    return (...args) => {
        clearTimeout(timeout);
        timeout = setTimeout(() => fn(...args), delay);
    };
};

// Initialize application
document.addEventListener('DOMContentLoaded', () => {
    initializeEventListeners();
    checkAPIHealth();
    loadSamples();

    // Check for query parameters (e.g., from Map Explorer)
    const urlParams = new URLSearchParams(window.location.search);
    if (urlParams.get('load_sample')) {
        setTimeout(() => {
            // Default to healthy farm for demo purposes
            analyzeSample('healthy_farm.png');
        }, 800);
    }

    // Set default date for API acquisition
    const dateInput = document.getElementById('apiDate');
    if (dateInput) {
        dateInput.value = new Date().toISOString().split('T')[0];
    }

    // Recover pending analysis from Field Management deep-link
    const pending = sessionStorage.getItem('pendingAnalysis');
    if (pending) {
        try {
            const field = JSON.parse(pending);
            sessionStorage.removeItem('pendingAnalysis');

            // Switch to API mode and populate
            switchAcquisition('api');
            setTimeout(() => {
                document.getElementById('apiLat').value = field.lat;
                document.getElementById('apiLon').value = field.lon;

                if (selectionMapInstance) {
                    const latlng = [field.lat, field.lon];
                    selectionMapInstance.setView(latlng, 15);
                    if (selectionMarker) selectionMarker.setLatLng(latlng);
                    else selectionMarker = L.marker(latlng).addTo(selectionMapInstance);
                }

                showNotification(`Loaded Field Coordinates: ${field.lat}, ${field.lon}`, 'info');
            }, 500);
        } catch (e) { console.error('Deep-link sync failed:', e); }
    }
});

/**
 * Initialize event listeners
 */
function initializeEventListeners() {
    const uploadZone = document.getElementById('uploadZone');
    const fileInput = document.getElementById('fileInput');
    const analyzeBtn = document.getElementById('analyzeBtn');

    // Upload zone click
    uploadZone.addEventListener('click', () => fileInput.click());

    // File input change
    fileInput.addEventListener('change', handleFileSelect);

    // Drag and drop
    uploadZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        uploadZone.classList.add('dragover');
    });

    uploadZone.addEventListener('dragleave', () => {
        uploadZone.classList.remove('dragover');
    });

    uploadZone.addEventListener('drop', (e) => {
        e.preventDefault();
        uploadZone.classList.remove('dragover');

        const files = e.dataTransfer.files;
        if (files.length > 0) {
            fileInput.files = files;
            handleFileSelect({ target: { files } });
        }
    });

    // Analyze button
    analyzeBtn.addEventListener('click', analyzeImage);

    // Export Buttons (Safe Checks)
    const btnPdf = document.getElementById('exportPdfBtn');
    if (btnPdf) btnPdf.addEventListener('click', () => window.print());

    const btnJson = document.getElementById('downloadJsonBtn');
    if (btnJson) btnJson.addEventListener('click', downloadJSON);

    // Save Field Button
    const saveFieldBtn = document.getElementById('saveFieldBtn');
    if (saveFieldBtn) saveFieldBtn.addEventListener('click', saveCurrentField);

    // i18n Switcher
    const langBtns = document.querySelectorAll('.lang-btn');
    langBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            langBtns.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            changeLanguage(btn.dataset.lang);
        });
    });
}

/**
 * i18n Dictionary
 */
const I18N = {
    en: {
        'dashboard': 'Dashboard',
        'analysis_ledger': 'Analysis Ledger',
        'my_fields': 'My Fields',
        'logout': 'Logout',
        'projected_yield': 'Projected Yield',
        'crop_type': 'Crop Type',
        'save_field': 'Save Field'
    },
    hi: {
        'dashboard': 'डैशबोर्ड',
        'analysis_ledger': 'विश्लेषण बही',
        'my_fields': 'मेरे खेत',
        'logout': 'लॉग आउट',
        'projected_yield': 'अनुमानित उपज',
        'crop_type': 'फसल का प्रकार',
        'save_field': 'खेत सहेजें'
    },
    es: {
        'dashboard': 'Tablero',
        'analysis_ledger': 'Libro de Análisis',
        'my_fields': 'Mis Campos',
        'logout': 'Cerrar Sesión',
        'projected_yield': 'Rendimiento Proyectado',
        'crop_type': 'Tipo de Cultivo',
        'save_field': 'Guardar Campo'
    }
};

function changeLanguage(lang) {
    const dict = I18N[lang];
    if (!dict) return;

    const navLinks = document.querySelectorAll('.nav-link');
    // Simple mapper for common nav items
    navLinks.forEach(link => {
        const text = link.textContent.trim().toLowerCase().replace(' ', '_');
        if (dict[text]) {
            const icon = link.innerHTML.match(/<svg.*<\/svg>/)?.[0] || '';
            link.innerHTML = icon + ' ' + dict[text];
        }
    });

    // Update specific UI labels
    document.querySelectorAll('[data-i18n]').forEach(el => {
        const key = el.dataset.i18n;
        if (dict[key]) el.textContent = dict[key];
    });

    showNotification(`Language set to: ${lang.toUpperCase()}`, 'info');
}

/**
 * Save the current analysis as a tracked field
 */
async function saveCurrentField() {
    if (!currentAnalysis) return showNotification('Perform an analysis first', 'error');

    const name = prompt('Enter a name for this field/plot:');
    if (!name) return;

    const payload = {
        name: name,
        lat: currentAnalysis.region_info?.lat || 0,
        lon: currentAnalysis.region_info?.lon || 0,
        crop_type: currentAnalysis.summary?.crop_type || 'Unknown',
        area_ha: 1.0 // Default for now
    };

    try {
        const res = await fetch('/api/fields', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (data.success) {
            showNotification('Field saved to your management system!', 'success');
        } else {
            showNotification(data.error, 'error');
        }
    } catch (e) {
        showNotification('Failed to save field', 'error');
    }
}

let historicalChartInstance = null;
let radarChartInstance = null;
let pieChartInstance = null;
let selectionMapInstance = null;
let selectionMarker = null;


/**
 * Check API health
 */
async function checkAPIHealth() {
    try {
        const response = await fetch(`${API_BASE}/api/health-check`);
        const data = await response.json();

        if (data.status === 'healthy') {
            console.log('✓ API is healthy');
        }
    } catch (error) {
        console.error('API health check failed:', error);
        showNotification('API connection failed. Please ensure the server is running.', 'error');
    }
}

/**
 * Load available sample images
 */
async function loadSamples() {
    try {
        const response = await fetch(`${API_BASE}/api/samples`);
        const data = await response.json();

        if (data.success && data.samples.length > 0) {
            const container = document.getElementById('sampleGrid') || document.getElementById('sampleButtons');
            if (container) {
                container.innerHTML = data.samples.map(filename => `
                    <button class="btn btn-secondary sample-card" style="font-size: 0.8rem; padding: 0.5rem 1rem; margin: 0.25rem; border: 1px solid var(--border-glass);" 
                            onclick="analyzeSample('${filename}')">
                        ${filename.replace('.png', '').replace('satellite_', '').replace('_', ' ')}
                    </button>
                `).join('');
            }
        } else {
            const container = document.getElementById('sampleGrid') || document.getElementById('sampleButtons');
            if (container) container.innerHTML = '<span style="font-size:0.8rem">No samples found</span>';
        }
    } catch (error) {
        console.error('Failed to load samples:', error);
    }
}

/**
 * Analyze a sample image
 */
async function analyzeSample(filename) {
    if (isAnalyzing) return;
    isAnalyzing = true;

    const analyzeBtn = document.getElementById('analyzeBtn');
    const originalText = analyzeBtn.innerHTML;

    // Update local preview
    const preview = document.getElementById('imagePreview');
    preview.innerHTML = `<img src="${API_BASE}/sample-image/${filename}" alt="Preview" style="max-width: 100%; border-radius: 0.75rem;">`;
    document.getElementById('fileName').textContent = filename;

    // Ensure button is visible for sample analysis
    const analyzeBtnMain = document.getElementById('analyzeBtn');
    analyzeBtnMain.style.display = 'block';
    analyzeBtnMain.disabled = false;

    // Start Analysis
    analyzeBtn.innerHTML = '<span class="spinner"></span> Analyzing...';
    analyzeBtn.disabled = true;
    document.getElementById('resultsSection').classList.remove('hidden');

    // Store sample info for display integration
    window.originalImageData = `${API_BASE}/sample-image/${filename}`;
    window.originalImageName = filename;

    try {
        const response = await fetch(`${API_BASE}/api/analyze-sample`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ filename })
        });

        if (!response.ok) throw new Error('Sample analysis failed');

        const data = await response.json();
        if (data.success) {
            currentAnalysis = data;
            displayResults(data);
            showNotification('Analysis complete!', 'success');
        } else {
            throw new Error(data.error || 'Analysis failed');
        }
    } catch (error) {
        console.error('Analysis error:', error);
        showNotification(`Analysis failed: ${error.message}`, 'error');
    } finally {
        analyzeBtn.innerHTML = originalText;
        analyzeBtn.disabled = false;
        isAnalyzing = false;
    }
}

// Make globally available
window.analyzeSample = analyzeSample;

/**
 * Handle file selection
 */
function handleFileSelect(event) {
    const files = event.target.files;

    if (files.length === 0) return;

    const file = files[0];

    // Validate file type
    if (!file.type.startsWith('image/')) {
        showNotification('Please select a valid image file', 'error');
        return;
    }

    // Update UI
    const analyzeBtn = document.getElementById('analyzeBtn');
    document.getElementById('fileName').textContent = file.name;
    analyzeBtn.disabled = false;
    analyzeBtn.style.display = 'block';

    // Preview image and store for results
    const reader = new FileReader();
    reader.onload = (e) => {
        const preview = document.getElementById('imagePreview');
        preview.innerHTML = `<img src="${e.target.result}" alt="Preview" style="max-width: 100%; border-radius: 0.75rem;">`;
        window.originalImageData = e.target.result;
        window.originalImageName = file.name;
    };
    reader.readAsDataURL(file);
}

/**
 * Analyze uploaded image
 */
async function analyzeImage() {
    if (isAnalyzing) return;
    isAnalyzing = true;

    const fileInput = document.getElementById('fileInput');
    let file = fileInput.files[0];

    // If no file, check if we have a sample selected
    if (!file && window.originalImageName && !window.originalImageName.startsWith('API_')) {
        analyzeSample(window.originalImageName);
        return;
    }

    if (!file) {
        showNotification('Please select an image first', 'error');
        return;
    }

    // Show loading state
    const analyzeBtn = document.getElementById('analyzeBtn');
    const originalText = analyzeBtn.innerHTML;
    analyzeBtn.innerHTML = '<span class="spinner"></span> Analyzing...';
    analyzeBtn.disabled = true;

    // Show results section
    document.getElementById('resultsSection').classList.remove('hidden');

    try {
        const formData = new FormData();
        formData.append('file', file);
        formData.append('image_type', 'satellite');

        const regionVal = document.getElementById('regionInput').value || "Global Explorer Zone";
        formData.append('region', regionVal);

        const response = await fetch(`${API_BASE}/api/analyze`, {
            method: 'POST',
            body: formData
        });

        if (response.status === 401) {
            showNotification('Session expired. Redirecting to login...', 'warning');
            setTimeout(() => window.location.href = '/login', 2000);
            return;
        }
        if (!response.ok) throw new Error('Analysis failed');

        const data = await response.json();
        if (data.success) {
            currentAnalysis = data;
            displayResults(data);
            showNotification('Analysis complete!', 'success');
        } else {
            throw new Error(data.error || 'Analysis failed');
        }
    } catch (error) {
        console.error('Analysis error:', error);
        showNotification(`Analysis failed: ${error.message}`, 'error');
    } finally {
        analyzeBtn.innerHTML = originalText;
        analyzeBtn.disabled = false;
        isAnalyzing = false;
    }
}

/**
 * Handle acquisition mode switching
 */
function switchAcquisition(mode) {
    const uploadSection = document.getElementById('uploadSection');
    const apiSection = document.getElementById('apiSection');
    const tabUpload = document.getElementById('tabUpload');
    const tabAPI = document.getElementById('tabAPI');
    const sampleContainer = document.getElementById('sampleContainer');

    if (mode === 'upload') {
        uploadSection.style.display = 'block';
        apiSection.style.display = 'none';
        tabUpload.classList.add('active');
        tabAPI.classList.remove('active');
        if (sampleContainer) sampleContainer.style.display = 'block';
    } else {
        uploadSection.style.display = 'none';
        apiSection.style.display = 'block';
        tabUpload.classList.remove('active');
        tabAPI.classList.add('active');
        if (sampleContainer) sampleContainer.style.display = 'none';

        // Initialize Map for coordinate selection
        setTimeout(initSelectionMap, 100);
    }
}

/**
 * Initialize the interactive selection map
 */
function initSelectionMap() {
    const mapContainer = document.getElementById('selectionMap');
    if (!mapContainer || selectionMapInstance) {
        if (selectionMapInstance) {
            selectionMapInstance.invalidateSize();
        }
        return;
    }

    selectionMapInstance = L.map('selectionMap').setView([20.0, 77.0], 4);

    // Premium Base Layers
    const satellite = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
        attribution: 'Tiles &copy; Esri &mdash; Source: Esri, i-cubed, USDA, USGS, AEX, GeoEye, Getmapping, Aerogrid, IGN, IGP, UPR-EGP, and the GIS User Community',
        maxZoom: 19
    });

    const darkBase = L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {
        attribution: '&copy; OpenStreetMap contributors &copy; CARTO',
        subdomains: 'abcd',
        maxZoom: 20
    });

    // Default to Satellite mode as requested
    satellite.addTo(selectionMapInstance);

    // Variant Overlays
    const heatmapLayer = L.heatLayer([], { radius: 25, blur: 15, maxZoom: 17 });

    // Layer Control Setup
    const baseMaps = {
        "Satellite Imagery": satellite,
        "Crop Pattern View": satellite, // Uses the same tiles but triggers an overlay filter
        "Dark Diagnostic": darkBase
    };

    const overlayMaps = {
        "Biomass Heatmap": heatmapLayer
    };

    L.control.layers(baseMaps, overlayMaps, {
        position: 'topright',
        collapsed: false
    }).addTo(selectionMapInstance);

    // Custom Mode Handler for Crop Pattern Spectral Filter
    selectionMapInstance.on('baselayerchange', (e) => {
        const container = document.getElementById('selectionMap');
        if (e.name === "Crop Pattern View") {
            container.classList.add('spectral-vision');
        } else {
            container.classList.remove('spectral-vision');
        }
    });

    // Initialize Real-Time Tracking
    new LiveTracker(selectionMapInstance);

    selectionMapInstance.on('click', debounce((e) => {
        const { lat, lng } = e.latlng;
        document.getElementById('apiLat').value = lat.toFixed(6);
        document.getElementById('apiLon').value = lng.toFixed(6);

        if (selectionMarker) {
            selectionMarker.setLatLng(e.latlng);
        } else {
            selectionMarker = L.marker(e.latlng).addTo(selectionMapInstance);
        }

        showNotification(`Selected: ${lat.toFixed(4)}, ${lng.toFixed(4)}`, 'info');
    }, 150));
}

/**
 * Fetch and Analyze from Sentinel Hub API
 */
async function fetchSatelliteData() {
    if (isAnalyzing) return;
    isAnalyzing = true;

    const lat = document.getElementById('apiLat').value;
    const lon = document.getElementById('apiLon').value;
    const date = document.getElementById('apiDate').value;

    if (!lat || !lon || !date) {
        return showNotification('Please provide Latitude, Longitude, and Date', 'error');
    }

    const fetchBtn = document.getElementById('fetchApiBtn');
    const originalText = fetchBtn.innerHTML;
    fetchBtn.innerHTML = '<span class="spinner"></span> Fetching & Analyzing...';
    fetchBtn.disabled = true;

    // Transition to results
    document.getElementById('resultsSection').classList.remove('hidden');

    try {
        const response = await fetch(`${API_BASE}/api/fetch-satellite`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ lat, lon, start_date: date })
        });

        if (!response.ok) throw new Error('API fetching failed');

        const data = await response.json();
        if (data.success) {
            currentAnalysis = data;

            // Set a placeholder or static map for API fetch preview
            //const MAPBOX_TOKEN = "YOUR_MAPBOX_TOKEN_HERE";
            //window.originalImageData = `https://api.mapbox.com/styles/v1/mapbox/satellite-v9/static/${lon},${lat},15,0/600x400?access_token=${MAPBOX_TOKEN}`;
            displayResults(data);
            showNotification('Satellite acquisition successful!', 'success');
        } else {
            throw new Error(data.error || 'Acquisition failed');
        }
    } catch (error) {
        console.error('Fetch error:', error);
        showNotification(`Acquisition failed: ${error.message}`, 'error');
    } finally {
        fetchBtn.innerHTML = originalText;
        fetchBtn.disabled = false;
        isAnalyzing = false;
    }
}

window.switchAcquisition = switchAcquisition;
window.fetchSatelliteData = fetchSatelliteData;

/**
 * Display analysis results
 */
function displayResults(data) {
    const resultsSection = document.getElementById('resultsSection');
    resultsSection.classList.remove('hidden');

    const pdfBtn = document.getElementById('exportPdfBtn');
    if (pdfBtn) pdfBtn.style.display = 'block';

    if (data.region_info && data.region_info.lat) {
        fetchMeteoData(data.region_info.lat, data.region_info.lon);
    }

    // Show original image in the results
    const inputImg = document.getElementById('inputImageDisplay');
    if (inputImg && window.originalImageData) {
        inputImg.src = window.originalImageData;
    }

    // Update health score
    updateHealthScore(data.cnn_prediction);

    // Update vegetation indices
    updateVegetationIndices(data.indices);

    // Update stress alerts
    updateStressAlerts(data.stress_alerts);

    // Update visualizations
    if (data.visualizations) {
        updateVisualizations(data.visualizations);
    }

    // Update CNN prediction details
    updateCNNPrediction(data.cnn_prediction);

    // Render historical chart and advanced charts
    renderHistoricalChart(data.indices && data.indices.ndvi ? data.indices.ndvi.mean : 0.65);
    renderAdvancedCharts(data);

    // Update Omni-Image capabilities (Crop Type/Yield)
    const ctNode = document.getElementById('cropType');
    const yldNode = document.getElementById('projectedYield');
    if (ctNode && data.summary.crop_type) ctNode.textContent = data.summary.crop_type;

    if (yldNode && data.summary.projected_yield) {
        animateValue('projectedYield', 0, data.summary.projected_yield, 1500, false, true);
        setTimeout(() => {
            if (yldNode) yldNode.textContent = `${data.summary.projected_yield.toFixed(2)} T/ha`;
        }, 1500);
    }

    // Update AI Executive Report
    if (data.ai_report) {
        const report = data.ai_report;
        const executiveContainer = document.getElementById('aiExecutiveReport');
        if (executiveContainer) {
            let measuresHtml = report.measures.map(m => `
                <div style="display: flex; align-items: flex-start; gap: 10px; margin-bottom: 0.8rem;">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="var(--primary-glow)" stroke-width="3" style="flex-shrink: 0; margin-top: 3px;"><polyline points="20 6 9 17 4 12"></polyline></svg>
                    <span style="color: var(--text-main); font-size: 0.95rem;">${m}</span>
                </div>
            `).join('');

            executiveContainer.innerHTML = `
                <div style="display: grid; grid-template-columns: 1.2fr 1fr; gap: 2rem;">
                    <div style="border-right: 1px solid var(--border-glass); padding-right: 2rem;">
                        <h3 style="color: var(--primary-glow); font-size: 0.8rem; text-transform: uppercase; letter-spacing: 2px; margin-bottom: 1rem;">Neural Feedback</h3>
                        <p style="font-size: 1.1rem; line-height: 1.6; color: #fff;">${report.feedback}</p>
                        <div style="margin-top: 1.5rem; padding: 1rem; background: rgba(16, 185, 129, 0.1); border-radius: 8px; border: 1px solid rgba(16, 185, 129, 0.2);">
                            <div style="display: flex; justify-content: space-between; align-items: center;">
                                <div>
                                    <span style="display: block; font-size: 0.7rem; color: var(--text-muted); text-transform: uppercase;">Vitality Summary</span>
                                    <span style="font-size: 1.25rem; font-weight: bold; color: var(--primary-glow);">${report.summary}</span>
                                </div>
                                <div style="text-align: right;">
                                    <span style="display: block; font-size: 0.7rem; color: var(--text-muted); text-transform: uppercase;">Plot ID</span>
                                    <span style="font-size: 0.9rem; color: #fff; font-family: 'JetBrains Mono', monospace;">${report.region}</span>
                                </div>
                            </div>
                        </div>
                    </div>
                    <div>
                        <h3 style="color: #F59E0B; font-size: 0.8rem; text-transform: uppercase; letter-spacing: 2px; margin-bottom: 1rem;">Agri-Recovery Measures</h3>
                        <div style="margin-top: 1rem;">${measuresHtml}</div>
                    </div>
                </div>
            `;
        }
    }

    // Synchronize local state with backend improvements
    if (data.region_info) {
        refreshFieldState(data.region_info.lat, data.region_info.lon);
    }
}

/**
 * Update health score display
 */
function animateValue(id, start, end, duration, isPercentage = false, isDecimal = false) {
    const obj = document.getElementById(id);
    if (!obj) return;

    let startTimestamp = null;
    const step = (timestamp) => {
        if (!startTimestamp) startTimestamp = timestamp;
        const progress = Math.min((timestamp - startTimestamp) / duration, 1);

        const easeProgress = 1 - Math.pow(1 - progress, 4);
        const currentVal = (easeProgress * (end - start) + start);

        let displayVal;
        if (isDecimal) displayVal = currentVal.toFixed(2);
        else displayVal = Math.floor(currentVal);

        if (isPercentage) obj.textContent = `${displayVal}%`;
        else obj.textContent = displayVal;

        if (progress < 1) window.requestAnimationFrame(step);
    };
    window.requestAnimationFrame(step);
}

function updateHealthScore(prediction) {
    const scoreText = document.getElementById('healthScore');
    const descText = document.getElementById('healthDescription');
    const scoreCircle = document.getElementById('healthRingActive');

    const score = Math.round(prediction.health_score);
    if (descText) descText.textContent = prediction.predicted_class;

    let color;
    if (score >= 70) color = '#10B981';
    else if (score >= 50) color = '#F59E0B';
    else if (score >= 30) color = '#F97316';
    else color = '#EF4444';

    if (scoreText) scoreText.style.color = color;

    animateValue('healthScore', 0, score, 1500, true);
    if (scoreCircle) {
        const circumference = 565.48; // 2 * PI * 90
        const offset = circumference - (score / 100) * circumference;
        scoreCircle.style.stroke = color;
        scoreCircle.style.strokeDashoffset = offset;
    }

    // Trigger System Notification
    if (score < 40 && "Notification" in window) {
        if (Notification.permission === "granted") {
            new Notification("GreenScope Alert", {
                body: `Critical Vitality Drop! Health level is at ${score}%. Immediate action required.`,
                icon: "/static/icon.svg"
            });
        } else if (Notification.permission !== "denied") {
            Notification.requestPermission().then(permission => {
                if (permission === "granted") {
                    new Notification("GreenScope Alert", {
                        body: `Critical Vitality Drop! Health level is at ${score}%. Immediate action required.`,
                        icon: "/static/icon.svg"
                    });
                }
            });
        }
    }
}

/**
 * Fetch Meteorological Data from Open-Meteo
 */
async function fetchMeteoData(lat, lon) {
    try {
        const res = await fetch(`https://api.open-meteo.com/v1/forecast?latitude=${lat}&longitude=${lon}&current=temperature_2m,relative_humidity_2m,wind_speed_10m`);
        const data = await res.json();
        const meteoDiv = document.getElementById('weatherMeteoData');
        if (meteoDiv && data.current) {
            meteoDiv.innerHTML = `
                <div style="text-align: center;">
                    <div style="font-size: 2rem; font-weight: bold; color: var(--primary-glow); font-family: 'JetBrains Mono', monospace;">${data.current.temperature_2m}°C</div>
                    <div style="font-size: 0.8rem; color: var(--text-muted); text-transform: uppercase;">Temperature</div>
                </div>
                <div style="text-align: center;">
                    <div style="font-size: 2rem; font-weight: bold; color: #60A5FA; font-family: 'JetBrains Mono', monospace;">${data.current.relative_humidity_2m}%</div>
                    <div style="font-size: 0.8rem; color: var(--text-muted); text-transform: uppercase;">Humidity</div>
                </div>
                <div style="text-align: center;">
                    <div style="font-size: 2rem; font-weight: bold; color: #A78BFA; font-family: 'JetBrains Mono', monospace;">${data.current.wind_speed_10m} <span style="font-size: 1rem;">km/h</span></div>
                    <div style="font-size: 0.8rem; color: var(--text-muted); text-transform: uppercase;">Wind Speed</div>
                </div>
            `;
        }
    } catch (err) {
        console.error("Meteo error:", err);
    }
}

/**
 * Export Mission Report as PDF
 */
function exportMissionReport() {
    const btn = document.getElementById('exportPdfBtn');
    if (!btn) return;
    const origText = btn.innerHTML;
    btn.innerHTML = '<span class="spinner"></span> COMPILING PDF...';
    btn.disabled = true;

    // Convert the entire main-content area minus some excessive padding
    const element = document.querySelector('.main-content');
    const opt = {
        margin: 0.2,
        filename: `GreenScope_Mission_Log_${new Date().getTime()}.pdf`,
        image: { type: 'jpeg', quality: 0.98 },
        html2canvas: { scale: 2, useCORS: true, logging: false, windowWidth: 1200 },
        jsPDF: { unit: 'in', format: 'a3', orientation: 'portrait' }
    };

    html2pdf().set(opt).from(element).save().then(() => {
        btn.innerHTML = origText;
        btn.disabled = false;
        showNotification('Mission PDF generated successfully', 'success');
    });
}
window.exportMissionReport = exportMissionReport;


function animateProgressCircle(element, percentage, color) {
    const circumference = 2 * Math.PI * 90;
    const offset = circumference - (percentage / 100) * circumference;

    element.innerHTML = `
        <svg width="220" height="220" style="transform: rotate(-90deg); filter: drop-shadow(0 0 15px ${color}90);">
            <circle cx="110" cy="110" r="90" stroke="rgba(255,255,255,0.05)" stroke-width="12" fill="none"/>
            <circle cx="110" cy="110" r="90" stroke="${color}" stroke-width="12" fill="none"
                    stroke-dasharray="${circumference}" stroke-dashoffset="${circumference}"
                    stroke-linecap="round" style="transition: stroke-dashoffset 1.5s cubic-bezier(0.16, 1, 0.3, 1);"/>
        </svg>
    `;

    element.offsetHeight;

    setTimeout(() => {
        const activeCircle = element.querySelector('circle:nth-child(2)');
        if (activeCircle) activeCircle.style.strokeDashoffset = offset;
    }, 50);
}

/**
 * Update vegetation indices
 */
function updateVegetationIndices(indices) {
    const container = document.getElementById('indicesContainer');

    container.innerHTML = Object.entries(indices).map(([name, data]) => `
        <div class="index-card fade-in">
            <div class="index-name">${name.toUpperCase()}</div>
            <div class="index-value" style="color: ${data.color}">${data.mean.toFixed(3)}</div>
            <div class="index-status" style="background: ${data.color}20; color: ${data.color}">
                ${data.health_status}
            </div>
            <div class="stats-grid" style="margin-top: 1rem; font-size: 0.75rem;">
                <div>
                    <div class="stat-label">Min</div>
                    <div style="font-weight: 600;">${data.min.toFixed(2)}</div>
                </div>
                <div>
                    <div class="stat-label">Max</div>
                    <div style="font-weight: 600;">${data.max.toFixed(2)}</div>
                </div>
                <div>
                    <div class="stat-label">Std</div>
                    <div style="font-weight: 600;">${data.std.toFixed(2)}</div>
                </div>
            </div>
        </div>
    `).join('');
}

/**
 * Update stress alerts
 */
function updateStressAlerts(alerts) {
    const container = document.getElementById('stressAlerts');
    if (!container) return;

    if (!alerts || alerts.length === 0) {
        container.innerHTML = `
            <div class="alert" style="background: rgba(34, 197, 94, 0.1); border-color: #22c55e; color: #22c55e;">
                <span class="alert-icon">✓</span>
                <div class="alert-content">
                    <h4>No Stress Detected</h4>
                    <p>Vegetation appears healthy across all indices.</p>
                </div>
            </div>
        `;
        return;
    }

    container.innerHTML = alerts.map(alert => {
        const alertClass = alert.level === 'CRITICAL' ? 'alert-danger' : 'alert-warning';
        const icon = alert.level === 'CRITICAL' ? '⚠️' : '⚡';

        return `
            <div class="alert ${alertClass}">
                <span class="alert-icon">${icon}</span>
                <div class="alert-content">
                    <h4>${alert.level}: ${alert.index}</h4>
                    <p>${alert.message}</p>
                    <p style="margin-top: 0.5rem; font-size: 0.75rem;">
                        Affected Area: ${alert.affected_area.toFixed(1)}% | 
                        Severity: ${alert.severity_score.toFixed(1)}/100
                    </p>
                </div>
            </div>
        `;
    }).join('');
}

/**
 * Update visualizations
 */
function updateVisualizations(visualizations) {
    const ndviImg = document.getElementById('ndviImage');
    const stressImg = document.getElementById('stressImage');

    if (ndviImg && visualizations.ndvi) {
        ndviImg.src = `data:image/png;base64,${visualizations.ndvi}`;
    } else if (ndviImg && visualizations.original) {
        ndviImg.src = `data:image/png;base64,${visualizations.original}`;
    }

    if (stressImg && visualizations.stress_heatmap) {
        stressImg.src = `data:image/png;base64,${visualizations.stress_heatmap}`;
    }
}

function switchVisualization(type) {
    // Deprecated framework
}

/**
 * Update CNN prediction details
 */
function updateCNNPrediction(prediction) {
    const container = document.getElementById('cnnPrediction');
    if (!container) return;

    container.innerHTML = `
        <div style="margin-bottom: 1rem;">
            <h4 style="margin-bottom: 0.5rem; color: #fff;">Class Probabilities</h4>
            ${Object.entries(prediction.class_probabilities).map(([className, prob]) => {
        const percentage = (prob * 100).toFixed(1);
        let color;
        if (className.includes('Healthy')) color = '#10B981';
        else if (className.includes('Moderate')) color = '#F59E0B';
        else if (className.includes('Severe')) color = '#F97316';
        else color = '#EF4444';

        return `
                    <div style="margin-bottom: 0.5rem;">
                        <div style="display: flex; justify-content: space-between; margin-bottom: 0.25rem; font-size: 0.875rem;">
                            <span>${className}</span>
                            <span style="font-weight: 600; color: ${color};">${percentage}%</span>
                        </div>
                        <div style="background: rgba(255,255,255,0.05); height: 8px; border-radius: 4px; overflow: hidden;">
                            <div style="background: ${color}; height: 100%; width: ${percentage}%; transition: width 0.5s ease-out;"></div>
                        </div>
                    </div>
                `;
    }).join('')}
        </div>
        <div class="stats-grid" style="margin-top: 1rem;">
            <div class="stat-item" style="background: rgba(255,255,255,0.02); padding: 10px; border-radius: 4px;">
                <div class="stat-label" style="font-size: 0.75rem; color: var(--text-muted);">Confidence</div>
                <div class="stat-value" style="font-size: 1.25rem; font-weight: bold; color: #fff;">${(prediction.confidence * 100).toFixed(1)}%</div>
            </div>
            <div class="stat-item" style="background: rgba(255,255,255,0.02); padding: 10px; border-radius: 4px;">
                <div class="stat-label" style="font-size: 0.75rem; color: var(--text-muted);">Health Score</div>
                <div class="stat-value" style="font-size: 1.25rem; font-weight: bold; color: var(--primary-glow);">${prediction.health_score.toFixed(1)}</div>
            </div>
        </div>
    `;
}

/**
 * Show notification
 */
function showNotification(message, type = 'info') {
    console.log(`[${type.toUpperCase()}] ${message}`);

    // You can implement a toast notification system here
    const colors = {
        success: '#22c55e',
        error: '#ef4444',
        info: '#3b82f6'
    };

    const notification = document.createElement('div');
    notification.style.cssText = `
        position: fixed;
        top: 20px;
        right: 20px;
        background: ${colors[type] || colors.info};
        color: white;
        padding: 1rem 1.5rem;
        border-radius: 0.75rem;
        box-shadow: 0 10px 15px -3px rgba(0, 0, 0, 0.1);
        z-index: 1000;
        animation: slideIn 0.3s ease-out;
    `;
    notification.textContent = message;

    document.body.appendChild(notification);

    setTimeout(() => {
        notification.style.animation = 'fadeOut 0.3s ease-out';
        setTimeout(() => notification.remove(), 300);
    }, 3000);
}

// Make functions globally available
window.switchVisualization = switchVisualization;

/**
 * Render historical trend chart
 */
function renderHistoricalChart(currentNdvi) {
    const ctx = document.getElementById('historicalChart').getContext('2d');

    if (historicalChartInstance) {
        historicalChartInstance.destroy();
    }

    // Generate mock historical data leading up to the current scan
    const months = ['Oct', 'Nov', 'Dec', 'Jan', 'Feb', 'Mar (Current)'];
    const baseValue = currentNdvi;
    const historicData = [
        Math.max(0, baseValue - 0.15),
        Math.max(0, baseValue - 0.08),
        Math.max(0, baseValue - 0.12),
        Math.max(0, baseValue - 0.05),
        Math.max(0, baseValue - 0.02),
        baseValue
    ];

    historicalChartInstance = new Chart(ctx, {
        type: 'line',
        data: {
            labels: months,
            datasets: [{
                label: 'Average NDVI',
                data: historicData,
                borderColor: '#10B981',
                backgroundColor: 'rgba(16, 185, 129, 0.1)',
                borderWidth: 3,
                tension: 0.4,
                fill: true,
                pointBackgroundColor: '#050b14',
                pointBorderColor: '#34d399',
                pointBorderWidth: 2,
                pointRadius: 5,
                pointHoverRadius: 7
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { labels: { color: '#94a3b8' } }
            },
            scales: {
                y: {
                    min: 0,
                    max: 1.0,
                    grid: { color: 'rgba(255,255,255,0.05)' },
                    ticks: { color: '#94a3b8' }
                },
                x: {
                    grid: { display: false },
                    ticks: { color: '#94a3b8' }
                }
            }
        }
    });
}

/**
 * Download Neural Output Data as JSON
 */
function downloadJSON() {
    if (!currentAnalysis) {
        showNotification('No analysis data available to download.', 'error');
        return;
    }
    const dataStr = "data:text/json;charset=utf-8," + encodeURIComponent(JSON.stringify(currentAnalysis, null, 2));
    const downloadAnchor = document.createElement('a');
    downloadAnchor.setAttribute("href", dataStr);
    downloadAnchor.setAttribute("download", "greenscope_analysis.json");
    document.body.appendChild(downloadAnchor);
    downloadAnchor.click();
    downloadAnchor.remove();
}

/**
 * Render Advanced Analytics Charts
 */
function renderAdvancedCharts(data) {
    if (radarChartInstance) radarChartInstance.destroy();
    if (pieChartInstance) pieChartInstance.destroy();

    const radarCtx = document.getElementById('radarChart')?.getContext('2d');
    const pieCtx = document.getElementById('pieChart')?.getContext('2d');
    if (!radarCtx || !pieCtx) return;

    // Radar Chart Data (NDVI, EVI, SAVI, NDMI means)
    const labels = [];
    const values = [];
    if (data.indices) {
        for (const [key, val] of Object.entries(data.indices)) {
            labels.push(key.toUpperCase());
            values.push(val.mean);
        }
    }

    radarChartInstance = new Chart(radarCtx, {
        type: 'radar',
        data: {
            labels: labels,
            datasets: [{
                label: 'Index Averages',
                data: values,
                backgroundColor: 'rgba(16, 185, 129, 0.2)',
                borderColor: '#10B981',
                pointBackgroundColor: '#10B981',
                pointBorderColor: '#fff',
                pointHoverBackgroundColor: '#fff',
                pointHoverBorderColor: '#10B981'
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                r: {
                    angleLines: { color: 'rgba(255, 255, 255, 0.1)' },
                    grid: { color: 'rgba(255, 255, 255, 0.1)' },
                    pointLabels: { color: '#94a3b8', font: { family: 'JetBrains Mono', size: 11 } },
                    ticks: { display: false }
                }
            },
            plugins: { legend: { display: false } }
        }
    });

    // Pie Chart Data
    const probs = data.cnn_prediction.class_probabilities || {};
    pieChartInstance = new Chart(pieCtx, {
        type: 'doughnut',
        data: {
            labels: Object.keys(probs),
            datasets: [{
                data: Object.values(probs).map(v => v * 100),
                backgroundColor: ['#22c55e', '#eab308', '#f97316', '#ef4444'],
                borderWidth: 0,
                hoverOffset: 4
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { position: 'bottom', labels: { color: '#94a3b8', padding: 20, font: { family: 'JetBrains Mono', size: 10 } } }
            },
            cutout: '70%'
        }
    });
}

/**
 * Generate simulated heatmap points based on center and zoom
 */
function updateMapHeatmap() {
    if (!selectionMapInstance) return;

    // Check if heatmap layer is active
    let heatLayer = null;
    selectionMapInstance.eachLayer(layer => {
        if (layer.setLatLngs) heatLayer = layer;
    });

    if (!heatLayer) return;

    const center = selectionMapInstance.getCenter();
    const points = [];

    // Simulate spectral hotspots
    for (let i = 0; i < 20; i++) {
        points.push([
            center.lat + (Math.random() - 0.5) * 0.1,
            center.lng + (Math.random() - 0.5) * 0.1,
            Math.random() // Intensity
        ]);
    }

    heatLayer.setLatLngs(points);
}

// Hook into map movement for heatmap sync
if (selectionMapInstance) {
    selectionMapInstance.on('moveend', updateMapHeatmap);
}

/* --------------------------------- */
/* REAL-TIME TRACKING (GPS UI Core)  */
/* --------------------------------- */
class LiveTracker {
    constructor(mapInstance) {
        this.map = mapInstance;
        this.watchId = null;
        this.marker = null;
        this.isTracking = false;
        this.setupControl();
    }

    setupControl() {
        const self = this;
        const TrackerControl = L.Control.extend({
            options: { position: 'bottomright' },
            onAdd: function () {
                const container = L.DomUtil.create('div', 'gps-fab');
                container.innerHTML = `<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 2a10 10 0 1 0 10 10H12V2Z" stroke="none"/><circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="3"/></svg>`;

                L.DomEvent.disableClickPropagation(container);
                container.onclick = () => self.toggleTracking(container);
                return container;
            }
        });
        this.map.addControl(new TrackerControl());
    }

    toggleTracking(fabEl) {
        if (!this.isTracking) {
            if ("geolocation" in navigator) {
                fabEl.classList.add('tracking-active');
                this.isTracking = true;
                this.watchId = navigator.geolocation.watchPosition(
                    (pos) => this.updateLocation(pos.coords),
                    (err) => {
                        console.error("GPS Error:", err);
                        this.stopTracking(fabEl);
                        showNotification("Live tracking requires location permissions.", "danger");
                    },
                    { enableHighAccuracy: true, maximumAge: 0 }
                );
                showNotification("Live GPS Tracking Enabled.", "success");
            } else {
                showNotification("Geolocation not supported by this device.", "warning");
            }
        } else {
            this.stopTracking(fabEl);
        }
    }

    updateLocation(coords) {
        const latlng = [coords.latitude, coords.longitude];
        if (!this.marker) {
            const icon = L.divIcon({ className: 'live-marker', iconSize: [20, 20] });
            this.marker = L.marker(latlng, { icon: icon, zIndexOffset: 1000 }).addTo(this.map);
        } else {
            this.marker.setLatLng(latlng);
        }

        // Auto-follow
        this.map.setView(latlng, this.map.getZoom() < 16 ? 16 : this.map.getZoom(), { animate: true, duration: 1 });

        // If on Analysis dashboard, update inputs
        const latInput = document.getElementById('apiLat');
        const lonInput = document.getElementById('apiLon');
        if (latInput && lonInput) {
            latInput.value = coords.latitude.toFixed(6);
            lonInput.value = coords.longitude.toFixed(6);

            // Move standard marker too
            if (typeof selectionMarker !== 'undefined') {
                if (selectionMarker) selectionMarker.setLatLng(latlng);
                else {
                    // Try accessing global if possible, or ignore since we update apiLat/Lon
                }
            }
        }
    }

    stopTracking(fabEl) {
        fabEl.classList.remove('tracking-active');
        this.isTracking = false;
        if (this.watchId) navigator.geolocation.clearWatch(this.watchId);
        if (this.marker) {
            this.map.removeLayer(this.marker);
            this.marker = null;
        }
        showNotification("Live GPS Tracking Disabled.", "info");
    }
}


