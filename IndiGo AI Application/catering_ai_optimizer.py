
"""
IndiGo 6E - AI Catering & Inventory Optimization

Features:
- Parquet schema discovery
- Historical demand forecasting
- Time-based model validation
- Random Forest vs seasonal-median benchmark
- Service-level-based uplift recommendations
- Stockout and surplus indicators
- Station and SKU intelligence
- Optional unit economics
- Isolation Forest pattern anomalies
- Flask dashboard integration

IMPORTANT:
This is a historical planning/backtest application.
It does not produce an approved operational uplift order.
"""

from pathlib import Path
from functools import lru_cache
from statistics import NormalDist
import math
import re

import numpy as np
import pandas as pd

from flask import jsonify, request, Response

ROOT = Path(__file__).resolve().parent

SOURCE = (
    ROOT / "Fact_Catering_Enhanced_IndiGo_Realistic.parquet"
)

ALIASES = {
    "date": [
        "FLIGHT_DATE", "CATERING_DATE", "OPERATION_DATE",
        "DEPARTURE_DATE", "DATE", "DAY", "MONTH_YEAR"
    ],
    "station": [
        "CATERING_LOADING_AIRPORT_IATA",
        "CATERING_LOADING_AIRPORT",
        "UPLIFT_AIRPORT_IATA", "UPLIFT_AIRPORT",
        "ORIGIN_IATA", "DEPARTURE_AIRPORT_IATA",
        "AIRPORT_IATA", "ORIGIN"
    ],
    "item": [
        "FOOD_ITEM_NAME", "MEAL_ITEM",
        "MENU_ITEM", "PRODUCT_NAME",
        "ITEM_NAME", "SKU_NAME",
        "CATERING_ITEM", "MEAL_NAME",
        "FOOD_ITEM", "SKU", "ITEM"
    ],
    "route": [
        "ROUTE", "ROUTE_CODE",
        "ROUTE_GROUP", "SECTOR",
        "OD_PAIR", "CITY_PAIR"
    ],
    "channel": [
        "SALES_CHANNEL", "MEAL_CHANNEL",
        "BOOKING_TYPE", "ORDER_CHANNEL",
        "SERVICE_TYPE", "REVENUE_STREAM"
    ],
    "loaded": [
        "MEALS_LOADED", "UNITS_LOADED",
        "LOADED_QUANTITY", "QUANTITY_LOADED",
        "QTY_LOADED", "LOADED_QTY",
        "CATERING_UPLIFT_QTY",
        "TOTAL_MEALS_LOADED", "UNITS_UPLIFTED",
        "UPLIFT_QTY", "LOADED_UNITS"
    ],
    "sold": [
        "MEALS_SOLD", "UNITS_SOLD",
        "SOLD_QUANTITY", "QUANTITY_SOLD",
        "QTY_SOLD", "SOLD_QTY",
        "TOTAL_MEALS_SOLD", "SOLD_UNITS"
    ],
    "wasted": [
        "MEALS_WASTED", "UNITS_WASTED",
        "WASTED_QUANTITY", "WASTED_QTY",
        "WASTE_QTY", "SPOILAGE_UNITS"
    ],
    "price": [
        "UNIT_SELLING_PRICE_INR",
        "SELLING_PRICE_PER_UNIT_INR",
        "SELLING_PRICE_INR",
        "UNIT_PRICE_INR",
        "SALE_PRICE_INR",
        "UNIT_SELLING_PRICE",
        "SELLING_PRICE_PER_UNIT"
    ],
    "cost": [
        "PROCUREMENT_COST_PER_UNIT_INR",
        "UNIT_PROCUREMENT_COST_INR",
        "COST_PER_UNIT_INR",
        "UNIT_COST_INR",
        "UNIT_PROCUREMENT_COST",
        "PROCUREMENT_COST_PER_UNIT"
    ]
}

def normalize(name):
    return re.sub(r"[^A-Z0-9]", "", str(name).upper())


def discover(columns):
    normalized = {
        normalize(col): col
        for col in columns
    }

    found = {}

    for purpose, options in ALIASES.items():
        match = None

        for option in options:
            key = normalize(option)

            if key in normalized:
                match = normalized[key]
                break

        found[purpose] = match

    return found


