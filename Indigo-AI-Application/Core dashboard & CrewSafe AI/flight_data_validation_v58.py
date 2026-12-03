
# ============================================================
# 6E CREWSAFE AI - VERSION 5.8
# FILE 2: FLIGHT DATA VALIDATION ENGINE
# ============================================================
#
# INPUTS:
#   fact_flight_daily_operations.csv
#   fact_crew_duty.csv
#   dim_pilot.csv
#   dim_cabin_crew.csv
#   payroll_targets_v58.csv
#
# FEATURES:
#   1. Flight-level source reconciliation
#   2. Duplicate and ambiguous flight detection
#   3. Airport timezone mapping
#   4. UTC and local timestamp reconstruction
#   5. Scheduled and actual departure separation
#   6. Estimated arrival timestamps
#   7. Midnight and timezone crossing support
#   8. Aircraft family validation
#   9. Crew staffing validation
#  10. Preservation of source-recorded crew identities
#  11. Estimated positioning seat availability
#  12. Pilot and senior cabin connectivity analysis
#  13. Monthly payroll workload feasibility
#  14. SQLite database and CSV exports
#  15. Source checksum protection
#  16. Built-in self-test
#
# IMPORTANT:
#   This is a data preparation module.
#   It does not generate crew assignments.
#   It does not certify DGCA compliance.
#
# Python 3.11+
# Windows timezone dependency:
#     python -m pip install tzdata
# ============================================================


import argparse
import csv
import hashlib
import json
import math
import re
import sqlite3
import tempfile

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


# ============================================================
# SECTION 1 - CONFIGURATION
# ============================================================

VERSION = "5.8"

BASE = Path(__file__).resolve().parent

DEFAULT_OUTPUT = (
    BASE
    / "generated_datasets"
    / "flight_validation_v58"
)

DEFAULT_PAYROLL = (
    BASE
    / "generated_datasets"
    / "payroll_v58"
    / "payroll_targets_v58.csv"
)

UTC = timezone.utc

BATCH_SIZE = 10000

MIN_CONNECTION_MINUTES = 40

MAX_CONNECTION_MINUTES = 180

MAX_DEPARTURE_DELAY_HOURS = 48

EPSILON = 0.000001


# ============================================================
# SECTION 2 - ACTUAL SOURCE COLUMN MAPPINGS
# ============================================================

KEY_COLUMNS = {
    "day": "Flight_Date",
    "flight_no": "Flight_Number",
    "origin": "Origin_IATA",
    "dest": "Destination_IATA",
}

OPERATION_COLUMNS = {
    **KEY_COLUMNS,

    "origin_name": "Origin_Airport",
    "dest_name": "Destination_Airport",
    "route_code": "Route_Code",
    "domestic": "Domestic_International",

    "scheduled_raw": "Scheduled_Departure_Time",
    "actual_raw": "Actual_Departure_Time",
    "departure_delay": "Departure_Delay_Minutes",
    "arrival_delay": "Arrival_Delay_Minutes",

    "aircraft_code": "Aircraft_Code",
    "aircraft_model": "Aircraft_Model",

    "capacity": "Total_Seat_Capacity",
    "boarded": "Boarded_Passenger_Count",

    "flight_status": "Flight_Status",
    "cancelled": "Is_Cancelled",
}

DUTY_COLUMNS = {
    **KEY_COLUMNS,

    "fid": "Crew_Duty_Key",
    "operation_key": "Operation_Key",

    "origin_name": "Origin_Airport",
    "dest_name": "Destination_Airport",

    "aircraft_type": "Aircraft_Type",
    "capacity": "Total_Seat_Capacity",

    "duty_type": "Duty_Type",
    "synthetic": "Synthetic_Flag",

    "duty_departure_raw": "Scheduled_Departure_Time",
    "flight_hours": "Flight_Hours",
    "duty_hours": "Duty_Hours",

    "pilot_count": "Pilot_Count",
    "cabin_count": "Cabin_Crew_Count",
    "senior_count": "Senior_Cabin_Attendant_Count",
    "ordinary_count": "Cabin_Attendant_Count",

    "captain_iga": "Captain_IGA_Code",
    "officer_iga": "First_Officer_IGA_Code",
    "senior_iga": "Senior_Cabin_Attendant_IGA_Code",
    "lead_iga": "Lead_Cabin_Crew_IGA_Code",

    "assigned_base": "Assigned_Crew_Base",

    "layover_flag": "Layover_Flag",
    "layover_hours": "Layover_Duration_Hours",
    "layover_city": "Layover_City",
    "layover_hotel": "Layover_Hotel_Name",

    "hotel_rooms": "Hotel_Rooms_Booked",
    "hotel_cost": "Crew_Hotel_Cost_INR",

    "source_dgca_flag": "DGCA_FDTL_Compliant_Flag",
}

PAYROLL_REQUIRED = [
    "iga",
    "month",
    "crew_category",
    "target_status",
    "target_flying_hours",
    "target_duty_hours",
    "target_deadheads",
    "target_domestic_layover_days",
    "target_international_layovers",
    "target_airport_standby",
    "target_home_standby",
]


# ============================================================
# SECTION 3 - GENERAL UTILITIES
# ============================================================

def clean(value):
    # Preserve numeric zero.
    if value is None:
        return ""

    return str(value).strip()


def norm(value):
    return " ".join(
        clean(value).upper().split()
    )


def clean_id(value):
    value = norm(value)

    if value in {
        "",
        "NONE",
        "NULL",
        "NAN",
        "N/A",
        "NA",
        "-"
    }:
        return ""

    return value


def number(value):
    text = clean(value)

    if not text:
        return None

    try:
        result = float(text)

        if math.isfinite(result):
            return result

    except (ValueError, TypeError, OverflowError):
        pass

    return None


def nonnegative_number(value):
    result = number(value)

    if result is None or result < 0:
        return None

    return result


def nonnegative_int(value):
    result = nonnegative_number(value)

    if result is None:
        return None

    if not result.is_integer():
        return None

    return int(result)


def valid_flight_hours(value):
    result = number(value)

    if result is None:
        return None

    if not 0 < result <= 24:
        return None

    return result


def parse_bool(value):
    value = norm(value)

    if value in {"1", "1.0", "Y", "YES", "TRUE"}:
        return True

    if value in {"0", "0.0", "N", "NO", "FALSE"}:
        return False

    return None


def parse_date(value):
    try:
        return date.fromisoformat(
            clean(value)
        )

    except ValueError:
        return None


def valid_airport(value):
    return bool(
        re.fullmatch(
            r"[A-Z]{3}",
            norm(value)
        )
    )


def valid_flight_number(value):
    return bool(
        re.fullmatch(
            r"[A-Z0-9]+",
            norm(value)
        )
    )


def iso(timestamp):
    if timestamp is None:
        return ""

    return datetime.fromtimestamp(
        timestamp,
        UTC
    ).isoformat()


def round_or_none(value, digits=4):
    return (
        round(value, digits)
        if value is not None
        else None
    )


def locate(filename):
    for folder in (
        BASE,
        BASE.parent,
        BASE.parent.parent
    ):
        path = folder / filename

        if path.is_file():
            return path

    raise FileNotFoundError(
        f"Cannot locate {filename}. "
        "Pass its complete path."
    )


def original_duty_source():
    report = (
        BASE
        / "generated_datasets"
        / "cabin_enrichment_report.json"
    )

    if report.is_file():

        with report.open(
            encoding="utf-8"
        ) as file:
            data = json.load(file)

        source = data.get(
            "original_source"
        )

        if source and Path(source).is_file():
            return Path(source)

    return locate(
        "fact_crew_duty.csv"
    )


def sha256(path):
    digest = hashlib.sha256()

    with Path(path).open("rb") as file:

        for chunk in iter(
            lambda: file.read(4 * 1024 * 1024),
            b""
        ):
            digest.update(chunk)

    return digest.hexdigest()


def read_csv(path, required):
    file = Path(path).open(
        "r",
        encoding="utf-8-sig",
        newline=""
    )

    reader = csv.DictReader(file)

    headers = reader.fieldnames or []

    missing = set(required) - set(headers)

    if missing:
        file.close()

        raise ValueError(
            f"{path}: missing columns "
            f"{sorted(missing)}"
        )

    if len(headers) != len(set(headers)):
        file.close()

        raise ValueError(
            f"{path}: duplicate CSV headers"
        )

    return file, reader


# ============================================================
# SECTION 4 - AIRCRAFT FAMILY VALIDATION
# ============================================================

def aircraft_family(value):
    value = norm(value)

    if "A320" in value or "A321" in value:
        return "A320_A321"

    if any(
        token in value
        for token in ("ATR72", "ATR 72", "ATR-72")
    ):
        return "ATR72"

    if "A350" in value:
        return "A350"

    if "787" in value:
        return "B787"

    if "777" in value:
        return "B777"

    if "737" in value:
        return "B737"

    return ""


def endorsements(value):
    value = norm(value)

    result = set()

    tokens = (
        "A320", "A321",
        "ATR72", "ATR 72", "ATR-72",
        "A350", "787", "777", "737"
    )

    for token in tokens:

        if token in value:

            family = aircraft_family(token)

            if family:
                result.add(family)

    return result


# ============================================================
# SECTION 5 - BUILT-IN AIRPORT TIMEZONE MAPPING
# ============================================================

INDIAN_AIRPORTS = set("""
DEL BOM BLR HYD MAA CCU PNQ AMD GOI GOX NMI
IDR IXC IXZ LKO JAI ATQ VNS PAT BBI IXB
COK TRV CCJ CNN TRZ VGA VTZ IXE MYQ
NAG RPR GAU IMF DIB JRG TEZ SXR IXJ LEH
IXA IXR IXD IXU IXG STV BDQ JLR BHO GWL
AGR UDR JDH JSA RAJ HBX KLH IXM TIR
PNY CDP IXY BHU KNU GAY DBR DGH IXW RJA
PBD HDO IXS SHL KJB AIP
""".split())


AIRPORT_ZONES = {
    airport: "Asia/Kolkata"
    for airport in INDIAN_AIRPORTS
}

AIRPORT_ZONES.update({

    # South Asia
    "CMB": "Asia/Colombo",
    "JAF": "Asia/Colombo",
    "MLE": "Indian/Maldives",
    "KTM": "Asia/Kathmandu",
    "DAC": "Asia/Dhaka",
    "CGP": "Asia/Dhaka",

    # Southeast Asia
    "BKK": "Asia/Bangkok",
    "DMK": "Asia/Bangkok",
    "HKT": "Asia/Bangkok",
    "CNX": "Asia/Bangkok",
    "KBV": "Asia/Bangkok",

    "SIN": "Asia/Singapore",

    "KUL": "Asia/Kuala_Lumpur",
    "PEN": "Asia/Kuala_Lumpur",
    "LGK": "Asia/Kuala_Lumpur",
    "JHB": "Asia/Kuala_Lumpur",

    "DPS": "Asia/Makassar",
    "CGK": "Asia/Jakarta",

    "HAN": "Asia/Ho_Chi_Minh",
    "SGN": "Asia/Ho_Chi_Minh",
    "DAD": "Asia/Ho_Chi_Minh",
    "PQC": "Asia/Ho_Chi_Minh",

    "RGN": "Asia/Yangon",
    "MDL": "Asia/Yangon",

    "PNH": "Asia/Phnom_Penh",
    "VTE": "Asia/Vientiane",

    # East Asia
    "HKG": "Asia/Hong_Kong",
    "CAN": "Asia/Shanghai",
    "PVG": "Asia/Shanghai",
    "PEK": "Asia/Shanghai",
    "SZX": "Asia/Shanghai",

    "NRT": "Asia/Tokyo",
    "HND": "Asia/Tokyo",
    "KIX": "Asia/Tokyo",
    "ICN": "Asia/Seoul",

    # Middle East
    "DXB": "Asia/Dubai",
    "AUH": "Asia/Dubai",
    "SHJ": "Asia/Dubai",
    "RKT": "Asia/Dubai",
    "DWC": "Asia/Dubai",
    "FJR": "Asia/Dubai",

    "MCT": "Asia/Muscat",
    "SLL": "Asia/Muscat",

    "DOH": "Asia/Qatar",
    "KWI": "Asia/Kuwait",
    "BAH": "Asia/Bahrain",

    "RUH": "Asia/Riyadh",
    "DMM": "Asia/Riyadh",
    "JED": "Asia/Riyadh",
    "MED": "Asia/Riyadh",
    "AHB": "Asia/Riyadh",

    # Central Asia and Caucasus
    "TBS": "Asia/Tbilisi",
    "GYD": "Asia/Baku",
    "ALA": "Asia/Almaty",
    "NQZ": "Asia/Almaty",
    "TAS": "Asia/Tashkent",
    "SKD": "Asia/Samarkand",
    "FRU": "Asia/Bishkek",

    # Turkey
    "IST": "Europe/Istanbul",
    "SAW": "Europe/Istanbul",

    # Africa
    "NBO": "Africa/Nairobi",
    "ADD": "Africa/Addis_Ababa",
    "MRU": "Indian/Mauritius",
    "SEZ": "Indian/Mahe",

    # Europe
    "AMS": "Europe/Amsterdam",
    "MAN": "Europe/London",
    "LHR": "Europe/London",
    "LGW": "Europe/London",
    "STN": "Europe/London",
    "BHX": "Europe/London",
    "CDG": "Europe/Paris",
    "FRA": "Europe/Berlin",
    "MUC": "Europe/Berlin",
    "CPH": "Europe/Copenhagen",
    "OSL": "Europe/Oslo",
    "ARN": "Europe/Stockholm",
    "ATH": "Europe/Athens",
    "MXP": "Europe/Rome",
    "FCO": "Europe/Rome",
})


