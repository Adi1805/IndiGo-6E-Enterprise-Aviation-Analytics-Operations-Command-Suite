
"""
CrewSafe AI - Future Flight Catering Forecast

Uses the selected V5 historical forecasting approach,
refitted on historical synthetic catering data.

No live bookings, flight schedule, or catering orders.
No modifications to source Parquet or SQLite files.
"""

from datetime import date
from functools import lru_cache
import re

import numpy as np
import pandas as pd
from flask import jsonify, request, Response

from catering_optimizer_v5 import (
    data,
    forecast_analysis,
    features,
    baseline,
    MODEL_CATEGORIES,
    singleflight_cache,
)


FIELDS = {
    "station": "Catering_Loading_Airport_IATA",
    "origin": "Origin_IATA",
    "destination": "Destination_IATA",
    "aircraft": "Aircraft_Model",
    "route_group": "Route_Group",
    "meal_window": "Meal_Window_Type",
    "entitlement": "Meal_Entitlement_Type",
}


def clean_text(value):
    return str(value or "").strip().upper()


def parse_optional_count(value, label):
    if value is None or str(value).strip() == "":
        return None

    try:
        value = float(value)
    except (ValueError, TypeError):
        raise ValueError(f"{label} must be a whole number.")

    if not np.isfinite(value) or value < 0:
        raise ValueError(f"{label} must be non-negative.")

    if value != int(value) or value > 5000:
        raise ValueError(
            f"{label} must be a whole number from 0 to 5000."
        )

    return int(value)


def parse_total_passengers(value):
    """Required planner input; reject invalid or fractional headcounts."""
    message = "Enter the total number of passengers as a whole number from 1 to 600."
    if isinstance(value, bool):
        raise ValueError(message)
    try:
        count = parse_optional_count(value, "Total number of passengers")
    except ValueError:
        raise ValueError(message) from None
    if count is None or not 1 <= count <= 600:
        raise ValueError(message)
    return count


def passenger_meal_context(historical, total_passengers):
    """Scale historical meal counts to the entered headcount, retaining estimates.

    The original scenario's entitlement-overlap logic still runs downstream.
    None preserves the historical context for the existing offline audit.
    """
    if total_passengers is None:
        return dict(historical)
    count = parse_total_passengers(total_passengers)
    previous = historical["passengers"]
    if previous <= 0:
        raise ValueError("Historical passenger count is unavailable for estimating meal entitlements.")
    from catering_purchase_scenario_v33 import integer_mean
    result = dict(historical)
    result.update(passengers=count,
                  prebook=min(count, integer_mean(historical["prebook"] * count / previous)),
                  included=min(count, integer_mean(historical["included"] * count / previous)))
    return result


def historical_options():
    _, df = data()

    result = {}

    for label, col in FIELDS.items():
        result[label] = sorted(
            str(x) for x in df[col].dropna().unique()
            if str(x).strip()
            and str(x).upper() != "UNSPECIFIED"
        )

    return result


@singleflight_cache(maxsize=1)
def future_model():
    from catering_model_store import load_bundle
    from catering_optimizer_v5 import SOURCE
    bundle = load_bundle(SOURCE)
    result = dict(bundle["future"])
    result["validation"] = bundle["evaluation"]["validation"]
    _, history = data()
    mask = (history["Onboard_Meals_Sold"].notna()
            & np.isfinite(history["Onboard_Meals_Sold"])
            & (history["Onboard_Meals_Sold"] >= 0))
    result["historical"] = history.loc[mask, ["Origin_IATA", "Destination_IATA", "Flight_Distance_KM"]]
    return result


def estimate_route_distance(history, origin, destination):
    same_route = history.loc[
        (history["Origin_IATA"] == origin)
        & (history["Destination_IATA"] == destination),
        "Flight_Distance_KM",
    ].dropna()

    same_route = same_route[same_route > 0]

    if len(same_route):
        return (
            float(same_route.median()),
            "Historical median for this origin-destination pair",
        )

    return None, None


def make_future_row(values, flight_day, distance, known_categories=None):
    row = {
        "Flight_Date": pd.Timestamp(flight_day),
        "Flight_Distance_KM": distance,
    }

    for field, col in FIELDS.items():
        raw = str(values.get(field) or "").strip()
        known = (known_categories or {}).get(col, [])
        # The source retains mixed-case aircraft and service descriptions.
        # Match their canonical spelling instead of sending unknown uppercase tokens.
        matches = [v for v in known if v.casefold() == raw.casefold()]
        if raw in known:
            row[col] = raw
        elif len(matches) == 1:
            row[col] = matches[0]
        elif len(matches) > 1:
            raise ValueError(f"Ambiguous historical category for {field}.")
        else:
            row[col] = raw

    return pd.DataFrame([row])