def numeric(series):
    return pd.to_numeric(
        series, errors="coerce"
    ).replace([np.inf, -np.inf], np.nan)


def baseline_prediction(train, target):
    stats = train.groupby(
        ["station", "item", "channel"]
    )["sold"].median().rename("estimate")

    lookup = target[
        ["station", "item", "channel"]
    ].reset_index(drop=True).merge(
        stats,
        left_on=["station", "item", "channel"],
        right_index=True,
        how="left"
    )

    item_stats = train.groupby(
        "item"
    )["sold"].median()

    return (
        lookup["estimate"]
        .fillna(lookup["item"].map(item_stats))
        .fillna(float(train["sold"].median()))
        .clip(lower=0)
        .to_numpy()
    )


def features(df):
    result = df[
        ["station", "item", "route", "channel"]
    ].copy()

    result["month"] = df["date"].dt.month
    result["weekday"] = df["date"].dt.dayofweek
    result["day_of_year"] = df["date"].dt.dayofyear
    result["weekend"] = (
        df["date"].dt.dayofweek >= 5
    ).astype(int)

    return result


def wape(actual, predicted):
    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)

    return round(
        100 * np.abs(actual - predicted).sum()
        / max(1.0, np.abs(actual).sum()),
        2
    )


@lru_cache(maxsize=1)
def prepare():
    if not SOURCE.is_file():
        raise FileNotFoundError(
            "Catering Parquet file not found. "
            "Place it in the AI_Apps/agents directory."
        )

    import pyarrow.parquet as pq

    schema = pq.read_schema(SOURCE)
    columns = list(schema.names)
    mapping = discover(columns)

    missing = [
        field for field in ("date", "loaded", "sold")
        if not mapping[field]
    ]

    if missing:
        raise ValueError(
            "Required catering fields not identified: "
            + ", ".join(missing)
            + ". Available columns: "
            + ", ".join(columns)
        )

    selected = list({
        value for value in mapping.values()
        if value is not None
    })

    source = pd.read_parquet(
        SOURCE, columns=selected
    )

    original_rows = len(source)

    clean = pd.DataFrame()

    date_value = source[mapping["date"]]

    clean["date"] = pd.to_datetime(
        date_value, errors="coerce"
    ).dt.normalize()

    for name in (
        "station", "item", "route", "channel"
    ):
        column = mapping[name]

        if column:
            clean[name] = (
                source[column].astype("string")
                .fillna("UNSPECIFIED")
                .str.strip()
                .replace("", "UNSPECIFIED")
                .astype(str)
            )
        else:
            clean[name] = "UNSPECIFIED"

    for field in (
        "loaded", "sold", "wasted", "price", "cost"
    ):
        column = mapping[field]

        if column:
            clean[field] = numeric(
                source[column]
            )
        else:
            clean[field] = np.nan

    valid = (
        clean["date"].notna()
        & clean["loaded"].notna()
        & clean["sold"].notna()
        & (clean["loaded"] >= 0)
        & (clean["sold"] >= 0)
    )

    dropped = int((~valid).sum())
    clean = clean.loc[valid].copy()

    if clean.empty:
        raise ValueError(
            "No usable records with date, "
            "loaded quantity and sold quantity."
        )

    inconsistent = int(
        (clean["sold"] > clean["loaded"]).sum()
    )

    has_waste = mapping["wasted"] is not None
    has_prices = (
        mapping["price"] is not None
        and mapping["cost"] is not None
    )

    # An actual waste field is used only when present.
    # Otherwise an unsold-inventory proxy is calculated.
    if not has_waste:
        clean["wasted"] = np.nan

    groups = [
        "date", "station", "route",
        "item", "channel"
    ]

    aggregated = clean.groupby(
        groups, observed=True, dropna=False
    ).agg(
        loaded=("loaded", "sum"),
        sold=("sold", "sum"),
        wasted=("wasted", "sum"),
        price=("price", "median"),
        cost=("cost", "median"),
        source_records=("loaded", "size")
    ).reset_index()

    # Pandas summation treats an entirely missing
    # group as zero. Restore missing-waste semantics.
    if not has_waste:
        aggregated["wasted"] = np.nan

    aggregated["unsold_proxy"] = (
        aggregated["loaded"] - aggregated["sold"]
    ).clip(lower=0)

    aggregated["sell_through"] = (
        aggregated["sold"]
        / aggregated["loaded"].replace(0, np.nan)
    ).fillna(0)

    aggregated = aggregated.sort_values(
        "date"
    ).reset_index(drop=True)

    monthly = aggregated.assign(
        month=aggregated["date"].dt.to_period("M")
    ).groupby("month").agg(
        loaded=("loaded", "sum"),
        sold=("sold", "sum"),
        surplus=("unsold_proxy", "sum")
    ).reset_index()

    monthly["month"] = (
        monthly["month"].astype(str)
    )

    station_summary = aggregated.groupby(
        "station"
    ).agg(
        loaded=("loaded", "sum"),
        sold=("sold", "sum"),
        surplus=("unsold_proxy", "sum"),
        records=("source_records", "sum")
    ).reset_index()

    station_summary["sell_through"] = (
        100 * station_summary["sold"]
        / station_summary["loaded"].replace(0, np.nan)
    ).fillna(0)

    station_summary = (
        station_summary.sort_values(
            "loaded", ascending=False
        ).head(30)
    )

    # Chronological backtest: the most recent
    # period is held out from model training.
    dates = sorted(
        aggregated["date"].unique()
    )

    eligible = (
        len(dates) >= 12
        and len(aggregated) >= 200
    )

    if eligible:
        cutoff = dates[
            int(len(dates) * 0.8)
        ]

        train = aggregated[
            aggregated["date"] < cutoff
        ].copy()

        test = aggregated[
            aggregated["date"] >= cutoff
        ].copy()

        eligible = (
            len(train) >= 80
            and len(test) >= 30
        )

    if not eligible:
        train = aggregated.copy()
        test = aggregated.tail(10000).copy()

    # Restrict the interactive backtest cohort
    # to a bounded number of historical rows.
    test = test.tail(20000).copy()

    reference_prediction = baseline_prediction(
        train, test
    )

    prediction = reference_prediction.copy()

    base_error = (
        wape(test["sold"], reference_prediction)
        if eligible else None
    )

    ml_error = None
    model_name = "Historical median benchmark"
    model_state = "NO_TEMPORAL_VALIDATION"

    if eligible:
        model_state = "BASELINE_VALIDATED"

        try:
            from sklearn.compose import ColumnTransformer
            from sklearn.preprocessing import OneHotEncoder
            from sklearn.ensemble import RandomForestRegressor
            from sklearn.pipeline import Pipeline

            categories = [
                "station", "item", "route", "channel"
            ]

            values = [
                "month", "weekday",
                "day_of_year", "weekend"
            ]

            processor = ColumnTransformer([
                (
                    "categories",
                    OneHotEncoder(
                        handle_unknown="ignore"
                    ),
                    categories
                ),
                ("calendar", "passthrough", values)
            ])

            model = Pipeline([
                ("features", processor),
                ("regressor", RandomForestRegressor(
                    n_estimators=55,
                    max_depth=12,
                    min_samples_leaf=5,
                    max_features=0.8,
                    random_state=42,
                    n_jobs=2
                ))
            ])

            # Controlled training size suitable for
            # a standard 16 GB Windows laptop.
            fit_data = train.sample(
                n=min(len(train), 30000),
                random_state=42
            )

            model.fit(
                features(fit_data),
                fit_data["sold"]
            )

            predicted = np.maximum(
                0,
                model.predict(features(test))
            )

            ml_error = wape(
                test["sold"], predicted
            )

            # Use ML only if it improves the
            # chronological holdout result.
            if ml_error < base_error * 0.98:
                prediction = predicted
                model_name = (
                    "Random Forest demand forecasting"
                )
                model_state = "ML_BACKTEST_SELECTED"
            else:
                model_state = (
                    "BASELINE_OUTPERFORMED_ML"
                )

        except (ImportError, ValueError) as exc:
            model_state = (
                "MODEL_FALLBACK: "
                + type(exc).__name__
            )

    test["forecast"] = np.maximum(
        0, prediction
    )

    # Historical volatility per station/product.
    # Never estimate uncertainty using future
    # observations from the held-out period.
    volatility = train.groupby(
        ["station", "item"]
    )["sold"].agg(["std", "count"])

    merged = test[
        ["station", "item"]
    ].merge(
        volatility,
        left_on=["station", "item"],
        right_index=True,
        how="left"
    )

    test["sample_count"] = (
        merged["count"].fillna(0).to_numpy()
    )

    global_std = (
        float(train["sold"].std())
        if len(train) > 1 else 1.0
    )

    if not np.isfinite(global_std):
        global_std = 1.0

    sigma = (
        merged["std"]
        .fillna(global_std)
        .to_numpy()
    )

    test["sigma"] = np.maximum.reduce([
        np.ones(len(test)),
        0.20 * test["forecast"].to_numpy(),
        sigma
    ])

    # Potential stockout signal. This does NOT
    # measure unobserved lost sales.
    test["stockout_signal"] = (
        (test["loaded"] > 0)
        & (
            test["sold"]
            >= 0.98 * test["loaded"]
        )
    )

    # Pre-booked meals should be planned from
    # actual confirmed orders, not a generalized
    # buy-on-board forecasting model.
    test["prebook"] = test[
        "channel"
    ].str.upper().str.contains(
        r"PRE.?BOOK|PREPAID|PRE.?ORDER",
        regex=True
    )

    # Independent descriptive anomaly analysis.
    anomaly_count = 0

    try:
        from sklearn.ensemble import IsolationForest

        sample = test.head(12000)

        if len(sample) >= 100:
            values = np.column_stack([
                np.log1p(
                    sample["loaded"].clip(lower=0)
                ),
                np.log1p(
                    sample["sold"].clip(lower=0)
                ),
                np.log1p(
                    sample["unsold_proxy"]
                ),
                sample["sell_through"].clip(0, 2)
            ])

            detector = IsolationForest(
                n_estimators=65,
                contamination=0.04,
                random_state=42,
                n_jobs=2
            )

            signals = (
                detector.fit_predict(values) == -1
            )

            anomaly_count = int(
                signals.sum()
            )

    except ImportError:
        pass

    return {
        "aggregated": aggregated,
        "test": test,
        "monthly": monthly,
        "stations": station_summary,
        "mapping": mapping,
        "columns": columns,
        "source_rows": original_rows,
        "usable_rows": len(clean),
        "dropped_rows": dropped,
        "inconsistent_rows": inconsistent,
        "has_waste": has_waste,
        "has_prices": has_prices,
        "model_name": model_name,
        "model_state": model_state,
        "baseline_wape": base_error,
        "ml_wape": ml_error,
        "anomaly_count": anomaly_count,
        "backtest": eligible,
        "date_start": str(aggregated["date"].min().date()),
        "date_end": str(aggregated["date"].max().date())
    }