# ============================================================
# SECTION 6 - TIMEZONE RESOLUTION
# ============================================================

def get_zone(name):
    try:
        return ZoneInfo(name)

    except ZoneInfoNotFoundError as exc:

        raise RuntimeError(
            f"Timezone unavailable: {name}\n"
            "Install timezone data using:\n"
            "python -m pip install tzdata"
        ) from exc


def build_timezone_mapping(
    db,
    override_path=None,
    strict=False
):
    """
    Resolution order:

    1. User-provided airport timezone mapping.
    2. Built-in airport mapping.
    3. Domestic-route evidence, assuming that Domestic
       records in the IndiGo dataset are Indian routes.

    Unknown international airport codes are NOT assigned
    guessed timezones.
    """

    get_zone("Asia/Kolkata")

    mappings = {
        airport: {
            "zone_name": zone,

            "source": "BUILTIN_MAPPING"
        }

        for airport, zone in AIRPORT_ZONES.items()
    }

    # User-supplied corrections.

    if override_path:

        file, reader = read_csv(
            override_path,
            ["IATA", "Time_Zone"]
        )

        seen = set()

        try:
            for row in reader:

                airport = norm(row["IATA"])

                zone_name = clean(
                    row["Time_Zone"]
                )

                if not valid_airport(airport):
                    raise ValueError(
                        f"Invalid airport code: {airport}"
                    )

                if airport in seen:
                    raise ValueError(
                        f"Duplicate timezone override: "
                        f"{airport}"
                    )

                get_zone(zone_name)

                seen.add(airport)

                mappings[airport] = {
                    "zone_name": zone_name,

                    "source": "USER_SUPPLIED_MAPPING"
                }

        finally:
            file.close()

    # Infer Indian timezones from domestic source routes.
    # This is an explicit dataset assumption.

    if not strict:

        rows = db.execute("""
            SELECT DISTINCT origin, dest

            FROM raw_operations

            WHERE valid_key=1

              AND UPPER(TRIM(domestic))='DOMESTIC'
        """)

        for row in rows:

            airports = (
                row["origin"],
                row["dest"]
            )

            # Do not infer from a domestic record if
            # either endpoint is explicitly mapped to
            # a non-Indian timezone.

            conflicting = any(
                airport in mappings

                and mappings[airport]["zone_name"]
                not in {
                    "Asia/Kolkata",
                    "Asia/Calcutta"
                }

                for airport in airports
            )

            if conflicting:
                continue

            for airport in airports:

                if airport not in mappings:

                    mappings[airport] = {
                        "zone_name": "Asia/Kolkata",

                        "source":
                            "DOMESTIC_SOURCE_INFERENCE"
                    }

    for entry in mappings.values():

        entry["zone"] = get_zone(
            entry["zone_name"]
        )

    return mappings


# ============================================================
# SECTION 7 - COMPREHENSIVE CLOCK PARSING
# ============================================================

def parse_clock(value):
    """
    Return seconds after local midnight.

    Supported examples:

        9:58 AM
        09:58
        9:58AM
        09:58:30
        12:00 AM
        12:00 PM
        24:00

    24:00 is interpreted as the following midnight.

    Invalid, empty or unsupported time formats return None.
    """

    value = norm(value).replace(".", "")

    match = re.fullmatch(
        r"(\d{1,2}):(\d{2})"
        r"(?::(\d{2}))?"
        r"\s*(AM|PM)?",
        value
    )

    if match is None:
        return None

    hour = int(match.group(1))
    minute = int(match.group(2))
    second = int(match.group(3) or 0)

    meridiem = match.group(4)

    if minute > 59 or second > 59:
        return None

    if meridiem:

        if not 1 <= hour <= 12:
            return None

        hour %= 12

        if meridiem == "PM":
            hour += 12

    else:

        if (
            hour == 24
            and minute == 0
            and second == 0
        ):
            return 86400

        if not 0 <= hour <= 23:
            return None

    return (
        hour * 3600
        + minute * 60
        + second
    )


# ============================================================
# SECTION 8 - LOCAL TIME TO UTC CONVERSION
# ============================================================

def local_to_utc(day, clock_seconds, zone):
    """
    Convert local date and clock to UTC timestamp.

    Ambiguous or nonexistent local timestamps around
    daylight-saving transitions are withheld.
    """

    if (
        day is None
        or clock_seconds is None
        or zone is None
    ):
        return None

    naive = (
        datetime.combine(
            day,
            datetime.min.time()
        )

        + timedelta(
            seconds=clock_seconds
        )
    )

    candidates = set()

    for fold in (0, 1):

        aware = naive.replace(
            tzinfo=zone,
            fold=fold
        )

        timestamp = aware.timestamp()

        restored = datetime.fromtimestamp(
            timestamp,
            zone
        ).replace(
            tzinfo=None
        )

        if restored == naive:
            candidates.add(timestamp)

    if len(candidates) != 1:
        return None

    return next(iter(candidates))


def local_iso(timestamp, zone):

    if timestamp is None or zone is None:
        return ""

    return datetime.fromtimestamp(
        timestamp,
        zone
    ).isoformat()


def local_hour(timestamp, zone):

    if timestamp is None or zone is None:
        return None

    result = datetime.fromtimestamp(
        timestamp,
        zone
    )

    return (
        result.hour
        + result.minute / 60
        + result.second / 3600
    )


# ============================================================
# SECTION 9 - SCHEDULE RECOVERY USING ACTUAL DEPARTURE
# ============================================================

def recover_schedule(
    day,
    actual_clock,
    delay_minutes,
    zone
):
    """
    Recover an estimated scheduled departure when:

    - Scheduled clock is unavailable.
    - Actual departure clock is valid.
    - Signed departure delay is available.
    - Exactly one reconstructed scheduled timestamp
      belongs to the source scheduled flight date.

    This is inferred schedule information.
    """

    if (
        day is None

        or actual_clock is None

        or actual_clock >= 86400

        or delay_minutes is None

        or zone is None

        or abs(delay_minutes)
            > MAX_DEPARTURE_DELAY_HOURS * 60
    ):
        return None

    possibilities = set()

    for offset in range(-3, 4):

        actual_day = day + timedelta(
            days=offset
        )

        actual = local_to_utc(
            actual_day,
            actual_clock,
            zone
        )

        if actual is None:
            continue

        scheduled = (
            actual
            - delay_minutes * 60
        )

        local_date = datetime.fromtimestamp(
            scheduled,
            zone
        ).date()

        if local_date == day:
            possibilities.add(scheduled)

    if len(possibilities) != 1:
        return None

    return next(
        iter(possibilities)
    )


# ============================================================
# SECTION 10 - ACTUAL DEPARTURE DATE RECONSTRUCTION
# ============================================================

def resolve_actual_departure(
    scheduled,
    actual_clock,
    delay_minutes,
    zone
):
    """
    Use scheduled timestamp and signed departure delay
    to establish the date of the actual departure.

    Prevent a midnight departure such as 12:10 AM
    from being treated as earlier on the wrong date.
    """

    if (
        scheduled is None
        or zone is None
    ):
        return (
            None,
            "ACTUAL_DATE_UNRESOLVED"
        )

    if (
        delay_minutes is None

        or abs(delay_minutes)
        > MAX_DEPARTURE_DELAY_HOURS * 60
    ):
        return (
            None,
            "ACTUAL_DELAY_ANCHOR_UNAVAILABLE"
        )

    predicted = (
        scheduled
        + delay_minutes * 60
    )

    if actual_clock is None:

        return (
            predicted,
            "DELAY_DERIVED_DEPARTURE_ESTIMATE"
        )

    predicted_day = datetime.fromtimestamp(
        predicted,
        zone
    ).date()

    possibilities = set()

    for offset in (-1, 0, 1):

        candidate = local_to_utc(
            predicted_day + timedelta(
                days=offset
            ),

            actual_clock,

            zone
        )

        if candidate is not None:
            possibilities.add(candidate)

    consistent = [
        candidate

        for candidate in possibilities

        if abs(
            candidate - predicted
        ) <= 60
    ]

    if len(consistent) != 1:

        return (
            None,
            "ACTUAL_CLOCK_DELAY_CONFLICT"
        )

    return (
        consistent[0],
        "ACTUAL_CLOCK_WITH_DELAY_DATE_ANCHOR"
    )


# ============================================================
# SECTION 11 - RECONSTRUCT FLIGHT TIMING
# ============================================================

def reconstruct_timing(
    day,
    origin,
    destination,
    scheduled_raw,
    actual_raw,
    departure_delay,
    ft,
    mappings,
    allow_inferred=True
):
    warnings = []
    blockers = []

    origin_mapping = mappings.get(origin)

    dest_mapping = mappings.get(destination)

    origin_zone = (
        origin_mapping["zone"]
        if origin_mapping else None
    )

    dest_zone = (
        dest_mapping["zone"]
        if dest_mapping else None
    )

    if origin_zone is None:
        blockers.append(
            "UNKNOWN_ORIGIN_TIMEZONE"
        )

    if dest_zone is None:
        blockers.append(
            "UNKNOWN_DESTINATION_TIMEZONE"
        )

    source_day = parse_date(day)

    scheduled_clock = parse_clock(
        scheduled_raw
    )

    actual_clock = parse_clock(
        actual_raw
    )

    delay = number(
        departure_delay
    )

    scheduled = None

    timing_source = (
        "UNRESOLVED_SCHEDULE"
    )

    if scheduled_clock is not None:

        scheduled = local_to_utc(
            source_day,
            scheduled_clock,
            origin_zone
        )

        if scheduled is not None:
            timing_source = (
                "SOURCE_SCHEDULED_CLOCK"
            )

        elif origin_zone is not None:
            blockers.append(
                "SCHEDULE_LOCAL_TIMESTAMP_AMBIGUOUS"
            )

    else:

        if allow_inferred:

            scheduled = recover_schedule(
                source_day,
                actual_clock,
                delay,
                origin_zone
            )

        if scheduled is not None:

            timing_source = (
                "INFERRED_FROM_ACTUAL_AND_DELAY"
            )

            warnings.append(
                "SCHEDULE_RECOVERED_FROM_ACTUAL"
            )

        else:

            reason = (
                "EMPTY_SCHEDULED_CLOCK"
                if not clean(scheduled_raw)
                else "UNSUPPORTED_SCHEDULED_CLOCK"
            )

            blockers.append(reason)

    if scheduled is None:
        blockers.append(
            "MISSING_SCHEDULED_DEPARTURE"
        )

    estimated_arrival = None

    if (
        scheduled is not None
        and ft is not None
    ):
        estimated_arrival = (
            scheduled + ft * 3600
        )

    actual_departure, actual_source = (
        resolve_actual_departure(
            scheduled,
            actual_clock,
            delay,
            origin_zone
        )
    )

    if actual_source == "ACTUAL_CLOCK_DELAY_CONFLICT":

        warnings.append(
            "ACTUAL_CLOCK_DELAY_CONFLICT"
        )

    actual_arrival_estimate = None

    if (
        actual_departure is not None
        and ft is not None
    ):
        actual_arrival_estimate = (
            actual_departure + ft * 3600
        )

    return {
        "dep": scheduled,

        "arr": estimated_arrival,

        "actual_dep": actual_departure,

        "actual_arr_est":
            actual_arrival_estimate,

        "dep_local": local_hour(
            scheduled,
            origin_zone
        ),

        "arr_local": local_hour(
            estimated_arrival,
            dest_zone
        ),

        "scheduled_departure_utc":
            iso(scheduled),

        "estimated_arrival_utc":
            iso(estimated_arrival),

        "reconstructed_actual_departure_utc":
            iso(actual_departure),

        "estimated_actual_arrival_utc":
            iso(actual_arrival_estimate),

        "scheduled_departure_local":
            local_iso(
                scheduled,
                origin_zone
            ),

        "estimated_arrival_local":
            local_iso(
                estimated_arrival,
                dest_zone
            ),

        "origin_timezone": (
            origin_mapping["zone_name"]
            if origin_mapping else ""
        ),

        "destination_timezone": (
            dest_mapping["zone_name"]
            if dest_mapping else ""
        ),

        "origin_timezone_source": (
            origin_mapping["source"]
            if origin_mapping else "UNKNOWN"
        ),

        "destination_timezone_source": (
            dest_mapping["source"]
            if dest_mapping else "UNKNOWN"
        ),

        "timing_provenance":
            timing_source,

        "actual_timing_provenance":
            actual_source,

        "arrival_provenance":
            "ESTIMATED_FROM_FLIGHT_HOURS",

        "warnings": warnings,

        "blockers": blockers,
    }


# ============================================================
# SECTION 12 - LOAD EXISTING CREW DIRECTORIES
# ============================================================

def load_profiles(path, kind):

    base_column = (
        "Pilot_Base_Airport"
        if kind == "PILOT"
        else "Crew_Base_Airport"
    )

    required = [
        "IGA_Code",
        "Full_Name",
        "Designation",
        "Aircraft_Endorsements",
        base_column
    ]

    file, reader = read_csv(
        path,
        required
    )

    profiles = {}

    counts = Counter()

    try:
        for row in reader:

            iga = clean_id(
                row.get("IGA_Code")
            )

            if not iga:
                continue

            counts[iga] += 1

            profiles[iga] = {
                "iga": iga,

                "kind": kind,

                "full_name": clean(
                    row.get("Full_Name")
                ),

                "designation": clean(
                    row.get("Designation")
                ),

                "home_base": norm(
                    row.get(base_column)
                ),

                "fleets": endorsements(
                    row.get(
                        "Aircraft_Endorsements"
                    )
                )
            }

    finally:
        file.close()

    duplicates = {
        iga

        for iga, count in counts.items()

        if count > 1
    }

    for iga in duplicates:
        profiles.pop(iga, None)

    return profiles, duplicates


