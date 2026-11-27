
# ============================================================
# 6E CREWSAFE AI - VERSION 5.8
# FILE 3: PILOT FDTL SCREENING ENGINE
# ============================================================
#
# Regulatory reference:
# DGCA CAR Section 7, Series J, Part III
# Issue III, dated 24 April 2019
# Revision 1: 8 January 2024
# Revision 2: 26 March 2024
#
# Scope:
#   Academic simulation of ordinary two-pilot
#   scheduled passenger flight operations.
#
# Unsupported special operations are held for review:
#   - Augmented flight crew operations
#   - Ultra-long-range operations
#   - Split-duty extensions
#   - Unforeseen operational extensions
#   - Unverified operator-specific exemptions
#
# Historical dates are classified, but the revised CAR
# baseline is used throughout the simulation.
#
# This module does not certify actual DGCA compliance
# or authorize an employee for real flight dispatch.
#
# Python 3.11+
# ============================================================

import argparse
import json
import math

from dataclasses import dataclass, field, asdict
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo


# ============================================================
# SECTION 1 - CONFIGURATION
# ============================================================

VERSION = "5.8"

UTC = timezone.utc

IST = ZoneInfo("Asia/Kolkata")

HOUR = 3600.0
MINUTE = 60.0
DAY = 86400.0

EPSILON = 0.000001

COMPLIANCE_STATUS = (
    "DGCA_COMPLIANCE_NOT_ESTABLISHED"
)

BASELINE_NAME = (
    "DGCA_CAR_7_J_III_REVISED_BASELINE_PROXY"
)


# ============================================================
# SECTION 2 - REGULATORY REFERENCE SOURCES
# ============================================================

REFERENCES = {
    "car": {
        "document": (
            "DGCA CAR Section 7, Series J, Part III"
        ),

        "revision": (
            "Revision 2 dated 26 March 2024"
        ),

        "url": (
            "https://aerobirds.in/wp-content/"
            "uploads/2024/03/FDTL-CAR-7J3.pdf"
        )
    },

    "dgca_revision_1": (
        "https://www.dgca.gov.in/digigov-portal/"
        "Upload?attachId="
        "YUKKrHOBzBr0RZyThH2OXw%3D%3D"
        "&flag=iframeAttachView"
    ),

    "government_summary": (
        "https://www.pib.gov.in/"
        "PressReleasePage.aspx?"
        "PRID=1994183"
    ),

    "indigo_exemption_end": (
        "https://newsonair.gov.in/"
        "dgca-says-temporary-fdtl-exemptions-"
        "granted-to-indigo-concludes/"
    )
}


# ============================================================
# SECTION 3 - TWO-PILOT OPERATING LIMITS
# ============================================================

# CAR paragraph 6.1
#
# Key:
#   Number of operating landings
#
# Value:
#   Maximum operating flight hours
#   Maximum flight duty period hours
#   Reference paragraph

DAY_LIMITS = {

    1: {
        "flight_hours": 10.0,
        "fdp_hours": 13.0,
        "reference": "6.1.3"
    },

    2: {
        "flight_hours": 9.0,
        "fdp_hours": 13.0,
        "reference": "6.1.2"
    },

    3: {
        "flight_hours": 8.0,
        "fdp_hours": 12.5,
        "reference": "6.1.1"
    },

    4: {
        "flight_hours": 8.0,
        "fdp_hours": 12.0,
        "reference": "6.1.1"
    },

    5: {
        "flight_hours": 8.0,
        "fdp_hours": 11.5,
        "reference": "6.1.1"
    },

    6: {
        "flight_hours": 8.0,
        "fdp_hours": 11.0,
        "reference": "6.1.1"
    }
}


NIGHT_LIMITS = {

    "flight_hours": 8.0,

    "fdp_hours": 10.0,

    "max_landings": 2,

    "reference": "6.1.4"
}


# CAR paragraph 8.

CUMULATIVE_LIMITS = {

    7: (35.0, 60.0),

    14: (65.0, 100.0),

    28: (100.0, 190.0),

    90: (300.0, 600.0),

    365: (1000.0, 1800.0)
}


# ============================================================
# SECTION 4 - SIMULATION PLANNING CONFIGURATION
# ============================================================

# These are planning assumptions, NOT mandatory
# reporting-time or turnaround values prescribed
# universally by DGCA.

REPORT_MINUTES = 60

RELEASE_MINUTES = 30

MIN_TURNAROUND_MINUTES = 40

MAX_CONNECTION_MINUTES = 180

MIN_POSITION_CONNECTION_MINUTES = 60

MAX_POSITION_CONNECTION_MINUTES = 240

DEFAULT_TRANSPORT_MINUTES = 30

MAX_STANDALONE_POSITIONING_HOURS = 12.0

MAX_CONSECUTIVE_NIGHT_DUTIES = 2

# The simulator deliberately does not use the
# limited exceptional third-consecutive-night provision.
#
# Night-to-day transition receives a conservative
# planning floor of 26 hours and one local night.
#
# This is NOT a substitute for the approved operator's
# detailed paragraph 13.3 implementation.

NIGHT_TRANSITION_PLANNING_REST = 26.0


# ============================================================
# SECTION 5 - BASIC UTILITIES
# ============================================================

def clean(value):

    if value is None:
        return ""

    return str(value).strip()


def norm(value):

    return " ".join(
        clean(value).upper().split()
    )


def timestamp(value):
    """
    Accept a UTC epoch timestamp, an aware datetime,
    or an ISO-8601 timestamp containing an offset.

    Reject missing or timezone-naive timestamps.
    """

    if isinstance(value, bool):

        raise ValueError(
            "Boolean is not a timestamp."
        )

    if isinstance(value, (int, float)):

        result = float(value)

    elif isinstance(value, datetime):

        if value.tzinfo is None:
            raise ValueError(
                "Timezone-naive datetime."
            )

        result = value.timestamp()

    elif isinstance(value, str):

        parsed = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if parsed.tzinfo is None:
            raise ValueError(
                "Timezone-naive timestamp."
            )

        result = parsed.timestamp()

    else:

        raise ValueError(
            "Invalid or missing timestamp."
        )

    if not math.isfinite(result):

        raise ValueError(
            "Non-finite timestamp."
        )

    return result


def finite_number(value):

    if isinstance(value, bool):
        raise ValueError(
            "Boolean is not a numeric duration."
        )

    result = float(value)

    if not math.isfinite(result):
        raise ValueError(
            "Non-finite numeric value."
        )

    return result


def iso(value):

    if value is None:
        return None

    return datetime.fromtimestamp(
        value,
        UTC
    ).isoformat()


def duration_hours(start, end):

    return (
        end - start
    ) / HOUR


def interval_overlap(
    first_start,
    first_end,
    second_start,
    second_end
):

    return max(

        0.0,

        min(
            first_end,
            second_end
        )

        - max(
            first_start,
            second_start
        )
    )


def rounded(value):

    if value is None:
        return None

    return round(value, 4)


# ============================================================
# SECTION 6 - HISTORICAL REGULATORY PERIOD
# ============================================================

def regulatory_period(
    duty_date,
    fleet=""
):
    """
    Classify the regulatory context.

    The simulator always uses the revised baseline.
    No operator-specific relaxation is applied merely
    because the date falls inside an exemption period.
    """

    if isinstance(duty_date, str):

        duty_date = date.fromisoformat(
            duty_date
        )

    if duty_date < date(2025, 7, 1):

        period = (
            "PRE_PHASE_1_REVIEW_REQUIRED"
        )

    elif duty_date < date(2025, 11, 1):

        period = (
            "PHASE_1_TRANSITION"
        )

    elif duty_date < date(2025, 12, 5):

        period = (
            "PHASE_2_IMPLEMENTATION"
        )

    elif duty_date <= date(2026, 2, 10):

       
        period = (
            "INDIGO_TEMPORARY_EXEMPTION_PERIOD"
        )

    else:

        period = (
            "POST_SPECIFIC_INDIGO_EXEMPTION"
        )

    return {
        "duty_date":
            duty_date.isoformat(),

        "historical_period":
            period,

        "fleet":
            fleet,

        "screening_baseline":
            BASELINE_NAME,

        "operator_variation_applied":
            False,

        "operator_scheme_verified":
            False,

        "dgca_compliance":
            COMPLIANCE_STATUS
    }


# ============================================================
# SECTION 7 - TIMEZONE UTILITIES
# ============================================================

def get_zone(zone_name):

    return ZoneInfo(zone_name)


def local_datetime(value, zone_name):

    return datetime.fromtimestamp(
        value,
        get_zone(zone_name)
    )


def timezone_difference(
    first_zone,
    second_zone,
    value
):

    first_offset = local_datetime(
        value,
        first_zone
    ).utcoffset()

    second_offset = local_datetime(
        value,
        second_zone
    ).utcoffset()

    difference = abs(
        (
            first_offset
            - second_offset
        ).total_seconds()
    ) / HOUR

    # Use the shorter clock-offset separation.
    return min(
        difference,
        24 - difference
    )


def local_boundary(day, hour, zone_name):

    zone = get_zone(zone_name)

    local = (
        datetime.combine(
            day,
            datetime.min.time()
        )
        + timedelta(hours=hour)
    )

    return local.replace(
        tzinfo=zone
    ).timestamp()


def window_intervals(
    start,
    end,
    zone_name,
    window_start,
    window_end
):
    """
    Produce local-time windows intersecting
    the supplied UTC interval.
    """

    if end <= start:
        return []

    first_day = (
        local_datetime(
            start,
            zone_name
        ).date()
        - timedelta(days=1)
    )

    last_day = local_datetime(
        end,
        zone_name
    ).date()

    intervals = []

    current = first_day

    while current <= last_day:

        left = local_boundary(
            current,
            window_start,
            zone_name
        )

        right = local_boundary(
            current,
            window_end,
            zone_name
        )

        if interval_overlap(
            start,
            end,
            left,
            right
        ) > 0:

            intervals.append(
                (current, left, right)
            )

        current += timedelta(days=1)

    return intervals


def exposure_hours(
    start,
    end,
    zone_name,
    window_start,
    window_end
):

    return sum(

        interval_overlap(
            start,
            end,
            left,
            right
        ) / HOUR

        for _, left, right in
        window_intervals(
            start,
            end,
            zone_name,
            window_start,
            window_end
        )
    )


def night_exposure_hours(
    start,
    end,
    zone_name
):

    return exposure_hours(
        start,
        end,
        zone_name,
        0,
        6
    )


def wocl_exposure_hours(
    start,
    end,
    zone_name
):

    return exposure_hours(
        start,
        end,
        zone_name,
        2,
        6
    )


def count_local_nights(
    rest_start,
    rest_end,
    zone_name
):
    """
    Planning proxy for local-night rest.

    Count nights with at least eight continuous
    elapsed hours within the local 22:00-08:00 window.

    The operator's approved fixed local-night
    definition is not available in this dataset.
    """

    count = 0

    windows = window_intervals(
        rest_start,
        rest_end,
        zone_name,
        22,
        32
    )

    for _, left, right in windows:

        available = interval_overlap(
            rest_start,
            rest_end,
            left,
            right
        )

        if available >= 8 * HOUR:
            count += 1

    return count