def expected_sales(mu, sigma, quantity):
    # Normal-distribution approximation, truncated
    # to avoid negative expected sold units.
    sigma = max(0.01, float(sigma))
    mu = max(0, float(mu))
    quantity = max(0, float(quantity))

    z = (quantity - mu) / sigma
    normal = NormalDist()

    shortage = (
        sigma * math.exp(-z*z/2)
        / math.sqrt(2*math.pi)
        + (mu-quantity)*(1-normal.cdf(z))
    )

    return max(0, min(
        quantity, mu - max(0, shortage)
    ))


def recommendations(service=0.90):
    data = prepare()
    df = data["test"].copy()

    z = NormalDist().inv_cdf(service)

    df["recommended"] = np.maximum(
        0,
        np.ceil(
            df["forecast"] + z * df["sigma"]
        )
    ).astype(int)

    # Do not automatically modify prebook
    # allocations without confirmed orders.
    df.loc[
        df["prebook"], "recommended"
    ] = df.loc[
        df["prebook"], "loaded"
    ].round().astype(int)

    df["change"] = (
        df["recommended"] - df["loaded"]
    )

    df["priority"] = np.select(
        [
            df["prebook"],
            df["change"] > 0,
            df["change"] < 0
        ],
        [
            "BOOKING_FEED_REQUIRED",
            "INCREASE_UPLIFT",
            "REDUCE_UPLIFT"
        ],
        default="MAINTAIN"
    )

    df["confidence"] = np.select(
        [
            df["sample_count"] >= 20,
            df["sample_count"] >= 5
        ],
        ["HIGHER_SAMPLE", "LIMITED_SAMPLE"],
        default="SPARSE_HISTORY"
    )

    # Optional model-based economics, calculated
    # only if price and cost are available.
    gains = []

    for row in df.itertuples():

        if (
            row.prebook
            or pd.isna(row.price)
            or pd.isna(row.cost)
        ):
            gains.append(np.nan)
            continue

        def contribution(q):
            sales = expected_sales(
                row.forecast, row.sigma, q
            )

            return (
                float(row.price) * sales
                - float(row.cost) * float(q)
            )

        gains.append(
            round(
                contribution(row.recommended)
                - contribution(row.loaded),
                2
            )
        )

    df["modeled_gain"] = gains

    return df


