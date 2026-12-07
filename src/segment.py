from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from sklearn.cluster import DBSCAN, KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

CORE_FEATURES = ["Annual_Income", "Spending_Score", "Purchase_Frequency"]


def detect_columns(df: pd.DataFrame) -> dict[str, str | None]:
  """Auto-detect relevant columns from a customer or shop CSV."""
  cols_lower = {c.lower().strip(): c for c in df.columns}

  def find_match(candidates: list[str]) -> str | None:
    for cand in candidates:
      if cand in cols_lower:
        return cols_lower[cand]
    for key, orig in cols_lower.items():
      if any(cand in key for cand in candidates):
        return orig
    return None

  numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()

  income_col = find_match([
      "annual_income",
      "income",
      "salary",
      "monetary",
      "revenue",
      "total_spend",
      "sales",
  ])
  spending_col = find_match(
      ["spending_score", "spending", "spend", "score"]
  )
  frequency_col = find_match([
      "purchase_frequency",
      "frequency",
      "visits",
      "orders",
      "purchases",
      "count",
  ])
  id_col = find_match(["customer_id", "customerid", "id", "code"])
  name_col = find_match(
      ["customer_name", "name", "full_name", "client_name", "buyer"]
  )
  phone_col = find_match(["phone", "mobile", "contact", "email"])
  category_col = find_match(
      ["category", "product", "item", "industry", "state", "city", "area"]
  )
  age_col = find_match(["age", "customer_age"])

  used = {c for c in [income_col, spending_col, frequency_col] if c is not None}
  remaining_num = [c for c in numeric_cols if c not in used]

  if income_col is None and remaining_num:
    income_col = remaining_num.pop(0)
  if spending_col is None and remaining_num:
    spending_col = remaining_num.pop(0)
  if frequency_col is None and remaining_num:
    frequency_col = remaining_num.pop(0)

  return {
      "income_col": income_col,
      "spending_col": spending_col,
      "frequency_col": frequency_col,
      "id_col": id_col,
      "name_col": name_col,
      "phone_col": phone_col,
      "category_col": category_col,
      "age_col": age_col,
  }


def assign_rfm_segment_meta(
    avg_income: float,
    avg_spend: float,
    avg_freq: float,
    inc_q: tuple[float, float],
    spend_q: tuple[float, float],
    freq_q: tuple[float, float],
) -> dict[str, str]:
  """Map cluster averages to RFM-style friendly segment names & actions."""
  high_inc = avg_income >= inc_q[1]
  high_spend = avg_spend >= spend_q[1]
  low_spend = avg_spend <= spend_q[0]
  high_freq = avg_freq >= freq_q[1]
  low_freq = avg_freq <= freq_q[0]

  if high_freq and high_spend and high_inc:
    return {
        "name": "Platinum Customer",
        "tone": "green",
        "action": (
            "Provide VIP priority service, exclusive early access, and referral"
            " rewards."
        ),
    }
  if high_freq and not low_spend:
    return {
        "name": "Very Loyal",
        "tone": "green",
        "action": (
            "Protect retention with loyalty points, refill combos, and repeat"
            " buyer perks."
        ),
    }
  if high_freq and low_spend:
    return {
        "name": "Becoming Loyal",
        "tone": "green",
        "action": (
            "Encourage larger baskets with bundle discounts and high-margin"
            " add-ons."
        ),
    }
  if not low_freq and high_spend:
    return {
        "name": "Potential Customer",
        "tone": "green",
        "action": (
            "Convert into a frequent shopper with follow-up offers and"
            " subscription/combo reminders."
        ),
    }
  if low_freq and not low_spend:
    return {
        "name": "At-Risk",
        "tone": "amber",
        "action": (
            "Send personalized win-back offers and reminders before their visit"
            " gap widens."
        ),
    }
  return {
      "name": "Lost Customer",
      "tone": "red",
      "action": (
          "Run a low-cost re-activation campaign with seasonal discounts or"
          " top-selling items."
      ),
  }