def calculate_buffer(model, future_row, percentile):
    """
    Buffer is based on positive historical
    validation underforecast residuals.

    It is NOT a calibrated future service guarantee.
    """
    validation = model["validation"].copy()

    denominator = validation["forecast"].clip(lower=10)

    validation["underforecast_ratio"] = (
        (
            validation["Onboard_Meals_Sold"]
            - validation["forecast"]
        ) / denominator
    ).clip(lower=0)

    global_ratio = float(
        validation["underforecast_ratio"].quantile(
            percentile
        )
    )

    station = future_row.iloc[0][
        "Catering_Loading_Airport_IATA"
    ]

    route = future_row.iloc[0]["Route_Group"]

    peers = validation.loc[
        (
            validation["Catering_Loading_Airport_IATA"]
            == station
        )
        & (validation["Route_Group"] == route),
        "underforecast_ratio",
    ]

    if len(peers) >= 30:
        local_ratio = float(peers.quantile(percentile))

        ratio = (
            0.70 * local_ratio
            + 0.30 * global_ratio
        )

        evidence = (
            f"{len(peers)} matching validation records"
        )
    else:
        ratio = global_ratio
        evidence = "Global validation-error fallback"

    if not np.isfinite(ratio):
        raise ValueError(
            "Historical validation uncertainty is unavailable."
        )

    was_capped = ratio > 0.25

    ratio = float(np.clip(ratio, 0, 0.25))

    return ratio, evidence, was_capped



# CREWSAFE_AUTOFILL_SAFE_V2
@lru_cache(maxsize=256)
def lookup_historical_flight(flight_number):
    """Look up a flight number in historical catering records only."""
    number = re.sub(r"\s+", "", str(flight_number or "").upper())
    if not re.fullmatch(r"[A-Z0-9]{3,16}", number):
        raise ValueError("Enter a valid flight number, e.g. 6E749.")

    _, df = data()
    stored_numbers = (
        df["Flight_Number"].astype(str).str.upper()
        .str.replace(r"\s+", "", regex=True)
    )
    matches = df.loc[stored_numbers == number, ["Flight_Date", "Origin_IATA", "Destination_IATA", "Catering_Loading_Airport_IATA", "Route_Group", "Aircraft_Model"]]
    if matches.empty:
        raise ValueError(
            "Flight number not found in historical records. "
            "This tool does not retrieve future airline schedules."
        )
    last_date = matches["Flight_Date"].max()
    recent = matches.loc[
        matches["Flight_Date"] >= last_date - pd.Timedelta(days=90)
    ]
    keys = [
        "Origin_IATA", "Destination_IATA",
        "Catering_Loading_Airport_IATA", "Route_Group"
    ]
    profiles = (
        recent.groupby(keys, dropna=False, observed=True)
        .agg(occurrences=("Flight_Date", "size"),
             last_seen=("Flight_Date", "max"))
        .reset_index()
        .sort_values(["occurrences", "last_seen"], ascending=[False, False])
    )
    if profiles.empty:
        raise ValueError("Historical route details unavailable.")
    chosen = profiles.iloc[0]
    share = float(chosen["occurrences"] / len(recent))
    if len(profiles) > 1 and share < 0.75:
        raise ValueError(
            "Conflicting historical origins, destinations or catering "
            "stations for this flight number. Verify the actual schedule."
        )
    result = {
        "flight_number": number,
        "origin": str(chosen["Origin_IATA"]).strip().upper(),
        "destination": str(chosen["Destination_IATA"]).strip().upper(),
        "station": str(chosen["Catering_Loading_Airport_IATA"]).strip().upper(),
        "route_group": str(chosen["Route_Group"]).strip(),
        "historical_records": int(len(recent)),
        "dominant_share_pct": round(share * 100, 1),
        "last_seen": str(last_date.date()),
        "source": "Historical catering records (not a future timetable)",
    }
    same = recent.loc[(recent["Origin_IATA"] == chosen["Origin_IATA"]) & (recent["Destination_IATA"] == chosen["Destination_IATA"])]
    counts = same["Aircraft_Model"].value_counts()
    counts = {str(k): int(n) for k,n in counts.items() if n > 0 and str(k).upper() != "UNSPECIFIED"}
    result["historical_aircraft_counts"] = counts
    if counts:
        best = max(counts, key=counts.get)
        result["historical_aircraft_suggestion"] = best if counts[best] / max(1,len(same)) >= .75 else None
    else:
        result["historical_aircraft_suggestion"] = None
    if not all(re.fullmatch(r"[A-Z]{3}", result[key])
               for key in ("origin", "destination", "station")):
        raise ValueError("Historical airport codes are incomplete or invalid.")
    if result["origin"] == result["destination"]:
        raise ValueError("Invalid historical route: identical airports.")
    if result["route_group"].upper() in ("", "UNSPECIFIED", "NAN"):
        raise ValueError("Historical route group is unavailable.")
    return result