def to_number(value):
    if pd.isna(value):
        return None

    return float(value)


HTML = r"""
<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>6E AI Catering Optimizer</title>
<style>
*{box-sizing:border-box}
body{
 margin:0;padding:20px;background:#f4f7fc;
 color:#172b50;font:13px "Segoe UI",Arial
}
h1{font-size:24px;margin:0 0 7px}
h2{font-size:17px;margin:0 0 12px}
p{color:#697a97;line-height:1.6}
.stats{
 display:grid;grid-template-columns:repeat(
 auto-fit,minmax(165px,1fr));gap:12px;
 margin:19px 0
}
.stat,.panel{
 background:white;border:1px solid #e0e7f1;
 border-radius:13px;padding:17px
}
.stat b{display:block;font-size:24px;margin-top:7px}
.stat span{font-size:11px;color:#697996}
.grid{
 display:grid;grid-template-columns:1fr 1fr;
 gap:13px;margin:15px 0
}
.toolbar{
 display:flex;flex-wrap:wrap;align-items:center;
 gap:10px;margin:16px 0
}
input,select,button{
 border:1px solid #d9e1ef;border-radius:8px;
 padding:10px 12px;font:inherit;background:white
}
button{cursor:pointer;font-weight:700}
button.primary{background:#2458c7;color:white}
table{width:100%;border-collapse:collapse;font-size:12px}
th,td{
 padding:11px;text-align:left;border-bottom:
 1px solid #e9eef7;vertical-align:top
}
th{background:#f0f4fa;color:#59708f}
.scroll{overflow:auto;max-height:490px}
.tag{
 display:inline-block;border-radius:6px;
 padding:5px 7px;font-size:10px;font-weight:700;
 background:#e9f0fd;color:#2552a3
}
.tag.risk{background:#fff0db;color:#8f5d00}
.tag.raise{background:#e5f5eb;color:#176f4c}
.tag.reduce{background:#e9f0fd;color:#2b59a9}
.note{
 background:#fff6e5;color:#7b5a22;
 padding:12px;border-radius:9px;margin:14px 0
}
.muted{color:#70809b}
.mini{font-size:11px}
@media(max-width:850px){
 .grid{grid-template-columns:1fr}
}
</style>
</head>
<body>

<h1>6E AI Catering & Inventory Optimizer</h1>
<p>
Demand intelligence, uplift recommendations,
waste diagnostics and catering station analytics.
</p>

<div class="note">
Historical planning and backtesting only.
Recommendations require confirmation of bookings,
flight schedules, stock availability, food safety,
aircraft capacity and catering lead times.
</div>

<div class="stats">
 <div class="stat">
  <span>Historical units loaded</span>
  <b id="loaded">—</b>
 </div>
 <div class="stat">
  <span>Historical units sold</span>
  <b id="sold">—</b>
 </div>
 <div class="stat">
  <span>Sell-through</span>
  <b id="sellthrough">—</b>
 </div>
 <div class="stat">
  <span id="waste-title">Unsold inventory proxy</span>
  <b id="waste">—</b>
 </div>
 <div class="stat">
  <span>Backtest WAPE</span>
  <b id="wape">—</b>
 </div>
</div>

<div class="grid">
 <div class="panel">
  <h2>Historical Catering Movement</h2>
  <div id="trend"></div>
 </div>
 <div class="panel">
  <h2>Catering Station Intelligence</h2>
  <div class="scroll">
   <table>
    <thead>
     <tr>
      <th>Station</th><th>Loaded</th>
      <th>Sold</th><th>Sell-through</th>
     </tr>
    </thead>
    <tbody id="stations"></tbody>
   </table>
  </div>
 </div>
</div>

<div class="panel">
 <h2>Model Validation & Data Quality</h2>
 <p id="model"></p>
 <p id="quality"></p>
 <p class="mini">
  Sales during stockouts can underestimate true demand.
  Anomaly scores identify unusual historical patterns,
  not fraud or confirmed data errors.
 </p>
</div>

<div class="panel" style="margin-top:14px">
 <h2>AI-Assisted Uplift Recommendations</h2>
 <p>
  The recommendations below replay a historical
  holdout period. They are not future flight orders.
 </p>

 <div class="toolbar">
  <label>Target service level</label>
  <select id="service">
   <option value="0.85">85%</option>
   <option value="0.90" selected>90%</option>
   <option value="0.95">95%</option>
   <option value="0.98">98%</option>
  </select>

  <input id="q" placeholder="Search station, route or item">
  <button class="primary" id="apply">Apply</button>
 </div>

 <div class="scroll">
  <table>
   <thead>
    <tr>
     <th>Date</th>
     <th>Station</th>
     <th>Route</th>
     <th>Product</th>
     <th>Channel</th>
     <th>Current uplift</th>
     <th>Predicted sales</th>
     <th>Recommended</th>
     <th>Change</th>
     <th>Decision</th>
     <th>Evidence</th>
    </tr>
   </thead>
   <tbody id="rows"></tbody>
  </table>
 </div>

 <p id="paging"></p>
 <button id="previous">Previous</button>
 <button id="next">Next</button>
</div>

<script>
const $=id=>document.getElementById(id);
const fmt=n=>Number(n||0).toLocaleString("en-IN");
const esc=s=>String(s??"—").replace(/&/g,"&amp;")
.replace(/</g,"&lt;").replace(/>/g,"&gt;")
.replace(/"/g,"&quot;");

let page=1,totalPages=1;

async function get(path){
 const res=await fetch(path);
 const d=await res.json();
 if(!res.ok)throw Error(d.error||"Request failed");
 return d;
}

function drawTrend(data){
 const values=data.map(x=>Number(x.loaded));
 const peak=Math.max(1,...values);
 const width=750,height=230;
 const step=width/Math.max(1,data.length);
 let bars="";
 data.forEach((x,i)=>{
  const a=Number(x.loaded)/peak*170;
  const b=Number(x.sold)/peak*170;
  const xpos=i*step+8;
  bars+=`
   <rect x="${xpos}" y="${190-a}"
    width="${Math.max(3,step*.35)}"
    height="${a}" fill="#174bb9"/>
   <rect x="${xpos+step*.36}" y="${190-b}"
    width="${Math.max(3,step*.35)}"
    height="${b}" fill="#39a29a"/>
   <text x="${xpos}" y="211" font-size="9"
    fill="currentColor">${esc(x.month.slice(5))}</text>`;
 });
 $("trend").innerHTML=`
  <svg viewBox="0 0 ${width} ${height}"
   style="width:100%;height:auto">
   ${bars}
   <text x="8" y="12" font-size="11"
    fill="#174bb9">Loaded</text>
   <text x="85" y="12" font-size="11"
    fill="#39a29a">Sold</text>
  </svg>`;
}

async function overview(){
 const d=await get("/api/catering/overview");

 $("loaded").textContent=fmt(d.loaded);
 $("sold").textContent=fmt(d.sold);
 $("sellthrough").textContent=
  d.sellthrough.toFixed(1)+"%";
 $("waste").textContent=fmt(d.waste);
 $("waste-title").textContent=d.actual_waste
  ?"Recorded wasted units"
  :"Unsold inventory proxy";

 $("wape").textContent=d.model.baseline_wape===null
  ?"Not validated"
  :(d.model.selected_wape+"%");

 $("model").textContent=
  "Selected approach: "+d.model.name+
  " | Status: "+d.model.state+
  " | Baseline WAPE: "+
  (d.model.baseline_wape??"N/A")+
  "% | Random Forest WAPE: "+
  (d.model.ml_wape??"N/A")+"%";

 $("quality").textContent=
  "Source rows: "+fmt(d.source_rows)+
  " | Usable rows: "+fmt(d.usable_rows)+
  " | Excluded rows: "+fmt(d.dropped)+
  " | Sold > loaded records: "+
  fmt(d.inconsistent)+
  " | Unusual-pattern sample: "+
  fmt(d.anomalies)+
  " | Historical period: "+
  d.start+" to "+d.end;

 drawTrend(d.monthly);

 $("stations").innerHTML=d.stations.map(x=>`
  <tr>
   <td><b>${esc(x.station)}</b></td>
   <td>${fmt(x.loaded)}</td>
   <td>${fmt(x.sold)}</td>
   <td>${Number(x.sell_through).toFixed(1)}%</td>
  </tr>
 `).join("");
}

async function load(){
 const query=new URLSearchParams({
  page:String(page),
  service:$("service").value,
  q:$("q").value.trim()
 });

 const d=await get(
  "/api/catering/recommendations?"+query
 );

 totalPages=Math.max(1,Math.ceil(d.total/40));

 $("rows").innerHTML=d.items.map(x=>{
  const delta=x.change;
  const clazz=delta>0?"raise":delta<0?"reduce":"";
  const signal=x.stockout_signal
   ?"Possible stockout"
   :"No stockout signal";

  return `
   <tr>
    <td>${esc(x.date)}</td>
    <td>${esc(x.station)}</td>
    <td>${esc(x.route)}</td>
    <td>${esc(x.item)}</td>
    <td>${esc(x.channel)}</td>
    <td>${fmt(x.loaded)}</td>
    <td>${Number(x.forecast).toFixed(1)}</td>
    <td><b>${fmt(x.recommended)}</b></td>
    <td>${delta>0?"+":""}${fmt(delta)}</td>
    <td><span class="tag ${clazz}">
     ${esc(x.priority)}</span></td>
    <td>
     ${esc(x.confidence)}
     <div class="mini muted">${signal}</div>
    </td>
   </tr>`;
 }).join("")||
 "<tr><td colspan='11'>No matching records</td></tr>";

 $("paging").textContent=
  `Page ${page} of ${totalPages} · `+
  `${fmt(d.total)} historical decision records`;

 $("previous").disabled=page<=1;
 $("next").disabled=page>=totalPages;
}

$("apply").onclick=()=>{page=1;load().catch(alert)};
$("service").onchange=()=>{page=1;load().catch(alert)};
$("previous").onclick=()=>{
 if(page>1){page--;load().catch(alert)}
};
$("next").onclick=()=>{
 if(page<totalPages){page++;load().catch(alert)}
};

overview().catch(e=>{
 $("model").textContent=e.message;
});
load().catch(e=>{
 $("rows").innerHTML=
  `<tr><td colspan="11">${esc(e.message)}</td></tr>`;
});
</script>
</body>
</html>
"""