# ============================================================
# SECTION 13 - STANDARDIZED FLIGHT DATABASE SCHEMA
# ============================================================

FLIGHT_SCHEMA = {
    "source_line": "INTEGER PRIMARY KEY",

    "fid": "TEXT",
    "operation_key": "TEXT",
    "operations_source_line": "INTEGER",

    "day": "TEXT",
    "flight_no": "TEXT",
    "origin": "TEXT",
    "dest": "TEXT",
    "route_code": "TEXT",
    "domestic": "TEXT",

    "aircraft_type": "TEXT",
    "aircraft_model": "TEXT",
    "aircraft_code": "TEXT",
    "fleet": "TEXT",

    "base": "TEXT",

    "pilot_count": "INTEGER",
    "cabin_count": "INTEGER",
    "senior": "INTEGER",
    "ordinary": "INTEGER",

    "ft": "REAL",
    "source_duty_hours": "REAL",

    "scheduled_raw": "TEXT",
    "actual_raw": "TEXT",
    "duty_departure_raw": "TEXT",

    "departure_delay_minutes": "REAL",
    "arrival_delay_minutes": "REAL",

    "dep": "REAL",
    "arr": "REAL",
    "actual_dep": "REAL",
    "actual_arr_est": "REAL",

    "dep_local": "REAL",
    "arr_local": "REAL",

    "scheduled_departure_utc": "TEXT",
    "estimated_arrival_utc": "TEXT",
    "reconstructed_actual_departure_utc": "TEXT",
    "estimated_actual_arrival_utc": "TEXT",

    "scheduled_departure_local": "TEXT",
    "estimated_arrival_local": "TEXT",

    "origin_timezone": "TEXT",
    "destination_timezone": "TEXT",

    "origin_timezone_source": "TEXT",
    "destination_timezone_source": "TEXT",

    "timing_provenance": "TEXT",
    "actual_timing_provenance": "TEXT",
    "arrival_provenance": "TEXT",

    "seat_capacity": "INTEGER",
    "boarded_passengers": "INTEGER",
    "seats_available": "INTEGER",

    "source_layover": "TEXT",
    "source_layover_hours": "REAL",
    "source_layover_city": "TEXT",
    "source_layover_hotel": "TEXT",
    "source_hotel_rooms": "INTEGER",
    "source_hotel_cost_inr": "REAL",

    "duty_type": "TEXT",
    "synthetic_flag": "TEXT",
    "flight_status": "TEXT",
    "cancelled": "INTEGER",

    "source_dgca_flag": "TEXT",

    "join_status": "TEXT",
    "operating_source": "INTEGER",

    "structural_ready": "INTEGER",
    "ready": "INTEGER",

    "hold_reasons": "TEXT",
    "warnings": "TEXT",

    "dgca_compliance": "TEXT",
}


def create_db(path):

    db = sqlite3.connect(
        str(path)
    )

    db.row_factory = sqlite3.Row

    db.execute(
        "PRAGMA journal_mode=DELETE"
    )

    db.execute(
        "PRAGMA synchronous=NORMAL"
    )

    db.execute(
        "PRAGMA temp_store=FILE"
    )

    for table, columns in (
        ("raw_operations", OPERATION_COLUMNS),
        ("raw_duty", DUTY_COLUMNS)
    ):

        definitions = [
            "source_line INTEGER PRIMARY KEY",
            "valid_key INTEGER"
        ]

        definitions.extend(
            f'"{column}" TEXT'

            for column in columns
        )

        sql = (
            f'CREATE TABLE "{table}" ('
            + ", ".join(definitions)
            + ")"
        )

        db.execute(sql)

    flight_definitions = ", ".join(

        f'"{column}" {data_type}'

        for column, data_type in
        FLIGHT_SCHEMA.items()
    )

    db.execute(
        "CREATE TABLE flights ("
        + flight_definitions
        + ")"
    )

    db.executescript("""
        CREATE TABLE crew_directory (
            kind TEXT,
            iga TEXT,
            full_name TEXT,
            designation TEXT,
            home_base TEXT,
            aircraft_families TEXT,

            PRIMARY KEY(kind, iga)
        );


        CREATE TABLE recorded_roles (
            source_line INTEGER,
            fid TEXT,
            kind TEXT,
            iga TEXT,
            role TEXT,
            profile_status TEXT,
            profile_findings TEXT,

            PRIMARY KEY(
                source_line,
                kind,
                iga
            )
        );


        CREATE TABLE airport_timezone_review (
            iata TEXT PRIMARY KEY,
            airport_name TEXT,
            departure_records INTEGER,
            arrival_records INTEGER,
            time_zone TEXT,
            mapping_source TEXT
        );
    """)

    db.commit()

    return db


# ============================================================
# SECTION 14 - SAFE BATCH INSERTION
# ============================================================

def insert_batch(db, table, rows):

    if not rows:
        return

    columns = tuple(
        rows[0].keys()
    )

    names = ", ".join(
        f'"{column}"'
        for column in columns
    )

    placeholders = ", ".join(
        "?" for _ in columns
    )

    sql = (
        f'INSERT INTO "{table}" '
        f'({names}) VALUES ({placeholders})'
    )

    db.executemany(

        sql,

        (
            tuple(
                row[column]
                for column in columns
            )

            for row in rows
        )
    )


# ============================================================
# SECTION 15 - STAGE ORIGINAL SOURCE CSV FILES
# ============================================================

def stage_source(
    db,
    path,
    table,
    columns,
    stats
):
    print(
        f"Loading {path.name}...",
        flush=True
    )

    file, reader = read_csv(
        path,
        list(columns.values())
    )

    batch = []

    count = 0

    try:
        for source in reader:

            values = {
                column: clean(
                    source.get(csv_column)
                )

                for column, csv_column
                in columns.items()
            }

            parsed_day = parse_date(
                values["day"]
            )

            if parsed_day is not None:
                values["day"] = (
                    parsed_day.isoformat()
                )

            for field in (
                "flight_no",
                "origin",
                "dest"
            ):
                values[field] = norm(
                    values[field]
                )

            if "fid" in values:

                values["fid"] = clean_id(
                    values["fid"]
                )

            valid_key = int(
                parsed_day is not None

                and valid_flight_number(
                    values["flight_no"]
                )

                and valid_airport(
                    values["origin"]
                )

                and valid_airport(
                    values["dest"]
                )
            )

            batch.append({
                "source_line":
                    reader.line_num,

                "valid_key":
                    valid_key,

                **values
            })

            count += 1

            if not valid_key:

                stats[
                    f"{table}_invalid_keys"
                ] += 1

            if len(batch) >= BATCH_SIZE:

                insert_batch(
                    db,
                    table,
                    batch
                )

                db.commit()

                batch.clear()

            if count % 100000 == 0:

                print(
                    f"  {count:,} records loaded",
                    flush=True
                )

        insert_batch(
            db,
            table,
            batch
        )

        db.commit()

    finally:
        file.close()

    stats[
        f"{table}_rows"
    ] = count

    print(
        f"{table}: {count:,} rows",
        flush=True
    )


# ============================================================
# SECTION 16 - FLIGHT MATCHING INDEXES
# ============================================================

def create_matching_indexes(db):

    print(
        "Creating source matching indexes...",
        flush=True
    )

    db.executescript("""
        CREATE INDEX ix_raw_ops_key
        ON raw_operations(
            day, flight_no, origin, dest
        );


        CREATE INDEX ix_raw_duty_key
        ON raw_duty(
            day, flight_no, origin, dest
        );


        CREATE INDEX ix_raw_duty_id
        ON raw_duty(fid);


        CREATE TABLE operation_keys AS

        SELECT
            day,
            flight_no,
            origin,
            dest,

            COUNT(*) AS n,

            MIN(source_line) AS selected_line

        FROM raw_operations

        WHERE valid_key=1

        GROUP BY
            day, flight_no, origin, dest;


        CREATE UNIQUE INDEX ix_operation_keys
        ON operation_keys(
            day, flight_no, origin, dest
        );


        CREATE TABLE duty_keys AS

        SELECT
            day,
            flight_no,
            origin,
            dest,
            COUNT(*) AS n

        FROM raw_duty

        WHERE valid_key=1

        GROUP BY
            day, flight_no, origin, dest;


        CREATE UNIQUE INDEX ix_duty_keys
        ON duty_keys(
            day, flight_no, origin, dest
        );


        CREATE TABLE duty_ids AS

        SELECT
            fid,
            COUNT(*) AS n

        FROM raw_duty

        WHERE fid<>''

        GROUP BY fid;


        CREATE UNIQUE INDEX ix_duty_ids
        ON duty_ids(fid);
    """)

    db.commit()


# ============================================================
# SECTION 17 - AIRPORT TIMEZONE REVIEW
# ============================================================

def build_airport_review(
    db,
    mappings
):
    query = """
        SELECT
            iata,

            MIN(airport_name) AS airport_name,

            SUM(departures) AS departures,

            SUM(arrivals) AS arrivals

        FROM (

            SELECT
                origin AS iata,
                MIN(origin_name) AS airport_name,
                COUNT(*) AS departures,
                0 AS arrivals

            FROM raw_operations

            WHERE origin<>''

            GROUP BY origin

            UNION ALL

            SELECT
                dest AS iata,
                MIN(dest_name) AS airport_name,
                0 AS departures,
                COUNT(*) AS arrivals

            FROM raw_operations

            WHERE dest<>''

            GROUP BY dest
        )

        GROUP BY iata

        ORDER BY iata
    """

    records = []

    for row in db.execute(query):

        mapping = mappings.get(
            row["iata"]
        )

        records.append({
            "iata":
                row["iata"],

            "airport_name":
                row["airport_name"],

            "departure_records":
                row["departures"],

            "arrival_records":
                row["arrivals"],

            "time_zone": (
                mapping["zone_name"]
                if mapping else ""
            ),

            "mapping_source": (
                mapping["source"]
                if mapping else "UNRESOLVED"
            )
        })

    insert_batch(
        db,
        "airport_timezone_review",
        records
    )

    db.commit()

    return records


# ============================================================
# SECTION 18 - MATCHING STATUS
# ============================================================

def determine_join_status(row):

    if not row["valid_key"]:

        return (
            "INVALID_FLIGHT_KEY"
        )

    if not row["fid"]:

        return (
            "MISSING_CREW_DUTY_KEY"
        )

    if row["duty_id_count"] != 1:

        return (
            "DUPLICATE_CREW_DUTY_KEY"
        )

    if row["duty_key_count"] != 1:

        return (
            "DUPLICATE_DUTY_FLIGHT_KEY"
        )

    if row["operation_key_count"] is None:

        return (
            "OPERATIONS_NOT_MATCHED"
        )

    if row["operation_key_count"] != 1:

        return (
            "OPERATIONS_AMBIGUOUS"
        )

    return "MATCHED"


# ============================================================
# SECTION 19 - PRESERVE SOURCE-RECORDED EMPLOYEE LINKS
# ============================================================

def source_roles(
    row,
    fleet,
    pilots,
    cabins
):
    identifiers = {}

    fields = (
        (
            "PILOT",
            "captain_iga",
            "Captain"
        ),

        (
            "PILOT",
            "officer_iga",
            "First Officer"
        ),

        (
            "CABIN",
            "senior_iga",
            "Senior Cabin Attendant"
        ),

        (
            "CABIN",
            "lead_iga",
            "Lead Cabin Crew"
        )
    )

    for kind, field, role in fields:

        iga = clean_id(
            row[field]
        )

        if not iga:
            continue

        identifiers.setdefault(
            (kind, iga),
            []
        ).append(role)

    results = []

    for (
        kind,
        iga
    ), role_list in identifiers.items():

        directory = (
            pilots
            if kind == "PILOT"
            else cabins
        )

        profile = directory.get(iga)

        findings = []

        if profile is None:

            profile_status = (
                "PROFILE_NOT_UNIQUELY_MATCHED"
            )

            findings.append(
                profile_status
            )

        else:

            profile_status = (
                "PROFILE_MATCHED"
            )

            if (
                not fleet

                or fleet not in
                profile["fleets"]
            ):

                findings.append(
                    "AIRCRAFT_ENDORSEMENT_"
                    "NOT_ESTABLISHED"
                )

            designation = norm(
                profile["designation"]
            )

            if kind == "PILOT":

                if (
                    "Captain" in role_list
                    and "CAPTAIN" not in designation
                ):
                    findings.append(
                        "CAPTAIN_DESIGNATION_MISMATCH"
                    )

                if (
                    "First Officer" in role_list

                    and not any(
                        word in designation

                        for word in (
                            "FIRST OFFICER",
                            "COPILOT",
                            "CO-PILOT"
                        )
                    )
                ):
                    findings.append(
                        "FIRST_OFFICER_"
                        "DESIGNATION_MISMATCH"
                    )

            else:

                if not any(
                    word in designation

                    for word in (
                        "SENIOR",
                        "LEAD",
                        "PURSER",
                        "SUPERVISOR",
                        "CHIEF"
                    )
                ):
                    findings.append(
                        "SENIOR_CABIN_"
                        "DESIGNATION_MISMATCH"
                    )

        if (
            kind == "PILOT"
            and len(role_list) > 1
        ):
            findings.append(
                "CAPTAIN_FIRST_OFFICER_"
                "IDENTITY_COLLISION"
            )

        if iga in pilots and iga in cabins:

            findings.append(
                "IGA_PRESENT_IN_BOTH_DIRECTORIES"
            )

        results.append({
            "source_line":
                row["source_line"],

            "fid":
                row["fid"],

            "kind":
                kind,

            "iga":
                iga,

            "role":
                " / ".join(role_list),

            "profile_status":
                profile_status,

            "profile_findings":
                "|".join(
                    dict.fromkeys(findings)
                )
        })

    return results