# ============================================================
# SECTION 8 - WOCL REDUCTION
# ============================================================

def wocl_reduction_hours(
    report,
    fdp_end,
    zone_name
):
    """
    Reference reduction for CAR paragraph 6.1.3.

    This is not automatically applied as a legal
    reduction to every day or night table row.
    """

    exposure = wocl_exposure_hours(
        report,
        fdp_end,
        zone_name
    )

    local_report = local_datetime(
        report,
        zone_name
    )

    starts_in_wocl = (
        2 <= local_report.hour < 6
    )

    if starts_in_wocl:

        return min(
            exposure,
            2.0
        )

    return exposure * 0.5


# ============================================================
# SECTION 9 - STRUCTURED FLIGHT MOVEMENT
# ============================================================

@dataclass(frozen=True)
class Movement:

    fid: str

    flight_number: str

    origin: str

    destination: str

    departure: float

    arrival: float

    flight_hours: float

    origin_timezone: str

    destination_timezone: str

    fleet: str

    movement_type: str = "OPERATING"

    pilot_count: int = 2

    timing_provenance: str = (
        "ESTIMATED_SCHEDULE_TIMELINE"
    )


def movement_from_flight(
    row,
    movement_type="OPERATING"
):
    """
    Convert a File 2 operating_candidates row
    into a structured movement.

    Both dictionaries and sqlite3.Row are supported.

    Use scheduled departure and estimated arrival
    consistently. Do not mix individual scheduled
    timestamps with actual departure timestamps.
    """

    row = dict(row)

    mode = norm(movement_type)

    if mode not in {
        "OPERATING",
        "POSITIONING"
    }:
        raise ValueError(
            "Unsupported movement type."
        )

    if row.get("ready") not in (
        1, "1", True
    ):
        raise ValueError(
            "Flight is not structurally ready."
        )

    if mode == "POSITIONING":

        seats = row.get(
            "seats_available"
        )

        if seats is None:

            raise ValueError(
                "Positioning capacity unavailable."
            )

        if finite_number(seats) <= 0:

            raise ValueError(
                "No estimated spare passenger seats."
            )

    return Movement(
        fid=clean(row["fid"]),

        flight_number=clean(
            row["flight_no"]
        ),

        origin=norm(row["origin"]),

        destination=norm(row["dest"]),

        departure=timestamp(row["dep"]),

        arrival=timestamp(row["arr"]),

        flight_hours=finite_number(
            row["ft"]
        ),

        origin_timezone=clean(
            row["origin_timezone"]
        ),

        destination_timezone=clean(
            row["destination_timezone"]
        ),

        fleet=norm(row["fleet"]),

        movement_type=mode,

        pilot_count=int(
            row["pilot_count"]
        ),

        timing_provenance=clean(
            row.get(
                "timing_provenance",
                "ESTIMATED_SCHEDULE_TIMELINE"
            )
        )
    )


# ============================================================
# SECTION 10 - STANDBY STRUCTURE
# ============================================================

@dataclass(frozen=True)
class Standby:

    airport: str

    timezone_name: str

    start: float

    end: float

    location_type: str = "AIRPORT"


def standby_credit(
    standby,
    activated=False
):
    """
    Return baseline standby accounting and a
    separate conservative planning credit.

    Treat all standby attendance as duty for
    simulation planning, even when the CAR
    cumulative accounting permits a lower credit.
    """

    start = timestamp(
        standby.start
    )

    end = timestamp(
        standby.end
    )

    hours = duration_hours(
        start,
        end
    )

    location = norm(
        standby.location_type
    )

    if hours <= 0:
        raise ValueError(
            "Invalid standby duration."
        )

    if location not in {
        "AIRPORT",
        "HOME",
        "HOTEL"
    }:
        raise ValueError(
            "Unknown standby location."
        )

    maximum = (
        8.0
        if location == "AIRPORT"
        else 12.0
    )

    if hours > maximum + EPSILON:

        raise ValueError(
            "STANDBY_DURATION_LIMIT_EXCEEDED"
        )

    if location == "AIRPORT":

        cumulative_credit = hours

        fdp_reduction = (
            hours if activated else 0.0
        )

    elif not activated:

        cumulative_credit = (
            hours * 0.25
        )

        fdp_reduction = 0.0

    elif hours < 6.0:

        cumulative_credit = 0.0

        fdp_reduction = 0.0

    else:

        # The applicable operator accounting
        # must be verified for this case.
        cumulative_credit = None

        fdp_reduction = hours * 0.5

    return {
        "standby_hours":
            hours,

        "baseline_cumulative_credit_hours":
            cumulative_credit,

        "baseline_fdp_reduction_hours":
            fdp_reduction,

        "planning_duty_credit_hours":
            hours,

        "activated":
            activated,

        "reference":
            "CAR 11.2"
    }


# ============================================================
# SECTION 11 - PILOT DUTY STRUCTURE
# ============================================================

@dataclass(frozen=True)
class PilotDuty:

    movements: tuple = ()

    standby: Optional[Standby] = None

    report: Optional[float] = None

    release: Optional[float] = None

    inbound_transport_minutes: float = (
        DEFAULT_TRANSPORT_MINUTES
    )

    outbound_transport_minutes: float = (
        DEFAULT_TRANSPORT_MINUTES
    )

    special_operation: str = "NONE"


# ============================================================
# SECTION 12 - COMPUTED DUTY METRICS
# ============================================================

@dataclass(frozen=True)
class DutyMetrics:

    duty_type: str

    first_origin: str

    final_destination: str

    origin_timezone: str

    destination_timezone: str

    report: float

    release: float

    fdp_end: Optional[float]

    operating_sectors: int

    positioning_sectors: int

    flight_hours: float

    positioning_hours: float

    duty_hours: float

    fdp_hours: float

    standby_hours: float

    fleet: str

    movement_ids: tuple

    flight_intervals: tuple

    landing_times: tuple

    timezones: tuple

    inbound_transport_minutes: float

    outbound_transport_minutes: float


def calculate_duty_metrics(duty):
    """
    Calculate a continuous duty period.

    No split-duty, augmented-crew or discretionary
    extension is applied.
    """

    if norm(duty.special_operation) != "NONE":

        raise ValueError(
            "SPECIAL_OPERATION_NOT_SUPPORTED"
        )

    movements = tuple(
        duty.movements
    )

    standby = duty.standby

    inbound = finite_number(
        duty.inbound_transport_minutes
    )

    outbound = finite_number(
        duty.outbound_transport_minutes
    )

    if inbound < 0 or outbound < 0:

        raise ValueError(
            "INVALID_TRANSPORT_DURATION"
        )

    if not movements and standby is None:

        raise ValueError(
            "EMPTY_DUTY"
        )

    # --------------------------------------------------------
    # Movement validation
    # --------------------------------------------------------

    seen_ids = set()

    previous = None

    operating = []

    positioning = []

    zones = set()

    for movement in movements:

        if movement.movement_type not in {
            "OPERATING",
            "POSITIONING"
        }:

            raise ValueError(
                "INVALID_MOVEMENT_TYPE"
            )

        if not movement.fid:

            raise ValueError(
                "MISSING_FLIGHT_ID"
            )

        if movement.fid in seen_ids:

            raise ValueError(
                "DUPLICATE_FLIGHT_IN_DUTY"
            )

        seen_ids.add(
            movement.fid
        )

        dep = timestamp(
            movement.departure
        )

        arr = timestamp(
            movement.arrival
        )

        ft = finite_number(
            movement.flight_hours
        )

        if (
            arr <= dep
            or ft <= 0
            or ft > 24
        ):

            raise ValueError(
                "INVALID_MOVEMENT_DURATION"
            )

        if abs(
            duration_hours(dep, arr) - ft
        ) > (1 / 60):

            raise ValueError(
                "FLIGHT_DURATION_TIMESTAMP_CONFLICT"
            )

        if (
            not movement.origin
            or not movement.destination
        ):

            raise ValueError(
                "MISSING_MOVEMENT_AIRPORT"
            )

        get_zone(
            movement.origin_timezone
        )

        get_zone(
            movement.destination_timezone
        )

        zones.add(
            movement.origin_timezone
        )

        zones.add(
            movement.destination_timezone
        )

        if previous is not None:

            if (
                previous.destination
                != movement.origin
            ):

                raise ValueError(
                    "AIRPORT_DISCONTINUITY_IN_DUTY"
                )

            connection = (
                dep - previous.arrival
            ) / MINUTE

            both_operating = (
                previous.movement_type
                == "OPERATING"

                and movement.movement_type
                == "OPERATING"
            )

            minimum = (
                MIN_TURNAROUND_MINUTES

                if both_operating

                else MIN_POSITION_CONNECTION_MINUTES
            )

            maximum = (
                MAX_CONNECTION_MINUTES

                if both_operating

                else MAX_POSITION_CONNECTION_MINUTES
            )

            if connection < minimum:

                raise ValueError(
                    "TURNAROUND_TOO_SHORT"
                )

            if connection > maximum:

                raise ValueError(
                    "CONNECTION_OUTSIDE_SUPPORTED_DUTY"
                )

        if movement.movement_type == "OPERATING":

            if movement.pilot_count != 2:

                raise ValueError(
                    "NON_TWO_PILOT_OPERATION_"
                    "REVIEW_REQUIRED"
                )

            if not movement.fleet:

                raise ValueError(
                    "UNKNOWN_OPERATING_FLEET"
                )

            operating.append(
                movement
            )

        else:

            positioning.append(
                movement
            )

        previous = movement

    fleets = {
        movement.fleet
        for movement in operating
    }

    if len(fleets) > 1:

        raise ValueError(
            "OPERATING_FLEET_CHANGE"
        )

    # --------------------------------------------------------
    # Determine report and release
    # --------------------------------------------------------

    standby_hours = 0.0

    if movements:

        first = movements[0]

        last = movements[-1]

        standard_report = (
            first.departure
            - REPORT_MINUTES * MINUTE
        )

        standard_release = (
            last.arrival
            + RELEASE_MINUTES * MINUTE
        )

        report = (

            timestamp(duty.report)

            if duty.report is not None

            else standard_report
        )

        release = (

            timestamp(duty.release)

            if duty.release is not None

            else standard_release
        )

        if report > standard_report:

            raise ValueError(
                "INSUFFICIENT_REPORTING_BUFFER"
            )

        if release < standard_release:

            raise ValueError(
                "INSUFFICIENT_RELEASE_BUFFER"
            )

        first_origin = first.origin

        final_destination = last.destination

        origin_timezone = (
            first.origin_timezone
        )

        destination_timezone = (
            last.destination_timezone
        )

        if standby is not None:

            credit = standby_credit(
                standby,
                activated=True
            )

            standby_hours = credit[
                "standby_hours"
            ]

            if norm(
                standby.airport
            ) != first_origin:

                raise ValueError(
                    "STANDBY_AIRPORT_DISCONTINUITY"
                )

            if standby.end > report:

                raise ValueError(
                    "STANDBY_OPERATING_DUTY_OVERLAP"
                )

            zones.add(
                standby.timezone_name
            )

            # Count the full continuous attendance
            # for conservative simulation screening.
            report = timestamp(
                standby.start
            )

    else:

        credit = standby_credit(
            standby,
            activated=False
        )

        standby_hours = credit[
            "standby_hours"
        ]

        report = timestamp(
            standby.start
        )

        release = timestamp(
            standby.end
        )

        first_origin = norm(
            standby.airport
        )

        final_destination = first_origin

        origin_timezone = (
            standby.timezone_name
        )

        destination_timezone = (
            standby.timezone_name
        )

        get_zone(origin_timezone)

        zones.add(
            origin_timezone
        )

        if duty.report is not None:

            if timestamp(duty.report) != report:

                raise ValueError(
                    "STANDBY_REPORT_CONFLICT"
                )

        if duty.release is not None:

            if timestamp(duty.release) != release:

                raise ValueError(
                    "STANDBY_RELEASE_CONFLICT"
                )

    if release <= report:

        raise ValueError(
            "INVALID_DUTY_PERIOD"
        )

    duty_hours = duration_hours(
        report,
        release
    )

    if duty_hours > 24:

        raise ValueError(
            "DUTY_EXCEEDS_SUPPORTED_DURATION"
        )

    # --------------------------------------------------------
    # Determine operating flight duty period
    # --------------------------------------------------------

    if operating:

        fdp_end = operating[-1].arrival

        fdp_hours = duration_hours(
            report,
            fdp_end
        )

        duty_type = (
            "MIXED_DUTY"

            if standby is not None
            or positioning

            else "OPERATING_DUTY"
        )

    else:

        fdp_end = None

        fdp_hours = 0.0

        duty_type = (
            "POSITIONING_DUTY"

            if positioning

            else "STANDBY_DUTY"
        )

    return DutyMetrics(
        duty_type=duty_type,

        first_origin=first_origin,

        final_destination=final_destination,

        origin_timezone=origin_timezone,

        destination_timezone=destination_timezone,

        report=report,

        release=release,

        fdp_end=fdp_end,

        operating_sectors=len(operating),

        positioning_sectors=len(positioning),

        flight_hours=sum(
            movement.flight_hours
            for movement in operating
        ),

        positioning_hours=sum(
            movement.flight_hours
            for movement in positioning
        ),

        duty_hours=duty_hours,

        fdp_hours=fdp_hours,

        standby_hours=standby_hours,

        fleet=next(
            iter(fleets),
            ""
        ),

        movement_ids=tuple(
            movement.fid
            for movement in movements
        ),

        flight_intervals=tuple(
            (
                movement.departure,
                movement.arrival
            )

            for movement in operating
        ),

        landing_times=tuple(
            movement.arrival

            for movement in operating
        ),

        timezones=tuple(
            sorted(zones)
        ),

        inbound_transport_minutes=inbound,

        outbound_transport_minutes=outbound
    )