def build_customer_recommendation(
    row: pd.Series, freq_median: float, spend_median: float
) -> str:
  """Generate a clear, shop-friendly recommendation for an individual customer."""
  if int(row["DBSCAN_Cluster"]) == -1:
    return (
        "Outlier pattern: check manually for VIP bulk orders or unusual"
        " transaction data."
    )
  is_regular = float(row["Purchase_Frequency"]) >= freq_median
  is_high_spend = float(row["Spending_Score"]) >= spend_median

  if is_regular and is_high_spend:
    return (
        "Regular & high-value buyer: offer VIP loyalty perks, early stock"
        " alerts, and referral bonuses."
    )
  if is_regular and not is_high_spend:
    return (
        "Buys regularly: suggest combo packs, add-on items, and repeat-order"
        " rewards to raise spend."
    )
  if not is_regular and is_high_spend:
    return (
        "High spend per visit: share new arrivals and bundle deals to increase"
        " visit frequency."
    )
  return (
      "Infrequent & lower spend: send a comeback offer or popular item"
      " reminder."
  )


def create_sample_shop_csv(csv_path: Path) -> Path:
  """Create a realistic sample shop CSV with names, contact, category, and age."""
  csv_path.parent.mkdir(parents=True, exist_ok=True)
  rng = np.random.default_rng(42)
  first_names = [
      "Aarav",
      "Ananya",
      "Rohan",
      "Meera",
      "Karthik",
      "Pooja",
      "Vikram",
      "Sneha",
      "Aditya",
      "Divya",
      "Nikhil",
      "Kavya",
      "Siddharth",
      "Neha",
      "Pranav",
      "Shruti",
  ]
  last_names = [
      "Kulkarni",
      "Deshpande",
      "Rao",
      "Patil",
      "Hegde",
      "Joshi",
      "Nair",
      "Shetty",
      "Sharma",
      "Verma",
      "Iyer",
      "Gowda",
  ]
  categories = [
      "Groceries & Essentials",
      "Apparel & Footwear",
      "Electronics",
      "Home & Kitchen",
      "Personal Care",
  ]

  n = 140
  names = [
      f"{rng.choice(first_names)} {rng.choice(last_names)}" for _ in range(n)
  ]
  df_shop = pd.DataFrame({
      "Customer_ID": [f"SHP-{i + 1:03d}" for i in range(n)],
      "Customer_Name": names,
      "Contact": [f"98{rng.integers(10000000, 99999999)}" for _ in range(n)],
      "Age": rng.integers(19, 68, size=n),
      "Category": rng.choice(categories, size=n),
      "Annual_Income": np.round(rng.normal(66, 24, size=n).clip(20, 145), 1),
      "Spending_Score": np.round(rng.normal(55, 24, size=n).clip(6, 99), 1),
      "Purchase_Frequency": rng.integers(1, 28, size=n),
  })
  df_shop.to_csv(csv_path, index=False)
  return csv_path