# ============================================================
# SECTION 20 - VALIDATE INDIVIDUAL FLIGHT
# ============================================================

def validate_flight(
    row,
    mappings,
    pilots,
    cabins,
    allow_inferred
):
    blockers = []

    warnings = []

    join_status = determine_join_status(
        row
    )

    matched = (
        join_status == "MATCHED"
    )

    if not matched:
        blockers.append(join_status)

    # --------------------------------------------------------
    # Source duty type and synthetic status
    # --------------------------------------------------------

    duty_type = norm(
        row["duty_type"]
    ).replace(" ", "_")

    synthetic = parse_bool(
        row["synthetic"]
    )

    if synthetic is True:

        blockers.append(
            "SOURCE_MARKED_SYNTHETIC"
        )

    elif synthetic is None:

        blockers.append(
            "UNKNOWN_SYNTHETIC_FLAG"
        )

    if duty_type != "ACTIVE_FLIGHT":

        blockers.append(
            "NON_OPERATING_SOURCE_DUTY"
        )

    # --------------------------------------------------------
    # Actual cancellation status
    # --------------------------------------------------------

    cancelled = None

    if matched:

        cancelled = parse_bool(
            row["o_cancelled"]
        )

        status = norm(
            row["o_flight_status"]
        )

        status_cancelled = (
            "CANCEL" in status
        )

        if status_cancelled:

            if cancelled is False:

                blockers.append(
                    "CANCELLATION_STATUS_CONFLICT"
                )

            cancelled = True

        if cancelled is True:

            blockers.append(
                "OPERATIONS_CANCELLED"
            )

        elif cancelled is None:

            blockers.append(
                "CANCELLATION_STATUS_UNKNOWN"
            )

    operating_source = int(
        matched

        and duty_type == "ACTIVE_FLIGHT"

        and synthetic is False

        and cancelled is False
    )

    # --------------------------------------------------------
    # Flight duration
    # --------------------------------------------------------

    ft = valid_flight_hours(
        row["flight_hours"]
    )

    if ft is None:

        blockers.append(
            "INVALID_FLIGHT_HOURS"
        )

    source_duty_hours = (
        nonnegative_number(
            row["duty_hours"]
        )
    )

    if (
        source_duty_hours is not None

        and ft is not None

        and source_duty_hours < ft
    ):
        warnings.append(
            "SOURCE_DUTY_HOURS_BELOW_FLIGHT_HOURS"
        )

    # --------------------------------------------------------
    # Aircraft family
    # --------------------------------------------------------

    duty_fleet = aircraft_family(
        row["aircraft_type"]
    )

    ops_fleet = aircraft_family(
        row["o_aircraft_model"]
    ) if matched else ""

    if not duty_fleet:

        blockers.append(
            "UNKNOWN_DUTY_AIRCRAFT_FAMILY"
        )

    if matched:

        if not ops_fleet:

            blockers.append(
                "UNKNOWN_OPERATIONS_AIRCRAFT_FAMILY"
            )

        elif (
            duty_fleet
            and duty_fleet != ops_fleet
        ):
            blockers.append(
                "AIRCRAFT_FAMILY_CONFLICT"
            )

    fleet = duty_fleet

    # --------------------------------------------------------
    # Required operating crew positions
    # --------------------------------------------------------

    pilot_count = nonnegative_int(
        row["pilot_count"]
    )

    cabin_count = nonnegative_int(
        row["cabin_count"]
    )

    senior = nonnegative_int(
        row["senior_count"]
    )

    ordinary = nonnegative_int(
        row["ordinary_count"]
    )

    if any(
        value is None

        for value in (
            pilot_count,
            cabin_count,
            senior,
            ordinary
        )
    ):

        blockers.append(
            "INVALID_CREW_COUNTS"
        )

    elif senior + ordinary != cabin_count:

        blockers.append(
            "CABIN_STAFFING_COUNT_CONFLICT"
        )

    if (
        operating_source
        and pilot_count is not None
        and pilot_count < 2
    ):

        blockers.append(
            "SOURCE_PILOT_COUNT_BELOW_TWO"
        )

    # --------------------------------------------------------
    # Source-recorded identities
    # --------------------------------------------------------

    roles = source_roles(
        row,
        fleet,
        pilots,
        cabins
    )

    named_pilots = sum(
        item["kind"] == "PILOT"

        for item in roles
    )

    named_cabin = sum(
        item["kind"] == "CABIN"

        for item in roles
    )

    if (
        pilot_count is not None
        and named_pilots != pilot_count
    ):

        warnings.append(
            "NAMED_PILOT_COUNT_DIFFERS"
        )

    if (
        senior is not None
        and named_cabin != senior
    ):

        warnings.append(
            "NAMED_SENIOR_COUNT_DIFFERS"
        )

    if any(
        item["profile_findings"]
        for item in roles
    ):

        warnings.append(
            "RECORDED_CREW_PROFILE_REVIEW"
        )

    # --------------------------------------------------------
    # Estimated passenger seat availability
    #
    # This is not confirmed booking availability.
    # --------------------------------------------------------

    capacity = None

    boarded = None

    seats_available = None

    if matched:

        capacity = nonnegative_int(
            row["o_capacity"]
        )

        boarded = nonnegative_int(
            row["o_boarded"]
        )

        duty_capacity = nonnegative_int(
            row["capacity"]
        )

        if (
            capacity is not None

            and boarded is not None

            and capacity > 0

            and boarded <= capacity
        ):

            seats_available = (
                capacity - boarded
            )

        else:

            warnings.append(
                "POSITIONING_CAPACITY_UNAVAILABLE"
            )

        if (
            duty_capacity is not None

            and capacity is not None

            and duty_capacity != capacity
        ):

            warnings.append(
                "SOURCE_SEAT_CAPACITY_CONFLICT"
            )

            seats_available = None

    # --------------------------------------------------------
    # Structural readiness before timing validation
    # --------------------------------------------------------

    structural_ready = int(
        not blockers
    )

    # --------------------------------------------------------
    # Flight timing
    # --------------------------------------------------------

    if matched:

        timing = reconstruct_timing(
            day=row["day"],

            origin=row["origin"],

            destination=row["dest"],

            scheduled_raw=row[
                "o_scheduled_raw"
            ],

            actual_raw=row[
                "o_actual_raw"
            ],

            departure_delay=row[
                "o_departure_delay"
            ],

            ft=ft,

            mappings=mappings,

            allow_inferred=allow_inferred
        )

        blockers.extend(
            timing.pop("blockers")
        )

        warnings.extend(
            timing.pop("warnings")
        )

        if norm(
            row["o_domestic"]
        ) == "DOMESTIC":

            for airport in (
                row["origin"],
                row["dest"]
            ):

                mapping = mappings.get(
                    airport
                )

                if (
                    mapping is not None

                    and mapping["zone_name"]
                    not in {
                        "Asia/Kolkata",
                        "Asia/Calcutta"
                    }
                ):

                    blockers.append(
                        "DOMESTIC_TIMEZONE_CONFLICT"
                    )

    else:

        timing = {
            field: None

            for field in (
                "dep",
                "arr",
                "actual_dep",
                "actual_arr_est",
                "dep_local",
                "arr_local"
            )
        }

        for field in (
            "scheduled_departure_utc",
            "estimated_arrival_utc",
            "reconstructed_actual_departure_utc",
            "estimated_actual_arrival_utc",
            "scheduled_departure_local",
            "estimated_arrival_local",
            "origin_timezone",
            "destination_timezone",
            "origin_timezone_source",
            "destination_timezone_source",
            "actual_timing_provenance",
            "arrival_provenance"
        ):
            timing[field] = ""

        timing["timing_provenance"] = (
            "SOURCE_MATCH_UNRESOLVED"
        )

    # --------------------------------------------------------
    # Source layover information
    #
    # Preserve the source aggregate.
    # It is NOT an individual employee layover event.
    # --------------------------------------------------------

    layover_flag = norm(
        row["layover_flag"]
    )

    layover_hours = nonnegative_number(
        row["layover_hours"]
    )

    if layover_flag not in {"Y", "N"}:

        warnings.append(
            "UNKNOWN_SOURCE_LAYOVER_FLAG"
        )

    if (
        layover_flag == "Y"

        and (
            layover_hours is None
            or layover_hours == 0
        )
    ):

        warnings.append(
            "SOURCE_LAYOVER_DURATION_UNAVAILABLE"
        )

    blockers = list(
        dict.fromkeys(blockers)
    )

    warnings = list(
        dict.fromkeys(warnings)
    )

    ready = int(
        not blockers

        and timing["dep"] is not None

        and timing["arr"] is not None
    )

    # --------------------------------------------------------
    # Standardized output flight row
    # --------------------------------------------------------

    result = {
        "source_line":
            row["source_line"],

        "fid":
            row["fid"],

        "operation_key":
            row["operation_key"],

        "operations_source_line": (
            row["o_source_line"]
            if matched else None
        ),

        "day":
            row["day"],

        "flight_no":
            row["flight_no"],

        "origin":
            row["origin"],

        "dest":
            row["dest"],

        "route_code": (
            row["o_route_code"]

            if matched

            else (
                row["origin"]
                + "-"
                + row["dest"]
            )
        ),

        "domestic": (
            norm(row["o_domestic"])
            if matched else ""
        ),

        "aircraft_type":
            row["aircraft_type"],

        "aircraft_model": (
            row["o_aircraft_model"]
            if matched else ""
        ),

        "aircraft_code": (
            row["o_aircraft_code"]
            if matched else ""
        ),

        "fleet":
            fleet,

        "base":
            norm(row["assigned_base"]),

        "pilot_count":
            pilot_count,

        "cabin_count":
            cabin_count,

        "senior":
            senior,

        "ordinary":
            ordinary,

        "ft":
            ft,

        "source_duty_hours":
            source_duty_hours,

        "scheduled_raw": (
            row["o_scheduled_raw"]
            if matched else ""
        ),

        "actual_raw": (
            row["o_actual_raw"]
            if matched else ""
        ),

        "duty_departure_raw":
            row["duty_departure_raw"],

        "departure_delay_minutes": (
            number(
                row["o_departure_delay"]
            )
            if matched else None
        ),

        "arrival_delay_minutes": (
            number(
                row["o_arrival_delay"]
            )
            if matched else None
        ),

        **timing,

        "seat_capacity":
            capacity,

        "boarded_passengers":
            boarded,

        "seats_available":
            seats_available,

        "source_layover":
            layover_flag,

        "source_layover_hours":
            layover_hours,

        "source_layover_city":
            row["layover_city"],

        "source_layover_hotel":
            row["layover_hotel"],

        "source_hotel_rooms":
            nonnegative_int(
                row["hotel_rooms"]
            ),

        "source_hotel_cost_inr":
            nonnegative_number(
                row["hotel_cost"]
            ),

        "duty_type":
            duty_type,

        "synthetic_flag":
            norm(row["synthetic"]),

        "flight_status": (
            row["o_flight_status"]
            if matched else ""
        ),

        "cancelled": (
            int(cancelled)
            if cancelled is not None else None
        ),

        "source_dgca_flag":
            norm(row["source_dgca_flag"]),

        "join_status":
            join_status,

        "operating_source":
            operating_source,

        "structural_ready":
            structural_ready,

        "ready":
            ready,

        "hold_reasons":
            "|".join(blockers),

        "warnings":
            "|".join(warnings),

        "dgca_compliance":
            "NOT_ESTABLISHED"
    }

    return (
        result,
        roles,
        blockers,
        warnings
    )


# ============================================================
# SECTION 21 - VALIDATE ALL SOURCE FLIGHTS
# ============================================================