# ============================================================
# SECTION 13 - ACCLIMATIZATION STATE
# ============================================================

@dataclass(frozen=True)
class AcclimatizationState:

    timezone_name: str

    reference_since: float

    evidence: str = (
        "SIMULATION_ASSUMPTION"
    )


def resolve_acclimatization(
    previous,
    metrics,
    previous_release=None
):
    """
    Conservative approximation of the revised
    CAR paragraph 3.1.

    For large timezone changes, retain the old
    reference until at least 48 hours of stable
    ground time has elapsed.

    This is stricter than some interpretations
    of the approved operator acclimatization model.
    """

    if previous is None:

        return AcclimatizationState(
            timezone_name=(
                metrics.origin_timezone
            ),

            reference_since=metrics.report
        )

    difference = timezone_difference(
        previous.timezone_name,

        metrics.origin_timezone,

        metrics.report
    )

    if difference <= 3.0:

        return AcclimatizationState(
            timezone_name=(
                metrics.origin_timezone
            ),

            reference_since=metrics.report
        )

    elapsed = (

        duration_hours(
            previous_release,
            metrics.report
        )

        if previous_release is not None

        else 0.0
    )

    if elapsed >= 48.0:

        return AcclimatizationState(
            timezone_name=(
                metrics.origin_timezone
            ),

            reference_since=metrics.report
        )

    return previous


# ============================================================
# SECTION 14 - DUTY HISTORY
# ============================================================

@dataclass(frozen=True)
class HistoryRecord:

    metrics: DutyMetrics

    night_duty: bool

    night_fdp: bool

    night_dates: tuple

    reference_timezone: str

    maximum_timezone_difference: float


@dataclass(frozen=True)
class PilotState:

    iga: str

    home_base: str

    home_timezone: str

    location: str

    available_from: float

    allowed_fleets: frozenset

    last_weekly_rest_end: float

    acclimatization: AcclimatizationState

    history: tuple = ()

    rotation_timezone_difference: float = 0.0

    pending_home_rest_hours: float = 0.0

    pending_home_rest_nights: int = 0

    used_flight_ids: frozenset = frozenset()

    initialization_provenance: str = (
        "INITIAL_HOME_AND_REST_ASSUMED"
    )


def initialize_pilot_state(
    iga,
    home_base,
    home_timezone,
    simulation_start,
    allowed_fleets
):
    """
    Create a new simulation-only pilot ledger.

    Initial location and adequate preceding rest
    are assumed, not authenticated.

    The ledger must not be used as an actual
    historical compliance determination.
    """

    start = timestamp(
        simulation_start
    )

    get_zone(home_timezone)

    iga = norm(iga)

    home_base = norm(home_base)

    fleets = frozenset(
        norm(fleet)

        for fleet in allowed_fleets

        if norm(fleet)
    )

    if not iga or not home_base:

        raise ValueError(
            "Missing pilot identity or home base."
        )

    if not fleets:

        raise ValueError(
            "No established fleet family."
        )

    return PilotState(
        iga=iga,

        home_base=home_base,

        home_timezone=home_timezone,

        location=home_base,

        available_from=start,

        allowed_fleets=fleets,

        last_weekly_rest_end=start,

        acclimatization=AcclimatizationState(
            timezone_name=home_timezone,

            reference_since=start
        )
    )


# ============================================================
# SECTION 15 - SCREENING FINDINGS
# ============================================================

@dataclass(frozen=True)
class Finding:

    code: str

    severity: str

    category: str

    reference: str

    actual: Optional[float] = None

    limit: Optional[float] = None

    detail: str = ""


@dataclass
class ScreeningResult:

    status: str

    findings: list = field(
        default_factory=list
    )

    metrics: Optional[DutyMetrics] = None

    regulatory_context: dict = field(
        default_factory=dict
    )

    calculated_limits: dict = field(
        default_factory=dict
    )

    rest_analysis: dict = field(
        default_factory=dict
    )

    cumulative_analysis: dict = field(
        default_factory=dict
    )

    next_state: Optional[PilotState] = field(
        default=None,
        repr=False
    )

    prior_state: Optional[PilotState] = field(
        default=None,
        repr=False
    )

    dgca_compliance: str = (
        COMPLIANCE_STATUS
    )

    @property
    def passed(self):

        return (
            self.status
            == "PLANNING_SCREEN_PASSED"
        )

    def to_dict(self):

        return {
            "status":
                self.status,

            "dgca_compliance":
                self.dgca_compliance,

            "findings": [
                asdict(finding)

                for finding in self.findings
            ],

            "metrics": (

                asdict(self.metrics)

                if self.metrics is not None

                else None
            ),

            "regulatory_context":
                self.regulatory_context,

            "calculated_limits":
                self.calculated_limits,

            "rest_analysis":
                self.rest_analysis,

            "cumulative_analysis":
                self.cumulative_analysis
        }


def add_finding(
    findings,
    code,
    severity,
    category,
    reference,
    actual=None,
    limit=None,
    detail=""
):

    findings.append(
        Finding(
            code=code,

            severity=severity,

            category=category,

            reference=reference,

            actual=rounded(actual),

            limit=rounded(limit),

            detail=detail
        )
    )


# ============================================================
# SECTION 16 - NIGHT DUTY CLASSIFICATION
# ============================================================

def classify_night(
    metrics,
    acclimatization,
    home_timezone
):
    """
    Evaluate each relevant timezone.

    The acclimatized reference is retained, and
    local airport zones are also checked as an
    additional conservative planning safeguard.

    Consequently this may classify more duties
    as night duties than an approved operator scheme.
    """

    zones = sorted(
        set(metrics.timezones)
        | {
            acclimatization.timezone_name
        }
    )

    exposures = {}

    night_dates = set()

    for zone in zones:

        night = night_exposure_hours(
            metrics.report,

            metrics.release,

            zone
        )

        fdp_night = (

            night_exposure_hours(
                metrics.report,

                metrics.fdp_end,

                zone
            )

            if metrics.fdp_end is not None

            else 0.0
        )

        wocl = (

            wocl_exposure_hours(
                metrics.report,

                metrics.fdp_end,

                zone
            )

            if metrics.fdp_end is not None

            else 0.0
        )

        exposures[zone] = {
            "night_hours":
                night,

            "fdp_night_hours":
                fdp_night,

            "wocl_hours":
                wocl
        }

        if fdp_night > 0:

            intervals = window_intervals(
                metrics.report,

                metrics.fdp_end,

                zone,

                0,

                6
            )

            for _, start, end in intervals:

                overlap_start = max(
                    start,
                    metrics.report
                )

                overlap_end = min(
                    end,
                    metrics.fdp_end
                )

                midpoint = (
                    overlap_start + overlap_end
                ) / 2

                # Normalize consecutive-night tracking
                # to the stable home reference.
                night_date = local_datetime(
                    midpoint,
                    home_timezone
                ).date()

                night_dates.add(
                    night_date.isoformat()
                )

    night_duty = any(

        value["night_hours"] > 0

        for value in exposures.values()
    )

    night_fdp = any(

        value["fdp_night_hours"] > 0

        for value in exposures.values()
    )

    return {
        "night_duty":
            night_duty,

        "night_fdp":
            night_fdp,

        "maximum_night_hours":
            max(
                value["night_hours"]
                for value in exposures.values()
            ),

        "maximum_wocl_hours":
            max(
                value["wocl_hours"]
                for value in exposures.values()
            ),

        "night_dates":
            tuple(sorted(night_dates)),

        "timezone_exposures":
            exposures
    }


# ============================================================
# SECTION 17 - APPLICABLE DUTY LIMITS
# ============================================================

