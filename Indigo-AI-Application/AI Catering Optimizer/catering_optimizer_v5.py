
"""
INDIGO 6E CATERING INTELLIGENCE V5
=================================
Historical, simulated airline catering analytics.

Uses the actual 113-column catering Parquet schema.

Features:
- Flight-level catering-fact explorer
- Passenger and service segmentation
- Pre-booked, onboard and complimentary meal analytics
- Catering revenue, costs, contribution and waste
- Station, route and caterer benchmarking
- Chronological demand forecasting
- Random Forest versus historical-median baseline
- Validation-calibrated onboard demand envelopes
- Data reconciliation and simulation governance

No live airline connections.
No automated catering orders.
No source-file modification.
"""

from pathlib import Path
from functools import lru_cache, wraps
from threading import RLock

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from flask import jsonify, request, Response

ROOT = Path(__file__).resolve().parent

SOURCE = (
    ROOT / "Fact_Catering_Enhanced_IndiGo_Realistic.parquet"
)

# Actual columns supplied by the user's
# original 113-column CSV/Parquet schema.

TEXT_FIELDS = [
    "Catering_Fact_Key",
    "Operation_Key",
    "Flight_Number",
    "Airport_IATA",
    "Caterer_Name",
    "Synthetic_Flag",
    "Origin_IATA",
    "Destination_IATA",
    "Route_Group",
    "Route_Scenario_Flag",
    "Aircraft_Model",
    "Meal_Entitlement_Type",
    "Meal_Category_Primary",
    "Catering_Loading_Airport_IATA",
    "Catering_Loading_City",
    "Meal_Window_Type",
    "Primary_Meal_Item",
    "Primary_Meal_Category",
    "Paid_Menu_Item_Description",
    "Prebooked_Meal_Item_Description",
    "IndiGoStretch_Meal_Item_Name",
    "Special_Dietary_Preference_Type",
    "Inflight_Service_Window_Tier",
    "Menu_Price_Source_Flag",
    "Published_Menu_Price_Verified_Flag",
    "Meal_Counts_Reconcile_Flag",
    "Passenger_Count_Reconcile_Flag",
    "Hot_Food_And_Hot_Beverage_Permitted_Flag",
    "IndiGoStretch_Offered_Flag",
    "Selected_Long_Haul_Meal_Service_Flag"
]

NUMBER_FIELDS = [
    "Meals_Loaded",
    "Meals_Sold",
    "Meals_Wasted",
    "Unsold_Meals",
    "Passenger_Count",
    "Passengers_IndiGoStretch",
    "Passengers_UpFront",
    "Passengers_Flexi_Plus",
    "Complimentary_Meals_Eligible",
    "Complimentary_Meals_Served",
    "Prebooked_Paid_Meals_Served",
    "Onboard_Meals_Sold",
    "Special_Dietary_Prebooked_Count",
    "Prebooked_Meal_Revenue_INR",
    "Onboard_Meal_Revenue_INR",
    "Meal_Revenue_INR",
    "Meal_Procurement_Cost_INR",
    "Net_Catering_Cost_INR",
    "Total_Catering_Contribution_INR",
    "Meal_Waste_Cost_INR",
    "Food_Waste_CO2e_Emissions_KG",
    "Catering_Uplift_Weight_KG",
    "Galley_Cart_Count_Loaded",
    "Flight_Distance_KM",
    "Flight_Duration_Minutes",
    "Catering_Ancillary_Yield_Per_Pax_INR"
]

MODEL_CATEGORIES = [
    "Catering_Loading_Airport_IATA",
    "Route_Group",
    "Aircraft_Model",
    "Meal_Window_Type",
    "Meal_Entitlement_Type",
    "Origin_IATA",
    "Destination_IATA"
]

# One shared lock across all expensive catering initializers. Unlike lru_cache
# alone, this prevents simultaneous cold requests from building duplicate frames.
_CATERING_INIT_LOCK = RLock()


def singleflight_cache(maxsize=1):
    def decorate(func):
        cached = lru_cache(maxsize=maxsize)(func)
        @wraps(func)
        def wrapper(*args, **kwargs):
            with _CATERING_INIT_LOCK:
                return cached(*args, **kwargs)
        wrapper.cache_clear = cached.cache_clear
        wrapper.cache_info = cached.cache_info
        return wrapper
    return decorate