def process_flights(
    db,
    mappings,
    pilots,
    cabins,
    stats,
    allow_inferred=True
):
    print(
        "Validating matched flight records...",
        flush=True
    )

    operation_select = ", ".join(

        f'o."{column}" AS "o_{column}"'

        for column in OPERATION_COLUMNS

        if column not in KEY_COLUMNS
    )

    query = f"""
        SELECT
            d.*,

            dk.n AS duty_key_count,

            di.n AS duty_id_count,

            ok.n AS operation_key_count,

            o.source_line AS o_source_line,

            {operation_select}

        FROM raw_duty d

        LEFT JOIN duty_keys dk

          ON d.day=dk.day

         AND d.flight_no=dk.flight_no

         AND d.origin=dk.origin

         AND d.dest=dk.dest


        LEFT JOIN duty_ids di

          ON d.fid=di.fid


        LEFT JOIN operation_keys ok

          ON d.day=ok.day

         AND d.flight_no=ok.flight_no

         AND d.origin=ok.origin

         AND d.dest=ok.dest


        LEFT JOIN raw_operations o

          ON o.source_line=ok.selected_line

         AND ok.n=1


        ORDER BY d.source_line
    """

    cursor = db.execute(query)

    flights_batch = []

    roles_batch = []

    hold_reasons = Counter()

    warning_reasons = Counter()

    join_counts = Counter()

    role_findings = Counter()

    timing_provenance = Counter()

    processed = 0

    for row in cursor:

        (
            flight,
            roles,
            blockers,
            warnings
        ) = validate_flight(
            row,

            mappings,

            pilots,

            cabins,

            allow_inferred
        )

        # This detects internal schema mistakes before
        # writing an inconsistent record.

        if set(flight) != set(FLIGHT_SCHEMA):

            missing = (
                set(FLIGHT_SCHEMA)
                - set(flight)
            )

            extra = (
                set(flight)
                - set(FLIGHT_SCHEMA)
            )

            raise RuntimeError(
                f"Internal flight schema mismatch. "
                f"Missing: {missing}; Extra: {extra}"
            )

        flights_batch.append(flight)

        roles_batch.extend(roles)

        hold_reasons.update(blockers)

        warning_reasons.update(warnings)

        join_counts[
            flight["join_status"]
        ] += 1

        timing_provenance[
            flight["timing_provenance"]
        ] += 1

        stats["recorded_crew_links"] += len(
            roles
        )

        for role in roles:

            if role["profile_findings"]:

                role_findings.update(
                    role[
                        "profile_findings"
                    ].split("|")
                )

        if flight["ready"]:

            stats[
                "ready_operating_flights"
            ] += 1

        else:

            stats[
                "held_source_records"
            ] += 1

        if flight["structural_ready"]:

            stats[
                "structurally_ready_flights"
            ] += 1

            if flight["dep"] is None:

                stats[
                    "missing_departures_after_validation"
                ] += 1

            if flight["arr"] is None:

                stats[
                    "missing_arrivals_after_validation"
                ] += 1

            if flight["arr_local"] is None:

                stats[
                    "missing_destination_local_times"
                ] += 1

        if (
            flight["timing_provenance"]

            == "INFERRED_FROM_ACTUAL_AND_DELAY"
        ):
            stats[
                "recovered_scheduled_departures"
            ] += 1

        if (
            flight["ready"]

            and flight["seats_available"]
                is not None

            and flight["seats_available"] > 0
        ):
            stats[
                "positioning_candidate_flights"
            ] += 1

        processed += 1

        if len(flights_batch) >= BATCH_SIZE:

            insert_batch(
                db,
                "flights",
                flights_batch
            )

            insert_batch(
                db,
                "recorded_roles",
                roles_batch
            )

            db.commit()

            flights_batch.clear()

            roles_batch.clear()

        if processed % 50000 == 0:

            print(
                f"Flights processed: {processed:,}"

                f" | Ready: "
                f"{stats['ready_operating_flights']:,}"

                f" | Held: "
                f"{stats['held_source_records']:,}",

                flush=True
            )

    insert_batch(
        db,
        "flights",
        flights_batch
    )

    insert_batch(
        db,
        "recorded_roles",
        roles_batch
    )

    db.commit()

    stats[
        "source_records_validated"
    ] = processed

    return {
        "hold_reasons":
            dict(hold_reasons),

        "warning_reasons":
            dict(warning_reasons),

        "join_status_counts":
            dict(join_counts),

        "crew_profile_findings":
            dict(role_findings),

        "timing_provenance_counts":
            dict(timing_provenance)
    }


# ============================================================
# SECTION 22 - OPTIMIZER DATABASE VIEWS
# ============================================================

def create_optimizer_views(db):

    print(
        "Creating optimizer indexes and views...",
        flush=True
    )

    db.executescript("""
        CREATE INDEX ix_flights_ready_dep
        ON flights(
            ready,
            dep,
            fid
        );


        CREATE INDEX ix_flights_origin_dep
        ON flights(
            ready,
            origin,
            fleet,
            dep
        );


        CREATE INDEX ix_flights_positioning
        ON flights(
            ready,
            origin,
            dest,
            dep
        );


        CREATE INDEX ix_flights_day
        ON flights(day);


        CREATE INDEX ix_flights_fid
        ON flights(fid);


        CREATE UNIQUE INDEX ix_ready_fid
        ON flights(fid)

        WHERE ready=1;


        CREATE INDEX ix_roles_person
        ON recorded_roles(
            kind,
            iga,
            source_line
        );


        CREATE VIEW operating_candidates AS

        SELECT *

        FROM flights

        WHERE ready=1;


        CREATE VIEW positioning_candidates AS

        SELECT *

        FROM flights

        WHERE ready=1

          AND seats_available IS NOT NULL

          AND seats_available>0;


        CREATE VIEW held_flights AS

        SELECT *

        FROM flights

        WHERE ready=0;


        CREATE VIEW source_recorded_assignments AS

        SELECT
            r.kind,

            r.iga,

            r.role,

            r.profile_status,

            r.profile_findings,

            f.*,

            'SOURCE_RECORDED'
            AS assignment_provenance

        FROM recorded_roles r

        JOIN flights f

          ON r.source_line=f.source_line;


        CREATE VIEW unmatched_operations AS

        SELECT o.*

        FROM raw_operations o

        LEFT JOIN duty_keys d

          ON o.day=d.day

         AND o.flight_no=d.flight_no

         AND o.origin=d.origin

         AND o.dest=d.dest

        WHERE
            o.valid_key=0

            OR d.n IS NULL;
    """)

    db.commit()


# ============================================================
# SECTION 23 - PILOT AND SENIOR CREW CONNECTIVITY AUDIT
# ============================================================

def connectivity_audit(db):

    print(
        "Analyzing recorded crew sector connectivity...",
        flush=True
    )

    query = """
        WITH sequence AS (

            SELECT
                r.kind,

                r.iga,

                r.role,

                f.day,

                f.dep,

                f.arr,

                f.origin,

                f.dest,

                f.fleet,

                LAG(f.source_line) OVER w
                    AS previous_line,

                LAG(f.arr) OVER w
                    AS previous_arrival,

                LAG(f.dest) OVER w
                    AS previous_destination,

                LAG(f.fleet) OVER w
                    AS previous_fleet,

                LAG(r.role) OVER w
                    AS previous_role

            FROM recorded_roles r

            JOIN flights f

              ON r.source_line=f.source_line

            WHERE f.operating_source=1

            WINDOW w AS (

                PARTITION BY
                    r.kind,
                    r.iga,
                    f.day

                ORDER BY
                    f.dep IS NULL,
                    f.dep,
                    f.source_line
            )
        ),

        classified AS (

            SELECT
                kind,

                CASE

                    WHEN dep IS NULL

                      OR previous_arrival IS NULL

                    THEN 'MISSING_TIMING'


                    WHEN dep<previous_arrival

                    THEN 'OVERLAPPING_FLIGHTS'


                    WHEN origin<>previous_destination

                    THEN 'AIRPORT_DISCONTINUITY'


                    WHEN fleet=''

                      OR previous_fleet=''

                    THEN 'UNKNOWN_AIRCRAFT_FAMILY'


                    WHEN fleet<>previous_fleet

                    THEN 'AIRCRAFT_FAMILY_CHANGE'


                    WHEN role<>previous_role

                    THEN 'ROLE_CHANGE'


                    WHEN (
                        dep-previous_arrival
                    )/60.0<?

                    THEN 'SHORT_TURNAROUND'


                    WHEN (
                        dep-previous_arrival
                    )/60.0>?

                    THEN 'LONG_CONNECTION'


                    ELSE
                        'POTENTIALLY_CONNECTABLE'

                END AS reason

            FROM sequence

            WHERE previous_line IS NOT NULL
        )

        SELECT
            kind,

            reason,

            COUNT(*) AS sector_pairs

        FROM classified

        GROUP BY
            kind,
            reason

        ORDER BY
            kind,
            sector_pairs DESC
    """

    result = [

        dict(row)

        for row in db.execute(
            query,

            (
                MIN_CONNECTION_MINUTES,

                MAX_CONNECTION_MINUTES
            )
        )
    ]

    daily_query = """
        WITH daily AS (

            SELECT
                r.kind,

                r.iga,

                f.day,

                COUNT(*) AS sectors

            FROM recorded_roles r

            JOIN flights f

              ON r.source_line=f.source_line

            WHERE f.operating_source=1

            GROUP BY
                r.kind,
                r.iga,
                f.day
        )

        SELECT
            kind,

            sectors,

            COUNT(*) AS employee_days

        FROM daily

        GROUP BY
            kind,
            sectors

        ORDER BY
            kind,
            sectors
    """

    daily_distribution = [

        dict(row)

        for row in db.execute(
            daily_query
        )
    ]

    return (
        result,
        daily_distribution
    )


# ============================================================
# SECTION 24 - LOAD VALIDATED PAYROLL TARGETS
# ============================================================

def load_payroll_demand(
    payroll_path,
    cabins
):
    print(
        "Loading validated monthly payroll targets...",
        flush=True
    )

    file, reader = read_csv(
        payroll_path,

        PAYROLL_REQUIRED
    )

    totals = defaultdict(
        Counter
    )

    seen = set()

    stats = Counter()

    metrics = [
        "target_flying_hours",

        "target_duty_hours",

        "target_deadheads",

        "target_domestic_layover_days",

        "target_international_layovers",

        "target_airport_standby",

        "target_home_standby"
    ]

    try:
        for row in reader:

            stats[
                "payroll_rows"
            ] += 1

            iga = clean_id(
                row["iga"]
            )

            month = clean(
                row["month"]
            )

            month_date = parse_date(
                month + "-01"
            )

            if (
                not iga

                or month_date is None

                or len(month) != 7
            ):
                raise ValueError(
                    "Invalid payroll employee/month key"
                )

            key = (
                iga,
                month
            )

            if key in seen:

                raise ValueError(
                    f"Duplicate payroll target: {key}"
                )

            seen.add(key)

            if row["target_status"] != "VALIDATED_TARGET":

                stats[
                    "payroll_review_targets_excluded"
                ] += 1

                continue

            if iga not in cabins:

                raise ValueError(
                    "Validated payroll target has "
                    f"no unique cabin profile: {iga}"
                )

            category = norm(
                row["crew_category"]
            )

            if category not in {
                "ORDINARY",
                "SENIOR"
            }:

                stats[
                    "payroll_other_categories_excluded"
                ] += 1

                continue

            group = totals[
                (month, category)
            ]

            parsed = {}

            for metric in metrics:

                if metric in {
                    "target_flying_hours",
                    "target_duty_hours"
                }:

                    value = nonnegative_number(
                        row[metric]
                    )

                else:

                    value = nonnegative_int(
                        row[metric]
                    )

                if value is None:

                    raise ValueError(
                        f"Invalid payroll target: "
                        f"{key}, {metric}"
                    )

                parsed[metric] = value

            group[
                "employee_month_records"
            ] += 1

            for metric, value in parsed.items():

                group[metric] += value

            stats[
                "payroll_targets_used"
            ] += 1

    finally:
        file.close()

    return totals, dict(stats)


# ============================================================
# SECTION 25 - MONTHLY OPERATING HOURS FEASIBILITY
# ============================================================

FEASIBILITY_FIELDS = [
    "month",

    "crew_category",

    "payroll_employee_months",

    "payroll_target_flying_hours",

    "payroll_target_duty_hours",

    "payroll_target_deadheads",

    "payroll_target_domestic_layover_days",

    "payroll_target_international_layovers",

    "payroll_target_airport_standby",

    "payroll_target_home_standby",

    "structural_operating_positions",

    "structural_operating_flight_hours",

    "ready_operating_positions",

    "ready_operating_flight_hours",

    "ready_hours_minus_payroll_target",

    "ready_hours_to_payroll_target_pct",

    "assessment"
]