NAV_SCRIPT = r"""
<!-- CREWSAFE_CATERING_NAV -->
<script>
(function(){
 function install(){
  if(document.querySelector(
   '[data-view="catering"]'
  ))return;

  const nav=document.querySelector(".sidebar nav");
  const content=document.querySelector(".content");

  if(!nav||!content)return;

  const button=document.createElement("button");
  button.className="nav-item";
  button.dataset.view="catering";
  button.innerHTML=
   '<span>🍱</span> AI Catering Optimizer';

  nav.appendChild(button);

  const section=document.createElement("section");
  section.id="view-catering";
  section.className="section";

  const frame=document.createElement("iframe");
  frame.src="/catering-optimizer";
  frame.title="AI Catering Optimizer";
  frame.style.width="100%";
  frame.style.height="1150px";
  frame.style.border="0";

  section.appendChild(frame);

  const footer=content.querySelector(".footer-note");

  if(footer)footer.before(section);
  else content.appendChild(section);

  if(typeof titles!=="undefined"){
   titles.catering=[
    "AI Catering Optimizer",
    "Demand, uplift and waste intelligence."
   ];
  }

  button.addEventListener("click",function(){
   if(typeof go==="function")go("catering");
  });
 }

 if(document.readyState==="loading"){
  document.addEventListener("DOMContentLoaded",install);
 }else{
  install();
 }
})();
</script>
"""


