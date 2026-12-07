# Customer Segmentation & Shop Analytics Dashboard

A full-stack customer segmentation application combining **K-Means Clustering** and **DBSCAN** in Python (`scikit-learn`, `pandas`, `numpy`) with a **Flask** backend API and an interactive **HTML/CSS/JavaScript + Chart.js** business intelligence dashboard[cite: 8, 10, 15, 19]. Designed so business and shop owners can upload customer CSV files, identify regular buyers, explore RFM-style customer segments, spot outliers, and act on targeted marketing recommendations[cite: 13, 19].

---

## Project Architecture & Features

* **ML Segmentation Pipeline (`src/segment.py`)**
  * Auto-detects customer/shop columns (income/spend, spending score, purchase frequency, ID, name, contact, category, and optional age) or generates a sample shop dataset (`sample_shop_customers.csv`).
  * Cleans missing numeric values via median imputation and caps extreme IQR outliers on a copy for K-Means stability while keeping unclipped scaled data for DBSCAN outlier detection (`label = -1`).
  * Standardizes features with `StandardScaler`, evaluates K-Means cluster counts using Inertia (Elbow Method) and Silhouette Score, fits `KMeans` and `DBSCAN`, and generates per-customer and per-segment recommendations.
  * Persists `models/scaler_km.joblib`, `models/kmeans_model.joblib`, `models/run_meta.joblib`, and `outputs/segmented_customers.csv`.
* **Flask Backend API (`src/app.py`)**
  * `GET /` — Renders the interactive BI dashboard (`templates/index.html`).
  * `GET /api/overview` — Returns KPIs, RFM-style segment summaries, category and age/income band breakdowns, top customers, regular buyers, and full customer rows.
  * `POST /api/upload` — Validates and processes an uploaded `.csv` file with configurable `k` (segments) and `eps` (DBSCAN radius), returning friendly error messages on empty files or missing columns.
  * `POST /api/predict` — Scores a single new or walk-in customer (`annual_income`, `spending_score`, `purchase_frequency`) using the saved scaler and K-Means model.
  * `GET /api/sample-csv` & `GET /api/download` — Downloads a sample shop CSV or exports `outputs/segmented_customers.csv`.
* **BI Dashboard Frontend (`templates/index.html`, `static/style.css`, `static/app.js`)**
  * Dark-teal/navy BI header, 6-card KPI strip, CSV upload & tuning controls, and interactive segment pills, category filter dropdown, and live search bar.
  * Charts powered by Chart.js: **Frequency vs. Spend Score** scatter plot (with DBSCAN `-1` outliers highlighted), **Customers per Segment** bar chart, **Sales / Spend by Category** chart, and optional **Age Group / Income Band** chart.
  * **Top 10 Customers** table and **Customer Segmentation Summary** table with in-cell horizontal progress bars (green = strong/loyal, amber = at-risk, red = lost).
  * **Who Buys Regularly** highlights, **Segment Recommendations**, a sortable/paginated **Segmented Customers Directory** with names and details, and a **Quick Check** customer scorer.

---

## Folder Structure

```text
customer-segmentation/
├── data/
│   ├── customers.csv
│   ├── sample_shop_customers.csv
│   └── uploaded_shop_customers.csv
├── models/
│   ├── kmeans_model.joblib
│   ├── scaler_km.joblib
│   └── run_meta.joblib
├── notebooks/
│   └── 01_segmentation.ipynb
├── outputs/
│   ├── plots/
│   └── segmented_customers.csv
├── src/
│   ├── app.py
│   └── segment.py
├── static/
│   ├── app.js
│   └── style.css
├── templates/
│   └── index.html
├── .venv/
└── requirements.txt
```

---

## Setup & Installation

1. Navigate to the project folder and activate your virtual environment in PowerShell:

```powershell
cd "D:\Haegl\AI ML Projects\customer-segmentation"
.\.venv\Scripts\Activate.ps1
```

2. Install dependencies (if not already installed):

```powershell
python -m pip install -r requirements.txt
```

---

## Running the Pipeline & Web App

### Run Batch Segmentation Only
```powershell
$env:PYTHONDONTWRITEBYTECODE="1"
$env:OPENBLAS_NUM_THREADS="1"
$env:OMP_NUM_THREADS="1"
python .\src\segment.py
```

### Start the Flask Dashboard Server
```powershell
$env:PYTHONDONTWRITEBYTECODE="1"
$env:OPENBLAS_NUM_THREADS="1"
$env:OMP_NUM_THREADS="1"
python .\src\app.py
```

Open **`http://127.0.0.1:5000`** in your browser to explore the sample shop data or upload your own CSV file.