def duty_limits(
    metrics,
    night_information,
    acclimatization
):
    """
    Conservative revised-baseline limits.

    Do not automatically grant the special
    beyond-acclimatized-zone night provision.
    """

    sectors = metrics.operating_sectors

    if sectors == 0:

        return {
            "maximum_flight_hours": 0.0,

            "maximum_fdp_hours": 0.0,

            "maximum_duty_hours":
                MAX_STANDALONE_POSITIONING_HOURS,

            "maximum_landings": 0,

            "reference":
                "NON_OPERATING_PLANNING_POLICY",

            "night_duty":
                night_information["night_duty"]
        }

    if sectors > 6:

        return {
            "maximum_flight_hours": 8.0,

            "maximum_fdp_hours": 11.0,

            "maximum_duty_hours": 12.0,

            "maximum_landings": 6,

            "reference": "6.1.1",

            "night_duty":
                night_information["night_duty"]
        }

    base = DAY_LIMITS[sectors]

    flight_limit = base[
        "flight_hours"
    ]

    fdp_limit = base[
        "fdp_hours"
    ]

    reference = base[
        "reference"
    ]

    maximum_landings = 6

    wocl_reduction = 0.0

    if sectors == 1:

        wocl_reduction = wocl_reduction_hours(
            metrics.report,

            metrics.fdp_end,

            acclimatization.timezone_name
        )

        fdp_limit -= wocl_reduction

    if night_information["night_duty"]:

        flight_limit = min(
            flight_limit,

            NIGHT_LIMITS["flight_hours"]
        )

        fdp_limit = min(
            fdp_limit,

            NIGHT_LIMITS["fdp_hours"]
        )

        maximum_landings = (
            NIGHT_LIMITS["max_landings"]
        )

        reference = (
            "6.1.4_CONSERVATIVE_PLANNING"
        )

    return {
        "maximum_flight_hours":
            flight_limit,

        "maximum_fdp_hours":
            fdp_limit,

        "maximum_duty_hours":
            fdp_limit + 1.0,

        "maximum_landings":
            maximum_landings,

        "wocl_reduction_hours":
            wocl_reduction,

        "night_duty":
            night_information["night_duty"],

        "maximum_wocl_exposure_hours":
            night_information[
                "maximum_wocl_hours"
            ],

        "reference":
            reference
    }


# ============================================================
# SECTION 18 - INDIVIDUAL DUTY SCREENING
# ============================================================

def check_individual_limits(
    metrics,
    limits,
    findings
):

    checks = (
        (
            "OPERATING_SECTOR_LIMIT_EXCEEDED",

            metrics.operating_sectors,

            limits["maximum_landings"],

            "SECTORS"
        ),

        (
            "FLIGHT_TIME_LIMIT_EXCEEDED",

            metrics.flight_hours,

            limits["maximum_flight_hours"],

            "FLIGHT_TIME"
        ),

        (
            "FDP_LIMIT_EXCEEDED",

            metrics.fdp_hours,

            limits["maximum_fdp_hours"],

            "FDP"
        ),

        (
            "DUTY_PERIOD_LIMIT_EXCEEDED",

            metrics.duty_hours,

            limits["maximum_duty_hours"],

            "DUTY_TIME"
        )
    )

    for code, actual, maximum, category in checks:

        if actual > maximum + EPSILON:

            add_finding(
                findings,

                code,

                "BLOCK",

                category,

                limits["reference"],

                actual,

                maximum
            )


# ============================================================
# SECTION 19 - TIMEZONE CROSSING EXPOSURE
# ============================================================

def maximum_timezone_difference(
    metrics,
    reference_timezone
):

    return max(

        max(

            timezone_difference(
                reference_timezone,

                zone,

                metrics.report
            ),

            timezone_difference(
                reference_timezone,

                zone,

                metrics.release
            )
        )

        for zone in metrics.timezones
    )


# ============================================================
# SECTION 20 - MINIMUM REST REQUIREMENTS
# ============================================================

def minimum_rest_hours(
    previous_record,
    current_metrics
):
    """
    CAR reference and conservative planning rest.

    Full preceding attendance is retained in
    simulation rest calculations.
    """

    previous = previous_record.metrics

    crossing = (
        previous_record
        .maximum_timezone_difference
    )

    if crossing > 7.0:

        timezone_rest = 36.0

    elif crossing > 3.0:

        timezone_rest = 18.0

    else:

        timezone_rest = 12.0

    if current_metrics.operating_sectors > 0:

        required = max(
            previous.duty_hours,

            timezone_rest,

            12.0
        )

    else:

        # Non-operating duties also retain
        # the conservative 12-hour floor.
        required = max(
            previous.duty_hours,

            timezone_rest,

            12.0
        )

    outbound = (
        previous.outbound_transport_minutes
    )

    inbound = (
        current_metrics.inbound_transport_minutes
    )

    # Conservative transport adjustment.
    # Transport itself is excluded from rest.
    additional_transport_rest = (
        2 * max(0.0, outbound - 30.0)

        + 2 * max(0.0, inbound - 30.0)
    ) / 60.0

    return {
        "minimum_rest_hours":
            required + additional_transport_rest,

        "timezone_rest_floor_hours":
            timezone_rest,

        "transport_adjustment_hours":
            additional_transport_rest
    }


# ============================================================
# SECTION 21 - CONSECUTIVE NIGHT DUTIES
# ============================================================

def longest_consecutive_night_run(
    night_dates
):

    dates = sorted({

        date.fromisoformat(value)

        for value in night_dates
    })

    longest = 0

    current = 0

    previous = None

    for day in dates:

        if (
            previous is not None

            and day == previous + timedelta(days=1)
        ):

            current += 1

        else:

            current = 1

        longest = max(
            longest,
            current
        )

        previous = day

    return longest


def recent_night_dates(
    history,
    report,
    days=8
):

    cutoff = (
        report
        - days * DAY
    )

    result = set()

    for record in history:

        if record.metrics.release > cutoff:

            result.update(
                record.night_dates
            )

    return result


def check_consecutive_nights(
    state,
    metrics,
    night_information,
    findings
):

    prior_dates = recent_night_dates(
        state.history,

        metrics.report
    )

    current_dates = set(
        night_information["night_dates"]
    )

    all_dates = sorted(
        prior_dates | current_dates
    )

    parsed = {
        date.fromisoformat(value)
        for value in all_dates
    }

    # Evaluate runs that contain a night
    # belonging to the proposed duty.
    for value in current_dates:

        current = date.fromisoformat(value)

        left = current

        right = current

        while (
            left - timedelta(days=1)
            in parsed
        ):

            left -= timedelta(days=1)

        while (
            right + timedelta(days=1)
            in parsed
        ):

            right += timedelta(days=1)

        run = (
            right - left
        ).days + 1

        if run > MAX_CONSECUTIVE_NIGHT_DUTIES:

            add_finding(
                findings,

                "CONSECUTIVE_NIGHT_LIMIT_EXCEEDED",

                "BLOCK",

                "NIGHT_DUTY",

                "13.1_CONSERVATIVE_POLICY",

                run,

                MAX_CONSECUTIVE_NIGHT_DUTIES
            )

            break

    return {
        "previous_night_dates":
            sorted(prior_dates),

        "proposed_night_dates":
            sorted(current_dates),

        "exceptional_third_night_allowed":
            False
    }


# ============================================================
# SECTION 22 - NIGHT-TO-DAY TRANSITION
# ============================================================

def required_night_transition(
    history,
    metrics,
    night_information
):

    if not history:

        return False

    if metrics.operating_sectors == 0:

        return False

    if night_information["night_fdp"]:

        return False

    # Only consecutive night runs that have
    # not yet received recovery rest matter.
    previous_nights = []

    for record in reversed(history):

        if record.night_fdp:

            previous_nights.append(
                record
            )

        elif record.metrics.operating_sectors > 0:

            break

    night_dates = set()

    for record in previous_nights:

        night_dates.update(
            record.night_dates
        )

    return (

        longest_consecutive_night_run(
            night_dates
        ) >= 2
    )


# ============================================================
# SECTION 23 - REST AND WEEKLY REST SCREENING
# ============================================================

def check_rest(
    state,
    metrics,
    night_information,
    findings
):

    result = {
        "rest_location":
            state.location,

        "last_weekly_rest_end":
            iso(state.last_weekly_rest_end),

        "weekly_rest_reset":
            False,

        "minimum_rest_hours":
            None,

        "available_rest_hours":
            None,

        "available_local_nights":
            None
    }

    weekly_anchor = (
        state.last_weekly_rest_end
    )

    if not state.history:

        if metrics.report < state.available_from:

            add_finding(
                findings,

                "DUTY_BEFORE_SIMULATION_START",

                "BLOCK",

                "REST",

                "INITIAL_STATE"
            )

        result[
            "initial_rest_assumed"
        ] = True

        return (
            result,
            weekly_anchor
        )

    previous_record = state.history[-1]

    previous = previous_record.metrics

    if metrics.report < previous.release:

        add_finding(
            findings,

            "DUTY_OVERLAP",

            "BLOCK",

            "CHRONOLOGY",

            "CONTINUITY"
        )

        return (
            result,
            weekly_anchor
        )

    rest_start = (

        previous.release

        + previous.outbound_transport_minutes
        * MINUTE
    )

    rest_end = (

        metrics.report

        - metrics.inbound_transport_minutes
        * MINUTE
    )

    available_rest = max(

        0.0,

        duration_hours(
            rest_start,
            rest_end
        )
    )

    rest = minimum_rest_hours(
        previous_record,

        metrics
    )

    required = rest[
        "minimum_rest_hours"
    ]

    local_nights = count_local_nights(
        rest_start,

        rest_end,

        previous.destination_timezone
    )

    required_nights = 0

    if previous.duty_hours > 18:

        required_nights = 1

    # --------------------------------------------------------
    # Pending recovery after return to home base
    # --------------------------------------------------------

    if state.location == state.home_base:

        required = max(
            required,

            state.pending_home_rest_hours
        )

        required_nights = max(
            required_nights,

            state.pending_home_rest_nights
        )

    # --------------------------------------------------------
    # Night-to-day recovery
    # --------------------------------------------------------

    night_transition = required_night_transition(
        state.history,

        metrics,

        night_information
    )

    if night_transition:

        required = max(
            required,

            NIGHT_TRANSITION_PLANNING_REST
        )

        required_nights = max(
            required_nights,

            1
        )

    if available_rest + EPSILON < required:

        add_finding(
            findings,

            "INSUFFICIENT_REST",

            "BLOCK",

            "REST",

            "10.1_10.5_13.3_PLANNING",

            available_rest,

            required
        )

    if local_nights < required_nights:

        add_finding(
            findings,

            "INSUFFICIENT_LOCAL_NIGHTS",

            "BLOCK",

            "REST",

            "10.4_10.7_13.3_PLANNING",

            local_nights,

            required_nights
        )

    # --------------------------------------------------------
    # Weekly rest
    # --------------------------------------------------------

    weekly_cutoff = (
        rest_start
        - 168 * HOUR
    )

    previous_night_fdps = sum(

        record.night_fdp

        for record in state.history

        if (
            record.metrics.release
            > weekly_cutoff
        )

        and (
            record.metrics.report
            < rest_start
        )
    )

    weekly_required = (

        60.0

        if previous_night_fdps > 3

        else 48.0
    )

    weekly_deadline = (
        weekly_anchor
        + 168 * HOUR
    )

    qualifies_as_weekly_rest = (

        state.location == state.home_base

        and available_rest + EPSILON
            >= weekly_required

        and local_nights >= 2
    )

    if qualifies_as_weekly_rest:

        if rest_start > weekly_deadline + EPSILON:

            add_finding(
                findings,

                "WEEKLY_REST_STARTED_TOO_LATE",

                "BLOCK",

                "WEEKLY_REST",

                "10.6"
            )

        else:

            weekly_anchor = rest_end

            result[
                "weekly_rest_reset"
            ] = True

    else:

        next_possible_rest_start = (

            metrics.release

            + metrics.outbound_transport_minutes
            * MINUTE
        )

        if next_possible_rest_start > (
            weekly_deadline + EPSILON
        ):

            add_finding(
                findings,

                "WEEKLY_REST_DEADLINE_EXCEEDED",

                "BLOCK",

                "WEEKLY_REST",

                "10.6"
            )

    result.update({
        "rest_start_utc":
            iso(rest_start),

        "rest_end_utc":
            iso(rest_end),

        "available_rest_hours":
            rounded(available_rest),

        "minimum_rest_hours":
            rounded(required),

        "available_local_nights":
            local_nights,

        "required_local_nights":
            required_nights,

        "night_transition":
            night_transition,

        "weekly_rest_hours_required":
            weekly_required,

        "night_fdps_before_rest":
            previous_night_fdps,

        "next_weekly_rest_deadline":
            iso(
                weekly_anchor
                + 168 * HOUR
            ),

        "transport_adjustment_hours":
            rest["transport_adjustment_hours"]
    })

    return (
        result,
        weekly_anchor
    )


