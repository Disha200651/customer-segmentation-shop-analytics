<div align="center">
  <h1>Customer Segmentation &amp; Shop Analytics Dashboard</h1>
  <p>
    A full-stack retail analytics and customer segmentation platform built with
    <strong>Python</strong>, <strong>Flask</strong>, <strong>Scikit-Learn</strong>, and <strong>Chart.js</strong>.
  </p>
  <p>
    <img src="https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
    <img src="https://img.shields.io/badge/Flask-Web_App-000000?style=for-the-badge&logo=flask&logoColor=white" alt="Flask" />
    <img src="https://img.shields.io/badge/Scikit--Learn-K--Means_%26_DBSCAN-F7931E?style=for-the-badge&logo=scikit-learn&logoColor=white" alt="Scikit-Learn" />
    <img src="https://img.shields.io/badge/Chart.js-BI_Dashboard-FF6384?style=for-the-badge&logo=chartdotjs&logoColor=white" alt="Chart.js" />
  </p>
</div>

<hr />

<p>
  Designed for <strong>Store Managers</strong> and <strong>Shop Owners</strong> to upload shop customer CSV datasets,
  identify regular repeat buyers, segment shoppers into RFM-style behavioral personas, isolate anomalous buyers
  (<code>DBSCAN = -1</code>), and act on targeted marketing recommendations.
</p>

<h2>Key Features</h2>

<table>
  <thead>
    <tr>
      <th>Module</th>
      <th>Capabilities</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><strong>ML Segmentation Pipeline</strong><br /><code>src/segment.py</code></td>
      <td>
        <ul>
          <li>Auto-detects shop CSV columns (<code>Customer_ID</code>, <code>Customer_Name</code>, <code>Contact</code>, <code>Category</code>, <code>Age</code>, <code>Annual_Income</code>, <code>Spending_Score</code>, <code>Purchase_Frequency</code>) or generates a sample shop CSV.</li>
          <li>Handles missing values via median imputation and caps extreme IQR outliers for K-Means stability while preserving unclipped scaled data for DBSCAN outlier detection (<code>-1</code>).</li>
          <li>Standardizes features with <code>StandardScaler</code>, evaluates cluster quality via Elbow Inertia and Silhouette Score, fits <code>KMeans</code> and <code>DBSCAN</code>, and generates per-customer recommendations.</li>
        </ul>
      </td>
    </tr>
    <tr>
      <td><strong>Role-Based Auth &amp; API</strong><br /><code>src/app.py</code></td>
      <td>
        <ul>
          <li><strong>Store Manager (<code>manager</code>):</strong> Full operational access to upload CSVs, tune <code>k</code> and <code>eps</code>, score walk-in customers, download CSV exports, and view full customer contacts.</li>
          <li><strong>Shop Owner (<code>owner</code>):</strong> Executive read-only dashboard access with contact numbers masked (<code>98******52</code>) for privacy.</li>
          <li>REST endpoints for overview metrics, CSV upload, single-customer prediction, sample CSV download, and segmented CSV export.</li>
        </ul>
      </td>
    </tr>
    <tr>
      <td><strong>Interactive BI Dashboard</strong><br /><code>templates/</code> &amp; <code>static/</code></td>
      <td>
        <ul>
          <li>Split-screen SaaS sign-in screen (<code>login.html</code>) with password toggle and quick-fill demo chips.</li>
          <li>6-card KPI strip, segment filter pills, category dropdown, and live customer search.</li>
          <li>Chart.js scatter matrix (<strong>Frequency vs. Spend Score</strong> with red DBSCAN outliers), segment counts, category sales, and age/income band charts.</li>
          <li>In-cell progress bar tables for <strong>Top 10 Customers</strong> and <strong>Customer Segmentation Summary</strong>, plus a sortable/paginated directory.</li>
        </ul>
      </td>
    </tr>
  </tbody>
</table>

<h2>REST API Endpoints</h2>

<table>
  <thead>
    <tr>
      <th>Method</th>
      <th>Endpoint</th>
      <th>Access</th>
      <th>Description</th>
    </tr>
  </thead>
  <tbody>
    <tr>
      <td><code>GET</code>, <code>POST</code></td>
      <td><code>/login</code></td>
      <td>Public</td>
      <td>Sign-in page and session authentication</td>
    </tr>
    <tr>
      <td><code>GET</code>, <code>POST</code></td>
      <td><code>/logout</code></td>
      <td>Authenticated</td>
      <td>Terminate session and redirect to <code>/login</code></td>
    </tr>
    <tr>
      <td><code>GET</code></td>
      <td><code>/</code></td>
      <td>Authenticated</td>
      <td>Render role-gated BI dashboard (<code>templates/index.html</code>)</td>
    </tr>
    <tr>
      <td><code>GET</code></td>
      <td><code>/api/overview</code></td>
      <td>Authenticated</td>
      <td>Return KPIs, RFM segments, chart datasets, top lists, and customer rows</td>
    </tr>
    <tr>
      <td><code>POST</code></td>
      <td><code>/api/upload</code></td>
      <td>Manager</td>
      <td>Upload shop <code>.csv</code>, run K-Means + DBSCAN, and update models</td>
    </tr>
    <tr>
      <td><code>POST</code></td>
      <td><code>/api/predict</code></td>
      <td>Manager</td>
      <td>Predict segment and action for a single walk-in customer</td>
    </tr>
    <tr>
      <td><code>GET</code></td>
      <td><code>/api/sample-csv</code></td>
      <td>Manager</td>
      <td>Download a sample shop dataset (<code>sample_shop_customers.csv</code>)</td>
    </tr>
    <tr>
      <td><code>GET</code></td>
      <td><code>/api/download</code></td>
      <td>Manager</td>
      <td>Export <code>outputs/segmented_customers.csv</code></td>
    </tr>
  </tbody>
</table>

<h2>Folder Structure</h2>

<pre><code>customer-segmentation/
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
│   ├── index.html
│   └── login.html
├── .venv/
└── requirements.txt</code></pre>

<h2>Setup &amp; Local Execution</h2>

<ol>
  <li>
    <strong>Navigate to the project folder and activate your virtual environment (PowerShell):</strong>
    <pre><code>cd "D:\Haegl\AI ML Projects\customer-segmentation"
.\.venv\Scripts\Activate.ps1</code></pre>
  </li>
  <li>
    <strong>Install dependencies:</strong>
    <pre><code>python -m pip install -r requirements.txt</code></pre>
  </li>
  <li>
    <strong>Run batch segmentation (optional):</strong>
    <pre><code>$env:PYTHONDONTWRITEBYTECODE="1"
$env:OPENBLAS_NUM_THREADS="1"
$env:OMP_NUM_THREADS="1"
python .\src\segment.py</code></pre>
  </li>
  <li>
    <strong>Start the Flask dashboard server:</strong>
    <pre><code>$env:PYTHONDONTWRITEBYTECODE="1"
$env:OPENBLAS_NUM_THREADS="1"
$env:OMP_NUM_THREADS="1"
python .\src\app.py</code></pre>
  </li>
</ol>

<p>
  Open <code>http://127.0.0.1:5000</code> in your browser and sign in using the demo roles:
</p>

<ul>
  <li><strong>Store Manager:</strong> <code>manager@shop.local</code> / <code>Manager@123</code></li>
  <li><strong>Shop Owner:</strong> <code>owner@shop.local</code> / <code>Owner@123</code></li>
</ul>
