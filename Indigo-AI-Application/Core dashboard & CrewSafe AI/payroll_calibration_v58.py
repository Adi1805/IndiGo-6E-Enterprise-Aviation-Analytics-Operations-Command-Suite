
# ============================================================
# 6E CREWSAFE AI - VERSION 5.8
# FILE 1: PAYROLL CALIBRATION MODULE
# ============================================================
#
# Input datasets:
#   1. fact_crew_monthly_payroll.csv
#   2. dim_cabin_crew.csv
#
# Features:
#   - Employee-level monthly payroll targets
#   - Existing IGA code matching
#   - Employee-month uniqueness validation
#   - Flying and duty-hour targets
#   - Deadheading targets
#   - Domestic and international layover targets
#   - Airport and home standby targets
#   - Allowance reconciliation
#   - Invalid record reporting
#   - Monthly and designation-level summaries
#   - Source file checksum protection
#   - Built-in self-test
#
# IMPORTANT:
# Payroll targets are soft optimization targets.
# They are NOT regulatory limits or proof of actual
# individual flight, layover or positioning movements.
#
# Python 3.11+
# No external Python packages required.
# ============================================================


import argparse
import calendar
import csv
import hashlib
import json
import math
import tempfile

from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path


# ============================================================
# SECTION 1 - PATH CONFIGURATION
# ============================================================

BASE = Path(__file__).resolve().parent

DEFAULT_OUTPUT = (
    BASE
    / "generated_datasets"
    / "payroll_v58"
)

VERSION = "5.8"


# ============================================================
# SECTION 2 - SOURCE COLUMN CONFIGURATION
# ============================================================

# The names on the left are standardized output fields.
# The names on the right are actual payroll CSV columns.

HOUR_FIELDS = {
    "target_flying_hours":
        "Monthly_Flying_Hours",

    "target_duty_hours":
        "Monthly_Duty_Hours",
}


COUNT_FIELDS = {
    "target_deadheads":
        "Deadhead_Flights_Count",

    "target_airport_standby":
        "Airport_Standby_Count",

    "target_home_standby":
        "Home_Standby_Count",

    "target_domestic_layover_days":
        "Domestic_Layover_Days",

    "target_international_layovers":
        "International_Layovers_Count",
}


ALLOWANCE_FIELDS = {
    "payroll_deadhead_allowance_inr":
        "Deadhead_Allowance_INR",

    "payroll_airport_standby_allowance_inr":
        "Airport_Standby_Allowance_INR",

    "payroll_domestic_layover_allowance_inr":
        "Domestic_Layover_Allowance_INR",

    "payroll_forex_allowance_usd":
        "Total_Forex_Allowance_USD",

    "payroll_forex_allowance_inr":
        "Total_Forex_Allowance_INR_Equivalent",

    "payroll_gross_salary_inr":
        "Gross_Monthly_Salary_INR",

    "payroll_total_compensation_inr":
        "Total_Monthly_Compensation_Including_Forex_INR",
}


TARGET_FIELDS = {
    **HOUR_FIELDS,
    **COUNT_FIELDS,
    **ALLOWANCE_FIELDS
}


PAYROLL_REQUIRED = [
    "Payroll_Month",
    "Payroll_Date",
    "Cabin_Crew_ID",
    "IGA_Code",
    "Full_Name",
    "Designation",
    "Crew_Base_Airport",
    *TARGET_FIELDS.values()
]


CABIN_REQUIRED = [
    "Cabin_Crew_ID",
    "IGA_Code",
    "Full_Name",
    "Designation",
    "Crew_Base_Airport",
    "Employment_Status",
    "Required_Documents_Verified",
    "Aircraft_Endorsements",
]


OUTPUT_FIELDS = [
    "iga",
    "cabin_crew_id",
    "full_name",
    "designation",
    "crew_category",
    "month",
    "payroll_date",
    "home_base",
    "directory_home_base",
    "employment_status",
    "documents_verified",
    "aircraft_endorsements",
    *TARGET_FIELDS.keys(),
    "target_provenance",
    "target_status",
    "validation_warnings"
]


REJECT_FIELDS = [
    "source_line",
    "iga",
    "cabin_crew_id",
    "payroll_month",
    "reason"
]


SUMMARY_FIELDS = [
    "month",
    "crew_category",
    "employee_month_records",
    *TARGET_FIELDS.keys()
]


MONTH_NAMES = {
    name.upper(): index
    for index, name in enumerate([
        "",
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December"
    ])
    if index > 0
}


MONTH_NAMES.update({
    name[:3]: index
    for name, index in
    list(MONTH_NAMES.items())
})


# ============================================================
# SECTION 3 - GENERAL UTILITIES
# ============================================================


def clean(value):
    if value is None:
        return ""

    return str(value).strip()


def norm(value):
    return " ".join(
        clean(value).upper().split()
    )


def clean_iga(value):
    value = norm(value)

    if value in {
        "",
        "N/A",
        "NA",
        "NONE",
        "NULL",
        "NAN",
        "-"
    }:
        return ""

    return value


def locate(filename):
    """
    Search the agents folder and its parent folders.
    """

    for folder in (
        BASE,
        BASE.parent,
        BASE.parent.parent
    ):
        candidate = folder / filename

        if candidate.is_file():
            return candidate

    raise FileNotFoundError(
        f"Cannot locate {filename}. "
        "Please provide the complete file path."
    )


def sha256(path):
    """
    Calculate the source file SHA256 checksum.
    """

    digest = hashlib.sha256()

    with Path(path).open("rb") as file:
        for chunk in iter(
            lambda: file.read(4 * 1024 * 1024),
            b""
        ):
            digest.update(chunk)

    return digest.hexdigest()


def read_csv(path, required_columns):
    """
    Open CSV and validate the required headers.
    """

    file = Path(path).open(
        "r",
        encoding="utf-8-sig",
        newline=""
    )

    reader = csv.DictReader(file)

    headers = reader.fieldnames or []

    missing = (
        set(required_columns)
        - set(headers)
    )

    if missing:
        file.close()

        raise ValueError(
            f"{path}: missing required columns: "
            f"{sorted(missing)}"
        )

    if len(headers) != len(set(headers)):
        file.close()

        raise ValueError(
            f"{path}: duplicate CSV column names."
        )

    return file, reader