def monthly_feasibility(
    db,
    payroll
):
    """
    Compare the total scheduled operating crew-hours
    with monthly employee payroll targets.

    Example:

    A flight with 4 ordinary cabin positions and
    2.5 flight hours contributes:

        4 * 2.5 = 10 ordinary crew-flight-hours.

    This is aggregate capacity, not proof of feasible
    individual rotations.
    """

    supply = {}

    for category, column in (
        ("ORDINARY", "ordinary"),
        ("SENIOR", "senior")
    ):

        query = f"""
            SELECT
                SUBSTR(day,1,7) AS month,

                SUM(
                    CASE

                        WHEN structural_ready=1

                        THEN COALESCE({column},0)

                        ELSE 0

                    END
                ) AS structural_positions,

                SUM(
                    CASE

                        WHEN structural_ready=1

                        THEN COALESCE({column},0)
                             * COALESCE(ft,0)

                        ELSE 0

                    END
                ) AS structural_hours,

                SUM(
                    CASE

                        WHEN ready=1

                        THEN COALESCE({column},0)

                        ELSE 0

                    END
                ) AS ready_positions,

                SUM(
                    CASE

                        WHEN ready=1

                        THEN COALESCE({column},0)
                             * COALESCE(ft,0)

                        ELSE 0

                    END
                ) AS ready_hours

            FROM flights

            WHERE structural_ready=1

            GROUP BY month
        """

        for row in db.execute(query):

            supply[
                (
                    row["month"],
                    category
                )
            ] = dict(row)

    rows = []

    keys = sorted(
        set(payroll)
        | set(supply)
    )

    for month, category in keys:

        demand = payroll.get(
            (month, category)
        )

        flight_supply = supply.get(
            (month, category),
            {}
        )

        ready_hours = float(
            flight_supply.get(
                "ready_hours",
                0
            )
        )

        structural_hours = float(
            flight_supply.get(
                "structural_hours",
                0
            )
        )

        target_hours = (
            demand["target_flying_hours"]

            if demand is not None

            else None
        )

        difference = None

        ratio = None

        if target_hours is None:

            assessment = (
                "PAYROLL_TARGET_UNAVAILABLE"
            )

        else:

            difference = round(
                ready_hours - target_hours,

                2
            )

            if target_hours > 0:

                ratio = round(
                    ready_hours
                    / target_hours
                    * 100,

                    2
                )

            if ready_hours + EPSILON < target_hours:

                assessment = (
                    "AGGREGATE_READY_HOURS_SHORTFALL"
                )

            else:

                assessment = (
                    "AGGREGATE_HOURS_SUFFICIENT_"
                    "INDIVIDUAL_FEASIBILITY_UNPROVEN"
                )

        rows.append({
            "month":
                month,

            "crew_category":
                category,

            "payroll_employee_months": (
                demand["employee_month_records"]
                if demand is not None else None
            ),

            "payroll_target_flying_hours":
                round_or_none(
                    target_hours,
                    2
                ),

            "payroll_target_duty_hours": (
                round(
                    demand["target_duty_hours"],
                    2
                )

                if demand is not None else None
            ),

            "payroll_target_deadheads": (
                demand["target_deadheads"]
                if demand is not None else None
            ),

            "payroll_target_domestic_layover_days": (
                demand[
                    "target_domestic_layover_days"
                ]

                if demand is not None else None
            ),

            "payroll_target_international_layovers": (
                demand[
                    "target_international_layovers"
                ]

                if demand is not None else None
            ),

            "payroll_target_airport_standby": (
                demand[
                    "target_airport_standby"
                ]

                if demand is not None else None
            ),

            "payroll_target_home_standby": (
                demand[
                    "target_home_standby"
                ]

                if demand is not None else None
            ),

            "structural_operating_positions":
                int(
                    flight_supply.get(
                        "structural_positions",
                        0
                    )
                ),

            "structural_operating_flight_hours":
                round(
                    structural_hours,
                    2
                ),

            "ready_operating_positions":
                int(
                    flight_supply.get(
                        "ready_positions",
                        0
                    )
                ),

            "ready_operating_flight_hours":
                round(
                    ready_hours,
                    2
                ),

            "ready_hours_minus_payroll_target":
                difference,

            "ready_hours_to_payroll_target_pct":
                ratio,

            "assessment":
                assessment
        })

    return rows


# ============================================================
# SECTION 26 - SUMMARIZE PAYROLL FEASIBILITY
# ============================================================

def summarize_feasibility(rows):

    result = {}

    for category in (
        "ORDINARY",
        "SENIOR"
    ):

        selected = [

            row

            for row in rows

            if row["crew_category"] == category

            and row[
                "payroll_target_flying_hours"
            ] is not None
        ]

        target = sum(

            row[
                "payroll_target_flying_hours"
            ]

            for row in selected
        )

        structural = sum(

            row[
                "structural_operating_flight_hours"
            ]

            for row in selected
        )

        ready = sum(

            row[
                "ready_operating_flight_hours"
            ]

            for row in selected
        )

        result[category] = {
            "months_compared":
                len(selected),

            "payroll_target_flying_hours":
                round(target, 2),

            "structural_operating_flight_hours":
                round(structural, 2),

            "ready_operating_flight_hours":
                round(ready, 2),

            "ready_hours_minus_target":
                round(ready - target, 2),

            "ready_hours_to_target_pct": (
                round(
                    ready / target * 100,
                    2
                )

                if target > 0 else None
            )
        }

    return result


# ============================================================
# SECTION 27 - SOURCE LAYOVER SUMMARY
# ============================================================

def summarize_source_layovers(db):

    query = """
        SELECT
            UPPER(TRIM(layover_flag))
                AS source_layover_flag,

            COUNT(*) AS source_records

        FROM raw_duty

        GROUP BY
            UPPER(TRIM(layover_flag))

        ORDER BY source_records DESC
    """

    return [

        dict(row)

        for row in db.execute(query)
    ]


# ============================================================
# SECTION 28 - DATABASE STRUCTURAL VALIDATION
# ============================================================

def validate_database(
    db,
    stats
):
    print(
        "Performing final structural validation...",
        flush=True
    )

    checks = {}

    checks["source_record_count_mismatch"] = abs(

        db.execute("""
            SELECT COUNT(*)
            FROM flights
        """).fetchone()[0]

        - db.execute("""
            SELECT COUNT(*)
            FROM raw_duty
        """).fetchone()[0]
    )

    queries = {

        "ready_flights_with_missing_times": """
            SELECT COUNT(*)
            FROM flights
            WHERE ready=1
              AND (
                    dep IS NULL
                    OR arr IS NULL
                    OR dep_local IS NULL
                    OR arr_local IS NULL
              )
        """,


        "ready_flights_with_invalid_duration": """
            SELECT COUNT(*)
            FROM flights
            WHERE ready=1
              AND (
                    ft IS NULL
                    OR ft<=0
                    OR arr<=dep
              )
        """,


        "ready_cancelled_or_synthetic_flights": """
            SELECT COUNT(*)
            FROM flights
            WHERE ready=1
              AND (
                    operating_source<>1
                    OR cancelled<>0
              )
        """,


        "ready_flights_with_ambiguous_matches": """
            SELECT COUNT(*)
            FROM flights
            WHERE ready=1
              AND join_status<>'MATCHED'
        """,


        "ready_flights_with_invalid_staffing": """
            SELECT COUNT(*)
            FROM flights
            WHERE ready=1
              AND (
                    senior IS NULL
                    OR ordinary IS NULL
                    OR cabin_count IS NULL
                    OR senior+ordinary<>cabin_count
              )
        """,


        "duplicate_ready_flight_keys": """
            SELECT COUNT(*)
            FROM (
                SELECT
                    day,
                    flight_no,
                    origin,
                    dest

                FROM flights

                WHERE ready=1

                GROUP BY
                    day,
                    flight_no,
                    origin,
                    dest

                HAVING COUNT(*)>1
            )
        """,


        "invalid_positioning_capacity": """
            SELECT COUNT(*)

            FROM positioning_candidates

            WHERE seats_available<=0

               OR seats_available>
                  seat_capacity
        """,


        "ready_flights_with_hold_reasons": """
            SELECT COUNT(*)
            FROM flights
            WHERE ready=1
              AND hold_reasons<>''
        """,


        "unsupported_dgca_certifications": """
            SELECT COUNT(*)
            FROM flights
            WHERE dgca_compliance
                  <>'NOT_ESTABLISHED'
        """,


        "orphan_recorded_crew_links": """
            SELECT COUNT(*)

            FROM recorded_roles r

            LEFT JOIN flights f

              ON r.source_line=f.source_line

            WHERE f.source_line IS NULL
        """
    }

    for name, query in queries.items():

        checks[name] = db.execute(
            query
        ).fetchone()[0]

    checks["crew_link_count_mismatch"] = abs(

        db.execute("""
            SELECT COUNT(*)

            FROM recorded_roles
        """).fetchone()[0]

        - stats[
            "recorded_crew_links"
        ]
    )

    for name, value in checks.items():

        print(
            f"{name}: {value:,}",
            flush=True
        )

    integrity = [

        row[0]

        for row in db.execute(
            "PRAGMA quick_check"
        )
    ]

    if integrity != ["ok"]:

        raise RuntimeError(
            f"SQLite integrity failure: {integrity}"
        )

    if any(
        value != 0
        for value in checks.values()
    ):

        raise RuntimeError(
            "Flight database structural validation "
            "failed:\n"

            + json.dumps(
                checks,
                indent=2
            )
        )

    return checks


# ============================================================
# SECTION 29 - CSV EXPORT UTILITIES
# ============================================================

def export_query(
    db,
    path,
    query,
    params=()
):
    cursor = db.execute(
        query,
        params
    )

    fields = [

        column[0]

        for column in cursor.description
    ]

    with Path(path).open(

        "x",

        encoding="utf-8-sig",

        newline=""

    ) as file:

        writer = csv.writer(
            file
        )

        writer.writerow(fields)

        while True:

            rows = cursor.fetchmany(
                BATCH_SIZE
            )

            if not rows:
                break

            writer.writerows(rows)


def write_dict_csv(
    path,
    fields,
    rows
):
    with Path(path).open(

        "x",

        encoding="utf-8-sig",

        newline=""

    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fields
        )

        writer.writeheader()

        for row in rows:

            writer.writerow(row)


# ============================================================
# SECTION 30 - EXPORT VALIDATION OUTPUTS
# ============================================================

def export_outputs(
    db,
    folder,
    connectivity,
    daily_distribution,
    feasibility
):
    queries = {

        "validated_flights_v58.csv": """
            SELECT *

            FROM operating_candidates
        """,


        "held_flights_v58.csv": """
            SELECT *

            FROM held_flights
        """,


        "flight_issues_v58.csv": """
            SELECT
                source_line,
                fid,
                day,
                flight_no,
                origin,
                dest,
                join_status,
                ready,
                scheduled_raw,
                actual_raw,
                origin_timezone,
                destination_timezone,
                hold_reasons,
                warnings

            FROM flights

            WHERE ready=0

               OR warnings<>''
        """,


        "airport_timezone_review_v58.csv": """
            SELECT *

            FROM airport_timezone_review

            ORDER BY
                mapping_source,
                iata
        """,


        "positioning_candidates_v58.csv": """
            SELECT
                fid,
                day,
                flight_no,
                origin,
                dest,
                fleet,
                dep,
                arr,
                scheduled_departure_utc,
                estimated_arrival_utc,
                seat_capacity,
                boarded_passengers,
                seats_available,

                'ESTIMATED_SPARE_SEATS'
                AS capacity_provenance

            FROM positioning_candidates
        """,


        "source_recorded_crew_links_v58.csv": """
            SELECT
                r.source_line,
                r.fid,
                r.kind,
                r.iga,
                r.role,
                r.profile_status,
                r.profile_findings,
                f.day,
                f.flight_no,
                f.origin,
                f.dest,
                f.join_status,
                f.ready

            FROM recorded_roles r

            JOIN flights f

              ON r.source_line=f.source_line
        """,


        "unmatched_operations_v58.csv": """
            SELECT *

            FROM unmatched_operations
        """
    }

    for filename, query in queries.items():

        print(
            "Exporting:",
            filename,

            flush=True
        )

        export_query(
            db,

            folder / filename,

            query
        )

    write_dict_csv(
        folder
        / "crew_connectivity_audit_v58.csv",

        [
            "kind",
            "reason",
            "sector_pairs"
        ],

        connectivity
    )

    write_dict_csv(
        folder
        / "source_daily_sector_distribution_v58.csv",

        [
            "kind",
            "sectors",
            "employee_days"
        ],

        daily_distribution
    )

    write_dict_csv(
        folder
        / "monthly_crew_hours_feasibility_v58.csv",

        FEASIBILITY_FIELDS,

        feasibility
    )


# ============================================================
# SECTION 31 - COMPLETE BUILD FUNCTION
# ============================================================