def register_catering_optimizer(app):

    @app.get("/api/catering/overview")
    def catering_overview():
        try:
            d = prepare()
            a = d["aggregated"]

            loaded = float(a["loaded"].sum())
            sold = float(a["sold"].sum())

            waste = (
                float(a["wasted"].sum())
                if d["has_waste"]
                else float(a["unsold_proxy"].sum())
            )

            return jsonify({
                "loaded": loaded,
                "sold": sold,
                "waste": waste,
                "sellthrough": (
                    100*sold/max(1,loaded)
                ),
                "actual_waste": d["has_waste"],
                "monthly": d["monthly"].to_dict(
                    orient="records"
                ),
                "stations": d["stations"].to_dict(
                    orient="records"
                ),
                "source_rows": d["source_rows"],
                "usable_rows": d["usable_rows"],
                "dropped": d["dropped_rows"],
                "inconsistent": d["inconsistent_rows"],
                "anomalies": d["anomaly_count"],
                "start": d["date_start"],
                "end": d["date_end"],
                "model": {
                    "name": d["model_name"],
                    "state": d["model_state"],
                    "baseline_wape": d["baseline_wape"],
                    "ml_wape": d["ml_wape"],
                    "selected_wape": (
                        d["ml_wape"]
                        if d["model_state"]
                           == "ML_BACKTEST_SELECTED"
                        else d["baseline_wape"]
                    )
                }
            })
        except Exception as exc:
            app.logger.exception(
                "Catering preparation failed"
            )
            return jsonify({
                "error": str(exc)
            }), 500

    @app.get("/api/catering/recommendations")
    def catering_recommendations():
        try:
            service = request.args.get(
                "service", 0.90, type=float
            )

            service = min(
                0.99, max(0.80, service)
            )

            page = max(1, min(
                request.args.get("page", 1, type=int),
                10000
            ))

            q = request.args.get(
                "q", ""
            ).strip().lower()[:60]

            df = recommendations(service)

            if q:
                mask = (
                    df["station"].str.lower().str.contains(
                        q, regex=False
                    )
                    | df["route"].str.lower().str.contains(
                        q, regex=False
                    )
                    | df["item"].str.lower().str.contains(
                        q, regex=False
                    )
                )

                df = df.loc[mask]

            df = df.assign(
                priority_size=df["change"].abs()
            ).sort_values(
                "priority_size", ascending=False
            )

            total = len(df)

            start = (page-1)*40

            selected = df.iloc[
                start:start+40
            ]

            items = []

            for row in selected.itertuples():
                items.append({
                    "date": str(row.date.date()),
                    "station": row.station,
                    "route": row.route,
                    "item": row.item,
                    "channel": row.channel,
                    "loaded": to_number(row.loaded),
                    "sold": to_number(row.sold),
                    "forecast": to_number(row.forecast),
                    "sigma": to_number(row.sigma),
                    "recommended": int(row.recommended),
                    "change": to_number(row.change),
                    "priority": row.priority,
                    "confidence": row.confidence,
                    "stockout_signal": bool(
                        row.stockout_signal
                    ),
                    "modeled_gain": to_number(
                        row.modeled_gain
                    )
                })

            return jsonify({
                "total": total,
                "page": page,
                "service": service,
                "items": items,
                "historical_backtest": (
                    prepare()["backtest"]
                )
            })

        except Exception as exc:
            app.logger.exception(
                "Catering recommendation failed"
            )
            return jsonify({
                "error": str(exc)
            }), 500

    @app.get("/api/catering/schema")
    def catering_schema():
        try:
            d = prepare()

            return jsonify({
                "source_columns": d["columns"],
                "detected_columns": d["mapping"],
                "rows": d["source_rows"],
                "model_state": d["model_state"]
            })
        except Exception as exc:
            return jsonify({
                "error": str(exc)
            }), 500

    @app.get("/catering-optimizer")
    def catering_page():
        return Response(
            HTML, mimetype="text/html"
        )

    @app.after_request
    def inject_catering_nav(response):
        if request.path != "/":
            return response

        if response.mimetype != "text/html":
            return response

        html = response.get_data(
            as_text=True
        )

        if "CREWSAFE_CATERING_NAV" in html:
            return response

        index = html.lower().rfind("</body>")

        if index >= 0:
            html = (
                html[:index]
                + NAV_SCRIPT
                + html[index:]
            )
            response.set_data(html)

        return response