# ============================================================
# SECTION 4 - NUMERIC VALIDATION
# ============================================================

def parse_nonnegative(value):
    """
    Parse a nonnegative finite number.

    Missing and invalid values are NOT converted to zero.
    """

    value = clean(value)

    if not value:
        return None

    try:
        result = Decimal(value)

    except (
        InvalidOperation,
        ValueError
    ):
        return None

    if not result.is_finite():
        return None

    if result < 0:
        return None

    try:
        converted = float(result)

    except (
        OverflowError,
        ValueError
    ):
        return None

    if not math.isfinite(converted):
        return None

    return result


def parse_hours(value):
    result = parse_nonnegative(value)

    if result is None:
        return None

    return float(result)


def parse_count(value):
    result = parse_nonnegative(value)

    if result is None:
        return None

    if result != result.to_integral_value():
        return None

    return int(result)


def parse_amount(value):
    result = parse_nonnegative(value)

    if result is None:
        return None

    return float(result)


# ============================================================
# SECTION 5 - PAYROLL MONTH PARSING
# ============================================================

def parse_month(value):
    """
    Supported payroll month formats:

        September 2025
        Sep 2025
        2025-09
        2025-09-30

    Output:

        2025-09
    """

    value = clean(value)

    if not value:
        return None

    # YYYY-MM
    if len(value) == 7:
        try:
            parsed = date.fromisoformat(
                value + "-01"
            )

            return parsed.strftime(
                "%Y-%m"
            )

        except ValueError:
            pass

    # YYYY-MM-DD
    try:
        parsed = date.fromisoformat(value)

        return parsed.strftime(
            "%Y-%m"
        )

    except ValueError:
        pass

    words = norm(value).split()

    if len(words) != 2:
        return None

    month_name, year_text = words

    month = MONTH_NAMES.get(
        month_name
    )

    if month is None:
        return None

    try:
        year = int(year_text)

        result = date(
            year,
            month,
            1
        )

        return result.strftime(
            "%Y-%m"
        )

    except ValueError:
        return None


def parse_payroll_date(value):
    """
    The actual source uses YYYY-MM-DD.
    """

    try:
        return date.fromisoformat(
            clean(value)
        )

    except ValueError:
        return None


def days_in_month(month):
    year, month_number = map(
        int,
        month.split("-")
    )

    return calendar.monthrange(
        year,
        month_number
    )[1]


# ============================================================
# SECTION 6 - CABIN CREW CATEGORY
# ============================================================

def crew_category(designation):
    designation = norm(
        designation
    )

    if any(
        word in designation
        for word in (
            "SENIOR",
            "LEAD",
            "CHIEF",
            "SUPERVISOR",
            "PURSER"
        )
    ):
        return "SENIOR"

    if designation == "CABIN ATTENDANT":
        return "ORDINARY"

    return "OTHER"


# ============================================================
# SECTION 7 - LOAD CABIN CREW DIRECTORY
# ============================================================

def load_cabin_directory(path):
    """
    Return existing cabin profiles indexed by IGA code.

    Duplicate IGA codes and duplicate Cabin_Crew_ID
    records are excluded from unambiguous matching.
    """

    file, reader = read_csv(
        path,
        CABIN_REQUIRED
    )

    profiles = {}

    iga_counts = Counter()

    cabin_id_counts = Counter()

    invalid_rows = 0

    source_rows = 0

    try:
        for row in reader:

            source_rows += 1

            iga = clean_iga(
                row.get("IGA_Code")
            )

            cabin_id = norm(
                row.get("Cabin_Crew_ID")
            )

            if iga:
                iga_counts[iga] += 1

            if cabin_id:
                cabin_id_counts[cabin_id] += 1

            if not iga or not cabin_id:
                invalid_rows += 1

                continue

            if iga in profiles:
                continue

            designation = clean(
                row.get("Designation")
            )

            profiles[iga] = {
                "iga":
                    iga,

                "cabin_crew_id":
                    cabin_id,

                "full_name":
                    clean(
                        row.get("Full_Name")
                    ),

                "designation":
                    designation,

                "crew_category":
                    crew_category(
                        designation
                    ),

                "home_base":
                    norm(
                        row.get(
                            "Crew_Base_Airport"
                        )
                    ),

                "employment_status":
                    norm(
                        row.get(
                            "Employment_Status"
                        )
                    ),

                "documents_verified":
                    norm(
                        row.get(
                            "Required_Documents_Verified"
                        )
                    ),

                "aircraft_endorsements":
                    clean(
                        row.get(
                            "Aircraft_Endorsements"
                        )
                    )
            }

    finally:
        file.close()

    duplicate_igas = {
        iga
        for iga, count in iga_counts.items()
        if count > 1
    }

    duplicate_cabin_ids = {
        cabin_id
        for cabin_id, count
        in cabin_id_counts.items()
        if count > 1
    }

    ambiguous_igas = set(
        duplicate_igas
    )

    for iga, profile in profiles.items():
        if (
            profile["cabin_crew_id"]
            in duplicate_cabin_ids
        ):
            ambiguous_igas.add(iga)

    for iga in ambiguous_igas:
        profiles.pop(
            iga,
            None
        )

    statistics = {
        "directory_source_rows":
            source_rows,

        "valid_directory_profiles":
            len(profiles),

        "duplicate_directory_iga_codes":
            len(duplicate_igas),

        "duplicate_directory_cabin_ids":
            len(duplicate_cabin_ids),

        "ambiguous_directory_iga_codes":
            len(ambiguous_igas),

        "invalid_directory_rows":
            invalid_rows
    }

    return (
        profiles,
        ambiguous_igas,
        statistics
    )


# ============================================================
# SECTION 8 - EMPLOYEE-MONTH DUPLICATE DETECTION
# ============================================================

def scan_payroll_keys(path):
    """
    First pass through payroll.

    Every valid IGA/month key should occur once.

    Both identical and conflicting duplicate records
    are considered ambiguous and excluded from targets.
    """

    file, reader = read_csv(
        path,
        PAYROLL_REQUIRED
    )

    counts = Counter()

    total_rows = 0

    months = set()

    try:
        for row in reader:

            total_rows += 1

            iga = clean_iga(
                row.get("IGA_Code")
            )

            month = parse_month(
                row.get("Payroll_Month")
            )

            if month:
                months.add(month)

            if iga and month:
                counts[
                    (iga, month)
                ] += 1

    finally:
        file.close()

    duplicate_keys = {
        key
        for key, count in counts.items()
        if count > 1
    }

    duplicate_rows = sum(
        counts[key]
        for key in duplicate_keys
    )

    return {
        "total_rows":
            total_rows,

        "months":
            sorted(months),

        "duplicate_keys":
            duplicate_keys,

        "duplicate_rows":
            duplicate_rows
    }