def build(
    operations_path,
    duty_path,
    pilot_path,
    cabin_path,
    payroll_path,
    output,
    timezone_path=None,
    strict_timezones=False,
    allow_inferred_schedule=True
):
    output = Path(output).resolve()

    if output.exists():

        raise FileExistsError(
            f"Output already exists: {output}\n"
            "Choose a fresh --output directory."
        )

    inputs = {
        "operations":
            Path(operations_path),

        "crew_duty":
            Path(duty_path),

        "pilot_directory":
            Path(pilot_path),

        "cabin_directory":
            Path(cabin_path),

        "validated_payroll":
            Path(payroll_path)
    }

    if timezone_path:

        inputs["timezone_overrides"] = (
            Path(timezone_path)
        )

    print("=" * 70)

    print(
        "6E CREWSAFE AI v5.8"
    )

    print(
        "FLIGHT DATA VALIDATION ENGINE"
    )

    print("=" * 70)

    print(
        "Calculating original source checksums...",
        flush=True
    )

    source_hashes = {

        name: sha256(path)

        for name, path in inputs.items()
    }

    stats = Counter()

    pilots, duplicate_pilots = (
        load_profiles(
            pilot_path,
            "PILOT"
        )
    )

    cabins, duplicate_cabins = (
        load_profiles(
            cabin_path,
            "CABIN"
        )
    )

    print(
        "Pilot profiles:",
        f"{len(pilots):,}",

        flush=True
    )

    print(
        "Cabin profiles:",
        f"{len(cabins):,}",

        flush=True
    )

    output.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with tempfile.TemporaryDirectory(

        prefix="flight_validation_v58_",

        dir=output.parent

    ) as temporary:

        staging = (
            Path(temporary)
            / "completed"
        )

        staging.mkdir()

        db_path = (
            staging

            / "flight_validation_v58.sqlite3"
        )

        db = create_db(
            db_path
        )

        try:

            # ------------------------------------------------
            # Store the employee directory
            # ------------------------------------------------

            profiles = []

            for directory in (
                pilots,
                cabins
            ):

                for profile in directory.values():

                    profiles.append({
                        "kind":
                            profile["kind"],

                        "iga":
                            profile["iga"],

                        "full_name":
                            profile["full_name"],

                        "designation":
                            profile["designation"],

                        "home_base":
                            profile["home_base"],

                        "aircraft_families":

                            "|".join(
                                sorted(
                                    profile["fleets"]
                                )
                            )
                    })

            insert_batch(
                db,
                "crew_directory",
                profiles
            )

            db.commit()

            # ------------------------------------------------
            # Stage both original flight fact tables
            # ------------------------------------------------

            stage_source(
                db,

                Path(operations_path),

                "raw_operations",

                OPERATION_COLUMNS,

                stats
            )

            stage_source(
                db,

                Path(duty_path),

                "raw_duty",

                DUTY_COLUMNS,

                stats
            )

            create_matching_indexes(db)

            # ------------------------------------------------
            # Resolve airport timezones
            # ------------------------------------------------

            print(
                "Resolving airport timezones...",
                flush=True
            )

            mappings = build_timezone_mapping(
                db,

                override_path=timezone_path,

                strict=strict_timezones
            )

            airport_review = (
                build_airport_review(
                    db,
                    mappings
                )
            )

            unresolved_airports = [

                airport

                for airport in airport_review

                if airport["mapping_source"]
                    == "UNRESOLVED"
            ]

            # ------------------------------------------------
            # Validate individual flight records
            # ------------------------------------------------

            details = process_flights(
                db,

                mappings,

                pilots,

                cabins,

                stats,

                allow_inferred_schedule
            )

            create_optimizer_views(db)

            # ------------------------------------------------
            # Source crew connectivity
            # ------------------------------------------------

            (
                connectivity,

                daily_distribution

            ) = connectivity_audit(db)

            # ------------------------------------------------
            # Payroll feasibility
            # ------------------------------------------------

            payroll_demand, payroll_stats = (
                load_payroll_demand(
                    payroll_path,
                    cabins
                )
            )

            feasibility = monthly_feasibility(
                db,

                payroll_demand
            )

            feasibility_summary = (
                summarize_feasibility(
                    feasibility
                )
            )

            source_layovers = (
                summarize_source_layovers(
                    db
                )
            )

            # ------------------------------------------------
            # Additional statistics
            # ------------------------------------------------

            stats["unmatched_operations_rows"] = (

                db.execute("""
                    SELECT COUNT(*)

                    FROM unmatched_operations
                """).fetchone()[0]
            )

            stats["matched_source_records"] = (

                db.execute("""
                    SELECT COUNT(*)

                    FROM flights

                    WHERE join_status='MATCHED'
                """).fetchone()[0]
            )

            stats["ready_inferred_schedule_rows"] = (

                db.execute("""
                    SELECT COUNT(*)

                    FROM flights

                    WHERE ready=1

                      AND timing_provenance=
                          'INFERRED_FROM_ACTUAL_AND_DELAY'
                """).fetchone()[0]
            )

            stats["source_recorded_pilot_links"] = (

                db.execute("""
                    SELECT COUNT(*)

                    FROM recorded_roles

                    WHERE kind='PILOT'
                """).fetchone()[0]
            )

            stats["source_recorded_cabin_links"] = (

                db.execute("""
                    SELECT COUNT(*)

                    FROM recorded_roles

                    WHERE kind='CABIN'
                """).fetchone()[0]
            )

            # ------------------------------------------------
            # Structural validation
            # ------------------------------------------------

            checks = validate_database(
                db,

                stats
            )

            # ------------------------------------------------
            # Export all outputs
            # ------------------------------------------------

            export_outputs(
                db,

                staging,

                connectivity,

                daily_distribution,

                feasibility
            )

            report = {
                "version":
                    VERSION,

                "module":
                    "flight_data_validation_v58",

                "build_date":
                    date.today().isoformat(),

                "statistics":
                    dict(stats),

                **details,

                "airport_mapping_counts":
                    dict(
                        Counter(

                            row["mapping_source"]

                            for row in airport_review
                        )
                    ),

                "unresolved_airports":
                    unresolved_airports,

                "duplicate_pilot_iga_codes":
                    len(duplicate_pilots),

                "duplicate_cabin_iga_codes":
                    len(duplicate_cabins),

                "crew_connectivity":
                    connectivity,

                "source_daily_sector_distribution":
                    daily_distribution,

                "source_layover_distribution":
                    source_layovers,

                "payroll_statistics":
                    payroll_stats,

                "monthly_payroll_feasibility":
                    feasibility,

                "payroll_feasibility_summary":
                    feasibility_summary,

                "validation":
                    checks,

                "input_sha256":
                    source_hashes,

                "source_paths": {

                    name: str(path.resolve())

                    for name, path in inputs.items()
                },

                "source_files_modified":
                    False,

                "new_employee_ids_created":
                    0,

                "new_flight_numbers_created":
                    0,

                "strict_timezones":
                    strict_timezones,

                "inferred_schedule_allowed":
                    allow_inferred_schedule,

                "crew_assignments_generated":
                    False,

                "dgca_compliance_certified":
                    False,

                "limitations": [

                    "Flight_Date is interpreted as "
                    "the scheduled origin-local date.",

                    "The built-in timezone map and "
                    "domestic-route inference are "
                    "subject to source review.",

                    "Unknown international airports "
                    "are withheld rather than guessed.",

                    "Actual departure dates are "
                    "reconstructed using delay evidence.",

                    "Actual arrival timestamps "
                    "are unavailable in the source.",

                    "All arrival timestamps "
                    "are estimated using flight hours.",

                    "The source crew-duty departure "
                    "field is retained separately and "
                    "does not replace scheduled time.",

                    "Spare seats are estimates from "
                    "seat capacity and boarded counts.",

                    "Source layover flags are not "
                    "individual employee layover events.",

                    "Source daily sector counts do not "
                    "prove continuous legal duties.",

                    "Payroll feasibility is aggregate "
                    "operating-hour capacity only.",

                    "Flight month is used for capacity "
                    "comparison; payroll accounting "
                    "boundaries may differ.",

                    "Source crew qualifications are "
                    "directory attributes, not proof "
                    "of date-specific authorization.",

                    "No FDTL, FDL or dispatch "
                    "certification is issued."
                ]
            }

        finally:
            db.close()

        # ----------------------------------------------------
        # Verify all original inputs remained unchanged
        # ----------------------------------------------------

        print(
            "Verifying original source checksums...",
            flush=True
        )

        for name, path in inputs.items():

            if sha256(path) != source_hashes[name]:

                raise RuntimeError(
                    f"Original source changed: {path}"
                )

        with (
            staging
            / "flight_validation_report_v58.json"
        ).open(

            "x",

            encoding="utf-8"

        ) as file:

            json.dump(
                report,

                file,

                indent=2,

                ensure_ascii=False
            )

        if output.exists():

            raise FileExistsError(
                f"Output already exists: {output}"
            )

        staging.rename(output)

    return report


# ============================================================
# SECTION 32 - PRINT FINAL REPORT
# ============================================================

def print_report(report, output):

    print(
        "\n" + "=" * 70
    )

    print(
        "CREWSAFE v5.8 FLIGHT VALIDATION REPORT"
    )

    print(
        "=" * 70
    )

    print(
        "\nSOURCE AND FLIGHT STATISTICS"
    )

    print("-" * 70)

    for name, count in sorted(
        report["statistics"].items()
    ):

        print(
            f"{name}: {count:,}"
        )

    print(
        "\nFLIGHT MATCHING RESULTS"
    )

    print("-" * 70)

    for name, count in sorted(
        report["join_status_counts"].items()
    ):

        print(
            f"{name}: {count:,}"
        )

    print(
        "\nTIMING PROVENANCE"
    )

    print("-" * 70)

    for name, count in sorted(
        report["timing_provenance_counts"].items()
    ):

        print(
            f"{name}: {count:,}"
        )

    print(
        "\nHOLD REASONS"
    )

    print("-" * 70)

    if not report["hold_reasons"]:
        print("None")

    for name, count in sorted(

        report["hold_reasons"].items(),

        key=lambda item: item[1],

        reverse=True
    ):

        print(
            f"{name}: {count:,}"
        )

    print(
        "\nAIRPORT TIMEZONE RESOLUTION"
    )

    print("-" * 70)

    for name, count in sorted(
        report["airport_mapping_counts"].items()
    ):

        print(
            f"{name}: {count:,}"
        )

    print(
        "\nUNRESOLVED AIRPORTS"
    )

    print("-" * 70)

    if not report["unresolved_airports"]:

        print("None")

    for airport in report["unresolved_airports"]:

        print(

            airport["iata"],

            "|",

            airport["airport_name"],

            "| Departures:",

            airport["departure_records"],

            "| Arrivals:",

            airport["arrival_records"]
        )

    print(
        "\nRECORDED CREW CONNECTIVITY"
    )

    print("-" * 70)

    for item in report["crew_connectivity"]:

        print(
            item["kind"],

            "|",

            item["reason"],

            "|",

            f"{item['sector_pairs']:,}"
        )

    print(
        "\nPAYROLL OPERATING HOURS FEASIBILITY"
    )

    print("-" * 70)

    for category, values in (

        report[
            "payroll_feasibility_summary"
        ].items()
    ):

        print(
            f"\n{category}"
        )

        print(

            "  Payroll flying-hour target:",

            f"{values['payroll_target_flying_hours']:,.2f}"
        )

        print(

            "  Structurally available crew-hours:",

            f"{values['structural_operating_flight_hours']:,.2f}"
        )

        print(

            "  Ready operating crew-hours:",

            f"{values['ready_operating_flight_hours']:,.2f}"
        )

        print(

            "  Difference from payroll:",

            f"{values['ready_hours_minus_target']:,.2f}"
        )

        ratio = values[
            "ready_hours_to_target_pct"
        ]

        if ratio is not None:

            print(
                "  Ready hours / payroll target:",

                f"{ratio:.2f}%"
            )

    print(
        "\nVALIDATION CHECKS"
    )

    print("-" * 70)

    for name, count in sorted(

        report["validation"].items()
    ):

        print(
            f"{name}: {count:,}"
        )

    print(
        "\n" + "=" * 70
    )

    print(
        "CREWSAFE v5.8 FLIGHT VALIDATION COMPLETED"
    )

    print(
        "=" * 70
    )

    print(
        "Original source files unchanged: YES"
    )

    print(
        "New employee IDs created: 0"
    )

    print(
        "New flight numbers created: 0"
    )

    print(
        "Structural database validation: PASSED"
    )

    print(
        "DGCA certification: NOT ESTABLISHED"
    )

    print(
        "\nGenerated files:"
    )

    for path in sorted(
        Path(output).iterdir()
    ):

        print(path)


# ============================================================
# SECTION 33 - BUILT-IN SELF-TEST
# ============================================================