# CREWSAFE_INFER_SERVICE_FIELDS_V2
def infer_historical_service_fields(flight_number, route_profile):
    """Resolve meal window/entitlement using recent matching historical flights.

    These values are *historical assumptions*, not a verified future menu.
    Do not silently choose a category when historical observations conflict.
    """
    import pandas as pd
    import re
    _, history = data()
    number = re.sub(r"\s+", "", str(flight_number or "").upper())
    stored = (history["Flight_Number"].astype(str).str.upper()
              .str.replace(r"\s+", "", regex=True))
    same = history.loc[
        (stored == number)
        & (history["Origin_IATA"] == route_profile["origin"])
        & (history["Destination_IATA"] == route_profile["destination"])
        & (history["Catering_Loading_Airport_IATA"] == route_profile["station"])
        & (history["Route_Group"] == route_profile["route_group"]),
        ["Flight_Date", "Meal_Window_Type", "Meal_Entitlement_Type"]
    ]
    if same.empty:
        raise ValueError(
            "Cannot infer historical meal service for this flight and route."
        )
    dates = pd.to_datetime(same["Flight_Date"], errors="coerce")
    latest = dates.max()
    if pd.isna(latest):
        raise ValueError("Historical service dates are unavailable.")
    recent = same.loc[dates >= latest - pd.Timedelta(days=90)]
    columns = ["Meal_Window_Type", "Meal_Entitlement_Type"]
    pairs = recent[columns].dropna().astype(str).apply(lambda col: col.str.strip())
    valid = ~pairs.apply(lambda col: col.str.upper().isin(["", "UNSPECIFIED", "NONE", "NAN"])).any(axis=1)
    pairs = pairs.loc[valid]
    if pairs.empty:
        raise ValueError("Cannot infer historical meal service for this flight.")
    counts = pairs.value_counts()
    share = float(counts.iloc[0]) / len(recent)
    if share < 0.70:
        raise ValueError("Historical meal service is ambiguous for " + number + "; no reliable forecast can be generated without verification.")
    window, entitlement = counts.index[0]
    return {"meal_window": str(window), "entitlement": str(entitlement)}