# ============================================================
# SECTION 9 - VALIDATE AN INDIVIDUAL PAYROLL RECORD
# ============================================================

def validate_payroll_record(
    row,
    profiles,
    ambiguous_igas,
    duplicate_keys
):
    errors = []

    warnings = []

    iga = clean_iga(
        row.get("IGA_Code")
    )

    cabin_id = norm(
        row.get("Cabin_Crew_ID")
    )

    month = parse_month(
        row.get("Payroll_Month")
    )

    payroll_date = parse_payroll_date(
        row.get("Payroll_Date")
    )

    payroll_designation = clean(
        row.get("Designation")
    )

    payroll_base = norm(
        row.get("Crew_Base_Airport")
    )

    # --------------------------------------------------------
    # Validate identity and month
    # --------------------------------------------------------

    if not iga:
        errors.append(
            "MISSING_IGA_CODE"
        )

    if not cabin_id:
        errors.append(
            "MISSING_CABIN_CREW_ID"
        )

    if month is None:
        errors.append(
            "INVALID_PAYROLL_MONTH"
        )

    if payroll_date is None:
        errors.append(
            "INVALID_PAYROLL_DATE"
        )

    elif month is not None:

        actual_month = payroll_date.strftime(
            "%Y-%m"
        )

        if actual_month != month:
            errors.append(
                "PAYROLL_MONTH_DATE_MISMATCH"
            )

    if (
        iga,
        month
    ) in duplicate_keys:

        errors.append(
            "DUPLICATE_EMPLOYEE_MONTH"
        )

    profile = profiles.get(iga)

    if iga in ambiguous_igas:
        errors.append(
            "AMBIGUOUS_EMPLOYEE_DIRECTORY"
        )

    elif iga and profile is None:
        errors.append(
            "IGA_NOT_FOUND_IN_CABIN_DIRECTORY"
        )

    if profile is not None:

        if (
            cabin_id
            != profile["cabin_crew_id"]
        ):
            errors.append(
                "CABIN_CREW_ID_MISMATCH"
            )

    if not payroll_base:
        errors.append(
            "MISSING_PAYROLL_HOME_BASE"
        )

    if not payroll_designation:
        errors.append(
            "MISSING_PAYROLL_DESIGNATION"
        )

    # --------------------------------------------------------
    # Validate flying and duty hours
    # --------------------------------------------------------

    values = {}

    for output_field, source_field in (
        HOUR_FIELDS.items()
    ):

        parsed = parse_hours(
            row.get(source_field)
        )

        if parsed is None:
            errors.append(
                f"INVALID_{source_field.upper()}"
            )

        values[output_field] = parsed

    # --------------------------------------------------------
    # Validate positioning, layover and standby counts
    # --------------------------------------------------------

    for output_field, source_field in (
        COUNT_FIELDS.items()
    ):

        parsed = parse_count(
            row.get(source_field)
        )

        if parsed is None:
            errors.append(
                f"INVALID_{source_field.upper()}"
            )

        values[output_field] = parsed

    # --------------------------------------------------------
    # Validate payroll allowances
    # --------------------------------------------------------

    for output_field, source_field in (
        ALLOWANCE_FIELDS.items()
    ):

        parsed = parse_amount(
            row.get(source_field)
        )

        if parsed is None:
            warnings.append(
                f"INVALID_{source_field.upper()}"
            )

        # Financial values do not control whether
        # an otherwise usable roster target is eligible.
        values[output_field] = parsed

    if errors:
        return (
            None,
            errors,
            warnings
        )

    # --------------------------------------------------------
    # Additional logical consistency warnings
    # --------------------------------------------------------

    flying = values[
        "target_flying_hours"
    ]

    duty = values[
        "target_duty_hours"
    ]

    if duty < flying:
        warnings.append(
            "DUTY_HOURS_BELOW_FLYING_HOURS"
        )

    if month is not None:

        maximum_calendar_hours = (
            days_in_month(month) * 24
        )

        if flying > maximum_calendar_hours:
            warnings.append(
                "FLYING_HOURS_EXCEED_CALENDAR_HOURS"
            )

        if duty > maximum_calendar_hours:
            warnings.append(
                "DUTY_HOURS_EXCEED_CALENDAR_HOURS"
            )

    if (
        values["target_deadheads"] == 0
        and (
            values[
                "payroll_deadhead_allowance_inr"
            ] or 0
        ) > 0
    ):
        warnings.append(
            "DEADHEAD_ALLOWANCE_WITH_ZERO_COUNT"
        )

    if (
        values[
            "target_domestic_layover_days"
        ] == 0

        and (
            values[
                "payroll_domestic_layover_allowance_inr"
            ] or 0
        ) > 0
    ):
        warnings.append(
            "DOMESTIC_ALLOWANCE_WITH_ZERO_LAYOVER_DAYS"
        )

    # --------------------------------------------------------
    # Compare payroll against the employee directory.
    #
    # A different payroll base or designation can
    # represent a historical transfer or promotion.
    # Do not silently overwrite payroll information.
    # --------------------------------------------------------

    if profile is None:
        return (
            None,
            ["EMPLOYEE_PROFILE_UNAVAILABLE"],
            warnings
        )

    if norm(
        row.get("Full_Name")
    ) != norm(
        profile["full_name"]
    ):
        warnings.append(
            "EMPLOYEE_NAME_MISMATCH"
        )

    if norm(
        payroll_designation
    ) != norm(
        profile["designation"]
    ):
        warnings.append(
            "DESIGNATION_DIFFERS_FROM_DIRECTORY"
        )

    if (
        payroll_base
        != profile["home_base"]
    ):
        warnings.append(
            "PAYROLL_BASE_DIFFERS_FROM_DIRECTORY"
        )

    if (
        profile["employment_status"]
        != "ACTIVE"
    ):
        warnings.append(
            "DIRECTORY_EMPLOYMENT_NOT_ACTIVE"
        )

    if (
        profile["documents_verified"]
        != "Y"
    ):
        warnings.append(
            "DIRECTORY_DOCUMENTS_NOT_VERIFIED"
        )

    category = crew_category(
        payroll_designation
    )

    if category == "OTHER":
        warnings.append(
            "UNRECOGNIZED_CREW_CATEGORY"
        )

    # --------------------------------------------------------
    # Construct a standardized employee-month target
    # --------------------------------------------------------

    target = {
        "iga":
            iga,

        "cabin_crew_id":
            cabin_id,

        "full_name":
            profile["full_name"],

        "designation":
            payroll_designation,

        "crew_category":
            category,

        "month":
            month,

        "payroll_date":
            payroll_date.isoformat(),

        "home_base":
            payroll_base,

        "directory_home_base":
            profile["home_base"],

        "employment_status":
            profile["employment_status"],

        "documents_verified":
            profile["documents_verified"],

        "aircraft_endorsements":
            profile["aircraft_endorsements"],

        **values,

        "target_provenance":
            "SOURCE_PAYROLL_MONTHLY_AGGREGATE",

        "target_status":
            (
                "REVIEW_REQUIRED"
                if warnings
                else "VALIDATED_TARGET"
            ),

        "validation_warnings":
            "|".join(
                dict.fromkeys(warnings)
            )
    }

    return (
        target,
        [],
        warnings
    )