# ============================================================
# SECTION 24 - ROLLING 24-HOUR SCREENING
# ============================================================

def check_rolling_24_hours(
    state,
    current_record,
    findings
):
    """
    Check sliding UTC windows rather than resetting
    duty and flight limits at midnight.

    This conservative model checks combined
    operating landings, operating hours, FDP and
    full duty attendance over any relevant 24 hours.
    """

    current = current_record.metrics

    cutoff = (
        current.report - DAY
    )

    records = [

        record

        for record in state.history

        if record.metrics.release > cutoff
    ]

    records.append(
        current_record
    )

    # Extrema of interval-overlap totals occur
    # at interval boundaries and shifted boundaries.
    points = {
        current.report,
        current.release
    }

    for record in records:

        metrics = record.metrics

        boundaries = [
            metrics.report,

            metrics.release,

            *metrics.landing_times
        ]

        if metrics.fdp_end is not None:

            boundaries.append(
                metrics.fdp_end
            )

        for start, end in metrics.flight_intervals:

            boundaries.extend(
                (start, end)
            )

        for point in boundaries:

            for candidate in (

                point,

                point + DAY
            ):

                if (
                    current.report
                    <= candidate
                    <= current.release
                ):

                    points.add(candidate)

                    # Handle discrete landing counts
                    # immediately before a boundary.
                    if (
                        candidate - 0.001
                        >= current.report
                    ):

                        points.add(
                            candidate - 0.001
                        )

    violations = set()

    maximum_observed = {
        "flight_hours": 0.0,

        "fdp_hours": 0.0,

        "duty_hours": 0.0,

        "landing_count": 0
    }

    for window_end in sorted(points):

        window_start = (
            window_end - DAY
        )

        ft = 0.0

        fdp = 0.0

        duty = 0.0

        landings = 0

        night = False

        has_operating_duty = False

        for record in records:

            metrics = record.metrics

            overlap = interval_overlap(
                window_start,

                window_end,

                metrics.report,

                metrics.release
            )

            if overlap <= 0:
                continue

            duty += overlap / HOUR

            if record.night_duty:

                night = True

            if metrics.operating_sectors > 0:

                has_operating_duty = True

            if metrics.fdp_end is not None:

                fdp += interval_overlap(
                    window_start,

                    window_end,

                    metrics.report,

                    metrics.fdp_end
                ) / HOUR

            for start, end in metrics.flight_intervals:

                ft += interval_overlap(
                    window_start,

                    window_end,

                    start,

                    end
                ) / HOUR

            landings += sum(

                window_start < value <= window_end

                for value in metrics.landing_times
            )

        maximum_observed["flight_hours"] = max(
            maximum_observed["flight_hours"],
            ft
        )

        maximum_observed["fdp_hours"] = max(
            maximum_observed["fdp_hours"],
            fdp
        )

        maximum_observed["duty_hours"] = max(
            maximum_observed["duty_hours"],
            duty
        )

        maximum_observed["landing_count"] = max(
            maximum_observed["landing_count"],
            landings
        )

        # Use an applicable operating table row
        # if operating duty intersects the window.
        if has_operating_duty:

            row = DAY_LIMITS[
                min(
                    6,
                    max(1, landings)
                )
            ]

            flight_max = row[
                "flight_hours"
            ]

            fdp_max = row[
                "fdp_hours"
            ]

            landings_max = 6

            if night:

                flight_max = min(
                    flight_max,
                    8.0
                )

                fdp_max = min(
                    fdp_max,
                    10.0
                )

                landings_max = 2

            duty_max = (
                fdp_max + 1.0
            )

        else:

            flight_max = 0.0

            fdp_max = 0.0

            landings_max = 0

            duty_max = (
                MAX_STANDALONE_POSITIONING_HOURS
            )

        checks = (
            (
                "ROLLING_24H_FLIGHT_LIMIT_EXCEEDED",
                ft,
                flight_max
            ),

            (
                "ROLLING_24H_FDP_LIMIT_EXCEEDED",
                fdp,
                fdp_max
            ),

            (
                "ROLLING_24H_DUTY_LIMIT_EXCEEDED",
                duty,
                duty_max
            ),

            (
                "ROLLING_24H_LANDINGS_LIMIT_EXCEEDED",
                landings,
                landings_max
            )
        )

        for code, actual, limit in checks:

            if (
                actual > limit + EPSILON
                and code not in violations
            ):

                violations.add(code)

                add_finding(
                    findings,

                    code,

                    "BLOCK",

                    "ROLLING_24H",

                    "6.1_6.2_PLANNING",

                    actual,

                    limit
                )

    return {

        key: rounded(value)

        for key, value in
        maximum_observed.items()
    }


# ============================================================
# SECTION 25 - CUMULATIVE WORKLOAD SCREENING
# ============================================================

def check_cumulative_limits(
    state,
    metrics,
    findings
):
    """
    Conservative cumulative limits.

    Count complete duty records intersecting the
    candidate's relevant rolling horizon.

    This can overcount boundary duties slightly,
    but it avoids unsafe undercounting and is
    efficient for candidate screening.

    Final roster validation should independently
    check the generated history.
    """

    result = {}

    for days, (
        flight_max,
        duty_max
    ) in CUMULATIVE_LIMITS.items():

        cutoff = (
            metrics.report
            - days * DAY
        )

        previous_ft = 0.0

        previous_duty = 0.0

        for record in reversed(
            state.history
        ):

            old = record.metrics

            if old.release <= cutoff:
                break

            previous_ft += old.flight_hours

            previous_duty += old.duty_hours

        flight_total = (

            previous_ft

            + metrics.flight_hours
        )

        duty_total = (

            previous_duty

            + metrics.duty_hours
        )

        result[str(days)] = {
            "flight_hours":
                rounded(flight_total),

            "maximum_flight_hours":
                flight_max,

            "remaining_flight_hours":
                rounded(
                    flight_max - flight_total
                ),

            "duty_hours":
                rounded(duty_total),

            "maximum_duty_hours":
                duty_max,

            "remaining_duty_hours":
                rounded(
                    duty_max - duty_total
                )
        }

        if flight_total > flight_max + EPSILON:

            add_finding(
                findings,

                f"CUMULATIVE_FLIGHT_{days}D_EXCEEDED",

                "BLOCK",

                "CUMULATIVE_FLIGHT_TIME",

                "8_PLANNING",

                flight_total,

                flight_max
            )

        if duty_total > duty_max + EPSILON:

            add_finding(
                findings,

                f"CUMULATIVE_DUTY_{days}D_EXCEEDED",

                "BLOCK",

                "CUMULATIVE_DUTY_TIME",

                "8_PLANNING",

                duty_total,

                duty_max
            )

    return result


# ============================================================
# SECTION 26 - RETURN-TO-HOME-BASE RECOVERY
# ============================================================

def home_recovery_requirement(
    rotation_timezone_difference
):

    if rotation_timezone_difference > 7:

        return (
            72.0,
            3
        )

    if rotation_timezone_difference > 3:

        return (
            36.0,
            2
        )

    return (
        0.0,
        0
    )


# ============================================================
# SECTION 27 - CREATE UPDATED PILOT STATE
# ============================================================

def create_next_state(
    state,
    record,
    acclimatization,
    weekly_anchor
):

    metrics = record.metrics

    home_difference = (
        maximum_timezone_difference(
            metrics,

            state.home_timezone
        )
    )

    rotation_difference = max(

        state.rotation_timezone_difference,

        home_difference
    )

    pending_hours = 0.0

    pending_nights = 0

    if metrics.final_destination == state.home_base:

        (
            pending_hours,

            pending_nights
        ) = home_recovery_requirement(
            rotation_difference
        )

        rotation_difference = 0.0

    # Retain enough previous history for the
    # longest cumulative screening window.
    cutoff = (

        metrics.release

        - 366 * DAY
    )

    history = tuple(

        old

        for old in state.history

        if old.metrics.release > cutoff

    ) + (record,)

    return PilotState(
        iga=state.iga,

        home_base=state.home_base,

        home_timezone=state.home_timezone,

        location=metrics.final_destination,

        available_from=metrics.release,

        allowed_fleets=state.allowed_fleets,

        last_weekly_rest_end=weekly_anchor,

        acclimatization=acclimatization,

        history=history,

        rotation_timezone_difference=rotation_difference,

        pending_home_rest_hours=pending_hours,

        pending_home_rest_nights=pending_nights,

        used_flight_ids=(

            state.used_flight_ids

            | frozenset(
                metrics.movement_ids
            )
        ),

        initialization_provenance=(
            state.initialization_provenance
        )
    )


# ============================================================
# SECTION 28 - MAIN PILOT SCREENING FUNCTION
# ============================================================