def run_segmentation(
    project_root: Path,
    csv_path: Path | None = None,
    k: int = 4,
    eps: float = 0.85,
    min_samples: int = 5,
    mapping: dict[str, str | None] | None = None,
) -> pd.DataFrame:
  """Clean data, fit K-Means + DBSCAN, and persist models & segmented CSV."""
  source_csv = csv_path or (project_root / "data" / "customers.csv")
  if not source_csv.exists():
    create_sample_shop_csv(source_csv)

  models_dir = project_root / "models"
  outputs_dir = project_root / "outputs"
  models_dir.mkdir(parents=True, exist_ok=True)
  outputs_dir.mkdir(parents=True, exist_ok=True)

  raw_df = pd.read_csv(source_csv)
  if raw_df.empty:
    raise ValueError(
        "The uploaded CSV file is empty. Please upload a file with customer"
        " rows."
    )

  detected = detect_columns(raw_df)
  col_map = {**detected, **({k2: v2 for k2, v2 in (mapping or {}).items() if v2})}

  income_src = col_map.get("income_col")
  spending_src = col_map.get("spending_col")
  freq_src = col_map.get("frequency_col")

  missing_cols = [
      name
      for name, col in [
          ("Income / Spend", income_src),
          ("Spending Score", spending_src),
          ("Purchase Frequency", freq_src),
      ]
      if not col or col not in raw_df.columns
  ]
  if missing_cols:
    raise ValueError(
        "Missing required numeric columns for: "
        + ", ".join(missing_cols)
        + ". Available columns: "
        + ", ".join(map(str, raw_df.columns))
    )

  df_clean = pd.DataFrame()
  if col_map.get("id_col") and col_map["id_col"] in raw_df.columns:
    df_clean["Customer_ID"] = raw_df[col_map["id_col"]].fillna("").astype(str)
  else:
    df_clean["Customer_ID"] = [f"CUST-{i + 1:04d}" for i in range(len(raw_df))]

  if col_map.get("name_col") and col_map["name_col"] in raw_df.columns:
    df_clean["Customer_Name"] = (
        raw_df[col_map["name_col"]].fillna("Walk-In Customer").astype(str)
    )
  else:
    df_clean["Customer_Name"] = [
        f"Customer {i + 1}" for i in range(len(raw_df))
    ]

  if col_map.get("phone_col") and col_map["phone_col"] in raw_df.columns:
    df_clean["Contact"] = raw_df[col_map["phone_col"]].fillna("-").astype(str)
  else:
    df_clean["Contact"] = "-"

  if col_map.get("category_col") and col_map["category_col"] in raw_df.columns:
    df_clean["Category"] = (
        raw_df[col_map["category_col"]].fillna("General").astype(str)
    )
  else:
    df_clean["Category"] = "General Store"

  if col_map.get("age_col") and col_map["age_col"] in raw_df.columns:
    df_clean["Age"] = pd.to_numeric(raw_df[col_map["age_col"]], errors="coerce")
  else:
    df_clean["Age"] = np.nan

  df_clean["Annual_Income"] = pd.to_numeric(
      raw_df[income_src], errors="coerce"
  )
  df_clean["Spending_Score"] = pd.to_numeric(
      raw_df[spending_src], errors="coerce"
  )
  df_clean["Purchase_Frequency"] = pd.to_numeric(
      raw_df[freq_src], errors="coerce"
  )

  for col in CORE_FEATURES:
    median_val = df_clean[col].median()
    df_clean[col] = df_clean[col].fillna(
        0.0 if pd.isna(median_val) else median_val
    )

  if len(df_clean) < 2:
    raise ValueError(
        "At least 2 customer rows are required to run clustering segmentation."
    )

  # Clip extreme IQR outliers for K-Means stability while preserving clean data for DBSCAN
  df_kmeans = df_clean.copy()
  for col in CORE_FEATURES:
    q1 = df_kmeans[col].quantile(0.25)
    q3 = df_kmeans[col].quantile(0.75)
    iqr = q3 - q1
    if iqr > 0:
      df_kmeans[col] = df_kmeans[col].clip(
          lower=q1 - 1.5 * iqr, upper=q3 + 1.5 * iqr
      )

  scaler_km = StandardScaler()
  X_km_scaled = scaler_km.fit_transform(df_kmeans[CORE_FEATURES])

  scaler_db = StandardScaler()
  X_db_scaled = scaler_db.fit_transform(df_clean[CORE_FEATURES])

  effective_k = min(max(2, int(k)), len(df_clean))
  kmeans_model = KMeans(n_clusters=effective_k, random_state=42, n_init=10)
  km_labels = kmeans_model.fit_predict(X_km_scaled)

  db_labels = DBSCAN(
      eps=float(eps), min_samples=min(int(min_samples), len(df_clean))
  ).fit_predict(X_db_scaled)

  df_clean["KMeans_Cluster"] = km_labels
  df_clean["DBSCAN_Cluster"] = db_labels

  freq_med = float(df_clean["Purchase_Frequency"].median())
  spend_med = float(df_clean["Spending_Score"].median())
  df_clean["Is_Regular_Buyer"] = df_clean["Purchase_Frequency"] >= freq_med
  df_clean["Recommendation"] = [
      build_customer_recommendation(r, freq_med, spend_med)
      for _, r in df_clean.iterrows()
  ]

  sil_score = None
  if len(set(km_labels)) >= 2 and len(df_clean) > effective_k:
    sil_score = round(float(silhouette_score(X_km_scaled, km_labels)), 4)

  joblib.dump(scaler_km, models_dir / "scaler_km.joblib")
  joblib.dump(kmeans_model, models_dir / "kmeans_model.joblib")
  df_clean.to_csv(outputs_dir / "segmented_customers.csv", index=False)

  joblib.dump(
      {
          "silhouette_score": sil_score,
          "k": effective_k,
          "regular_threshold": round(freq_med, 1),
      },
      models_dir / "run_meta.joblib",
  )
  return df_clean


if __name__ == "__main__":
  root = Path(__file__).resolve().parent.parent
  out = run_segmentation(root)
  print("Segmentation saved. Rows:", len(out))