def compact_text(series):
    normalized = text_column(series)
    # Keep high-cardinality IDs as strings; compress repeated descriptions.
    if normalized.nunique(dropna=False) <= max(1, len(normalized) // 5):
        return normalized.astype("category")
    return normalized


def available_schema():
    if not SOURCE.is_file():
        raise FileNotFoundError(
            f"Catering Parquet file not found: {SOURCE}"
        )

    parquet = pq.ParquetFile(SOURCE)

    columns = list(parquet.schema_arrow.names)

    required = [
        "Flight_Date",
        "Catering_Fact_Key",
        "Flight_Number",
        "Meals_Loaded",
        "Meals_Sold",
        "Meals_Wasted",
        "Onboard_Meals_Sold",
        "Prebooked_Paid_Meals_Served",
        "Complimentary_Meals_Served"
    ]

    missing = [
        c for c in required if c not in columns
    ]

    if missing:
        raise ValueError(
            "Required V5 columns missing: "
            + ", ".join(missing)
        )

    return {
        "source_rows": parquet.metadata.num_rows,
        "column_count": len(columns),
        "columns": columns
    }

def text_column(series):
    return (
        series.astype("string")
        .fillna("UNSPECIFIED")
        .str.strip()
        .replace("", "UNSPECIFIED")
        .astype(str)
    )

def flag_true(series):
    return (
        series.astype("string")
        .str.upper()
        .str.strip()
        .isin(["TRUE", "YES", "Y", "1", "T"])
    )

def number(value):
    if pd.isna(value):
        return None

    if isinstance(value, (np.integer, int)):
        return int(value)

    if isinstance(value, (np.floating, float)):
        return float(value)

    return value

def safe_record(row, columns):
    result = {}

    for col in columns:
        value = row[col]

        if isinstance(value, pd.Timestamp):
            value = value.strftime("%Y-%m-%d")
        else:
            value = number(value)

        result[col] = value

    return result

@singleflight_cache(maxsize=1)
def data():
    metadata = available_schema()

    requested = (
        ["Flight_Date"]
        + TEXT_FIELDS
        + NUMBER_FIELDS
    )

    selected = [
        col for col in requested
        if col in metadata["columns"]
    ]

    df = pd.read_parquet(
        SOURCE, columns=selected
    )

    for col in TEXT_FIELDS:
        if col in df:
            df[col] = compact_text(df[col])
        else:
            df[col] = pd.Categorical.from_codes(
                np.zeros(len(df), dtype=np.int8), ["UNSPECIFIED"]
            )

    for col in NUMBER_FIELDS:
        if col in df:
            df[col] = pd.to_numeric(
                df[col], errors="coerce"
            )
        else:
            df[col] = np.nan

    df["Flight_Date"] = pd.to_datetime(
        df["Flight_Date"],
        errors="coerce"
    ).dt.normalize()

    invalid = (
        df["Flight_Date"].isna()
        | df["Meals_Loaded"].isna()
        | df["Meals_Sold"].isna()
        | (df["Meals_Loaded"] < 0)
        | (df["Meals_Sold"] < 0)
    )

    invalid_count = int(invalid.sum())

    if invalid_count:
        df = df.loc[~invalid]
    del invalid

    if df.empty:
        raise ValueError(
            "No usable catering records."
        )

    df["unsold_proxy"] = (
        df["Meals_Loaded"]
        - df["Meals_Sold"]
    ).clip(lower=0)

    df["sellthrough"] = (
        100 * df["Meals_Sold"]
        / df["Meals_Loaded"].replace(0, np.nan)
    )

    df["waste_rate"] = (
        100 * df["Meals_Wasted"]
        / df["Meals_Loaded"].replace(0, np.nan)
    )

    df["onboard_per_100_pax"] = (
        100 * df["Onboard_Meals_Sold"]
        / df["Passenger_Count"].replace(0, np.nan)
    )

    df["revenue_per_pax"] = (
        df["Meal_Revenue_INR"]
        / df["Passenger_Count"].replace(0, np.nan)
    )

    df["recorded_service_meals"] = (
        df["Prebooked_Paid_Meals_Served"].fillna(0)
        + df["Onboard_Meals_Sold"].fillna(0)
        + df["Complimentary_Meals_Served"].fillna(0)
    )

    df["service_type"] = pd.Categorical(np.select(
        [
            (df["Onboard_Meals_Sold"].fillna(0) == 0)
            & (df["Complimentary_Meals_Served"].fillna(0) > 0),

            (df["Onboard_Meals_Sold"].fillna(0) == 0)
            & (df["Prebooked_Paid_Meals_Served"].fillna(0) > 0),

            (df["Onboard_Meals_Sold"].fillna(0) == 0)
        ],
        [
            "COMPLIMENTARY_SERVICE",
            "PREBOOK_ONLY_SERVICE",
            "NO_RECORDED_ONBOARD_SALES"
        ],
        default="ONBOARD_SALES_RECORDED"
    ))

    df["possible_quantity_issue"] = (
        df["Meals_Sold"] > df["Meals_Loaded"]
    )

    df["synthetic"] = flag_true(
        df["Synthetic_Flag"]
    )

    df = df.sort_values(
        ["Flight_Date", "Catering_Fact_Key"],
        ascending=[False, True], ignore_index=True
    )

    metadata["invalid_count"] = invalid_count

    metadata["duplicate_fact_keys"] = int(
        df["Catering_Fact_Key"].duplicated().sum()
    )

    metadata["unique_operations"] = int(
        df["Operation_Key"].nunique()
    )

    return metadata, df

def wape(y, p):
    actual = np.asarray(y, dtype=float)
    predicted = np.asarray(p, dtype=float)

    return round(
        100 * np.abs(actual - predicted).sum()
        / max(1.0, abs(actual).sum()),
        2
    )

def metrics(y, p):
    actual = np.asarray(y, dtype=float)
    predicted = np.asarray(p, dtype=float)

    return {
        "wape": wape(actual, predicted),
        "mae": round(
            float(np.mean(abs(actual - predicted))),
            3
        ),
        "bias": round(
            float(np.mean(predicted - actual)),
            3
        )
    }

def baseline(train, target):
    target = target.reset_index(drop=True)

    result = pd.Series(
        np.nan,
        index=target.index,
        dtype=float
    )

    tiers = [
        [
            "Catering_Loading_Airport_IATA",
            "Route_Group",
            "Meal_Window_Type"
        ],
        [
            "Catering_Loading_Airport_IATA",
            "Route_Group"
        ],
        ["Route_Group", "Meal_Window_Type"],
        ["Catering_Loading_Airport_IATA"],
        ["Route_Group"]
    ]

    for keys in tiers:
        values = train.groupby(
            keys, observed=True
        )["Onboard_Meals_Sold"].median()

        if len(keys) == 1:
            index = pd.Index(target[keys[0]])
        else:
            index = pd.MultiIndex.from_frame(
                target[keys]
            )

        predicted = values.reindex(
            index
        ).to_numpy(dtype=float)

        result = result.fillna(
            pd.Series(
                predicted, index=target.index
            )
        )

    global_median = float(
        train["Onboard_Meals_Sold"].median()
    )

    return result.fillna(
        global_median
    ).clip(lower=0).to_numpy()

def features(df):
    x = df[MODEL_CATEGORIES].copy()

    for col in MODEL_CATEGORIES:
        x[col] = x[col].astype("string").fillna(
            "UNSPECIFIED"
        ).astype(str)

    x["month"] = df["Flight_Date"].dt.month.astype(np.float32)
    x["weekday"] = df["Flight_Date"].dt.dayofweek.astype(np.float32)
    x["day_of_year"] = df["Flight_Date"].dt.dayofyear.astype(np.float32)

    # Route distance is available before departure
    # in principle. Actual flown passenger counts,
    # sales, revenue and meal uptake are excluded
    # to avoid target leakage.
    x["route_distance"] = (
        df["Flight_Distance_KM"]
        .fillna(0)
        .clip(lower=0).astype(np.float32)
    )

    return x

# Columns needed by model, historical recommendation table and its search.
FORECAST_COLUMNS = list(dict.fromkeys(MODEL_CATEGORIES + [
    "Flight_Date", "Flight_Distance_KM", "Onboard_Meals_Sold",
    "Flight_Number", "Caterer_Name", "Primary_Meal_Item", "Catering_Fact_Key",
    "service_type", "possible_quantity_issue",
]))

@singleflight_cache(maxsize=1)
def forecast_analysis():
    # Deliberate offline training: never fit a model inside a web request.
    from catering_model_store import load_bundle
    return load_bundle(SOURCE)["evaluation"]

@singleflight_cache(maxsize=1)
def onboard_scenario(percentile=0.90):
    m = forecast_analysis()

    val = m["validation"]
    test = m["test"].copy()

    percentile = float(percentile)

    percentile = max(
        0.85,
        min(0.98, percentile)
    )

    global_buffer = float(
        val["underforecast_ratio"].quantile(percentile)
    )

    peers = (
        val.groupby([
            "Catering_Loading_Airport_IATA",
            "Route_Group"
        ], observed=True)["underforecast_ratio"]
        .agg(
            count="size",
            quantile=lambda x: x.quantile(percentile)
        )
        .reset_index()
    )

    test = test.merge(
        peers,
        on=[
            "Catering_Loading_Airport_IATA",
            "Route_Group"
        ],
        how="left",
        validate="many_to_one"
    )

    peer_count = test["count"].fillna(0)

    local = test["quantile"].fillna(
        global_buffer
    )

    ratio = np.where(
        peer_count >= 30,
        0.7 * local + 0.3 * global_buffer,
        global_buffer
    )

    # Explicit historical modeling guardrail.
    # It is NOT a physical aircraft capacity.
    ratio = np.clip(ratio, 0, 0.25)

    test["planning_buffer_pct"] = (
        ratio * 100
    )

    test["onboard_envelope"] = np.ceil(
        np.maximum(
            0,
            test["forecast"] * (1 + ratio)
        )
    )

    test["observed_sales_covered"] = (
        test["Onboard_Meals_Sold"]
        <= test["onboard_envelope"]
    )

    test["planning_status"] = np.select(
        [
            test["service_type"] == "COMPLIMENTARY_SERVICE",
            test["service_type"] == "PREBOOK_ONLY_SERVICE",
            test["service_type"] == "NO_RECORDED_ONBOARD_SALES",
            test["possible_quantity_issue"]
        ],
        [
            "INCLUDED_MEAL_SERVICE",
            "PREBOOK_SERVICE_REVIEW",
            "ZERO_ONBOARD_SALES_REVIEW",
            "DATA_QUALITY_REVIEW"
        ],
        default="ONBOARD_DEMAND_SCENARIO"
    )

    # The envelope covers only potential onboard
    # purchases, not paid pre-orders, complimentary
    # entitlements or an authorized total uplift.

    return test

@singleflight_cache(maxsize=1)
def prior_history_data():
    from historical_demand_history import build_history
    return build_history(data()[1])

@singleflight_cache(maxsize=1)
def prior_history_scenario(percentile):
    from historical_demand_history import scenario
    return scenario(prior_history_data(), percentile)

def group_summary(df, key, limit=20):
    group = (
        df.groupby(
            key, observed=True, dropna=False
        )
        .agg(
            records=("Catering_Fact_Key", "size"),
            loaded=("Meals_Loaded", "sum"),
            sold=("Meals_Sold", "sum"),
            wasted=("Meals_Wasted", "sum"),
            onboard=("Onboard_Meals_Sold", "sum"),
            complimentary=(
                "Complimentary_Meals_Served", "sum"
            ),
            prebooked=(
                "Prebooked_Paid_Meals_Served", "sum"
            ),
            revenue=("Meal_Revenue_INR", "sum"),
            contribution=(
                "Total_Catering_Contribution_INR", "sum"
            ),
            waste_cost=("Meal_Waste_Cost_INR", "sum")
        )
        .reset_index()
    )

    # Align contribution with Power BI:
    # deduct recorded meal waste cost.
    group["contribution"] = (
        group["contribution"] - group["waste_cost"]
    )

    group["sellthrough"] = (
        100 * group["sold"]
        / group["loaded"].replace(0, np.nan)
    ).fillna(0)

    group["waste_pct"] = (
        100 * group["wasted"]
        / group["loaded"].replace(0, np.nan)
    ).fillna(0)

    group = group.sort_values(
        "loaded", ascending=False
    ).head(limit)

    return [
        safe_record(row, group.columns)
        for _, row in group.iterrows()
    ]

def monthly_summary(df):
    g = (
        df.groupby(df["Flight_Date"].dt.strftime("%Y-%m").rename("month"))
        .agg(
            loaded=("Meals_Loaded", "sum"),
            sold=("Meals_Sold", "sum"),
            wasted=("Meals_Wasted", "sum"),
            revenue=("Meal_Revenue_INR", "sum"),
            contribution=(
                "Total_Catering_Contribution_INR", "sum"
            )
        )
        .reset_index()
    )

    return [
        safe_record(row, g.columns)
        for _, row in g.iterrows()
    ]

def governance(df):
    counts = {}

    for col in (
        "Meal_Counts_Reconcile_Flag",
        "Passenger_Count_Reconcile_Flag",
        "Menu_Price_Source_Flag",
        "Published_Menu_Price_Verified_Flag",
        "Synthetic_Flag"
    ):
        counts[col] = (
            df[col]
            .value_counts(dropna=False)
            .head(8)
            .to_dict()
        )

    included = int(
        (
            df["service_type"]
            == "COMPLIMENTARY_SERVICE"
        ).sum()
    )

    zero_sales = int(
        (
            df["service_type"]
            == "NO_RECORDED_ONBOARD_SALES"
        ).sum()
    )

    return {
        "synthetic_flagged_records": int(
            df["synthetic"].sum()
        ),
        "sold_exceeds_loaded": int(
            df["possible_quantity_issue"].sum()
        ),
        "included_only_records": included,
        "unexplained_no_onboard_sales": zero_sales,
        "flag_distributions": counts
    }

RECORD_COLS = [
    "Catering_Fact_Key",
    "Operation_Key",
    "Flight_Date",
    "Flight_Number",
    "Origin_IATA",
    "Destination_IATA",
    "Catering_Loading_Airport_IATA",
    "Caterer_Name",
    "Route_Group",
    "Aircraft_Model",
    "Passenger_Count",
    "Meal_Entitlement_Type",
    "Meals_Loaded",
    "Meals_Sold",
    "Meals_Wasted",
    "Prebooked_Paid_Meals_Served",
    "Onboard_Meals_Sold",
    "Complimentary_Meals_Served",
    "Primary_Meal_Item",
    "Meal_Category_Primary",
    "Meal_Revenue_INR",
    "Total_Catering_Contribution_INR",
    "Meal_Waste_Cost_INR",
    "Catering_Uplift_Weight_KG",
    "Galley_Cart_Count_Loaded",
    "service_type"
]

def filter_rows(df, q, station, route):
    if station:
        df = df.loc[
            df["Catering_Loading_Airport_IATA"]
            == station
        ]

    if route:
        df = df.loc[
            df["Route_Group"] == route
        ]

    if q:
        q = q.lower()

        cols = [
            "Flight_Number",
            "Origin_IATA",
            "Destination_IATA",
            "Caterer_Name",
            "Primary_Meal_Item",
            "Catering_Fact_Key"
        ]

        mask = pd.Series(
            False, index=df.index
        )

        for col in cols:
            mask = mask | (
                df[col].str.lower()
                .str.contains(q, regex=False)
            )

        df = df.loc[mask]

    return df

HTML = r"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport"
content="width=device-width,initial-scale=1">
<title>6E Catering Intelligence V5</title>
<style>
*{box-sizing:border-box}
body{
 margin:0;background:#f4f7fc;
 color:#172a4a;
 font:13px "Segoe UI",Arial,sans-serif;
 padding:20px
}
h1{font-size:24px;margin:0 0 7px}
h2{font-size:17px;margin:0 0 12px}
p{color:#697a94;line-height:1.6}
.header{
 background:linear-gradient(110deg,#0a255e,#235cc9);
 color:white;padding:25px;border-radius:16px
}
.header h1{color:white}
.header p{color:#dce7ff}
.stats{
 display:grid;grid-template-columns:
 repeat(auto-fit,minmax(155px,1fr));
 gap:11px;margin:16px 0
}
.stat,.panel{
 border:1px solid #e1e8f3;
 background:white;border-radius:13px;padding:16px
}
.stat span{
 color:#78879c;font-size:11px;
 display:block;min-height:28px
}
.stat b{
 font-size:23px;display:block;margin-top:6px
}
.tabs{
 display:flex;gap:7px;flex-wrap:wrap;margin:18px 0
}
button,select,input{
 font:inherit;padding:10px;border-radius:8px;
 border:1px solid #d7e1f0;background:white
}
button{cursor:pointer;font-weight:650}
button.active,.primary{
 background:#2456bd;color:white;
 border-color:#2456bd
}
.pane{display:none}
.pane.active{display:block}
.grid{
 display:grid;grid-template-columns:1fr 1fr;
 gap:14px;align-items:start
}
.panel{margin-bottom:14px}
.scroll{overflow:auto;max-height:530px}
table{border-collapse:collapse;width:100%;font-size:12px}
th,td{
 padding:10px 12px;text-align:left;
 border-bottom:1px solid #e9edf6;
 vertical-align:top
}
th{
 background:#eff3fa;position:sticky;top:0;
 color:#536b8d;white-space:nowrap
}
td{white-space:nowrap}
td.wrap{white-space:normal;min-width:220px}
.toolbar{
 display:flex;flex-wrap:wrap;align-items:center;
 gap:10px;margin:12px 0
}
input{min-width:190px;flex:1}
.note{
 background:#fff6e5;color:#785621;
 padding:13px;border-radius:10px;
 line-height:1.6;margin:13px 0
}
.muted{color:#70809a}
.tag{
 font-size:10px;border-radius:7px;
 padding:5px 7px;background:#e8efff;
 color:#2455a2;font-weight:700
}
.warning{background:#fff0df;color:#92520d}
#trend{
 display:flex;gap:7px;overflow-x:auto;
 align-items:flex-end;height:210px
}
.month{min-width:47px;flex:1;text-align:center}
.pair{
 display:flex;gap:2px;height:175px;
 align-items:flex-end
}
.bar{flex:1;border-radius:3px 3px 0 0}
.blue{background:#2b58bb}
.teal{background:#38a693}
.month small{font-size:9px;color:#6f7e97}
.summaryline{
 display:flex;gap:15px;flex-wrap:wrap;
 color:#5c6c87;font-size:12px
}
.details{
 background:white;border:1px solid #d9e2f0;
 border-radius:12px;padding:15px;margin:14px 0
}
.detailgrid{
 display:grid;grid-template-columns:
 repeat(auto-fit,minmax(185px,1fr));gap:9px
}
.detailgrid div{
 padding:10px;background:#f5f7fc;
 border-radius:8px;overflow-wrap:anywhere
}
.detailgrid small{display:block;color:#7e8ba0}
@media(max-width:850px){
 .grid{grid-template-columns:1fr}
}
</style>
</head>
<body>

<div class="stats">
 <div class="stat"><span>Meals loaded</span>
  <b id="kloaded">—</b></div>
 <div class="stat"><span>Meals sold</span>
  <b id="ksold">—</b></div>
 <div class="stat"><span>Complimentary meals served</span>
  <b id="kcomp">—</b></div>
 <div class="stat"><span>Onboard meals sold</span>
  <b id="konboard">—</b></div>
 <div class="stat"><span>Recorded waste</span>
  <b id="kwaste">—</b></div>
 <div class="stat"><span>Meal Revenue</span>
  <b id="krevenue">—</b></div>
 <div class="stat"><span>Net Revenue</span>
  <b id="kcontribution">—</b></div>
</div>

<div class="tabs">
 <button class="active" data-tab="future">
  AI Demand Planner
 </button>
 <button data-tab="performance">
  Performance Cockpit
 </button>
 <button data-tab="commercial">
  Commercial & Suppliers
 </button>
 <button data-tab="flights">
  Flight Catering Explorer
 </button>
 <button data-tab="businessimpactv3">Inventory &amp; Business Impact</button>
 <button data-tab="forecast">
  Historical Demand Analysis
 </button>
 
</div>

<div class="pane" id="pane-businessimpactv3"><iframe id="businessimpactv3frame" title="Inventory & Business Impact" style="width:100%;height:1800px;border:0;border-radius:14px"></iframe></div>

<div class="pane active" id="pane-future">
 <iframe
  src="/catering-future"
  title="Future Flight Demand Forecast"
  loading="lazy"
  style="
   width:100%;
   height:1350px;
   border:0;
   border-radius:14px;
   background:#f4f7fc;
  ">
 </iframe>
</div>

<div class="pane" id="pane-performance">
 <div class="panel"><h2>Monthly meal uplift and sales</h2><p><span style="color:#2b58bb">■ Loaded</span> &nbsp; <span style="color:#38a693">■ Sold</span></p><div id="trend"></div></div>
 <div class="grid">
  <div class="panel"><h2>Station performance</h2><div class="scroll"><table><thead><tr><th>Station</th><th>Loaded</th><th>Sold</th><th>Waste %</th><th>Contribution</th></tr></thead><tbody id="stations"></tbody></table></div></div>
  <div class="panel"><h2>Route performance</h2><div class="scroll"><table><thead><tr><th>Route group</th><th>Loaded</th><th>Onboard sold</th><th>Waste %</th></tr></thead><tbody id="routes"></tbody></table></div></div>
 </div>
 <div class="panel"><h2>Meal service breakdown</h2><div id="service"></div></div>
</div>
<div class="pane" id="pane-commercial">
 <div class="panel"><h2>Supplier performance</h2><p id="commercialText"></p><div class="scroll"><table><thead><tr><th>Caterer</th><th>Loaded</th><th>Waste %</th><th>Contribution</th></tr></thead><tbody id="caterers"></tbody></table></div></div>
</div>
<div class="pane" id="pane-flights">
 <div class="panel"><h2>Flight Catering Explorer</h2>
 <div class="toolbar"><input id="flightsearch" placeholder="Search flight number, airport, caterer or item"><button id="findflights" class="primary">Search</button></div>
 <p id="flightError" role="status" class="muted"></p>
 <div class="scroll"><table><thead><tr><th>Date</th><th>Flight</th><th>Route</th><th>Station</th><th>Caterer</th><th>Passengers</th><th>Loaded</th><th>Sold</th><th>Waste</th><th>Details</th></tr></thead><tbody id="flightrows"></tbody></table></div>
 <div class="toolbar"><span id="flightpage"></span><button id="flightprev">Previous</button><button id="flightnext">Next</button></div>
 </div><div id="flightdetails" class="details" hidden></div>
</div>
<div class="pane" id="pane-forecast">
 <div class="panel"><h2>Historical Demand Analysis</h2>
 <div class="toolbar"><select id="historyview" aria-label="Historical record view"><option value="all" selected>All historical records</option><option value="test">V1 held-out test</option></select><input id="forecastsearch" placeholder="Search flight, airport, caterer or item"><label for="percentile">Planning buffer</label><select id="percentile"><option value="0.85">85th</option><option value="0.90" selected>90th</option><option value="0.95">95th</option><option value="0.98">98th</option></select><button id="forecastapply" class="primary">Apply</button></div>
 <p id="scenarioSummary" class="muted" role="status"></p>
 
 <div class="scroll"><table><thead><tr><th>Date</th><th>Flight</th><th>Station</th><th>Route group</th><th>Actual onboard</th><th id="historyforecastlabel">Prior-history forecast</th><th>Suggested onboard meals</th><th>Extra meal allowance (%)</th></tr></thead><tbody id="forecastrows"></tbody></table></div>
 <div class="toolbar"><span id="forecastpage"></span><button id="forecastprev">Previous</button><button id="forecastnext">Next</button></div>
 </div>
</div>
<p id="overviewError" role="status" class="muted"></p>


<script>
const $=id=>document.getElementById(id);
const fmt=v=>Number(v||0).toLocaleString("en-IN",{
 maximumFractionDigits:1
});
const money=v=>{
 const n=Number(v||0);
 return "₹"+(Math.abs(n)>=10000000
 ?(n/10000000).toFixed(2)+" Cr"
 :(Math.abs(n)>=100000
 ?(n/100000).toFixed(2)+" L"
 :fmt(n)));
};
const esc=v=>String(v??"—")
 .replace(/&/g,"&amp;")
 .replace(/</g,"&lt;")
 .replace(/>/g,"&gt;")
 .replace(/"/g,"&quot;");

let flightPage=1,forecastPage=1;
let flightPages=1,forecastPages=1;
let flightsLoaded=false,forecastLoaded=false;
let flightsBusy=false,forecastBusy=false;

async function api(path){
 const res=await fetch(path);
 const body=await res.json();
 if(!res.ok)throw Error(body.error||"Request failed");
 return body;
}

document.querySelectorAll("[data-tab]").forEach(button=>{
 button.onclick=()=>{
  const name=button.dataset.tab;

  document.querySelectorAll("[data-tab]").forEach(x=>
   x.classList.toggle("active",x===button)
  );

  document.querySelectorAll(".pane").forEach(x=>
   x.classList.toggle("active",
    x.id==="pane-"+name)
  );
  if(name==="businessimpactv3" && !$("businessimpactv3frame").getAttribute("src")) $("businessimpactv3frame").src="/catering-business-impact-v3";
  if(name==="flights" && !flightsLoaded) requestFlights();
  if(name==="forecast" && !forecastLoaded) requestForecast();
 };
});

function renderRows(id,rows,build,columns=12){
 $(id).innerHTML=rows.map(build).join("")||
 `<tr><td colspan="${columns}">No records</td></tr>`;
}

function renderTrend(months){
 const peak=Math.max(1,...months.map(x=>x.loaded));

 $("trend").innerHTML=months.map(x=>{
  const a=170*x.loaded/peak;
  const b=170*x.sold/peak;
  return `
   <div class="month">
    <div class="pair">
     <div class="bar blue" style="height:${a}px"></div>
     <div class="bar teal" style="height:${b}px"></div>
    </div>
    <small>${esc(x.month)}</small>
   </div>`;
 }).join("");
}

async function overview(){
 const d=await api("/api/catering/overview");
 const s=d.summary;

 $("kloaded").textContent=fmt(s.loaded);
 $("ksold").textContent=fmt(s.sold);
 $("kcomp").textContent=fmt(s.complimentary);
 $("konboard").textContent=fmt(s.onboard);
 $("kwaste").textContent=fmt(s.wasted);
 $("krevenue").textContent=money(s.revenue);
 $("kcontribution").textContent=money(s.contribution);


 renderTrend(d.monthly);

 renderRows("stations",d.stations,x=>`
  <tr><td>${esc(x.Catering_Loading_Airport_IATA)}</td>
  <td>${fmt(x.loaded)}</td><td>${fmt(x.sold)}</td>
  <td>${fmt(x.waste_pct)}%</td>
  <td>${money(x.contribution)}</td></tr>
 `);

 renderRows("routes",d.routes,x=>`
  <tr><td>${esc(x.Route_Group)}</td>
  <td>${fmt(x.loaded)}</td>
  <td>${fmt(x.onboard)}</td>
  <td>${fmt(x.waste_pct)}%</td></tr>
 `);

 renderRows("caterers",d.caterers,x=>`
  <tr><td>${esc(x.Caterer_Name)}</td>
  <td>${fmt(x.loaded)}</td>
  <td>${fmt(x.waste_pct)}%</td>
  <td>${money(x.contribution)}</td></tr>
 `);

 $("service").innerHTML=`
  <p><b>Paid pre-book meals served:</b>
   ${fmt(s.prebooked)}</p>
  <p><b>Onboard purchases recorded:</b>
   ${fmt(s.onboard)}</p>
  <p><b>Complimentary meals served:</b>
   ${fmt(s.complimentary)}</p>
  <p><b>Passenger records summed:</b>
   ${fmt(s.passengers)}</p>
  <p><b>Recorded waste cost:</b>
   ${money(s.waste_cost)}</p>
  <p><b>Modelled food-waste CO₂e:</b>
   ${fmt(s.co2e)} kg</p>`;

 $("commercialText").textContent=
  "This section compares recorded catering facts, "+
  "not audited financial results. Catering revenues, "+
  "contribution and supplier costs originate from "+
  "the dataset's modelled commercial assumptions. "+
  "Primary menu categories describe records; they "+
  "do not provide full SKU-by-SKU uplift quantities.";




}

async function loadFlights(){
 const p=new URLSearchParams({
  page:String(flightPage),
  q:$("flightsearch").value.trim()
 });

 const d=await api("/api/catering/flights?"+p);
 flightPages=Math.max(1,Math.ceil(d.total/30));

 renderRows("flightrows",d.items,x=>`
  <tr>
   <td>${esc(x.Flight_Date)}</td>
   <td><b>${esc(x.Flight_Number)}</b></td>
   <td>${esc(x.Origin_IATA)} →
       ${esc(x.Destination_IATA)}</td>
   <td>${esc(x.Catering_Loading_Airport_IATA)}</td>
   <td>${esc(x.Caterer_Name)}</td>
   <td>${fmt(x.Passenger_Count)}</td>
   <td>${fmt(x.Meals_Loaded)}</td>
   <td>${fmt(x.Meals_Sold)}</td>
   <td>${fmt(x.Meals_Wasted)}</td>
   <td><button data-id="${esc(x.Catering_Fact_Key)}"
       class="inspect">Inspect</button></td>
  </tr>
 `);

 document.querySelectorAll(".inspect").forEach(b=>{
  b.onclick=()=>inspect(b.dataset.id);
 });

 $("flightpage").textContent=
  "Page "+flightPage+" / "+flightPages+
  " · "+fmt(d.total)+" records";

 $("flightprev").disabled=flightPage<=1;
 $("flightnext").disabled=flightPage>=flightPages;
}

async function inspect(id){
 try{
  const p=new URLSearchParams({id});
  const d=await api("/api/catering/record?"+p);

  const hiddenFields=new Set([
   "Catering_Fact_Key", "Meal_Category_Primary", "Operation_Key",
   "Primary_Meal_Item", "service_type"
  ]);
  $("flightdetails").hidden=false;

  $("flightdetails").innerHTML=`
   <h2>Flight Catering Record</h2>
   <div class="detailgrid">
    ${Object.entries(d.record).filter(([key])=>!hiddenFields.has(key)).map(([key,value])=>`
     <div><small>${esc(key.replaceAll("_"," "))}</small>
      <b>${esc(value)}</b>
     </div>
    `).join("")}
   </div>`;

  $("flightdetails").scrollIntoView({
   behavior:"smooth",block:"nearest"
  });

 }catch(e){
  alert(e.message);
 }
}

async function loadForecast(){
 const p=new URLSearchParams({
  page:String(forecastPage),
  percentile:$("percentile").value,
  view:$("historyview").value,
  q:$("forecastsearch").value.trim()
 });

 const d=await api("/api/catering/recommendations?"+p);

 forecastPages=Math.max(1,Math.ceil(d.total/30));

 renderRows("forecastrows",d.items,x=>`
  <tr>
   <td>${esc(x.date)}</td>
   <td>${esc(x.flight)}</td>
   <td>${esc(x.station)}</td>
   <td>${esc(x.route)}</td>
   <td>${x.actual_onboard==null?"—":fmt(x.actual_onboard)}</td>
   <td>${x.forecast==null||!Number.isFinite(Number(x.forecast))?"—":fmt(Math.ceil(Number(x.forecast)))}</td>
   <td><b>${x.envelope==null?"—":fmt(x.envelope)}</b></td>
   <td>${x.buffer_pct==null?"—":fmt(x.buffer_pct)+"%"}</td>
  </tr>
 `,8);

 $("historyforecastlabel").textContent=d.view==="all"?"Prior-history forecast":"V1 test forecast";
 $("scenarioSummary").textContent=d.view==="all"?"Simulated data · Prior-day estimates (45-day history); — = insufficient prior data.":"Simulated data · V1 chronological holdout.";

 $("forecastpage").textContent=
  "Page "+forecastPage+" / "+forecastPages+
  " · "+fmt(d.total)+" matching records";

 $("forecastprev").disabled=forecastPage<=1;
 $("forecastnext").disabled=forecastPage>=forecastPages;
}

async function requestFlights(){
 if(flightsBusy)return;
 flightsBusy=true; $("flightError").textContent="Loading flight records…";
 try{await loadFlights();flightsLoaded=true;$("flightError").textContent="";}
 catch(e){$("flightError").textContent="Flight records: "+e.message;}
 finally{flightsBusy=false;}
}
async function requestForecast(){
 if(forecastBusy)return;
 forecastBusy=true;$("historyview").disabled=true;$("scenarioSummary").textContent="Loading historical scenarios…";
 try{await loadForecast();forecastLoaded=true;}
 catch(e){$("scenarioSummary").textContent="Historical scenarios: "+e.message;}
 finally{forecastBusy=false;$("historyview").disabled=false;}
}
$("findflights").onclick=()=>{if(!flightsBusy){flightPage=1;requestFlights();}};
$("flightsearch").onkeydown=e=>{if(e.key==="Enter"&&!flightsBusy){flightPage=1;requestFlights();}};
$("flightprev").onclick=()=>{if(!flightsBusy&&flightPage>1){flightPage--;requestFlights();}};
$("flightnext").onclick=()=>{if(!flightsBusy&&flightPage<flightPages){flightPage++;requestFlights();}};
$("historyview").onchange=()=>{if(!forecastBusy){forecastPage=1;requestForecast();}};
$("forecastapply").onclick=()=>{if(!forecastBusy){forecastPage=1;requestForecast();}};
$("percentile").onchange=()=>{if(!forecastBusy){forecastPage=1;requestForecast();}};
$("forecastprev").onclick=()=>{if(!forecastBusy&&forecastPage>1){forecastPage--;requestForecast();}};
$("forecastnext").onclick=()=>{if(!forecastBusy&&forecastPage<forecastPages){forecastPage++;requestForecast();}};
$("overviewError").textContent="Loading catering totals and model validation…";
overview().then(()=>{$("overviewError").textContent="";}).catch(e=>{
 $("overviewError").textContent="Catering overview: "+e.message;
});

</script>
</body>
</html>
"""

@singleflight_cache(maxsize=1)
def overview_payload():
    metadata, df = data()
    m = forecast_analysis()

    def total(col):
        return float(df[col].sum())

    summary = {
        "loaded": total("Meals_Loaded"),
        "sold": total("Meals_Sold"),
        "wasted": total("Meals_Wasted"),
        "prebooked": total(
            "Prebooked_Paid_Meals_Served"
        ),
        "onboard": total(
            "Onboard_Meals_Sold"
        ),
        "complimentary": total(
            "Complimentary_Meals_Served"
        ),
        "passengers": total(
            "Passenger_Count"
        ),
        "revenue": total(
            "Meal_Revenue_INR"
        ),
        "contribution": (
            total("Total_Catering_Contribution_INR")
            - total("Meal_Waste_Cost_INR")
        ),
        "waste_cost": total(
            "Meal_Waste_Cost_INR"
        ),
        "co2e": total(
            "Food_Waste_CO2e_Emissions_KG"
        ),
        "start": str(
            df["Flight_Date"].min().date()
        ),
        "end": str(
            df["Flight_Date"].max().date()
        )
    }

    quality = governance(df)

    quality.update({
        "source_rows": metadata["source_rows"],
        "valid_rows": len(df),
        "excluded": metadata["invalid_count"],
        "duplicate_fact_keys": (
            metadata["duplicate_fact_keys"]
        )
    })

    return {
        "summary": summary,
        "quality": quality,
        "monthly": monthly_summary(df),
        "stations": group_summary(
            df,
            "Catering_Loading_Airport_IATA"
        ),
        "routes": group_summary(
            df, "Route_Group"
        ),
        "caterers": group_summary(
            df, "Caterer_Name"
        ),
        "categories": group_summary(
            df, "Meal_Category_Primary"
        ),
        "model": {
            "selected": m["selected"],
            "status": m["model_status"],
            "baseline": m["baseline_validation"],
            "forest": m["rf_validation"],
            "test": m["test_metrics"],
            "train_rows": m["train_rows"],
            "validation_rows": m["validation_rows"],
            "test_rows": m["test_rows"]
        }
    }

def register_catering_optimizer(app):
    from catering_business_impact_v3 import register_business_impact
    register_business_impact(app)

    @app.get("/api/catering/schema")
    def v5_schema():
        try:
            return jsonify(available_schema())
        except Exception as exc:
            return jsonify({
                "error": str(exc)
            }), 422

    @app.get("/api/catering/overview")
    def v5_overview():
        try:
            return jsonify(overview_payload())

        except Exception as exc:
            app.logger.exception(
                "Catering V5 overview failed"
            )
            return jsonify({
                "error": str(exc)
            }), 500

    @app.get("/api/catering/flights")
    def v5_flights():
        try:
            _, df = data()

            page = max(
                1,
                request.args.get(
                    "page", 1, type=int
                )
            )

            q = request.args.get(
                "q", ""
            ).strip()[:80]

            filtered = filter_rows(
                df, q, "", ""
            )

            total = len(filtered)

            start = (page - 1) * 30

            selected = filtered.iloc[
                start:start+30
            ]

            items = [
                safe_record(row, RECORD_COLS)
                for _, row in selected.iterrows()
            ]

            return jsonify({
                "items": items,
                "total": total,
                "page": page
            })

        except Exception as exc:
            app.logger.exception(
                "Catering V5 flight explorer failed"
            )
            return jsonify({
                "error": str(exc)
            }), 500

    @app.get("/api/catering/record")
    def v5_record():
        try:
            _, df = data()

            key = request.args.get(
                "id", ""
            ).strip()

            if not key:
                return jsonify({
                    "error": "Catering record ID required"
                }), 400

            matched = df.loc[
                df["Catering_Fact_Key"] == key
            ]

            if matched.empty:
                return jsonify({
                    "error": "Catering record not found"
                }), 404

            row = matched.iloc[0]

            return jsonify({
                "record": safe_record(
                    row, RECORD_COLS
                )
            })

        except Exception as exc:
            app.logger.exception(
                "Catering V5 record error"
            )
            return jsonify({
                "error": str(exc)
            }), 500

    @app.get("/api/catering/recommendations")
    def v5_recommendations():
        try:
            percentile = request.args.get(
                "percentile", 0.90, type=float
            )

            if percentile is None:
                percentile = 0.90

            percentile = max(
                0.85,
                min(0.98, percentile)
            )

            page = max(
                1,
                request.args.get(
                    "page", 1, type=int
                )
            )

            q = request.args.get(
                "q", ""
            ).strip()[:80]

            view = request.args.get("view", "all")
            if view not in ("all", "test"):
                return jsonify({"error": "Unknown history view"}), 400
            all_results = prior_history_scenario(percentile) if view == "all" else onboard_scenario(percentile)

            coverage_value = all_results["observed_sales_covered"].mean()
            coverage = round(100 * float(coverage_value), 2) if pd.notna(coverage_value) else None

            filtered = filter_rows(
                all_results,
                q, "", ""
            )

            # Full-history source is already sorted by date and fact key;
            # newest dates first, not the highest forecasts first.
            if view == "test":
                filtered = filtered.sort_values(["Flight_Date", "Catering_Fact_Key"], ascending=[False, True])

            total = len(filtered)
            start = (page-1)*30

            selected = filtered.iloc[
                start:start+30
            ]

            items = []

            for _, row in selected.iterrows():
                items.append({
                    "date": str(
                        row["Flight_Date"].date()
                    ),
                    "flight": row["Flight_Number"],
                    "station": row[
                        "Catering_Loading_Airport_IATA"
                    ],
                    "route": row["Route_Group"],
                    "actual_onboard": number(row["Onboard_Meals_Sold"]),
                    "forecast": number(row["forecast"]),
                    "envelope": int(row["onboard_envelope"]) if pd.notna(row["onboard_envelope"]) else None,
                    "buffer_pct": number(row["planning_buffer_pct"]),
                    "status": row["planning_status"]
                })

            return jsonify({
                "items": items,
                "total": total,
                "page": page,
                "sample_size": len(all_results),
                "view": view,
                "observed_coverage_pct": coverage,
                "historical_only": True,
                "approved_total_uplift": False
            })

        except Exception as exc:
            app.logger.exception(
                "Catering V5 forecasting failed"
            )
            return jsonify({
                "error": str(exc)
            }), 500

    @app.get("/catering-optimizer")
    def v5_page():
        return Response(
            HTML,
            mimetype="text/html"
        )