def screen_pilot_duty(
    state,
    duty
):
    """
    Public API for the future rotation optimizer.

    The original state is never modified.

    A new state is produced only if the proposed
    duty passes all implemented planning checks.
    """

    findings = []

    try:

        metrics = calculate_duty_metrics(
            duty
        )

    except (
        ValueError,
        TypeError,
        OverflowError,
        KeyError
    ) as exc:

        add_finding(
            findings,

            "DUTY_INPUT_REVIEW_REQUIRED",

            "REVIEW",

            "INPUT_VALIDATION",

            "SUPPORTED_MODEL",

            detail=str(exc)
        )

        return ScreeningResult(
            status="REVIEW_REQUIRED",

            findings=findings,

            prior_state=state
        )

    duty_date = local_datetime(
        metrics.report,

        metrics.origin_timezone
    ).date()

    context = regulatory_period(
        duty_date,

        metrics.fleet
    )

    # --------------------------------------------------------
    # Persistent geographical continuity
    # --------------------------------------------------------

    if state.location != metrics.first_origin:

        add_finding(
            findings,

            "PILOT_LOCATION_DISCONTINUITY",

            "BLOCK",

            "LOCATION",

            "SIMULATION_CONSTRAINT",

            detail=(

                f"Current location: {state.location}; "

                f"required: {metrics.first_origin}"
            )
        )

    if metrics.report < state.available_from:

        add_finding(
            findings,

            "PILOT_ALREADY_ON_DUTY",

            "BLOCK",

            "CHRONOLOGY",

            "SIMULATION_CONSTRAINT"
        )

    if set(metrics.movement_ids) & (
        state.used_flight_ids
    ):

        add_finding(
            findings,

            "DUPLICATE_EMPLOYEE_FLIGHT_ASSIGNMENT",

            "BLOCK",

            "ASSIGNMENT",

            "SIMULATION_CONSTRAINT"
        )

    # --------------------------------------------------------
    # Fleet qualification
    # --------------------------------------------------------

    if (

        metrics.operating_sectors > 0

        and metrics.fleet
            not in state.allowed_fleets
    ):

        add_finding(
            findings,

            "FLEET_QUALIFICATION_NOT_ESTABLISHED",

            "BLOCK",

            "QUALIFICATION",

            "DIRECTORY_PLANNING_CONSTRAINT"
        )

    # --------------------------------------------------------
    # Acclimatization
    # --------------------------------------------------------

    previous_release = (

        state.history[-1].metrics.release

        if state.history

        else None
    )

    acclimatization = resolve_acclimatization(
        state.acclimatization,

        metrics,

        previous_release
    )

    crossing = max(

        maximum_timezone_difference(
            metrics,

            acclimatization.timezone_name
        ),

        maximum_timezone_difference(
            metrics,

            state.home_timezone
        )
    )

    # --------------------------------------------------------
    # Night exposure and applicable limits
    # --------------------------------------------------------

    night_information = classify_night(
        metrics,

        acclimatization,

        state.home_timezone
    )

    limits = duty_limits(
        metrics,

        night_information,

        acclimatization
    )

    limits["acclimatized_timezone"] = (
        acclimatization.timezone_name
    )

    limits["maximum_timezone_difference"] = (
        rounded(crossing)
    )

    limits["night_exposure"] = (
        night_information
    )

    check_individual_limits(
        metrics,

        limits,

        findings
    )

    # --------------------------------------------------------
    # Standby accounting
    # --------------------------------------------------------

    if duty.standby is not None:

        limits["standby_accounting"] = (
            standby_credit(
                duty.standby,

                activated=bool(
                    duty.movements
                )
            )
        )

    # --------------------------------------------------------
    # Consecutive nights
    # --------------------------------------------------------

    limits["consecutive_night_analysis"] = (
        check_consecutive_nights(
            state,

            metrics,

            night_information,

            findings
        )
    )

    # --------------------------------------------------------
    # Rest and weekly rest
    # --------------------------------------------------------

    (
        rest_analysis,

        weekly_anchor
    ) = check_rest(
        state,

        metrics,

        night_information,

        findings
    )

    # --------------------------------------------------------
    # Current record and rolling limitations
    # --------------------------------------------------------

    current_record = HistoryRecord(
        metrics=metrics,

        night_duty=(
            night_information["night_duty"]
        ),

        night_fdp=(
            night_information["night_fdp"]
        ),

        night_dates=(
            night_information["night_dates"]
        ),

        reference_timezone=(
            acclimatization.timezone_name
        ),

        maximum_timezone_difference=crossing
    )

    cumulative = check_cumulative_limits(
        state,

        metrics,

        findings
    )

    cumulative["24_hours"] = (
        check_rolling_24_hours(
            state,

            current_record,

            findings
        )
    )

    # --------------------------------------------------------
    # Evidence and regulatory limitations
    # --------------------------------------------------------

    add_finding(
        findings,

        "APPROVED_OPERATOR_SCHEME_NOT_VERIFIED",

        "ADVISORY",

        "REGULATORY_EVIDENCE",

        "CAR_4.1_4.2"
    )

    add_finding(
        findings,

        "ESTIMATED_DUTY_TIMELINE",

        "ADVISORY",

        "TIMING_EVIDENCE",

        "SOURCE_DATA"
    )

    add_finding(
        findings,

        "PRE_DATASET_HISTORY_NOT_AUTHENTICATED",

        "ADVISORY",

        "HISTORICAL_EVIDENCE",

        "INITIAL_SIMULATION_STATE"
    )

    if (
        metrics.positioning_sectors > 0
    ):

        add_finding(
            findings,

            "POSITIONING_BOOKING_NOT_AUTHENTICATED",

            "ADVISORY",

            "POSITIONING",

            "SOURCE_DATA"
        )

    if crossing > 3:

        add_finding(
            findings,

            "INTERNATIONAL_ACCLIMATIZATION_PROXY",

            "ADVISORY",

            "TIMEZONE",

            "3.1"
        )

    if context["historical_period"] == (
        "INDIGO_TEMPORARY_EXEMPTION_PERIOD"
    ):

        add_finding(
            findings,

            "TEMPORARY_RELAXATION_NOT_APPLIED",

            "ADVISORY",

            "REGULATORY_CONTEXT",

            "DATE_SPECIFIC_VARIATION"
        )

    # --------------------------------------------------------
    # Final planning decision
    # --------------------------------------------------------

    has_block = any(

        finding.severity == "BLOCK"

        for finding in findings
    )

    has_review = any(

        finding.severity == "REVIEW"

        for finding in findings
    )

    if has_block:

        status = (
            "PLANNING_SCREEN_FAILED"
        )

    elif has_review:

        status = (
            "REVIEW_REQUIRED"
        )

    else:

        status = (
            "PLANNING_SCREEN_PASSED"
        )

    next_state = None

    if status == "PLANNING_SCREEN_PASSED":

        next_state = create_next_state(
            state,

            current_record,

            acclimatization,

            weekly_anchor
        )

    return ScreeningResult(
        status=status,

        findings=findings,

        metrics=metrics,

        regulatory_context=context,

        calculated_limits=limits,

        rest_analysis=rest_analysis,

        cumulative_analysis=cumulative,

        next_state=next_state,

        prior_state=state
    )


# ============================================================
# SECTION 29 - SAFE STATE COMMIT
# ============================================================

def commit_pilot_duty(
    state,
    screening_result
):
    """
    Accept an already screened duty.

    Prevent stale screening results from overwriting
    a more recently updated employee state.
    """

    if not screening_result.passed:

        raise RuntimeError(
            "Cannot commit a failed or unresolved duty."
        )

    if screening_result.prior_state is not state:

        raise RuntimeError(
            "Stale screening result. "
            "Screen the duty against current state again."
        )

    if screening_result.next_state is None:

        raise RuntimeError(
            "No valid updated pilot state."
        )

    return screening_result.next_state


# ============================================================
# SECTION 30 - COCKPIT PAIR SCREENING
# ============================================================

def screen_cockpit_pair(
    captain_state,
    officer_state,
    duty
):
    """
    Both pilots must independently pass screening
    before the proposed pairing can be accepted.

    Designation, medical, licence, recency and
    route-specific qualification checks must also
    be performed by the future assignment engine.
    """

    if captain_state.iga == officer_state.iga:

        return {
            "passed": False,

            "status":
                "COCKPIT_IDENTITY_COLLISION",

            "captain": None,

            "first_officer": None
        }

    captain = screen_pilot_duty(
        captain_state,

        duty
    )

    officer = screen_pilot_duty(
        officer_state,

        duty
    )

    passed = (
        captain.passed
        and officer.passed
    )

    return {
        "passed":
            passed,

        "status": (

            "PAIR_SCREEN_PASSED"

            if passed

            else "PAIR_SCREEN_FAILED"
        ),

        "captain":
            captain,

        "first_officer":
            officer,

        "dgca_compliance":
            COMPLIANCE_STATUS
    }


# ============================================================
# SECTION 31 - RULE REFERENCE REPORT
# ============================================================

def rules_report(duty_date):

    return {
        "version":
            VERSION,

        "module":
            "dgca_pilot_rules_v58",

        "regulatory_context":
            regulatory_period(
                duty_date
            ),

        "two_pilot_day_limits":
            DAY_LIMITS,

        "night_limits":
            NIGHT_LIMITS,

        "cumulative_limits":

            {
                str(days): {

                    "flight_hours":
                        values[0],

                    "duty_hours":
                        values[1]
                }

                for days, values in
                CUMULATIVE_LIMITS.items()
            },

        "planning_assumptions": {
            "report_minutes":
                REPORT_MINUTES,

            "release_minutes":
                RELEASE_MINUTES,

            "minimum_turnaround_minutes":
                MIN_TURNAROUND_MINUTES,

            "maximum_connection_minutes":
                MAX_CONNECTION_MINUTES,

            "minimum_positioning_connection_minutes":
                MIN_POSITION_CONNECTION_MINUTES,

            "maximum_positioning_connection_minutes":
                MAX_POSITION_CONNECTION_MINUTES,

            "transport_minutes_each_way":
                DEFAULT_TRANSPORT_MINUTES,

            "maximum_consecutive_nights":
                MAX_CONSECUTIVE_NIGHT_DUTIES,

            "night_transition_rest_hours":
                NIGHT_TRANSITION_PLANNING_REST,

            "weekly_rest_at_home_base":
                True,

            "weekly_rest_hours":
                48,

            "enhanced_weekly_rest_hours":
                60,

            "maximum_weekly_rest_interval_hours":
                168,

            "temporary_exemptions_applied":
                False
        },

        "unsupported_operations": [
            "Augmented flight crews",

            "Ultra-long-range operations",

            "Split-duty extensions",

            "Discretionary duty extensions",

            "Training flights",

            "Operator-specific approved variations",

            "Temporary home-base postings"
        ],

        "references":
            REFERENCES,

        "dgca_compliance":
            COMPLIANCE_STATUS
    }


# ============================================================
# SECTION 32 - SELF-TEST HELPERS
# ============================================================

def test_time(value):

    return datetime.fromisoformat(
        value
    ).replace(
        tzinfo=IST
    ).timestamp()


def test_movement(
    fid,

    origin,

    destination,

    departure,

    arrival,

    movement_type="OPERATING",

    fleet="A320_A321",

    origin_timezone="Asia/Kolkata",

    destination_timezone="Asia/Kolkata"
):

    dep = test_time(
        departure
    )

    arr = test_time(
        arrival
    )

    return Movement(
        fid=fid,

        flight_number=fid,

        origin=origin,

        destination=destination,

        departure=dep,

        arrival=arr,

        flight_hours=duration_hours(
            dep,
            arr
        ),

        origin_timezone=origin_timezone,

        destination_timezone=destination_timezone,

        fleet=fleet,

        movement_type=movement_type,

        pilot_count=2
    )


def test_state(
    iga="TEST-PILOT-01",
    start="2026-01-01T00:00:00"
):

    return initialize_pilot_state(
        iga=iga,

        home_base="DEL",

        home_timezone="Asia/Kolkata",

        simulation_start=test_time(
            start
        ),

        allowed_fleets={
            "A320_A321"
        }
    )


def finding_codes(result):

    return {
        finding.code

        for finding in result.findings
    }


# ============================================================
# SECTION 33 - BUILT-IN SELF-TEST
# ============================================================