def predict_future(values):
    # Offline audit callers may omit this new input; the HTTP planner requires it.
    total_passengers = (parse_total_passengers(values["total_passengers"])
                        if "total_passengers" in values else None)
    # Derive hidden route features from the historical lookup on the server,
    # so browser-supplied values cannot silently override them.
    inferred = lookup_historical_flight(values.get("flight_number"))
    values = dict(values)
    for field in ("origin", "destination", "station", "route_group"):
        values[field] = inferred[field]
    values.pop("distance_km", None)
    values.pop("complimentary", None)

    # The form no longer requests these two fields.
    # Infer them only from compatible recent historical records.
    values.update(infer_historical_service_fields(
        values.get("flight_number"), inferred
    ))

    model = future_model()
    history = model["historical"]

    flight_number = clean_text(
        values.get("flight_number")
    )

    if not re.fullmatch(
        r"[A-Z0-9 ]{3,16}",
        flight_number,
    ):
        raise ValueError(
            "Enter a valid flight identifier, e.g. 6E749."
        )

    try:
        flight_day = date.fromisoformat(
            str(values.get("flight_date", ""))
        )
    except ValueError:
        raise ValueError(
            "Enter a valid departure date."
        )

    if flight_day < date.today():
        raise ValueError(
            "Choose today or a future departure date."
        )

    if flight_day <= model["last_date"]:
        raise ValueError(
            "The date must be later than the "
            "last historical training date."
        )

    cleaned = {
        field: clean_text(values.get(field))
        for field in FIELDS
    }

    for key in ("origin", "destination", "station"):
        if not re.fullmatch(
            r"[A-Z]{3}",
            cleaned[key],
        ):
            raise ValueError(
                f"{key} must be a three-letter IATA code."
            )

    if cleaned["origin"] == cleaned["destination"]:
        raise ValueError(
            "Origin and destination must differ."
        )

    for key in ("aircraft", "route_group",
                "meal_window", "entitlement"):
        if not cleaned[key]:
            raise ValueError(
                f"Please select {key.replace('_', ' ')}."
            )

    try:
        percentile = float(
            values.get("percentile", 0.90)
        )
    except (ValueError, TypeError):
        raise ValueError("Invalid buffer percentile.")

    if percentile not in (0.85, 0.90, 0.95, 0.98):
        raise ValueError(
            "Choose 85th, 90th, 95th or 98th."
        )

    manual_distance = values.get("distance_km")

    if manual_distance not in (None, ""):
        try:
            distance = float(manual_distance)
        except (ValueError, TypeError):
            raise ValueError(
                "Route distance must be numeric."
            )

        distance_source = "Manually entered"
    else:
        distance, distance_source = estimate_route_distance(
            history,
            cleaned["origin"],
            cleaned["destination"],
        )

        if distance is None:
            raise ValueError(
                "No historical distance found for this route. "
                "Enter the planned route distance in kilometres."
            )

    if not np.isfinite(distance) or not 20 <= distance <= 20000:
        raise ValueError(
            "Route distance must be between 20 and 20,000 km."
        )

    confirmed_prebook = parse_optional_count(
        values.get("confirmed_prebook"),
        "Confirmed paid pre-booked meals",
    )

    complimentary = parse_optional_count(
        values.get("complimentary"),
        "Confirmed complimentary meal requirements",
    )

    row = make_future_row(
        cleaned, flight_day, distance, model["known_categories"]
    )

    if model["estimator"] is not None:
        forecast = float(
            model["estimator"].predict(
                features(row)
            )[0]
        )
    else:
        forecast = float(
            baseline(
                model["training"],
                row,
            )[0]
        )

    # V1 is retained as the validated fallback. V2 is a separately trained,
    # locally saved artifact; HTTP requests never train either model.
    from catering_demand_v2 import load_bundle, future_inputs, menu_plan
    bundle = load_bundle()
    expected = parse_optional_count(values.get("expected_passengers"), "Expected passengers")
    if expected is not None and expected > 600:
        raise ValueError("Expected passengers must be 0–600.")
    food_share = parse_optional_count(values.get("food_share", 100), "Food share percentage")
    if food_share is None or food_share > 100:
        raise ValueError("Food share must be 0–100 percent.")
    v2 = future_inputs(bundle, row, flight_number, expected)
    mode = str(values.get("forecast_mode", "auto"))
    if mode not in ("v2", "auto", "v1"):
        raise ValueError("Unknown forecast mode.")
    if mode == "v1" and expected is not None:
        raise ValueError("V1 does not use passenger input. Choose V2 or clear Expected passengers.")
    reserve_pct = parse_optional_count(values.get("snack_reserve_pct", 30), "Extra packaged snack reserve")
    if reserve_pct is None or reserve_pct > 100:
        raise ValueError("Extra packaged snack reserve must be 0–100 percent.")
    v1_forecast = max(0.0, forecast)
    use_v2 = mode == "v2" or (mode == "auto" and (bundle["report"]["selected_default"] == "V2" or expected is not None))
    selected_name = model["selected"] + " (V1)"
    selected_wape = model["test_wape"]
    buffer_model = model
    if use_v2:
        forecast = v2["forecast"]
        selected_name = "Histogram Gradient Boosting (V2)"
        selected_wape = bundle["report"]["v2_conditional_actual_pax_test" if expected is not None else "v2_test"]["wape"]
        buffer_model = {"validation": bundle["scenario_validation" if expected is not None else "validation"]}
    forecast = max(0, forecast)
    ratio, evidence, capped = calculate_buffer(buffer_model, row, percentile)

    envelope = int(
        np.ceil(forecast * (1 + ratio))
    )

    food_plan = menu_plan(bundle, row, int(np.ceil(forecast)), envelope,
                          v2["duration"] if v2["duration"] is not None else np.nan, food_share, reserve_pct)
    planned_stock = envelope + food_plan["snack_reserve_units"]
    # New independent forecast-conditioned plan; legacy keys remain API-compatible.
    from catering_unified_planner import historical_context
    from catering_purchase_scenario_v33 import historical_meals, plan as purchase_plan
    _, full_history = data()
    hot, matched, duration = historical_context(full_history, row, flight_number)
    meal_context = passenger_meal_context(
        historical_meals(full_history, row, flight_number), total_passengers)
    unified = purchase_plan(row, forecast, hot, duration, meal_context, percentile, compare_strategies=values.get("compare_strategies") is True)
    from catering_beverage_supplies import supply_plan
    unified["passenger_count_source"] = "user_entered" if total_passengers is not None else "historical_estimate"
    unified["beverage_supplies"] = supply_plan(unified)
    unified.update(historical_matches=matched, duration_minutes=duration)
    provisional_total = None

    if (
        confirmed_prebook is not None
        and complimentary is not None
    ):
        provisional_total = (
            confirmed_prebook
            + complimentary
            + planned_stock
        )

    warnings = [
        "Synthetic historical-data forecast. "
        "Not verified against live IndiGo operations.",
        "Flight number and schedule have not "
        "been independently verified.",
        "Planning envelope is not a catering "
        "order or aircraft-capacity approval.",
    ]

    warnings.append("Food quantities are an estimated split using primary-menu label frequencies, not observed product sales. Food share is a user planning assumption; no separate beverage or bar quantities are inferred.")
    if expected is not None:
        warnings.append("Passenger-input scenario: evaluation with recorded historical passenger counts is a retrospective proxy, not proof of real pre-departure accuracy.")
    if v2["matching_flight_aircraft_records"] < 3:
        warnings.append("Few or no matching flight/aircraft records; broader historical profiles were used. Verify aircraft and planned timetable.")
    if use_v2 and bundle["report"]["selected_default"] != "V2":
        warnings.append("V2 planning mode selected explicitly; V1 had lower historical validation WAPE. V2 is not proven more accurate in automatic mode.")
    if not use_v2:
        warnings.append("V1 benchmark selected. V1 does not use expected passenger count or the new flight-specific profile features.")
    warnings.append("Packaged snack reserve is a user-defined inventory policy, additional to the calibrated base stock. Check storage, expiry, cart capacity and stock already onboard.")
    if flight_day >= date(2026, 11, 1):
        warnings.append(
            "The forecast date follows the historical "
            "dataset and November 2026 menu changes. "
            "New-product demand is not independently validated."
        )

    if capped:
        warnings.append(
            "The historical planning buffer exceeded "
            "25% and was capped for this scenario."
        )

    for key, col in FIELDS.items():
        known = set(model["known_categories"][col])

        if row.iloc[0][col] not in known:
            warnings.append(
                f"{key.replace('_', ' ').title()} "
                "was not represented in the full eligible "
                "training data."
            )

    if confirmed_prebook is None or complimentary is None:
        warnings.append(
            "Total meal uplift is unavailable because "
            "one or both confirmed meal-obligation "
            "inputs were left blank."
        )

    if cleaned["entitlement"] != "UNSPECIFIED":
        warnings.append(
            "Selected entitlement category must "
            "be checked against current airline rules."
        )

    return {
        "historical_route_lookup": inferred,
        "onboard_plus_paid": (
            None if confirmed_prebook is None
            else int(confirmed_prebook + planned_stock)
        ),
        "flight_number": flight_number,
        "flight_date": flight_day.isoformat(),
        "origin": cleaned["origin"],
        "destination": cleaned["destination"],
        "catering_station": cleaned["station"],
        "selected_model": selected_name,
        "demand_v2_context": v2,
        "food_plan": food_plan,
        "unified_inventory_plan": unified,
        "purchase_scenario_note": "V3.3 is a simulated purchase and pack-cost scenario; legacy forecast fields retain their original historical meaning. Historical business-impact report does not evaluate this scenario.",
        "forecast_mode": mode,
        "comparison": {"v1_forecast": round(v1_forecast, 2), "v2_forecast": round(v2["forecast"], 2),
                       "v1_validation_wape": bundle["report"]["v1_validation"]["wape"],
                       "v2_validation_wape": bundle["report"]["v2_validation"]["wape"]},
        "planned_onboard_stock": planned_stock,
        "default_model_selection": bundle["report"]["selected_default"],
        "training_rows": model["training_rows"],
        "last_training_date": str(model["last_date"]),
        "historical_test_wape_pct": selected_wape,
        "historical_test_wape_basis": "Recorded-passenger conditional proxy" if expected is not None else "Automatic historical-estimate mode",
        "predicted_onboard_sales": round(forecast, 2),
        "rounded_onboard_forecast": int(np.ceil(forecast)),
        "planning_buffer_pct": round(ratio * 100, 2),
        "planning_envelope": envelope,
        "validation_evidence": evidence,
        "distance_km": round(distance, 1),
        "distance_source": distance_source,
        "confirmed_prebook": confirmed_prebook,
        "complimentary_requirements": complimentary,
        "provisional_total": provisional_total,
        "approved_order": False,
        "warnings": warnings,
    }


