from functools import wraps
import os
from pathlib import Path
import sys
from flask import Flask, flash, jsonify, redirect, render_template, request, send_file, url_for
from flask_login import LoginManager, UserMixin, current_user, login_required, login_user, logout_user
from flask_sqlalchemy import SQLAlchemy
import joblib
import numpy as np
import pandas as pd
from werkzeug.security import check_password_hash, generate_password_hash

SRC_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SRC_DIR.parent

if str(SRC_DIR) not in sys.path:
  sys.path.insert(0, str(SRC_DIR))

from segment import (
    CORE_FEATURES,
    assign_rfm_segment_meta,
    create_sample_shop_csv,
    detect_columns,
    run_segmentation,
)

SCALER_PATH = PROJECT_ROOT / "models" / "scaler_km.joblib"
MODEL_PATH = PROJECT_ROOT / "models" / "kmeans_model.joblib"
META_PATH = PROJECT_ROOT / "models" / "run_meta.joblib"
AUTH_DB_PATH = PROJECT_ROOT / "models" / "shop_auth.db"
SEG_CSV_PATH = PROJECT_ROOT / "outputs" / "segmented_customers.csv"
UPLOAD_CSV_PATH = PROJECT_ROOT / "data" / "uploaded_shop_customers.csv"
SAMPLE_CSV_PATH = PROJECT_ROOT / "data" / "sample_shop_customers.csv"

app = Flask(
    __name__,
    template_folder=str(PROJECT_ROOT / "templates"),
    static_folder=str(PROJECT_ROOT / "static"),
)
app.config["SECRET_KEY"] = os.environ.get("FLASK_SECRET_KEY", "dev-shop-analytics-secret-change-in-prod")
app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{AUTH_DB_PATH}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Please sign in to access the Customer Segmentation Dashboard."


class User(UserMixin, db.Model):
  id = db.Column(db.Integer, primary_key=True)
  name = db.Column(db.String(120), nullable=False)
  email = db.Column(db.String(160), unique=True, nullable=False)
  password_hash = db.Column(db.String(256), nullable=False)
  role = db.Column(db.String(32), nullable=False, default="owner")  # manager | owner
  is_active_user = db.Column(db.Boolean, nullable=False, default=True)

  def set_password(self, password: str) -> None:
    self.password_hash = generate_password_hash(password)

  def verify_password(self, password: str) -> bool:
    return check_password_hash(self.password_hash, password)


@login_manager.user_loader
def load_user(user_id: str):
  return db.session.get(User, int(user_id))