def run_self_test():

    print(
        "=" * 70
    )

    print(
        "6E CREWSAFE v5.8 "
        "PILOT FDTL SELF-TEST"
    )

    print(
        "=" * 70
    )

    # --------------------------------------------------------
    # TEST 1 - Regulatory period
    # --------------------------------------------------------

    assert regulatory_period(
        "2025-09-01"
    )["historical_period"] == (
        "PHASE_1_TRANSITION"
    )

    assert regulatory_period(
        "2025-11-01"
    )["historical_period"] == (
        "PHASE_2_IMPLEMENTATION"
    )

    assert regulatory_period(
        "2026-01-15"
    )["historical_period"] == (
        "INDIGO_TEMPORARY_EXEMPTION_PERIOD"
    )

    assert not regulatory_period(
        "2026-01-15"
    )["operator_variation_applied"]

    assert regulatory_period(
        "2026-02-11"
    )["historical_period"] == (
        "POST_SPECIFIC_INDIGO_EXEMPTION"
    )

    print(
        "[PASS] Date-specific regulatory context"
    )

    # --------------------------------------------------------
    # TEST 2 - Two-sector base-return duty
    # --------------------------------------------------------

    pilot = test_state()

    first = test_movement(
        "TEST-F1",

        "DEL",
        "BOM",

        "2026-01-01T08:00:00",

        "2026-01-01T10:00:00"
    )

    second = test_movement(
        "TEST-F2",

        "BOM",
        "DEL",

        "2026-01-01T11:00:00",

        "2026-01-01T13:00:00"
    )

    duty = PilotDuty(
        movements=(
            first,
            second
        )
    )

    result = screen_pilot_duty(
        pilot,

        duty
    )

    assert result.passed, result.to_dict()

    assert result.metrics.operating_sectors == 2

    assert result.metrics.flight_hours == 4.0

    assert result.metrics.fdp_hours == 6.0

    assert result.metrics.duty_hours == 6.5

    assert result.calculated_limits[
        "maximum_flight_hours"
    ] == 9.0

    updated = commit_pilot_duty(
        pilot,

        result
    )

    assert updated.location == "DEL"

    assert not pilot.history

    print(
        "[PASS] Connected two-sector base-return duty"
    )

    # --------------------------------------------------------
    # TEST 3 - Outstation overnight layover
    # --------------------------------------------------------

    outward = test_movement(
        "TEST-F3",

        "DEL",
        "BLR",

        "2026-01-02T09:00:00",

        "2026-01-02T11:30:00"
    )

    result = screen_pilot_duty(
        updated,

        PilotDuty(
            movements=(outward,)
        )
    )

    assert result.passed, result.to_dict()

    away = commit_pilot_duty(
        updated,

        result
    )

    assert away.home_base == "DEL"

    assert away.location == "BLR"

    onward = test_movement(
        "TEST-F4",

        "BLR",
        "HYD",

        "2026-01-03T10:00:00",

        "2026-01-03T11:30:00"
    )

    result = screen_pilot_duty(
        away,

        PilotDuty(
            movements=(onward,)
        )
    )

    assert result.passed, result.to_dict()

    print(
        "[PASS] Outstation layover and next-day duty"
    )

    # --------------------------------------------------------
    # TEST 4 - Airport discontinuity
    # --------------------------------------------------------

    teleport = test_movement(
        "TEST-F5",

        "DEL",
        "BOM",

        "2026-01-03T10:00:00",

        "2026-01-03T12:00:00"
    )

    result = screen_pilot_duty(
        away,

        PilotDuty(
            movements=(teleport,)
        )
    )

    assert not result.passed

    assert "PILOT_LOCATION_DISCONTINUITY" in (
        finding_codes(result)
    )

    print(
        "[PASS] Airport discontinuity rejected"
    )

    # --------------------------------------------------------
    # TEST 5 - Valid night duty
    # --------------------------------------------------------

    night_state = test_state()

    night_first = test_movement(
        "NIGHT-1",

        "DEL",
        "BOM",

        "2026-01-02T02:00:00",

        "2026-01-02T04:00:00"
    )

    night_second = test_movement(
        "NIGHT-2",

        "BOM",
        "DEL",

        "2026-01-02T05:00:00",

        "2026-01-02T07:00:00"
    )

    result = screen_pilot_duty(
        night_state,

        PilotDuty(
            movements=(
                night_first,

                night_second
            )
        )
    )

    assert result.passed, result.to_dict()

    assert result.calculated_limits[
        "night_duty"
    ]

    assert result.calculated_limits[
        "maximum_fdp_hours"
    ] == 10.0

    assert result.metrics.operating_sectors == 2

    print(
        "[PASS] Valid night operation permitted"
    )

    # --------------------------------------------------------
    # TEST 6 - Excessive night landings
    # --------------------------------------------------------

    third = test_movement(
        "NIGHT-3",

        "DEL",
        "JAI",

        "2026-01-02T08:00:00",

        "2026-01-02T09:00:00"
    )

    result = screen_pilot_duty(
        night_state,

        PilotDuty(
            movements=(
                night_first,

                night_second,

                third
            )
        )
    )

    assert not result.passed

    assert "OPERATING_SECTOR_LIMIT_EXCEEDED" in (
        finding_codes(result)
    )

    print(
        "[PASS] Excessive night landings rejected"
    )

    # --------------------------------------------------------
    # TEST 7 - WOCL calculation
    # --------------------------------------------------------

    wocl = wocl_exposure_hours(
        test_time(
            "2026-01-02T01:00:00"
        ),

        test_time(
            "2026-01-02T07:00:00"
        ),

        "Asia/Kolkata"
    )

    assert wocl == 4.0

    reduction = wocl_reduction_hours(
        test_time(
            "2026-01-02T03:00:00"
        ),

        test_time(
            "2026-01-02T08:00:00"
        ),

        "Asia/Kolkata"
    )

    assert reduction == 2.0

    print(
        "[PASS] WOCL exposure and reference reduction"
    )

    # --------------------------------------------------------
    # TEST 8 - Excessive flight time
    # --------------------------------------------------------

    long_flight = test_movement(
        "LONG-FLIGHT",

        "DEL",
        "BOM",

        "2026-01-02T07:30:00",

        "2026-01-02T18:30:00"
    )

    result = screen_pilot_duty(
        test_state(),

        PilotDuty(
            movements=(long_flight,)
        )
    )

    assert not result.passed

    assert "FLIGHT_TIME_LIMIT_EXCEEDED" in (
        finding_codes(result)
    )

    print(
        "[PASS] Excessive flight time rejected"
    )

    # --------------------------------------------------------
    # TEST 9 - Insufficient rest
    # --------------------------------------------------------

    early_next = test_movement(
        "EARLY-NEXT",

        "DEL",
        "PNQ",

        "2026-01-01T21:00:00",

        "2026-01-01T23:00:00"
    )

    result = screen_pilot_duty(
        updated,

        PilotDuty(
            movements=(early_next,)
        )
    )

    assert not result.passed

    assert "INSUFFICIENT_REST" in (
        finding_codes(result)
    )

    print(
        "[PASS] Insufficient rest rejected"
    )

    # --------------------------------------------------------
    # TEST 10 - Pre-duty positioning
    # --------------------------------------------------------

    pre = test_movement(
        "POSITION-BEFORE",

        "DEL",
        "BOM",

        "2026-01-02T08:00:00",

        "2026-01-02T10:00:00",

        movement_type="POSITIONING"
    )

    operate = test_movement(
        "OPERATE-AFTER",

        "BOM",
        "DEL",

        "2026-01-02T11:00:00",

        "2026-01-02T13:00:00"
    )

    result = screen_pilot_duty(
        test_state(),

        PilotDuty(
            movements=(
                pre,

                operate
            )
        )
    )

    assert result.passed, result.to_dict()

    assert result.metrics.flight_hours == 2.0

    assert result.metrics.fdp_hours == 6.0

    assert result.metrics.positioning_sectors == 1

    assert result.metrics.operating_sectors == 1

    print(
        "[PASS] Pre-duty deadheading accounting"
    )

    # --------------------------------------------------------
    # TEST 11 - Post-duty positioning
    # --------------------------------------------------------

    operate_first = test_movement(
        "OPERATE-FIRST",

        "DEL",
        "BOM",

        "2026-01-02T08:00:00",

        "2026-01-02T10:00:00"
    )

    post = test_movement(
        "POSITION-AFTER",

        "BOM",
        "DEL",

        "2026-01-02T11:00:00",

        "2026-01-02T13:00:00",

        movement_type="POSITIONING"
    )

    result = screen_pilot_duty(
        test_state(),

        PilotDuty(
            movements=(
                operate_first,

                post
            )
        )
    )

    assert result.passed, result.to_dict()

    assert result.metrics.fdp_hours == 3.0

    assert result.metrics.duty_hours == 6.5

    assert result.metrics.flight_hours == 2.0

    print(
        "[PASS] Post-duty deadheading accounting"
    )

    # --------------------------------------------------------
    # TEST 12 - Standalone positioning
    # --------------------------------------------------------

    result = screen_pilot_duty(
        test_state(),

        PilotDuty(
            movements=(pre,)
        )
    )

    assert result.passed, result.to_dict()

    assert result.metrics.flight_hours == 0

    assert result.metrics.fdp_hours == 0

    assert result.metrics.operating_sectors == 0

    assert result.metrics.positioning_sectors == 1

    assert result.next_state.location == "BOM"

    print(
        "[PASS] Standalone positioning duty"
    )

    # --------------------------------------------------------
    # TEST 13 - Airport standby
    # --------------------------------------------------------

    airport_standby = Standby(
        airport="DEL",

        timezone_name="Asia/Kolkata",

        start=test_time(
            "2026-01-02T08:00:00"
        ),

        end=test_time(
            "2026-01-02T12:00:00"
        ),

        location_type="AIRPORT"
    )

    result = screen_pilot_duty(
        test_state(),

        PilotDuty(
            standby=airport_standby
        )
    )

    assert result.passed, result.to_dict()

    assert result.metrics.duty_hours == 4.0

    assert result.metrics.flight_hours == 0

    assert result.calculated_limits[
        "standby_accounting"
    ][
        "baseline_cumulative_credit_hours"
    ] == 4.0

    print(
        "[PASS] Airport standby"
    )

    # --------------------------------------------------------
    # TEST 14 - Home standby
    # --------------------------------------------------------

    home_standby = Standby(
        airport="DEL",

        timezone_name="Asia/Kolkata",

        start=test_time(
            "2026-01-02T09:00:00"
        ),

        end=test_time(
            "2026-01-02T17:00:00"
        ),

        location_type="HOME"
    )

    credit = standby_credit(
        home_standby,

        activated=False
    )

    assert credit[
        "baseline_cumulative_credit_hours"
    ] == 2.0

    assert credit[
        "planning_duty_credit_hours"
    ] == 8.0

    print(
        "[PASS] Home standby accounting"
    )

    # --------------------------------------------------------
    # TEST 15 - Local-night rest
    # --------------------------------------------------------

    nights = count_local_nights(
        test_time(
            "2026-01-01T21:00:00"
        ),

        test_time(
            "2026-01-03T09:00:00"
        ),

        "Asia/Kolkata"
    )

    assert nights == 2

    print(
        "[PASS] Local-night rest calculation"
    )

    # --------------------------------------------------------
    # TEST 16 - Weekly rest reset
    # --------------------------------------------------------

    after_weekly_rest = test_movement(
        "WEEKLY-RETURN",

        "DEL",
        "BOM",

        "2026-01-04T09:00:00",

        "2026-01-04T11:00:00"
    )

    result = screen_pilot_duty(
        updated,

        PilotDuty(
            movements=(after_weekly_rest,)
        )
    )

    assert result.passed, result.to_dict()

    assert result.rest_analysis[
        "weekly_rest_reset"
    ]

    print(
        "[PASS] Weekly rest reset at home base"
    )

    # --------------------------------------------------------
    # TEST 17 - Two consecutive nights allowed;
    # a third night rejected by planning policy
    # --------------------------------------------------------

    night_pilot = test_state()

    for day_number in (2, 3, 4):

        movement_a = test_movement(
            f"CN-{day_number}-A",

            "DEL",
            "BOM",

            f"2026-01-{day_number:02d}T02:00:00",

            f"2026-01-{day_number:02d}T04:00:00"
        )

        movement_b = test_movement(
            f"CN-{day_number}-B",

            "BOM",
            "DEL",

            f"2026-01-{day_number:02d}T05:00:00",

            f"2026-01-{day_number:02d}T07:00:00"
        )

        result = screen_pilot_duty(
            night_pilot,

            PilotDuty(
                movements=(
                    movement_a,

                    movement_b
                )
            )
        )

        # In this case the rolling 24-hour
        # restriction can also be relevant.
        # Test the consecutive-night rule directly.

        metrics = calculate_duty_metrics(
            PilotDuty(
                movements=(
                    movement_a,

                    movement_b
                )
            )
        )

        if day_number < 4:

            night_info = classify_night(
                metrics,

                night_pilot.acclimatization,

                night_pilot.home_timezone
            )

            direct_findings = []

            check_consecutive_nights(
                night_pilot,

                metrics,

                night_info,

                direct_findings
            )

            assert not direct_findings

            # Isolated fixture for testing this rule.
            # This is not an optimizer commit.
            record = HistoryRecord(
                metrics=metrics,

                night_duty=True,

                night_fdp=True,

                night_dates=night_info[
                    "night_dates"
                ],

                reference_timezone=(
                    "Asia/Kolkata"
                ),

                maximum_timezone_difference=0.0
            )

            night_pilot = create_next_state(
                night_pilot,

                record,

                night_pilot.acclimatization,

                night_pilot.last_weekly_rest_end
            )

        else:

            assert (
                "CONSECUTIVE_NIGHT_LIMIT_EXCEEDED"

                in finding_codes(result)
            )

    print(
        "[PASS] Consecutive night planning limit"
    )

    # --------------------------------------------------------
    # TEST 18 - Fleet qualification
    # --------------------------------------------------------

    wrong_fleet = test_movement(
        "WRONG-FLEET",

        "DEL",
        "BOM",

        "2026-01-02T08:00:00",

        "2026-01-02T10:00:00",

        fleet="ATR72"
    )

    result = screen_pilot_duty(
        test_state(),

        PilotDuty(
            movements=(wrong_fleet,)
        )
    )

    assert "FLEET_QUALIFICATION_NOT_ESTABLISHED" in (
        finding_codes(result)
    )

    print(
        "[PASS] Fleet qualification constraint"
    )

    # --------------------------------------------------------
    # TEST 19 - Duplicate flight assignment
    # --------------------------------------------------------

    result = screen_pilot_duty(
        updated,

        duty
    )

    assert not result.passed

    assert "DUPLICATE_EMPLOYEE_FLIGHT_ASSIGNMENT" in (
        finding_codes(result)
    )

    print(
        "[PASS] Duplicate assignment prevention"
    )

    # --------------------------------------------------------
    # TEST 20 - Cockpit pairing
    # --------------------------------------------------------

    captain = test_state(
        "TEST-CAPTAIN"
    )

    officer = test_state(
        "TEST-OFFICER"
    )

    pair = screen_cockpit_pair(
        captain,

        officer,

        duty
    )

    assert pair["passed"]

    invalid_pair = screen_cockpit_pair(
        captain,

        captain,

        duty
    )

    assert not invalid_pair["passed"]

    print(
        "[PASS] Independent cockpit pair screening"
    )

    # --------------------------------------------------------
    # TEST 21 - Stale result protection
    # --------------------------------------------------------

    original = test_state()

    decision = screen_pilot_duty(
        original,

        duty
    )

    assert decision.passed

    committed = commit_pilot_duty(
        original,

        decision
    )

    stale_rejected = False

    try:

        commit_pilot_duty(
            committed,

            decision
        )

    except RuntimeError:

        stale_rejected = True

    assert stale_rejected

    print(
        "[PASS] Stale screening result prevention"
    )

    # --------------------------------------------------------
    # TEST 22 - Timezone recovery
    # --------------------------------------------------------

    assert home_recovery_requirement(
        2.5
    ) == (0.0, 0)

    assert home_recovery_requirement(
        5.0
    ) == (36.0, 2)

    assert home_recovery_requirement(
        8.0
    ) == (72.0, 3)

    print(
        "[PASS] Return-to-home timezone recovery"
    )

    # --------------------------------------------------------
    # TEST 23 - Cumulative limits
    # --------------------------------------------------------

    cumulative_state = test_state()

    # Isolated history fixture totaling 34 flight
    # hours before the proposed operating duty.
    # The purpose is to test cumulative arithmetic.

    fixture = []

    for day_number in range(1, 6):

        hours = (
            6.0
            if day_number == 5
            else 7.0
        )

        departure = test_time(
            f"2026-01-{day_number:02d}T08:00:00"
        )

        arrival = (
            departure
            + hours * HOUR
        )

        movement = Movement(
            fid=f"CUM-{day_number}",

            flight_number=f"CUM-{day_number}",

            origin="DEL",

            destination="BOM",

            departure=departure,

            arrival=arrival,

            flight_hours=hours,

            origin_timezone="Asia/Kolkata",

            destination_timezone="Asia/Kolkata",

            fleet="A320_A321"
        )

        metrics = calculate_duty_metrics(
            PilotDuty(
                movements=(movement,)
            )
        )

        fixture.append(
            HistoryRecord(
                metrics=metrics,

                night_duty=False,

                night_fdp=False,

                night_dates=(),

                reference_timezone=(
                    "Asia/Kolkata"
                ),

                maximum_timezone_difference=0.0
            )
        )

    from dataclasses import replace

    cumulative_state = replace(
        cumulative_state,

        history=tuple(fixture)
    )

    candidate = test_movement(
        "CUM-CANDIDATE",

        "DEL",
        "BOM",

        "2026-01-06T08:00:00",

        "2026-01-06T10:00:00"
    )

    candidate_metrics = calculate_duty_metrics(
        PilotDuty(
            movements=(candidate,)
        )
    )

    findings = []

    cumulative = check_cumulative_limits(
        cumulative_state,

        candidate_metrics,

        findings
    )

    assert cumulative["7"][
        "flight_hours"
    ] == 36.0

    assert any(

        finding.code
        == "CUMULATIVE_FLIGHT_7D_EXCEEDED"

        for finding in findings
    )

    print(
        "[PASS] Rolling cumulative flight-hour limit"
    )

    # --------------------------------------------------------
    # TEST 24 - Rolling 24-hour duty limits
    # --------------------------------------------------------

    previous = test_movement(
        "ROLLING-OLD",

        "DEL",
        "BOM",

        "2026-01-02T08:00:00",

        "2026-01-02T16:00:00"
    )

    following = test_movement(
        "ROLLING-NEW",

        "BOM",
        "DEL",

        "2026-01-03T05:30:00",

        "2026-01-03T09:30:00"
    )

    first_metrics = calculate_duty_metrics(
        PilotDuty(
            movements=(previous,)
        )
    )

    next_metrics = calculate_duty_metrics(
        PilotDuty(
            movements=(following,)
        )
    )

    old_record = HistoryRecord(
        metrics=first_metrics,

        night_duty=False,

        night_fdp=False,

        night_dates=(),

        reference_timezone="Asia/Kolkata",

        maximum_timezone_difference=0
    )

    new_record = HistoryRecord(
        metrics=next_metrics,

        night_duty=True,

        night_fdp=True,

        night_dates=("2026-01-03",),

        reference_timezone="Asia/Kolkata",

        maximum_timezone_difference=0
    )

    rolling_state = replace(
        test_state(),

        history=(old_record,)
    )

    findings = []

    check_rolling_24_hours(
        rolling_state,

        new_record,

        findings
    )

    assert any(

        finding.code.startswith(
            "ROLLING_24H_"
        )

        for finding in findings
    )

    print(
        "[PASS] Rolling 24-hour screening"
    )

    # --------------------------------------------------------
    # TEST 25 - No unsupported certification
    # --------------------------------------------------------

    final_result = screen_pilot_duty(
        test_state(),

        duty
    )

    assert final_result.passed

    assert final_result.dgca_compliance == (
        "DGCA_COMPLIANCE_NOT_ESTABLISHED"
    )

    print(
        "[PASS] Unsupported certification prevented"
    )

    print(
        "\n" + "=" * 70
    )

    print(
        "ALL CREWSAFE v5.8 PILOT FDTL "
        "SELF-TESTS PASSED"
    )

    print(
        "=" * 70
    )