# ============================================================
# SECTION 10 - SUMMARY AGGREGATION
# ============================================================

def new_summary():
    result = {
        "employee_month_records": 0
    }

    for field in TARGET_FIELDS:
        result[field] = Decimal("0")

    return result


def add_to_summary(summary, target):
    summary[
        "employee_month_records"
    ] += 1

    for field in TARGET_FIELDS:

        value = target.get(field)

        if value is None:
            continue

        summary[field] += Decimal(
            str(value)
        )


def serializable_summary(summary):
    result = {}

    for key, value in summary.items():

        if key == "employee_month_records":
            result[key] = int(value)

        elif key in COUNT_FIELDS:
            result[key] = int(value)

        else:
            result[key] = round(
                float(value),
                4
            )

    return result


def summarize_targets(targets):
    """
    Prepare:

    1. Overall payroll totals
    2. Month/category totals
    3. Designation category totals
    """

    overall = new_summary()

    monthly = defaultdict(
        new_summary
    )

    categories = defaultdict(
        new_summary
    )

    for target in targets.values():

        month = target["month"]

        category = target[
            "crew_category"
        ]

        add_to_summary(
            overall,
            target
        )

        add_to_summary(
            monthly[
                (month, category)
            ],
            target
        )

        add_to_summary(
            categories[category],
            target
        )

    monthly_rows = []

    for (
        month,
        category
    ), summary in sorted(
        monthly.items()
    ):

        monthly_rows.append({
            "month": month,

            "crew_category": category,

            **serializable_summary(
                summary
            )
        })

    category_rows = {
        category: serializable_summary(
            summary
        )

        for category, summary
        in sorted(
            categories.items()
        )
    }

    return (
        serializable_summary(overall),
        monthly_rows,
        category_rows
    )


# ============================================================
# SECTION 11 - MAIN PAYROLL TARGET LOADER
# ============================================================

def load_payroll_targets(
    payroll_path,
    cabin_path,
    verbose=True
):
    """
    Public API used by the future v5.8 optimizer.

    Returns:

        targets
        report
        rejected_records

    targets is a dictionary indexed by:

        (IGA_Code, YYYY-MM)
    """

    if verbose:
        print(
            "Loading cabin crew directory...",
            flush=True
        )

    (
        profiles,
        ambiguous_igas,
        directory_stats
    ) = load_cabin_directory(
        cabin_path
    )

    if verbose:
        print(
            "Valid cabin profiles:",
            f"{len(profiles):,}",
            flush=True
        )

        print(
            "Scanning payroll employee-month keys...",
            flush=True
        )

    scan = scan_payroll_keys(
        payroll_path
    )

    duplicate_keys = scan[
        "duplicate_keys"
    ]

    if verbose:
        print(
            "Payroll records:",
            f"{scan['total_rows']:,}",
            flush=True
        )

        print(
            "Duplicate employee-month keys:",
            f"{len(duplicate_keys):,}",
            flush=True
        )

    targets = {}

    rejected_records = []

    reject_reasons = Counter()

    warning_reasons = Counter()

    processed = 0

    file, reader = read_csv(
        payroll_path,
        PAYROLL_REQUIRED
    )

    try:
        for row in reader:

            processed += 1

            (
                target,
                errors,
                warnings
            ) = validate_payroll_record(
                row,

                profiles,

                ambiguous_igas,

                duplicate_keys
            )

            if errors:

                rejected_records.append({
                    "source_line":
                        reader.line_num,

                    "iga":
                        clean_iga(
                            row.get("IGA_Code")
                        ),

                    "cabin_crew_id":
                        norm(
                            row.get(
                                "Cabin_Crew_ID"
                            )
                        ),

                    "payroll_month":
                        clean(
                            row.get(
                                "Payroll_Month"
                            )
                        ),

                    "reason":
                        "|".join(
                            dict.fromkeys(errors)
                        )
                })

                reject_reasons.update(
                    set(errors)
                )

            else:

                key = (
                    target["iga"],
                    target["month"]
                )

                if key in targets:
                    raise RuntimeError(
                        "Unexpected duplicate target "
                        f"after validation: {key}"
                    )

                targets[key] = target

                warning_reasons.update(
                    set(warnings)
                )

            if (
                verbose
                and processed % 25000 == 0
            ):
                print(
                    "Payroll records processed:",
                    f"{processed:,}",
                    "| Accepted:",
                    f"{len(targets):,}",
                    "| Rejected:",
                    f"{len(rejected_records):,}",
                    flush=True
                )

    finally:
        file.close()

    # Every row must be accepted or rejected.
    if processed != (
        len(targets)
        + len(rejected_records)
    ):
        raise RuntimeError(
            "Payroll record reconciliation failed."
        )

    if processed != scan["total_rows"]:
        raise RuntimeError(
            "Payroll changed between validation passes."
        )

    (
        overall,
        monthly_summary,
        category_summary
    ) = summarize_targets(
        targets
    )

    employees = {
        target["iga"]
        for target in targets.values()
    }

    months = sorted({
        target["month"]
        for target in targets.values()
    })

    employee_month_counts = Counter(
        target["iga"]
        for target in targets.values()
    )

    monthly_employee_counts = Counter(
        target["month"]
        for target in targets.values()
    )

    target_status_counts = Counter(
        target["target_status"]
        for target in targets.values()
    )

    missing_allowance_values = {
        field: sum(
            target.get(field) is None
            for target in targets.values()
        )

        for field in ALLOWANCE_FIELDS
    }

    report = {
        "version":
            VERSION,

        "module":
            "payroll_calibration_v58",

        "source_payroll_records":
            processed,

        "accepted_employee_month_targets":
            len(targets),

        "rejected_payroll_records":
            len(rejected_records),

        "duplicate_employee_month_keys":
            len(duplicate_keys),

        "rows_with_duplicate_keys":
            scan["duplicate_rows"],

        "unique_matched_employees":
            len(employees),

        "source_payroll_months":
            scan["months"],

        "validated_payroll_months":
            months,

        "payroll_month_count":
            len(months),

        "directory_employees_without_targets":
            len(
                set(profiles) - employees
            ),

        "monthly_employee_counts":
            dict(
                sorted(
                    monthly_employee_counts.items()
                )
            ),

        "employee_month_count_distribution":
            dict(
                sorted(
                    Counter(
                        employee_month_counts.values()
                    ).items()
                )
            ),

        "target_status_counts":
            dict(
                target_status_counts
            ),

        "directory_statistics":
            directory_stats,

        "rejection_reasons":
            dict(reject_reasons),

        "warning_reasons":
            dict(warning_reasons),

        "missing_allowance_values":
            missing_allowance_values,

        "overall_totals":
            overall,

        "category_totals":
            category_summary,

        "monthly_summary":
            monthly_summary,

        "new_employee_iga_codes_created":
            0,

        "target_type":
            "SOFT_OPTIMIZATION_TARGETS",

        "pilot_payroll_included":
            False,

        "individual_movements_authenticated":
            False,

        "dgca_compliance_certified":
            False,

        "limitations": [
            "Payroll values are monthly aggregates.",

            "Payroll records do not identify the "
            "actual operating or positioning flight "
            "of an employee.",

            "Domestic layover days and international "
            "layover events are different units.",

            "Payroll targets do not establish "
            "regulatory compliance.",

            "Historical payroll base may differ "
            "from the current directory base.",

            "Current employment or document status "
            "is not proof of historical eligibility.",

            "Financial totals exclude invalid or "
            "missing allowance amounts.",

            "Targets with unresolved warnings should "
            "be reviewed before optimization.",

            "Unachievable targets must remain "
            "unmet rather than force unsafe or "
            "inconsistent movements."
        ]
    }

    return (
        targets,
        report,
        rejected_records
    )