def run_self_test():

    print(
        "Running CrewSafe v5.8 "
        "flight validation self-test..."
    )

    # --------------------------------------------------------
    # Clock parser tests
    # --------------------------------------------------------

    assert parse_clock("9:58 AM") == (
        9 * 3600 + 58 * 60
    )

    assert parse_clock("09:58") == (
        9 * 3600 + 58 * 60
    )

    assert parse_clock("9:58AM") == (
        9 * 3600 + 58 * 60
    )

    assert parse_clock("12:00 AM") == 0

    assert parse_clock("12:00 PM") == 43200

    assert parse_clock("24:00") == 86400

    assert parse_clock("25:00") is None

    assert parse_clock("10:75") is None

    assert parse_clock("") is None

    print(
        "[PASS] Comprehensive clock parsing"
    )

    # --------------------------------------------------------
    # Midnight crossing tests
    # --------------------------------------------------------

    indian_zone = get_zone(
        "Asia/Kolkata"
    )

    day = date(
        2025,
        9,
        1
    )

    scheduled = local_to_utc(

        day,

        parse_clock("11:50 PM"),

        indian_zone
    )

    actual, source = resolve_actual_departure(

        scheduled,

        parse_clock("12:10 AM"),

        20,

        indian_zone
    )

    assert actual is not None

    assert actual - scheduled == 1200

    assert datetime.fromtimestamp(

        actual,

        indian_zone

    ).date() == date(
        2025,
        9,
        2
    )

    print(
        "[PASS] Actual departure midnight crossing"
    )

    # --------------------------------------------------------
    # Schedule reconstruction tests
    # --------------------------------------------------------

    recovered = recover_schedule(

        day,

        parse_clock("10:10 AM"),

        10,

        indian_zone
    )

    assert recovered == local_to_utc(

        day,

        parse_clock("10:00 AM"),

        indian_zone
    )

    print(
        "[PASS] Schedule recovery from actual departure"
    )

    # --------------------------------------------------------
    # DST ambiguity test
    # --------------------------------------------------------

    london = get_zone(
        "Europe/London"
    )

    ambiguous = local_to_utc(

        date(2025, 10, 26),

        parse_clock("01:30"),

        london
    )

    assert ambiguous is None

    print(
        "[PASS] Ambiguous local timestamp detection"
    )

    # --------------------------------------------------------
    # Aircraft family tests
    # --------------------------------------------------------

    assert aircraft_family(
        "Airbus A321neo-222"
    ) == "A320_A321"

    assert aircraft_family(
        "ATR 72-600"
    ) == "ATR72"

    assert endorsements(
        "A320/A321 Family, B787-9 Widebody"
    ) == {
        "A320_A321",
        "B787"
    }

    print(
        "[PASS] Aircraft family classification"
    )

    # --------------------------------------------------------
    # Isolated full integration test
    # --------------------------------------------------------

    with tempfile.TemporaryDirectory() as temporary:

        folder = Path(temporary)

        operations_path = (
            folder / "test_operations.csv"
        )

        duty_path = (
            folder / "test_duty.csv"
        )

        pilot_path = (
            folder / "test_pilots.csv"
        )

        cabin_path = (
            folder / "test_cabins.csv"
        )

        payroll_path = (
            folder / "test_payroll.csv"
        )

        output = (
            folder / "test_output"
        )

        def write_source(
            path,
            mapping,
            records
        ):

            rows = []

            for record in records:

                rows.append({

                    source_column:

                    record.get(
                        internal_column,
                        ""
                    )

                    for internal_column,
                    source_column

                    in mapping.items()
                })

            write_dict_csv(

                path,

                list(mapping.values()),

                rows
            )

        def make_operation(
            flight_no,
            origin,
            dest,
            departure,
            actual,
            delay,
            domestic="Domestic"
        ):

            return {
                "day":
                    "2025-09-01",

                "flight_no":
                    flight_no,

                "origin":
                    origin,

                "dest":
                    dest,

                "origin_name":
                    origin,

                "dest_name":
                    dest,

                "route_code":
                    origin + "-" + dest,

                "domestic":
                    domestic,

                "scheduled_raw":
                    departure,

                "actual_raw":
                    actual,

                "departure_delay":
                    delay,

                "arrival_delay":
                    0,

                "aircraft_code":
                    "32Q",

                "aircraft_model":
                    "Airbus A321neo",

                "capacity":
                    180,

                "boarded":
                    150,

                "flight_status":
                    "On-Time",

                "cancelled":
                    0
            }

        def make_duty(
            fid,
            operation
        ):

            return {
                "day":
                    operation["day"],

                "flight_no":
                    operation["flight_no"],

                "origin":
                    operation["origin"],

                "dest":
                    operation["dest"],

                "fid":
                    fid,

                "operation_key":
                    fid,

                "origin_name":
                    operation["origin_name"],

                "dest_name":
                    operation["dest_name"],

                "aircraft_type":
                    "Airbus A321neo-222",

                "capacity":
                    180,

                "duty_type":
                    "Active_Flight",

                "synthetic":
                    "N",

                "duty_departure_raw":
                    operation["scheduled_raw"],

                "flight_hours":
                    2.0,

                "duty_hours":
                    3.5,

                "pilot_count":
                    2,

                "cabin_count":
                    5,

                "senior_count":
                    1,

                "ordinary_count":
                    4,

                "captain_iga":
                    "TEST-PILOT-01",

                "officer_iga":
                    "TEST-PILOT-02",

                "senior_iga":
                    "TEST-SENIOR-01",

                "lead_iga":
                    "TEST-SENIOR-01",

                "assigned_base":
                    "DEL",

                "layover_flag":
                    "N",

                "layover_hours":
                    0,

                "hotel_rooms":
                    0,

                "hotel_cost":
                    0,

                "source_dgca_flag":
                    "Y"
            }

        # Valid overnight flight.

        op1 = make_operation(

            "TEST001",
            "DEL",
            "BOM",
            "11:50 PM",
            "12:10 AM",
            20
        )

        # Unknown test airport inferred from domestic
        # route evidence, explicitly marked inferred.

        op2 = make_operation(

            "TEST002",
            "DEL",
            "QZX",
            "09:00",
            "09:00",
            0
        )

        # Unknown international origin: must be held.

        op3 = make_operation(

            "TEST003",
            "QZZ",
            "DEL",
            "10:00",
            "10:00",
            0,
            "International"
        )

        # Duplicate operations records: must be held.

        op4 = make_operation(

            "TEST004",
            "DEL",
            "BLR",
            "11:00",
            "11:00",
            0
        )

        # No matching operations record.

        op5 = make_operation(

            "TEST005",
            "DEL",
            "CCU",
            "14:00",
            "14:00",
            0
        )

        # Missing scheduled clock with recoverable
        # actual departure and delay evidence.

        op6 = make_operation(

            "TEST006",
            "BOM",
            "HYD",
            "",
            "10:10 AM",
            10
        )

        write_source(
            operations_path,

            OPERATION_COLUMNS,

            [
                op1,

                op2,

                op3,

                op4,

                op4.copy(),

                op6
            ]
        )

        write_source(
            duty_path,

            DUTY_COLUMNS,

            [

                make_duty(
                    f"F{index}",
                    operation
                )

                for index, operation in
                enumerate(
                    [
                        op1,
                        op2,
                        op3,
                        op4,
                        op5,
                        op6
                    ],

                    start=1
                )
            ]
        )

        # Test pilots

        pilot_fields = [
            "IGA_Code",
            "Full_Name",
            "Designation",
            "Aircraft_Endorsements",
            "Pilot_Base_Airport"
        ]

        write_dict_csv(

            pilot_path,

            pilot_fields,

            [
                {
                    "IGA_Code":
                        "TEST-PILOT-01",

                    "Full_Name":
                        "Test Captain",

                    "Designation":
                        "Captain",

                    "Aircraft_Endorsements":
                        "A320/A321 Family",

                    "Pilot_Base_Airport":
                        "DEL"
                },

                {
                    "IGA_Code":
                        "TEST-PILOT-02",

                    "Full_Name":
                        "Test First Officer",

                    "Designation":
                        "First Officer",

                    "Aircraft_Endorsements":
                        "A320/A321 Family",

                    "Pilot_Base_Airport":
                        "DEL"
                }
            ]
        )

        # Test cabin directory

        cabin_fields = [
            "IGA_Code",
            "Full_Name",
            "Designation",
            "Aircraft_Endorsements",
            "Crew_Base_Airport"
        ]

        write_dict_csv(

            cabin_path,

            cabin_fields,

            [
                {
                    "IGA_Code":
                        "TEST-SENIOR-01",

                    "Full_Name":
                        "Test Senior",

                    "Designation":
                        "Senior Cabin Attendant",

                    "Aircraft_Endorsements":
                        "A320/A321 Family",

                    "Crew_Base_Airport":
                        "DEL"
                },

                {
                    "IGA_Code":
                        "TEST-CABIN-01",

                    "Full_Name":
                        "Test Cabin",

                    "Designation":
                        "Cabin Attendant",

                    "Aircraft_Endorsements":
                        "A320/A321 Family",

                    "Crew_Base_Airport":
                        "DEL"
                }
            ]
        )

        # Test validated payroll inputs

        def test_payroll(
            iga,
            category
        ):

            return {
                "iga": iga,

                "month": "2025-09",

                "crew_category": category,

                "target_status":
                    "VALIDATED_TARGET",

                "target_flying_hours":
                    60,

                "target_duty_hours":
                    90,

                "target_deadheads":
                    2,

                "target_domestic_layover_days":
                    1,

                "target_international_layovers":
                    0,

                "target_airport_standby":
                    1,

                "target_home_standby":
                    1
            }

        write_dict_csv(

            payroll_path,

            PAYROLL_REQUIRED,

            [
                test_payroll(
                    "TEST-CABIN-01",
                    "ORDINARY"
                ),

                test_payroll(
                    "TEST-SENIOR-01",
                    "SENIOR"
                )
            ]
        )

        original_hash = sha256(
            duty_path
        )

        report = build(

            operations_path,

            duty_path,

            pilot_path,

            cabin_path,

            payroll_path,

            output
        )

        database = (

            output

            / "flight_validation_v58.sqlite3"
        )

        db = sqlite3.connect(
            str(database)
        )

        try:

            count = db.execute("""
                SELECT COUNT(*)
                FROM flights
            """).fetchone()[0]

            assert count == 6

            count = db.execute("""
                SELECT COUNT(*)

                FROM operating_candidates
            """).fetchone()[0]

            assert count == 3

            count = db.execute("""
                SELECT COUNT(*)

                FROM held_flights
            """).fetchone()[0]

            assert count == 3

            print(
                "[PASS] Full flight source reconciliation"
            )

            # Duplicate operations.

            status = db.execute("""
                SELECT join_status
                FROM flights
                WHERE fid='F4'
            """).fetchone()[0]

            assert status == (
                "OPERATIONS_AMBIGUOUS"
            )

            # Unmatched source duty.

            status = db.execute("""
                SELECT join_status
                FROM flights
                WHERE fid='F5'
            """).fetchone()[0]

            assert status == (
                "OPERATIONS_NOT_MATCHED"
            )

            print(
                "[PASS] Duplicate and unmatched flight handling"
            )

            # Unknown airport.

            findings = db.execute("""
                SELECT hold_reasons
                FROM flights
                WHERE fid='F3'
            """).fetchone()[0]

            assert (
                "UNKNOWN_ORIGIN_TIMEZONE"
                in findings
            )

            # Domestic inference.

            mapping = db.execute("""
                SELECT mapping_source

                FROM airport_timezone_review

                WHERE iata='QZX'
            """).fetchone()[0]

            assert mapping == (
                "DOMESTIC_SOURCE_INFERENCE"
            )

            print(
                "[PASS] Unknown and inferred airport handling"
            )

            # Positioning seat estimates.

            available = db.execute("""
                SELECT seats_available
                FROM flights
                WHERE fid='F1'
            """).fetchone()[0]

            assert available == 30

            print(
                "[PASS] Positioning capacity calculation"
            )

            # Existing recorded identity preservation.

            links = db.execute("""
                SELECT COUNT(*)

                FROM recorded_roles
            """).fetchone()[0]

            assert links == 18

            print(
                "[PASS] Existing crew identity preservation"
            )

            # Each valid flight contributes
            # 4 ordinary positions x 2 hours.

            ready_hours = report[
                "payroll_feasibility_summary"
            ][
                "ORDINARY"
            ][
                "ready_operating_flight_hours"
            ]

            assert ready_hours == 24.0

            print(
                "[PASS] Payroll supply feasibility calculation"
            )

            assert all(

                value == 0

                for value in report[
                    "validation"
                ].values()
            )

        finally:
            db.close()

        assert sha256(
            duty_path
        ) == original_hash

        print(
            "[PASS] Source file protection"
        )

    print(
        "\n" + "=" * 70
    )

    print(
        "ALL CREWSAFE v5.8 FLIGHT VALIDATION "
        "SELF-TESTS PASSED"
    )

    print(
        "=" * 70
    )


# ============================================================
# SECTION 34 - MAIN APPLICATION
# ============================================================

def main(args):

    operations_path = (

        Path(args.operations)

        if args.operations

        else locate(
            "fact_flight_daily_operations.csv"
        )
    )

    duty_path = (

        Path(args.duty)

        if args.duty

        else original_duty_source()
    )

    pilot_path = (

        Path(args.pilots)

        if args.pilots

        else locate(
            "dim_pilot.csv"
        )
    )

    cabin_path = (

        Path(args.cabins)

        if args.cabins

        else locate(
            "dim_cabin_crew.csv"
        )
    )

    payroll_path = Path(
        args.payroll
    )

    if not payroll_path.is_file():

        raise FileNotFoundError(
            f"Validated payroll file not found:\n"
            f"{payroll_path}\n"
            "Complete payroll_calibration_v58.py first."
        )

    # Protect against accidentally selecting a
    # modified crew-duty enrichment dataset.

    enrichment_report = (

        BASE

        / "generated_datasets"

        / "cabin_enrichment_report.json"
    )

    if enrichment_report.is_file():

        with enrichment_report.open(

            encoding="utf-8"

        ) as file:

            enrichment = json.load(file)

        expected = enrichment.get(
            "original_sha256_after"
        )

        if expected:

            if sha256(duty_path).lower() != (
                expected.lower()
            ):

                raise ValueError(
                    "Selected crew-duty input does not "
                    "match the original source checksum."
                )

    output = Path(
        args.output
    ).resolve()

    report = build(

        operations_path,

        duty_path,

        pilot_path,

        cabin_path,

        payroll_path,

        output,

        timezone_path=(
            args.timezones or None
        ),

        strict_timezones=(
            args.strict_timezones
        ),

        allow_inferred_schedule=(
            not args.no_inferred_schedule
        )
    )

    print_report(
        report,
        output
    )


# ============================================================
# SECTION 35 - COMMAND LINE ARGUMENTS
# ============================================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser(

        description=(
            "6E CrewSafe AI v5.8 "
            "flight data validation engine"
        )
    )

    parser.add_argument(

        "--operations",

        default="",

        help=(
            "Path to fact_flight_daily_operations.csv"
        )
    )

    parser.add_argument(

        "--duty",

        default="",

        help=(
            "Path to original fact_crew_duty.csv"
        )
    )

    parser.add_argument(

        "--pilots",

        default="",

        help=(
            "Path to dim_pilot.csv"
        )
    )

    parser.add_argument(

        "--cabins",

        default="",

        help=(
            "Path to dim_cabin_crew.csv"
        )
    )

    parser.add_argument(

        "--payroll",

        default=str(
            DEFAULT_PAYROLL
        ),

        help=(
            "Path to validated payroll_targets_v58.csv"
        )
    )

    parser.add_argument(

        "--timezones",

        default="",

        help=(
            "Optional timezone override CSV "
            "with IATA and Time_Zone columns"
        )
    )

    parser.add_argument(

        "--strict-timezones",

        action="store_true",

        help=(
            "Disable timezone inference from "
            "domestic routes"
        )
    )

    parser.add_argument(

        "--no-inferred-schedule",

        action="store_true",

        help=(
            "Disable schedule recovery from "
            "actual departure and delay"
        )
    )

    parser.add_argument(

        "--output",

        default=str(
            DEFAULT_OUTPUT
        ),

        help=(
            "Output directory for validated flights"
        )
    )

    parser.add_argument(

        "--self-test",

        action="store_true",

        help=(
            "Run isolated tests without using "
            "the original datasets"
        )
    )

    args = parser.parse_args()

    if args.self_test:

        run_self_test()

    else:

        main(args)


# ============================================================
# END OF FLIGHT DATA VALIDATION MODULE v5.8
# ============================================================