# ============================================================
# SECTION 34 - DEMONSTRATION
# ============================================================

def run_demo():

    pilot = initialize_pilot_state(
        iga="DEMO-PILOT",

        home_base="DEL",

        home_timezone="Asia/Kolkata",

        simulation_start=test_time(
            "2026-01-01T00:00:00"
        ),

        allowed_fleets={
            "A320_A321"
        }
    )

    movements = (

        test_movement(
            "DEMO-F1",

            "DEL",
            "BOM",

            "2026-01-02T08:00:00",

            "2026-01-02T10:00:00"
        ),

        test_movement(
            "DEMO-F2",

            "BOM",
            "DEL",

            "2026-01-02T11:00:00",

            "2026-01-02T13:00:00"
        )
    )

    result = screen_pilot_duty(
        pilot,

        PilotDuty(
            movements=movements
        )
    )

    print(
        json.dumps(
            result.to_dict(),

            indent=2,

            ensure_ascii=False
        )
    )


# ============================================================
# SECTION 35 - COMMAND LINE ARGUMENTS
# ============================================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description=(
            "6E CrewSafe AI v5.8 "
            "Pilot FDTL Screening Engine"
        )
    )

    parser.add_argument(
        "--self-test",

        action="store_true",

        help=(
            "Run isolated screening tests"
        )
    )

    parser.add_argument(
        "--rules",

        action="store_true",

        help=(
            "Display reference rules"
        )
    )

    parser.add_argument(
        "--date",

        default=date.today().isoformat(),

        help=(
            "Rule context date: YYYY-MM-DD"
        )
    )

    parser.add_argument(
        "--demo",

        action="store_true",

        help=(
            "Run an illustrative pilot duty"
        )
    )

    args = parser.parse_args()

    if args.self_test:

        run_self_test()

    elif args.demo:

        run_demo()

    else:

        try:

            context_date = date.fromisoformat(
                args.date
            )

        except ValueError:

            parser.error(
                "--date must use YYYY-MM-DD"
            )

        print(
            json.dumps(
                rules_report(context_date),

                indent=2,

                ensure_ascii=False
            )
        )


# ============================================================
# END OF DGCA PILOT FDTL SCREENING MODULE v5.8
# ============================================================