# ============================================================
# SECTION 12 - GET TARGET FOR AN EMPLOYEE
# ============================================================

def get_monthly_target(
    targets,
    iga,
    month,
    allow_review=False
):
    """
    Retrieve an existing employee-month target.

    REVIEW_REQUIRED records are withheld by default.

    Missing targets return None, not invented values.
    """

    normalized_iga = clean_iga(
        iga
    )

    normalized_month = parse_month(
        month
    )

    target = targets.get(
        (
            normalized_iga,
            normalized_month
        )
    )

    if target is None:
        return None

    if (
        not allow_review
        and target["target_status"]
            != "VALIDATED_TARGET"
    ):
        return None

    return target.copy()


# ============================================================
# SECTION 13 - COMPARE ROSTER WITH PAYROLL TARGETS
# ============================================================

def compare_with_payroll(
    target,
    actual
):
    """
    Compare generated roster metrics with payroll.

    Actual values can include:

        flying_hours
        duty_hours
        deadheads
        airport_standby
        home_standby
        domestic_layover_days
        international_layovers

    Positive remaining = target not yet achieved.

    Negative remaining = actual exceeds target.

    This is an optimization comparison, NOT a
    regulatory compliance check.
    """

    if target is None:
        return {
            "status":
                "NO_VALIDATED_PAYROLL_TARGET"
        }

    result = {
        "iga":
            target["iga"],

        "month":
            target["month"],

        "target_status":
            target["target_status"],

        "metrics": {}
    }

    fields = [
        *HOUR_FIELDS.keys(),
        *COUNT_FIELDS.keys()
    ]

    complete = True

    for field in fields:

        metric = field.removeprefix(
            "target_"
        )

        planned = target[field]

        if field in COUNT_FIELDS:
            achieved = parse_count(
                actual.get(metric)
            )

        else:
            achieved = parse_hours(
                actual.get(metric)
            )

        if achieved is None:

            result["metrics"][metric] = {
                "target": planned,

                "actual": None,

                "remaining": None,

                "absolute_deviation": None,

                "achievement_pct": None,

                "status":
                    "ACTUAL_VALUE_UNAVAILABLE"
            }

            complete = False

            continue

        remaining = round(
            planned - achieved,
            4
        )

        absolute_deviation = round(
            abs(remaining),
            4
        )

        if planned > 0:
            achievement = round(
                achieved / planned * 100,
                2
            )

        else:
            # A percentage is undefined when
            # the target is zero.
            achievement = None

        if abs(remaining) < 0.0001:
            status = "TARGET_MATCHED"

        elif remaining > 0:
            status = "BELOW_TARGET"

        else:
            status = "ABOVE_TARGET"

        result["metrics"][metric] = {
            "target":
                planned,

            "actual":
                achieved,

            "remaining":
                remaining,

            "absolute_deviation":
                absolute_deviation,

            "achievement_pct":
                achievement,

            "status":
                status
        }

    result["status"] = (
        "COMPARISON_AVAILABLE"
        if complete
        else "PARTIAL_COMPARISON"
    )

    return result


# ============================================================
# SECTION 14 - REMAINING MONTHLY TARGETS
# ============================================================

def remaining_targets(
    target,
    actual
):
    """
    Calculate remaining workload.

    Used by the future optimization engine to
    prioritize employees below payroll targets.

    actual is expected to contain every metric,
    initialized to zero by the simulator when
    no allocation has yet been performed.
    """

    if target is None:
        return None

    if target["target_status"] != "VALIDATED_TARGET":
        return None

    comparison = compare_with_payroll(
        target,
        actual
    )

    if comparison["status"] != "COMPARISON_AVAILABLE":
        return None

    remaining = {}

    for metric, values in (
        comparison["metrics"].items()
    ):

        remaining[metric] = max(
            0,
            values["remaining"]
        )

    return remaining