def role_required(*allowed_roles: str):
  def decorator(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
      if not current_user.is_authenticated:
        if request.path.startswith("/api/"):
          return jsonify({"error": "Authentication required."}), 401
        return login_manager.unauthorized()
      if not current_user.is_active_user or current_user.role not in allowed_roles:
        if request.path.startswith("/api/"):
          return jsonify({"error": "Access restricted to Store Manager."}), 403
        flash("Only the Store Manager can perform that action.", "error")
        return redirect(url_for("index"))
      return fn(*args, **kwargs)
    return wrapper
  return decorator


def seed_default_users() -> None:
  PROJECT_ROOT.joinpath("models").mkdir(parents=True, exist_ok=True)
  db.create_all()

  # Remove deprecated viewer account if upgrading an existing DB
  viewer_user = User.query.filter_by(email="viewer@shop.local").first()
  if viewer_user:
    db.session.delete(viewer_user)

  defaults = [
      ("Store Manager", "manager@shop.local", "Manager@123", "manager"),
      ("Shop Owner", "owner@shop.local", "Owner@123", "owner"),
  ]
  for full_name, email, raw_pass, role in defaults:
    existing = User.query.filter_by(email=email).first()
    if not existing:
      u = User(name=full_name, email=email, role=role)
      u.set_password(raw_pass)
      db.session.add(u)
  db.session.commit()


def mask_contact(contact: str) -> str:
  cleaned = str(contact or "").strip()
  if not cleaned or cleaned == "-":
    return "-"
  if len(cleaned) <= 4:
    return "****"
  return f"{cleaned[:2]}{'*' * (len(cleaned) - 4)}{cleaned[-2:]}"


def load_state():
  if not SCALER_PATH.exists() or not MODEL_PATH.exists() or not SEG_CSV_PATH.exists():
    run_segmentation(PROJECT_ROOT)
  scaler = joblib.load(SCALER_PATH)
  model = joblib.load(MODEL_PATH)
  df = pd.read_csv(SEG_CSV_PATH)
  meta = (
      joblib.load(META_PATH)
      if META_PATH.exists()
      else {"silhouette_score": None, "k": 4, "regular_threshold": 10.0}
  )
  return scaler, model, df, meta


with app.app_context():
  seed_default_users()

scaler_km, kmeans_model, seg_df, run_meta = load_state()


def compute_segment_catalog(df: pd.DataFrame) -> dict[int, dict]:
  cluster_stats = []
  for cid in sorted(df["KMeans_Cluster"].unique()):
    sub = df[df["KMeans_Cluster"] == cid]
    cluster_stats.append({
        "cid": int(cid),
        "avg_income": float(sub["Annual_Income"].mean()) if len(sub) else 0.0,
        "avg_spend": float(sub["Spending_Score"].mean()) if len(sub) else 0.0,
        "avg_freq": float(sub["Purchase_Frequency"].mean()) if len(sub) else 0.0,
    })

  inc_vals = [s["avg_income"] for s in cluster_stats] or [0.0]
  spend_vals = [s["avg_spend"] for s in cluster_stats] or [0.0]
  freq_vals = [s["avg_freq"] for s in cluster_stats] or [0.0]

  inc_q = (float(np.quantile(inc_vals, 0.35)), float(np.quantile(inc_vals, 0.68)))
  spend_q = (float(np.quantile(spend_vals, 0.35)), float(np.quantile(spend_vals, 0.68)))
  freq_q = (float(np.quantile(freq_vals, 0.35)), float(np.quantile(freq_vals, 0.68)))

  catalog = {}
  used_names = set()
  fallback_pool = [
      ("Platinum Customer", "green"),
      ("Very Loyal", "green"),
      ("Becoming Loyal", "green"),
      ("Potential Customer", "green"),
      ("At-Risk", "amber"),
      ("Lost Customer", "red"),
  ]

  for idx, st in enumerate(cluster_stats):
    meta = assign_rfm_segment_meta(
        st["avg_income"], st["avg_spend"], st["avg_freq"], inc_q, spend_q, freq_q
    )
    name = meta["name"]
    tone = meta["tone"]
    if name in used_names:
      fb_name, fb_tone = fallback_pool[idx % len(fallback_pool)]
      name = fb_name if fb_name not in used_names else f"{fb_name} ({st['cid']})"
      tone = fb_tone
    used_names.add(name)
    catalog[st["cid"]] = {
        "cluster": st["cid"],
        "name": name,
        "tone": tone,
        "action": meta["action"],
    }
  return catalog


def build_band_breakdown(df: pd.DataFrame) -> dict | None:
  work = df.copy()
  work["Spend_Proxy"] = work["Annual_Income"] * (work["Spending_Score"] / 100.0)

  if "Age" in work.columns and work["Age"].notna().sum() >= 3:
    bins = [0, 24, 34, 44, 59, 120]
    labels = ["18-24", "25-34", "35-44", "45-59", "60+"]
    work["Band"] = pd.cut(work["Age"], bins=bins, labels=labels, include_lowest=True)
    grouped = work.groupby("Band", observed=False)["Spend_Proxy"].sum().reset_index()
    return {
        "title": "Sales / Spend by Age Group",
        "labels": [str(r["Band"]) for _, r in grouped.iterrows()],
        "values": [round(float(r["Spend_Proxy"]), 2) for _, r in grouped.iterrows()],
    }

  if "Annual_Income" in work.columns and len(work) >= 3:
    try:
      work["Band"] = pd.qcut(
          work["Annual_Income"],
          q=4,
          labels=["Low", "Lower-Mid", "Upper-Mid", "High"],
          duplicates="drop",
      )
      grouped = work.groupby("Band", observed=False)["Spend_Proxy"].sum().reset_index()
      return {
          "title": "Sales / Spend by Income Band",
          "labels": [str(r["Band"]) for _, r in grouped.iterrows()],
          "values": [round(float(r["Spend_Proxy"]), 2) for _, r in grouped.iterrows()],
      }
    except Exception:
      return None
  return None


@app.route("/login", methods=["GET", "POST"])
def login():
  if current_user.is_authenticated:
    return redirect(url_for("index"))

  if request.method == "POST":
    email = (request.form.get("email") or "").strip().lower()
    password = request.form.get("password") or ""
    user = User.query.filter_by(email=email).first()
    if user and user.is_active_user and user.verify_password(password):
      login_user(user)
      next_page = request.args.get("next") or url_for("index")
      return redirect(next_page)
    flash("Invalid email or password.", "error")

  return render_template("login.html")


@app.route("/logout", methods=["GET", "POST"])
@login_required
def logout():
  logout_user()
  flash("You have been signed out.", "info")
  return redirect(url_for("login"))


@app.route("/")
@login_required
def index():
  is_manager = current_user.role == "manager"
  return render_template(
      "index.html",
      user_name=current_user.name,
      user_role=current_user.role,
      can_manage_data=is_manager,
  )


@app.route("/api/overview", methods=["GET"])
@login_required
def overview():
  is_manager = current_user.role == "manager"
  catalog = compute_segment_catalog(seg_df)
  regular_threshold = float(run_meta.get("regular_threshold", 10.0))

  work_df = seg_df.copy()
  work_df["Sales_Value"] = work_df["Annual_Income"] * (work_df["Spending_Score"] / 100.0)
  work_df["Segment_Name"] = work_df["KMeans_Cluster"].map(
      lambda c: catalog.get(int(c), {}).get("name", f"Segment {int(c)}")
  )
  work_df["Segment_Tone"] = work_df["KMeans_Cluster"].map(
      lambda c: catalog.get(int(c), {}).get("tone", "green")
  )
  work_df["Is_Regular"] = work_df["Purchase_Frequency"] >= regular_threshold

  segments_summary = []
  for cid, info in catalog.items():
    sub = work_df[work_df["KMeans_Cluster"] == cid]
    segments_summary.append({
        "cluster": cid,
        "name": info["name"],
        "tone": info["tone"],
        "action": info["action"],
        "count": int(len(sub)),
        "share_pct": round(float(len(sub) / max(1, len(work_df)) * 100), 1),
        "total_sales": round(float(sub["Sales_Value"].sum()), 2),
        "avg_income": round(float(sub["Annual_Income"].mean()), 1),
        "avg_spending": round(float(sub["Spending_Score"].mean()), 1),
        "avg_frequency": round(float(sub["Purchase_Frequency"].mean()), 1),
    })

  cat_grouped = work_df.groupby("Category", as_index=False)["Sales_Value"].sum().sort_values("Sales_Value", ascending=False)
  category_sales = [{"category": str(r["Category"]), "sales": round(float(r["Sales_Value"]), 2)} for _, r in cat_grouped.iterrows()]

  top_customers = [
      {
          "customer_id": str(r["Customer_ID"]),
          "name": str(r["Customer_Name"]),
          "category": str(r["Category"]),
          "sales": round(float(r["Sales_Value"]), 2),
          "frequency": float(r["Purchase_Frequency"]),
      }
      for _, r in work_df.sort_values("Sales_Value", ascending=False).head(10).iterrows()
  ]

  regular_buyers = [
      {
          "customer_id": str(r["Customer_ID"]),
          "name": str(r["Customer_Name"]),
          "contact": str(r["Contact"]) if is_manager else mask_contact(str(r["Contact"])),
          "category": str(r["Category"]),
          "frequency": float(r["Purchase_Frequency"]),
          "spending_score": float(r["Spending_Score"]),
          "segment_name": str(r["Segment_Name"]),
      }
      for _, r in work_df[work_df["Is_Regular"]].sort_values(["Purchase_Frequency", "Sales_Value"], ascending=False).head(12).iterrows()
  ]

  customers_rows = [
      {
          "customer_id": str(r["Customer_ID"]),
          "name": str(r["Customer_Name"]),
          "contact": str(r["Contact"]) if is_manager else mask_contact(str(r["Contact"])),
          "category": str(r["Category"]),
          "annual_income": float(r["Annual_Income"]),
          "spending_score": float(r["Spending_Score"]),
          "purchase_frequency": float(r["Purchase_Frequency"]),
          "sales_value": round(float(r["Sales_Value"]), 2),
          "cluster": int(r["KMeans_Cluster"]),
          "segment_name": str(r["Segment_Name"]),
          "tone": str(r["Segment_Tone"]),
          "dbscan": int(r["DBSCAN_Cluster"]),
          "is_regular": bool(r["Is_Regular"]),
          "recommendation": str(r["Recommendation"]),
      }
      for _, r in work_df.iterrows()
  ]

  categories_list = sorted(work_df["Category"].dropna().unique().astype(str).tolist())

  return jsonify({
      "user": {"name": current_user.name, "role": current_user.role, "can_manage_data": is_manager},
      "kpis": {
          "total_customers": int(len(work_df)),
          "regular_buyers": int(work_df["Is_Regular"].sum()),
          "customer_groups": int(len(segments_summary)),
          "outliers": int((work_df["DBSCAN_Cluster"] == -1).sum()),
          "total_sales": round(float(work_df["Sales_Value"].sum()), 2),
          "avg_spend_score": round(float(work_df["Spending_Score"].mean()), 1),
          "regular_threshold": regular_threshold,
      },
      "segments": segments_summary,
      "category_sales": category_sales,
      "categories": categories_list,
      "band_chart": build_band_breakdown(work_df),
      "top_customers": top_customers,
      "regular_buyers": regular_buyers,
      "customers": customers_rows,
  })


@app.route("/api/upload", methods=["POST"])
@role_required("manager")
def upload_dataset():
  global scaler_km, kmeans_model, seg_df, run_meta
  if "file" not in request.files or request.files["file"].filename == "":
    return jsonify({"error": "Please select a CSV file before clicking Run Segmentation."}), 400

  file = request.files["file"]
  if not file.filename.lower().endswith(".csv"):
    return jsonify({"error": "Invalid file type. Please upload a .csv file."}), 400

  try:
    k_val = int(request.form.get("k", 4))
    eps_val = float(request.form.get("eps", 0.85))
  except ValueError:
    return jsonify({"error": "Groups (k) and Outlier Radius must be valid numbers."}), 400

  UPLOAD_CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
  file.save(UPLOAD_CSV_PATH)

  try:
    preview = pd.read_csv(UPLOAD_CSV_PATH)
    detected = detect_columns(preview)
    run_segmentation(
        PROJECT_ROOT,
        csv_path=UPLOAD_CSV_PATH,
        k=k_val,
        eps=eps_val,
        mapping=detected,
    )
    scaler_km, kmeans_model, seg_df, run_meta = load_state()
  except pd.errors.EmptyDataError:
    return jsonify({"error": "The CSV file appears empty or unreadable."}), 400
  except Exception as exc:
    return jsonify({"error": str(exc)}), 400

  return jsonify({"message": f"Segmented {len(seg_df)} customers successfully."})


@app.route("/api/sample-csv", methods=["GET"])
@role_required("manager")
def sample_csv():
  path = create_sample_shop_csv(SAMPLE_CSV_PATH)
  return send_file(path, as_attachment=True, download_name="sample_shop_customers.csv")


@app.route("/api/download", methods=["GET"])
@role_required("manager")
def download_csv():
  if not SEG_CSV_PATH.exists():
    return jsonify({"error": "Segmented CSV not found yet."}), 404
  return send_file(SEG_CSV_PATH, as_attachment=True, download_name="segmented_customers.csv")


@app.route("/api/predict", methods=["POST"])
@role_required("manager")
def predict():
  payload = request.get_json(silent=True) or {}
  try:
    income = float(payload["annual_income"])
    spending = float(payload["spending_score"])
    frequency = float(payload["purchase_frequency"])
  except (KeyError, TypeError, ValueError):
    return jsonify({"error": "Please enter valid numbers for Income/Spend, Spending Score, and Frequency."}), 400

  catalog = compute_segment_catalog(seg_df)
  raw_input = pd.DataFrame([[income, spending, frequency]], columns=CORE_FEATURES)
  scaled_input = scaler_km.transform(raw_input)
  cid = int(kmeans_model.predict(scaled_input)[0])
  seg_info = catalog.get(
      cid,
      {"cluster": cid, "name": f"Segment {cid}", "tone": "green", "action": "Offer tailored promotions based on visit frequency."},
  )
  is_regular = frequency >= float(run_meta.get("regular_threshold", 10.0))

  return jsonify({
      "cluster": cid,
      "segment_name": seg_info["name"],
      "tone": seg_info["tone"],
      "action": seg_info["action"],
      "is_regular": is_regular,
  })


if __name__ == "__main__":
  app.run(host="127.0.0.1", port=5000, debug=False)