PAGE = r"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Future Flight Catering Forecast</title>
<style>
*{box-sizing:border-box}
[hidden]{display:none!important}
body{
 font:13px "Segoe UI",Arial,sans-serif;
 background:#f4f7fc;color:#182d4d;
 margin:0;padding:6px
}
h2{font-size:21px;margin:4px 0 8px}
h3{font-size:15px}
p{line-height:1.6;color:#74829a}
.panel{
 background:white;border:1px solid #dfe7f2;
 border-radius:14px;padding:20px;margin:12px 0
}
.grid{
 display:grid;grid-template-columns:
 repeat(auto-fit,minmax(230px,1fr));
 gap:15px
}
.field{display:flex;flex-direction:column;gap:6px}
label{font-weight:650;font-size:12px;color:#506280}
input,select{
 width:100%;padding:11px;
 background:white;border:1px solid #d5dfef;
 border-radius:8px;font:inherit;color:#17294a
}
button{
 background:#2357be;color:white;border:0;
 border-radius:9px;padding:13px 22px;
 cursor:pointer;font-weight:700;margin-top:16px
}
.cards{
 display:grid;grid-template-columns:
 repeat(auto-fit,minmax(180px,1fr));
 gap:12px
}
.card{
 background:#f4f7fc;border-radius:12px;
 padding:15px
}
.card small{color:#75839a}
.card strong{display:block;font-size:24px;margin-top:8px}
.divider{height:1px;background:#e5eaf2;margin:18px 0}
.sub{color:#73839a;font-size:12px}
.error{color:#a33333}
.food-table{width:100%;border-collapse:collapse;font-size:13px}
.food-table th,.food-table td{padding:11px 10px;text-align:left;border-bottom:1px solid #e5eaf2}
.food-table th{background:#edf2fb;color:#506280}
.food-table td:nth-child(n+3),.food-table th:nth-child(n+3){text-align:right}
.food-table tfoot{background:#f4f7fc;font-weight:700}
.notice{
 padding:10px;background:#f3f6fb;
 border-radius:8px;margin-top:8px
}
</style>
</head>
<body>
<div class="panel">
 <h2>AI Demand Planner</h2>
 <p>
 Enter a flight number, date and total number of passengers to plan onboard food and drinks.
 </p>

 <form id="forecastForm">
<p class="sub">Simulated planning estimates · Historical menu reference (through Sep 2026).</p>
  <p id="flightLookupNote" class="sub">
   Enter a flight number to auto-fill the historical route.
  </p>
  <div class="grid">
   <div class="field">
    <label>Flight number</label>
    <input name="flight_number"
     placeholder="e.g. 6E749" required maxlength="16">
   </div>

   <div class="field">
    <label>Departure Date</label>
    <input name="flight_date"
     id="flightDate" type="date" required>
   </div>

   <div class="field">
    <label>Origin airport (IATA)</label>
    <input name="origin" placeholder="DEL"
     minlength="3" maxlength="3" required readonly>
   </div>

   <div class="field">
    <label>Destination airport (IATA)</label>
    <input name="destination" placeholder="BLR"
     minlength="3" maxlength="3" required readonly>
   </div>

   <div class="field">
    <label>Catering uplift station</label>
    <input name="station" id="station" placeholder="Auto-filled from flight number" readonly required>
   </div>

   <div class="field">
    <label>Aircraft model</label>
    <select name="aircraft" id="aircraft" required></select>
   </div>

   

   

   

   


   <div class="field">
    <label for="totalPassengers">Total number of passengers</label>
    <input name="total_passengers" id="totalPassengers" type="number"
     min="1" max="600" step="1" placeholder="e.g. 181" required>
   </div>

   <div class="field">
    <label>Stock protection level</label>
    <select name="percentile">
     <option value="0.85">85th</option>
     <option value="0.90" selected>90th</option>
     <option value="0.95">95th</option>
     <option value="0.98">98th</option>
    </select>
   </div>
  </div>

  <button type="submit" id="generate">
   Generate Food &amp; Beverage Plan
  </button>
 </form>
 <p id="status" class="sub"></p>
</div>

<div class="panel" id="results" hidden>
 <h2 id="flightTitle">Forecast Results</h2>
 <div class="cards">
  <div class="card">
   <small>Expected food purchases</small>
   <strong id="predicted">—</strong>
  </div>
  <div class="card">
   <small>Recommended food stock</small>
   <strong id="buffer">—</strong>
  </div>
  <div class="card">
   <small>Recommended drink servings</small>
   <strong id="envelope">—</strong>
  </div>
 </div>
 <p id="purchaseSummary" class="sub"></p>
 <p id="drinkSources" class="sub"></p>
 <p id="planCost" class="sub"></p>
 <div class="divider"></div>
 <h3>Food &amp; Munchies Loading Plan</h3>
 <small class="sub">Onboard food sales only. Pre-booked and included food must be planned separately.</small>
 <p id="planAlert" class="sub" role="status" hidden></p>
 <label style="display:flex;align-items:center;gap:8px;margin:12px 0"><input type="checkbox" id="useExisting" style="width:auto"> Account for confirmed reusable snacks already onboard</label>
 <p id="reuseNote" class="sub" hidden>Enter only sealed, unexpired Munchies approved for reuse on this aircraft. No automatic stock transfer is assumed. Excess stock is not counted toward loading.</p>
 <div style="overflow-x:auto"><table class="food-table">
 <thead><tr><th>Menu item</th><th>Category</th><th>Expected requests</th><th>Recommended stock</th><th class="existing-col" hidden>Usable onboard</th><th>New units to load</th></tr></thead>
 <tbody id="foodRows"></tbody><tfoot id="foodTotals"></tfoot>
 </table></div>
 <p id="foodSummary" class="sub" aria-live="polite"></p>
 <div id="hotSection" hidden>
 <div class="divider"></div><h3>Hot Beverage Preparation Plan</h3>
 <p class="sub">Servings to prepare onboard. Materials are not prepared cups.</p>
 <div style="overflow-x:auto"><table class="food-table"><thead><tr><th>Beverage</th><th>Preparation material</th><th>Expected servings</th><th>Planned servings</th><th>Material needed</th><th>Packs to load</th></tr></thead><tbody id="hotRows"></tbody><tfoot id="hotTotals"></tfoot></table></div>
 </div>
 <div id="coldSection" hidden>
 <div class="divider"></div><h3>Cold Beverage Loading Plan</h3>
 <div style="overflow-x:auto"><table class="food-table"><thead><tr><th>Beverage</th><th>Serving method</th><th>Expected servings</th><th>Planned servings</th><th>Liquid needed</th><th>Containers to load</th></tr></thead><tbody id="coldRows"></tbody><tfoot id="coldTotals"></tfoot></table></div>
 </div>
 <div id="suppliesSection"><div class="divider"></div><h3>Beverage Preparation &amp; Catering Supplies</h3>
 <div class="cards" id="supplyCards"></div>
 <p class="sub">Illustrative recipe and pack sizes; not verified IndiGo specifications. Water shown is for hot drink preparation only, not total aircraft water uplift. Pack rounding may leave unused material. Confirm actual supplies and existing stock before loading.</p>
 </div>
</div>

<script>
const $=id=>document.getElementById(id);
const fmt=n=>Number(n).toLocaleString("en-IN",{
 maximumFractionDigits:2
});
const esc=s=>String(s??"")
 .replace(/&/g,"&amp;")
 .replace(/</g,"&lt;")
 .replace(/>/g,"&gt;")
 .replace(/"/g,"&quot;");

function localISO(d){
 return [
  d.getFullYear(),
  String(d.getMonth()+1).padStart(2,"0"),
  String(d.getDate()).padStart(2,"0")
 ].join("-");
}

const today=new Date();
const tomorrow=new Date(today);
tomorrow.setDate(today.getDate()+1);

$("flightDate").min=localISO(today);
$("flightDate").value=localISO(tomorrow);

async function loadOptions(){
 const response=await fetch(
  "/api/catering/future-options"
 );

 const data=await response.json();

 if(!response.ok){
  throw Error(data.error||"Options unavailable");
 }

 for(const name of ["aircraft"]){
  const select=$(name);
  const placeholder=document.createElement("option");
  placeholder.value="";
  placeholder.textContent="Select "+name.replaceAll("_"," ");
  select.appendChild(placeholder);

  for(const value of data[name]||[]){
   const option=document.createElement("option");
   option.value=value;
   option.textContent=value;
   select.appendChild(option);
  }
 }
}


// Historical autofill; not a live flight timetable.
let flightLookupTimer = null;
let flightLookupSequence = 0;
let lastAircraftFlight = null;
async function resolveFlightRoute(){
  const sequence = ++flightLookupSequence;
  const flightBox = document.querySelector('input[name="flight_number"]');
  const number = flightBox.value.trim();
  const origin = document.querySelector('input[name="origin"]');
  const destination = document.querySelector('input[name="destination"]');
  const station = document.querySelector('input[name="station"]');
  origin.value = ""; destination.value = ""; station.value = "";
  if(number.length < 3){
    $("flightLookupNote").textContent = "Enter a flight number to find the historical route.";
    return;
  }
  $("flightLookupNote").textContent = "Looking up the historical flight...";
  try{
    const response = await fetch(
      "/api/catering/flight-lookup?flight_number=" + encodeURIComponent(number)
    );
    const result = await response.json();
    if(sequence !== flightLookupSequence || flightBox.value.trim() !== number) return;
    if(!response.ok) throw Error(result.error || "Route not found");
    origin.value = result.origin;
    destination.value = result.destination;
    station.value = result.station;
    const aircraft=$("aircraft"), suggested=result.historical_aircraft_suggestion;
    if(lastAircraftFlight !== result.flight_number){
      aircraft.value = "";
      if(suggested && Array.from(aircraft.options).some(o=>o.value===suggested)) aircraft.value=suggested;
      lastAircraftFlight = result.flight_number;
    }
    $("flightLookupNote").textContent =
      "Historical match: " + result.historical_records +
      " recent records; last seen " + result.last_seen +
      ". Historical aircraft: " + Object.entries(result.historical_aircraft_counts||{}).map(([a,n])=>a+" ("+n+")").join(", ") + ". Verify the future timetable and aircraft before using this forecast.";
  }catch(error){
    if(sequence === flightLookupSequence){
      $("flightLookupNote").textContent = "Route lookup: " + error.message;
    }
  }
}
const flightNumberBox = document.querySelector('input[name="flight_number"]');
flightNumberBox.addEventListener("input", () => {
  clearTimeout(flightLookupTimer);
  ++flightLookupSequence;
  flightLookupTimer = setTimeout(resolveFlightRoute, 450);
});
flightNumberBox.addEventListener("blur", resolveFlightRoute);

let activePlan=null;
function updateUplift(){
 if(!activePlan)return;
 const reuse=$("useExisting").checked;
 $("reuseNote").hidden=!reuse;
 document.querySelectorAll(".existing-col").forEach(x=>x.hidden=!reuse);
 let food=0,used=0,excess=0;
 for(const [idx,i] of activePlan.items.entries()){
   if(!i.sku.startsWith("FOOD_"))continue;
   const input=$("onboard_"+idx);
   const raw=reuse&&input?Number(input.value):0;
   const available=Number.isFinite(raw)?Math.max(0,Math.min(1000,Math.floor(raw))):0;
   if(input&&reuse&&input.value!==""&&String(available)!==input.value)input.value=String(available);
   const applied=Math.min(available,i.target_stock);
   const fresh=i.target_stock-applied;
   used+=applied;excess+=available-applied;
   food+=fresh;
   $("fresh_"+idx).textContent=fmt(fresh);
 }
 $("foodTotals").innerHTML=`<tr><td colspan="2">Total</td><td>${fmt(activePlan.expected_food)}</td><td>${fmt(activePlan.food_target)}</td><td class="existing-col" ${reuse?"":"hidden"}>${fmt(used)}</td><td>${fmt(food)}</td></tr>`;
 $("foodSummary").textContent="New food units to load: "+fmt(food)+(reuse?" · "+fmt(used)+" existing units used toward targets":"")+(excess?" · "+fmt(excess)+" excess onboard units need review":"");
}
function showUnifiedPlan(plan){
 activePlan=plan;$("useExisting").checked=false;
 const notes=[];
 if(!plan.drinks_allowed)notes.push("Non-water drinks excluded by the short-service scenario.");
 if(!plan.hot_service)notes.push("Hot items excluded under historical service rules.");
 if(plan.assortment_reduced)notes.push("Assortment reduced to fit assumed capacity.");
 if(plan.protection_capped)notes.push("Selected total stock protection target is not fully met under the modeled cost and resource limits.");
 if(plan.profile_source!=="exact_group")notes.push("Broader historical product mix used.");
 if(plan.expected_food>plan.food_target||plan.expected_drinks>plan.drink_target)notes.push("Recommended stock is below expected requests for a category.");
 if(plan.items.some(i=>i.target_stock<i.estimated_requests))notes.push("Some individual items may run short under the selected policy.");
 const alert=$("planAlert");alert.textContent=notes.join(" ");alert.hidden=!notes.length;
 $("foodRows").innerHTML=plan.items.map((i,idx)=>!i.sku.startsWith("FOOD_")?"":`<tr><td>${esc(i.name)}</td><td>${esc(i.category)}</td><td>${fmt(i.estimated_requests)}</td><td>${fmt(i.target_stock)}</td><td class="existing-col" hidden>${i.carryover_allowed?`<input id="onboard_${idx}" type="number" min="0" max="1000" step="1" value="0" aria-label="Confirmed usable ${esc(i.name)}" style="width:75px">`:"—"}</td><td><strong id="fresh_${idx}"></strong></td></tr>`).join("");
 $("foodRows").querySelectorAll("input").forEach(x=>x.addEventListener("input",updateUplift));updateUplift();
 showBeverageSupplies(plan.beverage_supplies);
}
function showBeverageSupplies(b){
 if(!b)throw Error("Beverage supply plan unavailable. Check the V3.1 installation.");
 $("suppliesSection").hidden=!activePlan.drinks_allowed;
 $("hotSection").hidden=!b.hot.length;$("coldSection").hidden=!b.cold.length||!activePlan.drinks_allowed;
 const qty=(n,u)=>fmt(n)+" "+u;
 for(const [key,rows] of [["hot",b.hot],["cold",b.cold]]){
   $(key+"Rows").innerHTML=rows.map(r=>`<tr><td>${esc(r.name)}</td><td>${key==="hot"?esc(r.material):"Ready-made / poured"}</td><td>${fmt(r.expected_servings)}</td><td>${fmt(r.recommended_servings)}</td><td>${qty(r.quantity_required,esc(r.unit))}</td><td><strong>${fmt(r.packs_to_load)} × ${qty(r.pack_size,esc(r.unit))}</strong></td></tr>`).join("");
   $(key+"Totals").innerHTML=`<tr><td colspan="2">Total servings</td><td>${fmt(rows.reduce((a,r)=>a+r.expected_servings,0))}</td><td>${fmt(rows.reduce((a,r)=>a+r.recommended_servings,0))}</td><td colspan="2"></td></tr>`;
 }
 const cards=[];
 if(b.hot.length)cards.push(["Hot drink cups",fmt(b.hot_cups)],["Stirrers (assumed)",fmt(b.stirrers)],["Hot preparation water",fmt(b.hot_preparation_water_ml/1000)+" L"]);
 if(b.cold.length&&activePlan.drinks_allowed)cards.push(["Cold drink cups",fmt(b.cold_cups)],["Cold liquid needed",fmt(b.cold_liquid_required_ml/1000)+" L"],["Cold liquid in full containers",fmt(b.cold_liquid_loaded_ml/1000)+" L"]);
 $("supplyCards").innerHTML=cards.map(([k,v])=>`<div class="card"><small>${esc(k)}</small><strong>${esc(v)}</strong></div>`).join("");
}
$("useExisting").addEventListener("change",updateUplift);
$("forecastForm").addEventListener("submit",async e=>{
 e.preventDefault();

 const button=$("generate");
 button.disabled=true;
 $("status").className="sub";
 $("status").textContent="Preparing stock plan...";
 $("results").hidden=true;

 try{
  const values=Object.fromEntries(
   new FormData(e.target).entries()
  );

  const response=await fetch(
   "/api/catering/future-forecast",{
    method:"POST",
    headers:{"Content-Type":"application/json"},
    body:JSON.stringify(values)
   }
  );

  const d=await response.json();

  if(!response.ok){
   throw Error(d.error||"Forecast failed");
  }

  $("flightTitle").textContent=
   d.flight_number+" · "+d.origin+" → "+
   d.destination+" · "+d.flight_date;

  const plan=d.unified_inventory_plan;
  if(!plan) throw Error("Unified inventory plan unavailable. Check the update installation.");
  $("predicted").textContent=fmt(plan.expected_food)+" items";
  $("purchaseSummary").textContent="Total passengers: "+fmt(plan.passengers)+" · Estimated purchasing passengers: "+fmt(plan.buyers)+" · Assumed purchase rate: "+plan.purchase_rate_range.map(x=>fmt(x*100)+"%").join("–");
  $("drinkSources").textContent="Estimated drinks: "+fmt(plan.expected_drinks)+" servings · Onboard orders ≈ "+fmt(Math.round(plan.drink_sources.onboard))+" · Pre-booked meals ≈ "+fmt(Math.round(plan.drink_sources.prebook))+" · Included meals ≈ "+fmt(Math.round(plan.drink_sources.included))+". ";
  $("planCost").textContent=({balanced:"Balanced plan",profit:"Profit-focused plan",service:"Service-focused plan"}[plan.strategy]||"Stock plan")+" · Estimated stock cost before snack reuse: ₹"+fmt(plan.estimated_pack_purchase_cost_inr)+" (assumed prices; excludes pre-booked and included food)";
  $("buffer").textContent=fmt(plan.food_target)+" units";
  $("envelope").textContent=fmt(plan.drink_target)+" servings";
  showUnifiedPlan(plan);
  $("results").hidden=false;
  $("status").textContent="Stock plan ready.";

 }catch(error){
  $("status").textContent=
   "Unable to forecast: "+error.message;
  $("status").className="error";

 }finally{
  button.disabled=false;
 }
});

loadOptions().catch(error=>{
 $("status").textContent=error.message;
 $("status").className="error";
});
</script>
</body>
</html>
"""


def register_future_forecast(app):

    @app.get("/api/catering/flight-lookup")
    def catering_flight_lookup():
        number = request.args.get("flight_number", "")
        try:
            return jsonify(lookup_historical_flight(number))
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 422

    @app.get("/api/catering/future-options")
    def future_options_api():
        try:
            return jsonify(historical_options())
        except Exception as exc:
            app.logger.exception("Future options failed")
            return jsonify({"error": str(exc)}), 500

    @app.post("/api/catering/future-forecast")
    def future_forecast_api():
        payload = request.get_json(silent=True)

        if not isinstance(payload, dict):
            return jsonify({
                "error": "A JSON object is required."
            }), 400

        try:
            parse_total_passengers(payload.get("total_passengers"))
            return jsonify(predict_future(payload))

        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

        except Exception as exc:
            app.logger.exception("Future forecast failed")
            return jsonify({"error": str(exc)}), 500

    @app.get("/catering-future")
    def future_forecast_page():
        return Response(PAGE, mimetype="text/html")