# ============================================================
# SECTION 15 - EXPORT CSV FILES
# ============================================================

def write_csv(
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


def export_outputs(
    output,
    targets,
    report,
    rejected_records
):
    """
    Export into a temporary staging directory.

    The final output folder is created only after
    all files have been successfully written.
    """

    output = Path(output).resolve()

    if output.exists():
        raise FileExistsError(
            f"Output folder already exists: {output}\n"
            "Choose a new output directory."
        )

    output.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with tempfile.TemporaryDirectory(
        prefix="payroll_v58_",
        dir=output.parent
    ) as temporary:

        staging = (
            Path(temporary)
            / "completed"
        )

        staging.mkdir()

        # ----------------------------------------------------
        # Individual monthly employee targets
        # ----------------------------------------------------

        write_csv(
            staging
            / "payroll_targets_v58.csv",

            OUTPUT_FIELDS,

            (
                targets[key]

                for key in sorted(targets)
            )
        )

        # ----------------------------------------------------
        # Monthly summaries
        # ----------------------------------------------------

        write_csv(
            staging
            / "payroll_monthly_summary_v58.csv",

            SUMMARY_FIELDS,

            report["monthly_summary"]
        )

        # ----------------------------------------------------
        # Designation-level summaries
        # ----------------------------------------------------

        category_fields = [
            "crew_category",

            "employee_month_records",

            *TARGET_FIELDS.keys()
        ]

        category_rows = [
            {
                "crew_category":
                    category,

                **summary
            }

            for category, summary in
            report["category_totals"].items()
        ]

        write_csv(
            staging
            / "payroll_category_summary_v58.csv",

            category_fields,

            category_rows
        )

        # ----------------------------------------------------
        # Rejected payroll records
        # ----------------------------------------------------

        write_csv(
            staging
            / "payroll_rejected_records_v58.csv",

            REJECT_FIELDS,

            rejected_records
        )

        # ----------------------------------------------------
        # Payroll targets requiring further review
        # ----------------------------------------------------

        write_csv(
            staging
            / "payroll_review_required_v58.csv",

            OUTPUT_FIELDS,

            (
                target

                for target in targets.values()

                if target["target_status"]
                == "REVIEW_REQUIRED"
            )
        )

        # ----------------------------------------------------
        # Final validation report
        # ----------------------------------------------------

        report_path = (
            staging
            / "payroll_calibration_report_v58.json"
        )

        with report_path.open(
            "x",
            encoding="utf-8"
        ) as file:

            json.dump(
                report,
                file,
                indent=2,
                ensure_ascii=False
            )

        # Finalize without modifying an existing directory.
        if output.exists():
            raise FileExistsError(
                f"Output already exists: {output}"
            )

        staging.rename(output)

    return output


# ============================================================
# SECTION 16 - PRINT CALIBRATION REPORT
# ============================================================

def print_report(report):

    print(
        "\n" + "=" * 70
    )

    print(
        "CREWSAFE AI v5.8 - PAYROLL CALIBRATION REPORT"
    )

    print(
        "=" * 70
    )

    print(
        "Source payroll records:",
        f"{report['source_payroll_records']:,}"
    )

    print(
        "Accepted employee-month targets:",
        f"{report['accepted_employee_month_targets']:,}"
    )

    print(
        "Rejected payroll records:",
        f"{report['rejected_payroll_records']:,}"
    )

    print(
        "Unique matched employees:",
        f"{report['unique_matched_employees']:,}"
    )

    print(
        "Payroll months:",
        report["payroll_month_count"]
    )

    print(
        "Duplicate employee-month keys:",
        report["duplicate_employee_month_keys"]
    )

    print(
        "New employee IGA codes:",
        report["new_employee_iga_codes_created"]
    )

    print(
        "\nTARGET VALIDATION STATUS"
    )

    print("-" * 70)

    for status, count in (
        report["target_status_counts"].items()
    ):
        print(
            f"{status}: {count:,}"
        )

    print(
        "\nOVERALL PAYROLL TARGETS"
    )

    print("-" * 70)

    totals = report[
        "overall_totals"
    ]

    print(
        "Flying hours:",
        f"{totals['target_flying_hours']:,.2f}"
    )

    print(
        "Duty hours:",
        f"{totals['target_duty_hours']:,.2f}"
    )

    print(
        "Deadheading flights:",
        f"{totals['target_deadheads']:,}"
    )

    print(
        "Domestic layover days:",
        f"{totals['target_domestic_layover_days']:,}"
    )

    print(
        "International layovers:",
        f"{totals['target_international_layovers']:,}"
    )

    print(
        "Airport standby count:",
        f"{totals['target_airport_standby']:,}"
    )

    print(
        "Home standby count:",
        f"{totals['target_home_standby']:,}"
    )

    print(
        "Deadheading allowance:",
        f"INR {totals['payroll_deadhead_allowance_inr']:,.2f}"
    )

    print(
        "\nCREW CATEGORY TARGETS"
    )

    print("-" * 70)

    for category, values in (
        report["category_totals"].items()
    ):

        print(
            f"\n{category}"
        )

        print(
            "  Employee-month records:",
            f"{values['employee_month_records']:,}"
        )

        print(
            "  Flying hours:",
            f"{values['target_flying_hours']:,.2f}"
        )

        print(
            "  Duty hours:",
            f"{values['target_duty_hours']:,.2f}"
        )

        print(
            "  Deadheading:",
            f"{values['target_deadheads']:,}"
        )

        print(
            "  Domestic layover days:",
            f"{values['target_domestic_layover_days']:,}"
        )

        print(
            "  International layovers:",
            f"{values['target_international_layovers']:,}"
        )

    print(
        "\nREJECTION REASONS"
    )

    print("-" * 70)

    if not report["rejection_reasons"]:
        print("None")

    else:
        for reason, count in (
            report["rejection_reasons"].items()
        ):
            print(
                f"{reason}: {count:,}"
            )

    print(
        "\nVALIDATION WARNINGS"
    )

    print("-" * 70)

    if not report["warning_reasons"]:
        print("None")

    else:
        for reason, count in (
            report["warning_reasons"].items()
        ):
            print(
                f"{reason}: {count:,}"
            )

    print(
        "\nMONTHLY EMPLOYEE COUNTS"
    )

    print("-" * 70)

    for month, count in (
        report["monthly_employee_counts"].items()
    ):
        print(
            f"{month}: {count:,}"
        )

    print(
        "=" * 70
    )


# ============================================================
# SECTION 17 - STANDALONE BUILD
# ============================================================

def main(args):

    payroll_path = (
        Path(args.payroll)

        if args.payroll

        else locate(
            "fact_crew_monthly_payroll.csv"
        )
    )

    cabin_path = (
        Path(args.cabins)

        if args.cabins

        else locate(
            "dim_cabin_crew.csv"
        )
    )

    output = Path(
        args.output
    ).resolve()

    if output.exists():
        raise FileExistsError(
            f"Output already exists: {output}\n"
            "Please choose a fresh --output folder."
        )

    print("=" * 70)

    print(
        "6E CREWSAFE AI v5.8"
    )

    print(
        "EMPLOYEE MONTHLY PAYROLL CALIBRATION"
    )

    print("=" * 70)

    print(
        "\nPayroll source:",
        payroll_path.resolve()
    )

    print(
        "Cabin directory:",
        cabin_path.resolve()
    )

    print(
        "\nCalculating source checksums...",
        flush=True
    )

    source_hashes = {
        "payroll":
            sha256(payroll_path),

        "cabin_directory":
            sha256(cabin_path)
    }

    (
        targets,
        report,
        rejected_records
    ) = load_payroll_targets(
        payroll_path,

        cabin_path
    )

    if not targets:
        raise RuntimeError(
            "No usable payroll targets were generated."
        )

    print(
        "\nVerifying original source checksums...",
        flush=True
    )

    if (
        sha256(payroll_path)
        != source_hashes["payroll"]
    ):
        raise RuntimeError(
            "Payroll source changed during processing."
        )

    if (
        sha256(cabin_path)
        != source_hashes["cabin_directory"]
    ):
        raise RuntimeError(
            "Cabin directory changed during processing."
        )

    report["input_sha256"] = (
        source_hashes
    )

    report["source_files_modified"] = (
        False
    )

    report["build_date"] = (
        date.today().isoformat()
    )

    report["source_paths"] = {
        "payroll":
            str(payroll_path.resolve()),

        "cabin_directory":
            str(cabin_path.resolve())
    }

    output = export_outputs(
        output,

        targets,

        report,

        rejected_records
    )

    print_report(
        report
    )

    # Optional employee-month example.
    if args.iga:

        target = get_monthly_target(
            targets,

            args.iga,

            args.month,

            allow_review=True
        )

        print(
            "\nREQUESTED EMPLOYEE TARGET"
        )

        print("-" * 70)

        if target is None:
            print(
                "Employee-month target not found."
            )

        else:
            print(
                json.dumps(
                    target,

                    indent=2,

                    ensure_ascii=False
                )
            )

    print(
        "\n" + "=" * 70
    )

    print(
        "CREWSAFE v5.8 PAYROLL CALIBRATION COMPLETED"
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
        "Payroll targets generated: YES"
    )

    print(
        "DGCA certification: NOT ESTABLISHED"
    )

    print(
        "\nGenerated files:"
    )

    for path in sorted(
        output.iterdir()
    ):
        print(path)


# ============================================================
# SECTION 18 - BUILT-IN SELF-TEST
# ============================================================

def run_self_test():
    """
    Test using isolated temporary CSV files.

    TEST identifiers exist only in this test and
    are never added to actual employee datasets.
    """

    print(
        "Running CrewSafe v5.8 payroll self-test..."
    )

    # --------------------------------------------------------
    # Test date parsing
    # --------------------------------------------------------

    assert (
        parse_month("September 2025")
        == "2025-09"
    )

    assert (
        parse_month("Sep 2025")
        == "2025-09"
    )

    assert (
        parse_month("2025-09")
        == "2025-09"
    )

    assert (
        parse_month("Invalid Month")
        is None
    )

    print(
        "[PASS] Payroll month parsing"
    )

    # --------------------------------------------------------
    # Test numeric validation
    # --------------------------------------------------------

    assert (
        parse_hours("56.9")
        == 56.9
    )

    assert (
        parse_count("3")
        == 3
    )

    assert (
        parse_count("2.5")
        is None
    )

    assert (
        parse_count("-1")
        is None
    )

    assert (
        parse_hours("NaN")
        is None
    )

    assert (
        parse_hours("")
        is None
    )

    print(
        "[PASS] Numeric and count validation"
    )

    # --------------------------------------------------------
    # Isolated integration test
    # --------------------------------------------------------

    with tempfile.TemporaryDirectory() as temporary:

        folder = Path(temporary)

        cabin_path = (
            folder / "test_cabin.csv"
        )

        payroll_path = (
            folder / "test_payroll.csv"
        )

        directory_rows = [
            {
                "Cabin_Crew_ID":
                    "TEST-CC-01",

                "IGA_Code":
                    "TEST-IGA-01",

                "Full_Name":
                    "Test Cabin Employee",

                "Designation":
                    "Cabin Attendant",

                "Crew_Base_Airport":
                    "BOM",

                "Employment_Status":
                    "Active",

                "Required_Documents_Verified":
                    "Y",

                "Aircraft_Endorsements":
                    "A320/A321 Family"
            },

            {
                "Cabin_Crew_ID":
                    "TEST-CC-02",

                "IGA_Code":
                    "TEST-IGA-02",

                "Full_Name":
                    "Test Senior Employee",

                "Designation":
                    "Senior Cabin Attendant",

                "Crew_Base_Airport":
                    "DEL",

                "Employment_Status":
                    "Active",

                "Required_Documents_Verified":
                    "Y",

                "Aircraft_Endorsements":
                    "A320/A321 Family"
            }
        ]

        write_csv(
            cabin_path,

            CABIN_REQUIRED,

            directory_rows
        )

        def make_payroll(
            iga,
            cabin_id,
            name,
            designation,
            base,
            month,
            payroll_date
        ):

            row = {
                field: "0"

                for field in
                PAYROLL_REQUIRED
            }

            row.update({
                "IGA_Code": iga,

                "Cabin_Crew_ID": cabin_id,

                "Full_Name": name,

                "Designation": designation,

                "Crew_Base_Airport": base,

                "Payroll_Month": month,

                "Payroll_Date": payroll_date,

                "Monthly_Flying_Hours":
                    "56.9",

                "Monthly_Duty_Hours":
                    "88.3",

                "Deadhead_Flights_Count":
                    "3",

                "Deadhead_Allowance_INR":
                    "750",

                "Domestic_Layover_Days":
                    "1",

                "Domestic_Layover_Allowance_INR":
                    "750",

                "Airport_Standby_Count":
                    "1",

                "Home_Standby_Count":
                    "1"
            })

            return row

        valid_september = make_payroll(
            "TEST-IGA-01",

            "TEST-CC-01",

            "Test Cabin Employee",

            "Cabin Attendant",

            "BOM",

            "September 2025",

            "2025-09-30"
        )

        valid_october = {
            **valid_september,

            "Payroll_Month":
                "October 2025",

            "Payroll_Date":
                "2025-10-31"
        }

        duplicate_senior = make_payroll(
            "TEST-IGA-02",

            "TEST-CC-02",

            "Test Senior Employee",

            "Senior Cabin Attendant",

            "DEL",

            "September 2025",

            "2025-09-30"
        )

        invalid_hours = {
            **valid_september,

            "Payroll_Month":
                "November 2025",

            "Payroll_Date":
                "2025-11-30",

            "Monthly_Flying_Hours":
                "-20"
        }

        unknown_employee = {
            **valid_september,

            "IGA_Code":
                "TEST-UNKNOWN",

            "Cabin_Crew_ID":
                "TEST-UNKNOWN-CC"
        }

        payroll_rows = [
            valid_september,

            valid_october,

            duplicate_senior,

            duplicate_senior.copy(),

            invalid_hours,

            unknown_employee
        ]

        write_csv(
            payroll_path,

            PAYROLL_REQUIRED,

            payroll_rows
        )

        source_hash_before = sha256(
            payroll_path
        )

        (
            targets,
            report,
            rejects
        ) = load_payroll_targets(
            payroll_path,

            cabin_path,

            verbose=False
        )

        assert len(targets) == 2

        assert len(rejects) == 4

        assert (
            report[
                "duplicate_employee_month_keys"
            ] == 1
        )

        assert (
            report[
                "source_payroll_records"
            ] == 6
        )

        print(
            "[PASS] Employee identity matching"
        )

        print(
            "[PASS] Duplicate employee-month rejection"
        )

        print(
            "[PASS] Invalid payroll records rejected"
        )

        # ----------------------------------------------------
        # Test individual monthly target retrieval
        # ----------------------------------------------------

        target = get_monthly_target(
            targets,

            "TEST-IGA-01",

            "2025-09"
        )

        assert target is not None

        assert (
            target[
                "target_flying_hours"
            ] == 56.9
        )

        assert (
            target[
                "target_deadheads"
            ] == 3
        )

        assert get_monthly_target(
            targets,

            "TEST-UNKNOWN",

            "2025-09"

        ) is None

        print(
            "[PASS] Individual monthly target retrieval"
        )

        # ----------------------------------------------------
        # Test payroll reconciliation
        # ----------------------------------------------------

        assert (
            report["overall_totals"][
                "target_deadheads"
            ] == 6
        )

        assert (
            report["overall_totals"][
                "target_flying_hours"
            ] == 113.8
        )

        print(
            "[PASS] Payroll target reconciliation"
        )

        # ----------------------------------------------------
        # Test target comparison
        # ----------------------------------------------------

        actual = {
            "flying_hours":
                40,

            "duty_hours":
                65,

            "deadheads":
                1,

            "airport_standby":
                0,

            "home_standby":
                1,

            "domestic_layover_days":
                1,

            "international_layovers":
                0
        }

        comparison = compare_with_payroll(
            target,

            actual
        )

        assert (
            comparison["metrics"]["deadheads"][
                "remaining"
            ] == 2
        )

        remaining = remaining_targets(
            target,

            actual
        )

        assert remaining["flying_hours"] == 16.9

        assert remaining["deadheads"] == 2

        print(
            "[PASS] Target versus actual comparison"
        )

        # ----------------------------------------------------
        # Test complete output generation
        # ----------------------------------------------------

        output = export_outputs(
            folder / "test_output",

            targets,

            report,

            rejects
        )

        assert len(
            list(output.iterdir())
        ) == 6

        print(
            "[PASS] CSV and JSON output generation"
        )

        # ----------------------------------------------------
        # Test source protection
        # ----------------------------------------------------

        assert (
            sha256(payroll_path)
            == source_hash_before
        )

        print(
            "[PASS] Original source protection"
        )

    print(
        "\n" + "=" * 70
    )

    print(
        "ALL CREWSAFE v5.8 PAYROLL SELF-TESTS PASSED"
    )

    print(
        "=" * 70
    )


# ============================================================
# SECTION 19 - COMMAND LINE ARGUMENTS
# ============================================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description=(
            "6E CrewSafe AI v5.8 "
            "employee payroll calibration module"
        )
    )

    parser.add_argument(
        "--payroll",

        default="",

        help=(
            "Path to fact_crew_monthly_payroll.csv"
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
        "--output",

        default=str(DEFAULT_OUTPUT),

        help=(
            "Output directory for payroll targets"
        )
    )

    parser.add_argument(
        "--iga",

        default="",

        help=(
            "Optional employee IGA code to inspect"
        )
    )

    parser.add_argument(
        "--month",

        default="",

        help=(
            "Payroll month for employee inspection"
        )
    )

    parser.add_argument(
        "--self-test",

        action="store_true",

        help=(
            "Run isolated tests using temporary data"
        )
    )

    args = parser.parse_args()

    if args.iga and not args.month:
        parser.error(
            "--iga requires --month"
        )

    if args.month and not args.iga:
        parser.error(
            "--month requires --iga"
        )

    if (
        args.month

        and parse_month(args.month) is None
    ):
        parser.error(
            "Invalid payroll month. Use YYYY-MM."
        )

    if args.self_test:
        run_self_test()

    else:
        main(args)


# ============================================================
# END OF PAYROLL CALIBRATION MODULE v5.8
# ============================================================
