
# ============================================================
# 6E CREWSAFE AI - VERSION 5.8
# FILE 4: CABIN CREW FDTL SCREENING ENGINE
# ============================================================
#
# Regulatory baseline:
# DGCA CAR Section 7, Series J, Part I
# Issue IV, dated 3 August 2018
# Effective: 1 November 2018
#
# Scope:
#   Senior Cabin Attendants
#   Ordinary Cabin Attendants
#   Scheduled non-augmented operations
#
# IMPORTANT:
# Academic roster simulation only.
# No actual dispatch authorization or DGCA certification.
#
# Dependencies:
#   dgca_pilot_rules_v58.py
#   payroll_calibration_v58.py
#   tzdata
#
# Python 3.11+
# ============================================================

import argparse
import json
import math

from dataclasses import dataclass, field, asdict
from datetime import date, datetime, timedelta
from typing import Optional


# ============================================================
# SECTION 1 - SHARED UTILITIES
# ============================================================

# Import general utilities only.
# Pilot-specific FDTL limits are NOT imported.

from dgca_pilot_rules_v58 import (
    Movement,
    Standby,
    timestamp,
    finite_number,
    norm,
    iso,
    local_datetime,
    get_zone,
    timezone_difference,
    interval_overlap,
    window_intervals,
    exposure_hours,
    duration_hours,
    Finding,
    movement_from_flight,
    test_time,
    test_movement,
)

from payroll_calibration_v58 import (
    get_monthly_target,
    compare_with_payroll,
)


# ============================================================
# SECTION 2 - CONFIGURATION
# ============================================================

VERSION = "5.8"

HOUR = 3600.0
MINUTE = 60.0
DAY = 86400.0

EPSILON = 0.000001

COMPLIANCE_STATUS = (
    "DGCA_COMPLIANCE_NOT_ESTABLISHED"
)

BASELINE_NAME = (
    "DGCA_CAR_7_J_I_ISSUE_IV_PLANNING_PROXY"
)

CAR_EFFECTIVE_DATE = date(2018, 11, 1)

CAR_URL = (
    "https://www.dgca.gov.in/digigov-portal/"
    "Upload?attachId=3wx22YVUicufhfD%2B"
    "liZZrg%3D%3D&flag=iframeAttachView"
)

DRAFT_URL = (
    "https://www.dgca.gov.in/digigov-portal/"
    "Upload?attachId=il6xIB9QE6ehTbKQ7uUHyQ"
    "%3D%3D&baseLocale=en_US&flag=iframeAttachView"
)


# ============================================================
# SECTION 3 - CABIN CREW REGULATORY REFERENCE LIMITS
# ============================================================

CABIN_FLIGHT_LIMITS = (
    {
        "maximum_flight_hours": 8.0,
        "maximum_fdp_hours": 12.0,
        "maximum_landings": 6,
        "reference": "6.1.1",
    },
    {
        "maximum_flight_hours": 11.0,
        "maximum_fdp_hours": 15.0,
        "maximum_landings": 3,
        "reference": "6.1.2",
    },
    {
        "maximum_flight_hours": 14.0,
        "maximum_fdp_hours": 18.0,
        "maximum_landings": 1,
        "reference": "6.1.3",
    },
)

# CAR 6.2

CUMULATIVE_FLIGHT_LIMITS = {
    7: 40.0,
    28: 115.0,
    90: 300.0,
    365: 1000.0,
}

# CAR 6.3

CUMULATIVE_DUTY_LIMITS = {
    7: 65.0,
    28: 210.0,
}

WEEKLY_REST_HOURS = 36.0

WEEKLY_REST_LOCAL_NIGHTS = 2

WEEKLY_REST_INTERVAL_HOURS = 168.0

AIRPORT_STANDBY_MAX_HOURS = 8.0

HOME_STANDBY_MAX_HOURS = 12.0


# ============================================================
# SECTION 4 - SIMULATION PLANNING ASSUMPTIONS
# ============================================================

# These are conservative simulation parameters.
# They are NOT universally prescribed DGCA values.

REPORT_MINUTES = 60

# CAR paragraph 3.2.1 for scheduled services.

CABIN_POST_FLIGHT_MINUTES = 30

INTERNATIONAL_MEDICAL_RELEASE_MINUTES = 60

RELEASE_MINUTES = 30

MIN_TURNAROUND_MINUTES = 40

MAX_CONNECTION_MINUTES = 180

MIN_POSITION_CONNECTION_MINUTES = 60

MAX_POSITION_CONNECTION_MINUTES = 240

DEFAULT_TRANSPORT_MINUTES = 30

MAX_SUPPORTED_OPERATING_FLIGHT_HOURS = 11.0

MAX_SUPPORTED_OPERATING_FDP_HOURS = 15.0

MAX_PLANNING_TOTAL_DUTY_HOURS = 15.0

MAX_STANDALONE_POSITIONING_HOURS = 12.0

MAX_CONSECUTIVE_NIGHTS = 2

MAX_CONSECUTIVE_NIGHT_PAIRS_PER_WEEK = 1

# Fixed eight-hour planning local-night window.
# Operator-specific approved definition is unknown.

LOCAL_NIGHT_START = 22

LOCAL_NIGHT_END = 30

CABIN_NIGHT_START = 0

CABIN_NIGHT_END = 5

WOCL_START = 2

WOCL_END = 6

# Do not switch away from the home reference
# merely because a new local timezone is encountered.

ACCLIMATIZATION_GROUND_HOURS = 48.0


# ============================================================
# SECTION 5 - GENERAL HELPERS
# ============================================================

def rounded(value):

    if value is None:
        return None

    return round(value, 4)


def crew_category(value):

    value = norm(value)

    if value == "ORDINARY":
        return "ORDINARY"

    if value == "SENIOR":
        return "SENIOR"

    if value == "CABIN ATTENDANT":
        return "ORDINARY"

    if any(
        token in value
        for token in (
            "SENIOR",
            "LEAD",
            "SUPERVISOR",
            "PURSER",
            "CHIEF",
        )
    ):
        return "SENIOR"

    return "OTHER"


def add_finding(
    findings,
    code,
    severity,
    category,
    reference,
    actual=None,
    limit=None,
    detail="",
):

    findings.append(
        Finding(
            code=code,
            severity=severity,
            category=category,
            reference=reference,
            actual=rounded(actual),
            limit=rounded(limit),
            detail=detail,
        )
    )


def finding_codes(result):

    return {
        item.code
        for item in result.findings
    }


# ============================================================
# SECTION 6 - REGULATORY DATE CONTEXT
# ============================================================

def regulatory_period(duty_date):

    if isinstance(duty_date, str):

        duty_date = date.fromisoformat(
            duty_date
        )

    supported = (
        duty_date >= CAR_EFFECTIVE_DATE
    )

    return {
        "duty_date": duty_date.isoformat(),

        "historical_period": (
            "ISSUE_IV_REFERENCE_PERIOD"

            if supported

            else "PRE_ISSUE_IV_REVIEW_REQUIRED"
        ),

        "screening_baseline": BASELINE_NAME,

        "reference_effective_date":
            CAR_EFFECTIVE_DATE.isoformat(),

        "date_supported_by_baseline":
            supported,

        "latest_revision_independently_established":
            False,

        "operator_scheme_verified":
            False,

        "draft_issue_v_applied":
            False,

        "operator_variation_applied":
            False,

        "dgca_compliance":
            COMPLIANCE_STATUS,
    }


# ============================================================
# SECTION 7 - CABIN STANDBY ACCOUNTING
# ============================================================

def cabin_standby_credit(
    standby,
    activated=False,
):

    start = timestamp(
        standby.start
    )

    end = timestamp(
        standby.end
    )

    hours = duration_hours(
        start,
        end,
    )

    location = norm(
        standby.location_type
    )

    if location not in {
        "AIRPORT",
        "HOME",
        "HOTEL",
    }:

        raise ValueError(
            "UNKNOWN_STANDBY_LOCATION"
        )

    if hours <= 0:

        raise ValueError(
            "INVALID_STANDBY_DURATION"
        )

    get_zone(
        standby.timezone_name
    )

    limit = (
        AIRPORT_STANDBY_MAX_HOURS

        if location == "AIRPORT"

        else HOME_STANDBY_MAX_HOURS
    )

    if hours > limit + EPSILON:

        raise ValueError(
            "STANDBY_DURATION_LIMIT_EXCEEDED"
        )

    if location == "AIRPORT":

        baseline_credit = hours

        fdp_reduction = (
            hours if activated else 0.0
        )

        reference = "8.2.2"

    elif not activated:

        baseline_credit = hours * 0.25

        fdp_reduction = 0.0

        reference = "8.2.4"

    elif hours < 6.0:

        baseline_credit = 0.0

        fdp_reduction = 0.0

        reference = "8.2.3a"

    else:

        # The precise operator cumulative
        # accounting is not established.
        # Retain full attendance for planning.

        baseline_credit = None

        fdp_reduction = hours * 0.5

        reference = "8.2.3b"

    return {
        "location_type": location,

        "standby_hours": hours,

        "maximum_standby_hours": limit,

        "baseline_cumulative_credit_hours":
            baseline_credit,

        "baseline_fdp_reduction_hours":
            fdp_reduction,

        "planning_duty_credit_hours":
            hours,

        "activated": activated,

        "reference": reference,
    }


# ============================================================
# SECTION 8 - CABIN DUTY STRUCTURE
# ============================================================

@dataclass(frozen=True)
class CabinDuty:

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

    international_post_flight_medical: bool = False


# ============================================================
# SECTION 9 - COMPUTED CABIN DUTY METRICS
# ============================================================

@dataclass(frozen=True)
class CabinDutyMetrics:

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

    standby_location_type: str

    fleet: str

    movement_ids: tuple

    flight_intervals: tuple

    landing_times: tuple

    timezones: tuple

    inbound_transport_minutes: float

    outbound_transport_minutes: float


# ============================================================
# SECTION 10 - CALCULATE CABIN DUTY METRICS
# ============================================================

def calculate_cabin_duty_metrics(duty):

    if norm(duty.special_operation) != "NONE":

        raise ValueError(
            "SPECIAL_OPERATION_NOT_SUPPORTED"
        )

    movements = tuple(
        duty.movements
    )

    standby = duty.standby

    if not movements and standby is None:

        raise ValueError("EMPTY_DUTY")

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

    operating = []

    positioning = []

    seen = set()

    zones = set()

    previous = None

    # --------------------------------------------------------
    # Validate each movement
    # --------------------------------------------------------

    for movement in movements:

        mode = movement.movement_type

        if mode not in {
            "OPERATING",
            "POSITIONING",
        }:

            raise ValueError(
                "INVALID_MOVEMENT_TYPE"
            )

        if not movement.fid:

            raise ValueError(
                "MISSING_FLIGHT_ID"
            )

        if movement.fid in seen:

            raise ValueError(
                "DUPLICATE_FLIGHT_IN_DUTY"
            )

        seen.add(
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
        ) > 1 / 60:

            raise ValueError(
                "MOVEMENT_DURATION_CONFLICT"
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

        zones.update({
            movement.origin_timezone,
            movement.destination_timezone,
        })

        if previous is not None:

            if previous.destination != movement.origin:

                raise ValueError(
                    "AIRPORT_DISCONTINUITY_IN_DUTY"
                )

            gap = (
                dep - previous.arrival
            ) / MINUTE

            if gap < 0:

                raise ValueError(
                    "OVERLAPPING_MOVEMENTS"
                )

            both_operating = (
                previous.movement_type == "OPERATING"
                and mode == "OPERATING"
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

            if gap < minimum:

                raise ValueError(
                    "TURNAROUND_TOO_SHORT"
                )

            if gap > maximum:

                raise ValueError(
                    "CONNECTION_OUTSIDE_SUPPORTED_DUTY"
                )

        if mode == "OPERATING":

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
    # Calculate report and release
    # --------------------------------------------------------

    standby_hours = 0.0

    standby_location_type = ""

    if movements:

        first = movements[0]

        last = movements[-1]

        standard_report = (
            first.departure
            - REPORT_MINUTES * MINUTE
        )

        post_minutes = RELEASE_MINUTES

        if duty.international_post_flight_medical:

            post_minutes = (
                INTERNATIONAL_MEDICAL_RELEASE_MINUTES
            )

        standard_release = (
            last.arrival
            + post_minutes * MINUTE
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

            credit = cabin_standby_credit(
                standby,
                activated=True,
            )

            standby_hours = credit[
                "standby_hours"
            ]

            standby_location_type = credit[
                "location_type"
            ]

            if norm(standby.airport) != first_origin:

                raise ValueError(
                    "STANDBY_AIRPORT_DISCONTINUITY"
                )

            if timestamp(standby.end) > report:

                raise ValueError(
                    "STANDBY_DUTY_OVERLAP"
                )

            # Avoid leaving a long unexplained gap
            # in an activated standby duty.

            gap = duration_hours(
                timestamp(standby.end),
                report,
            )

            if gap > 2.0:

                raise ValueError(
                    "STANDBY_ACTIVATION_GAP_REVIEW"
                )

            zones.add(
                standby.timezone_name
            )

            # Conservative accounting:
            # count the entire continuous period.

            report = timestamp(
                standby.start
            )

    else:

        credit = cabin_standby_credit(
            standby,
            activated=False,
        )

        standby_hours = credit[
            "standby_hours"
        ]

        standby_location_type = credit[
            "location_type"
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

        zones.add(
            standby.timezone_name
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
        release,
    )

    if duty_hours > 24:

        raise ValueError(
            "DUTY_EXCEEDS_SUPPORTED_DURATION"
        )

    # --------------------------------------------------------
    # Cabin-specific FDP
    #
    # IMPORTANT:
    # Last operating arrival PLUS 30 minutes.
    # This differs from the pilot FDP calculation.
    # --------------------------------------------------------

    if operating:

        fdp_end = (
            operating[-1].arrival
            + CABIN_POST_FLIGHT_MINUTES * MINUTE
        )

        if fdp_end > release:

            raise ValueError(
                "CABIN_FDP_AFTER_RELEASE"
            )

        # Ensure post-operating positioning does
        # not begin before post-flight duties end.

        last_operating = operating[-1]

        for movement in positioning:

            if (
                movement.departure
                >= last_operating.arrival

                and movement.departure
                < fdp_end
            ):

                raise ValueError(
                    "POSITIONING_BEFORE_FDP_COMPLETION"
                )

        fdp_hours = duration_hours(
            report,
            fdp_end,
        )

        duty_type = (

            "MIXED_DUTY"

            if standby is not None or positioning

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

    return CabinDutyMetrics(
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
            item.flight_hours
            for item in operating
        ),

        positioning_hours=sum(
            item.flight_hours
            for item in positioning
        ),

        duty_hours=duty_hours,

        fdp_hours=fdp_hours,

        standby_hours=standby_hours,

        standby_location_type=standby_location_type,

        fleet=next(iter(fleets), ""),

        movement_ids=tuple(
            item.fid
            for item in movements
        ),

        flight_intervals=tuple(
            (
                item.departure,
                item.arrival,
            )
            for item in operating
        ),

        landing_times=tuple(
            item.arrival
            for item in operating
        ),

        timezones=tuple(sorted(zones)),

        inbound_transport_minutes=inbound,

        outbound_transport_minutes=outbound,
    )


# ============================================================
# SECTION 11 - ACCLIMATIZATION STATE
# ============================================================

@dataclass(frozen=True)
class CabinAcclimatization:

    timezone_name: str

    reference_since: float

    away_from_home_since: Optional[float] = None

    evidence: str = (
        "SIMULATED_ACCLIMATIZATION"
    )


# ============================================================
# SECTION 12 - CABIN HISTORY RECORD
# ============================================================

@dataclass(frozen=True)
class CabinHistoryRecord:

    metrics: CabinDutyMetrics

    night_duty: bool

    night_fdp: bool

    night_dates: tuple

    reference_timezone: str

    maximum_timezone_difference: float

    wocl_hours: float


# ============================================================
# SECTION 13 - PERSISTENT CABIN CREW STATE
# ============================================================

@dataclass(frozen=True)
class CabinState:

    iga: str

    category: str

    home_base: str

    home_timezone: str

    location: str

    available_from: float

    allowed_fleets: frozenset

    last_weekly_rest_end: float

    acclimatization: CabinAcclimatization

    history: tuple = ()

    rotation_timezone_difference: float = 0.0

    pending_home_rest_hours: float = 0.0

    pending_home_rest_nights: int = 0

    used_flight_ids: frozenset = frozenset()

    initialization_provenance: str = (
        "INITIAL_HOME_AND_REST_ASSUMED"
    )


def initialize_cabin_state(
    iga,
    home_base,
    home_timezone,
    simulation_start,
    allowed_fleets,
    designation="Cabin Attendant",
):

    start = timestamp(
        simulation_start
    )

    get_zone(
        home_timezone
    )

    iga = norm(iga)

    home_base = norm(
        home_base
    )

    category = crew_category(
        designation
    )

    if not iga or not home_base:

        raise ValueError(
            "MISSING_CREW_IDENTITY_OR_HOME_BASE"
        )

    if category not in {
        "SENIOR",
        "ORDINARY",
    }:

        raise ValueError(
            "UNKNOWN_CABIN_CREW_CATEGORY"
        )

    fleets = frozenset(
        norm(value)
        for value in allowed_fleets
        if norm(value)
    )

    if not fleets:

        raise ValueError(
            "NO_ESTABLISHED_AIRCRAFT_FAMILY"
        )

    return CabinState(
        iga=iga,

        category=category,

        home_base=home_base,

        home_timezone=home_timezone,

        location=home_base,

        available_from=start,

        allowed_fleets=fleets,

        last_weekly_rest_end=start,

        acclimatization=CabinAcclimatization(
            timezone_name=home_timezone,

            reference_since=start,
        ),
    )


# ============================================================
# SECTION 14 - SCREENING RESULT
# ============================================================

@dataclass
class CabinScreeningResult:

    status: str

    findings: list = field(
        default_factory=list
    )

    metrics: Optional[CabinDutyMetrics] = None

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

    payroll_analysis: dict = field(
        default_factory=dict
    )

    next_state: Optional[CabinState] = field(
        default=None,
        repr=False,
    )

    prior_state: Optional[CabinState] = field(
        default=None,
        repr=False,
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
                asdict(item)
                for item in self.findings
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
                self.cumulative_analysis,

            "payroll_analysis":
                self.payroll_analysis,
        }


# ============================================================
# SECTION 15 - TIMEZONE EXPOSURE
# ============================================================

def maximum_timezone_difference(
    metrics,
    reference_timezone,
):

    return max(
        (
            timezone_difference(
                reference_timezone,
                zone,
                point,
            )

            for zone in metrics.timezones

            for point in (
                metrics.report,
                metrics.release,
            )
        ),
        default=0.0,
    )


def resolve_acclimatization(
    state,
    metrics,
):

    previous = state.acclimatization

    difference = (
        maximum_timezone_difference(
            metrics,
            state.home_timezone,
        )
    )

    # Home reference is retained for duties
    # within three timezone hours.

    if difference <= 3.0:

        return CabinAcclimatization(
            timezone_name=state.home_timezone,

            reference_since=metrics.report,

            away_from_home_since=(
                previous.away_from_home_since
            ),
        )

    away_since = (
        previous.away_from_home_since
    )

    if away_since is None:

        away_since = metrics.report

    previous_release = (

        state.history[-1].metrics.release

        if state.history

        else None
    )

    stable_ground_hours = (

        duration_hours(
            previous_release,
            metrics.report,
        )

        if previous_release is not None

        else 0.0
    )

    if (
        state.location != state.home_base

        and stable_ground_hours
            >= ACCLIMATIZATION_GROUND_HOURS
    ):

        return CabinAcclimatization(
            timezone_name=metrics.origin_timezone,

            reference_since=metrics.report,

            away_from_home_since=away_since,
        )

    return CabinAcclimatization(
        timezone_name=previous.timezone_name,

        reference_since=previous.reference_since,

        away_from_home_since=away_since,
    )


# ============================================================
# SECTION 16 - NIGHT AND WOCL ANALYSIS
# ============================================================

def cabin_wocl_reduction(
    report,
    fdp_end,
    zone_name,
):

    if fdp_end is None:
        return 0.0

    exposure = exposure_hours(
        report,
        fdp_end,
        zone_name,
        WOCL_START,
        WOCL_END,
    )

    local_report = local_datetime(
        report,
        zone_name,
    )

    if 2 <= local_report.hour < 6:

        return min(
            exposure,
            2.0,
        )

    return exposure * 0.5


def classify_cabin_night(
    metrics,
    acclimatization,
    home_timezone,
):

    # Additional local airport zones are
    # screened conservatively.
    #
    # This is a planning safeguard, not a claim
    # that the CAR requires every zone to be used.

    zones = sorted(
        set(metrics.timezones)
        | {
            home_timezone,

            acclimatization.timezone_name,
        }
    )

    details = {}

    night_dates = set()

    for zone in zones:

        night_hours = exposure_hours(
            metrics.report,
            metrics.release,
            zone,
            CABIN_NIGHT_START,
            CABIN_NIGHT_END,
        )

        fdp_night_hours = 0.0

        wocl = 0.0

        reduction = 0.0

        if metrics.fdp_end is not None:

            fdp_night_hours = exposure_hours(
                metrics.report,
                metrics.fdp_end,
                zone,
                CABIN_NIGHT_START,
                CABIN_NIGHT_END,
            )

            wocl = exposure_hours(
                metrics.report,
                metrics.fdp_end,
                zone,
                WOCL_START,
                WOCL_END,
            )

            reduction = cabin_wocl_reduction(
                metrics.report,
                metrics.fdp_end,
                zone,
            )

            for _, start, end in window_intervals(
                metrics.report,
                metrics.fdp_end,
                zone,
                CABIN_NIGHT_START,
                CABIN_NIGHT_END,
            ):

                left = max(
                    start,
                    metrics.report,
                )

                right = min(
                    end,
                    metrics.fdp_end,
                )

                midpoint = (
                    left + right
                ) / 2

                # Stable home-calendar tracking.

                night_dates.add(
                    local_datetime(
                        midpoint,
                        home_timezone,
                    ).date().isoformat()
                )

        details[zone] = {
            "night_hours":
                rounded(night_hours),

            "fdp_night_hours":
                rounded(fdp_night_hours),

            "wocl_hours":
                rounded(wocl),

            "wocl_reduction_hours":
                rounded(reduction),
        }

    return {
        "night_duty": any(
            item["night_hours"] > 0
            for item in details.values()
        ),

        "night_fdp": any(
            item["fdp_night_hours"] > 0
            for item in details.values()
        ),

        "maximum_wocl_hours": max(
            (
                item["wocl_hours"]
                for item in details.values()
            ),
            default=0.0,
        ),

        "maximum_wocl_reduction_hours": max(
            (
                item["wocl_reduction_hours"]
                for item in details.values()
            ),
            default=0.0,
        ),

        "night_dates":
            tuple(sorted(night_dates)),

        "timezone_exposures":
            details,
    }


# ============================================================
# SECTION 17 - APPLICABLE CABIN DUTY LIMITS
# ============================================================

def flight_limit_band(flight_hours):

    for band in CABIN_FLIGHT_LIMITS:

        if (
            flight_hours
            <= band["maximum_flight_hours"]
            + EPSILON
        ):

            return band.copy()

    return {
        "maximum_flight_hours": None,

        "maximum_fdp_hours": 22.0,

        "maximum_landings": 1,

        "reference": "6.1.4_ULR",
    }


def cabin_duty_limits(
    metrics,
    night_information,
):

    if metrics.operating_sectors == 0:

        maximum_duty = (
            MAX_STANDALONE_POSITIONING_HOURS
        )

        if metrics.duty_type == "STANDBY_DUTY":

            maximum_duty = (

                AIRPORT_STANDBY_MAX_HOURS

                if metrics.standby_location_type
                    == "AIRPORT"

                else HOME_STANDBY_MAX_HOURS
            )

        return {
            "maximum_flight_hours": 0.0,

            "maximum_fdp_hours": 0.0,

            "maximum_landings": 0,

            "maximum_duty_hours":
                maximum_duty,

            "wocl_reduction_hours": 0.0,

            "reference":
                "NON_OPERATING_PLANNING_POLICY",

            "augmentation_review_required":
                False,
        }

    limits = flight_limit_band(
        metrics.flight_hours
    )

    reduction = night_information[
        "maximum_wocl_reduction_hours"
    ]

    limits["unadjusted_fdp_hours"] = (
        limits["maximum_fdp_hours"]
    )

    limits["maximum_fdp_hours"] = (
        limits["maximum_fdp_hours"]
        - reduction
    )

    limits["wocl_reduction_hours"] = (
        reduction
    )

    limits["maximum_duty_hours"] = (
        MAX_PLANNING_TOTAL_DUTY_HOURS
    )

    limits["augmentation_review_required"] = (

        metrics.flight_hours
        > MAX_SUPPORTED_OPERATING_FLIGHT_HOURS

        or metrics.fdp_hours
        > MAX_SUPPORTED_OPERATING_FDP_HOURS
    )

    return limits


# ============================================================
# SECTION 18 - INDIVIDUAL CABIN DUTY SCREEN
# ============================================================

def check_individual_limits(
    metrics,
    limits,
    findings,
):

    if limits["augmentation_review_required"]:

        add_finding(
            findings,

            "AUGMENTATION_OR_ULR_REVIEW_REQUIRED",

            "REVIEW",

            "SUPPORTED_OPERATION",

            "CAR_7.6",

            detail=(
                "Non-augmented simulation does not "
                "support this flight time or FDP."
            ),
        )

    checks = (
        (
            "CABIN_FLIGHT_TIME_LIMIT_EXCEEDED",

            metrics.flight_hours,

            limits["maximum_flight_hours"],

            "FLIGHT_TIME",
        ),
        (
            "CABIN_FDP_LIMIT_EXCEEDED",

            metrics.fdp_hours,

            limits["maximum_fdp_hours"],

            "FDP",
        ),
        (
            "CABIN_LANDING_LIMIT_EXCEEDED",

            metrics.operating_sectors,

            limits["maximum_landings"],

            "SECTORS",
        ),
        (
            "CABIN_TOTAL_DUTY_LIMIT_EXCEEDED",

            metrics.duty_hours,

            limits["maximum_duty_hours"],

            "DUTY_TIME",
        ),
    )

    for code, actual, limit, category in checks:

        if limit is None:
            continue

        if actual > limit + EPSILON:

            reference = limits["reference"]

            if category == "DUTY_TIME":

                reference = (
                    "CONSERVATIVE_PLANNING_POLICY"
                )

            add_finding(
                findings,

                code,

                "BLOCK",

                category,

                reference,

                actual,

                limit,
            )


# ============================================================
# SECTION 19 - LOCAL NIGHT REST CALCULATION
# ============================================================

def count_cabin_local_nights(
    rest_start,
    rest_end,
    timezone_name,
):

    if rest_end <= rest_start:
        return 0

    count = 0

    for _, left, right in window_intervals(
        rest_start,
        rest_end,
        timezone_name,
        LOCAL_NIGHT_START,
        LOCAL_NIGHT_END,
    ):

        # Require the complete planning local-night
        # window and at least eight elapsed hours.

        if (
            rest_start <= left + EPSILON

            and rest_end >= right - EPSILON

            and right - left >= 8 * HOUR
        ):

            count += 1

    return count


# ============================================================
# SECTION 20 - MINIMUM REST REQUIREMENTS
# ============================================================

def minimum_cabin_rest(previous_record):

    previous = (
        previous_record.metrics
    )

    crossing = (
        previous_record
        .maximum_timezone_difference
    )

    if crossing >= 7.0:

        timezone_floor = 36.0

    elif crossing >= 3.0:

        timezone_floor = 14.0

    else:

        timezone_floor = 12.0

    required = max(
        previous.duty_hours,
        timezone_floor,
        12.0,
    )

    baseline_standby_rest = None

    if previous.duty_type == "STANDBY_DUTY":

        baseline_standby_rest = (

            12.0

            if previous.standby_location_type
                == "AIRPORT"

            else 8.0
        )

    # The simulator deliberately retains at least
    # 12 hours after all standby and positioning.

    return {
        "minimum_rest_hours":
            required,

        "timezone_rest_floor_hours":
            timezone_floor,

        "baseline_unactivated_standby_rest_hours":
            baseline_standby_rest,

        "minimum_local_nights": (
            1 if previous.duty_hours > 18 else 0
        ),
    }


# ============================================================
# SECTION 21 - INTERNATIONAL HOME RECOVERY
# ============================================================

def home_recovery_requirement(
    timezone_difference_hours,
):

    # Conservative policy:
    # apply the longer recovery option even where
    # the WOCL-dependent CAR table may permit less.

    if timezone_difference_hours > 7.0:

        return (
            72.0,
            3,
        )

    if timezone_difference_hours > 3.0:

        return (
            36.0,
            2,
        )

    return (
        0.0,
        0,
    )


# ============================================================
# SECTION 22 - CONSECUTIVE NIGHT OPERATIONS
# ============================================================

def check_consecutive_nights(
    state,
    metrics,
    night_information,
    findings,
):

    if not night_information["night_dates"]:

        return {
            "proposed_night_dates": [],

            "consecutive_night_pairs": 0,
        }

    current_dates = {
        date.fromisoformat(value)

        for value in
        night_information["night_dates"]
    }

    # Conservative eight-calendar-date window
    # to avoid undercounting a 168-hour period.

    cutoff = (
        min(current_dates)
        - timedelta(days=7)
    )

    all_dates = set(
        current_dates
    )

    for record in reversed(state.history):

        if (
            record.metrics.release
            < metrics.report - 8 * DAY
        ):

            break

        for value in record.night_dates:

            day = date.fromisoformat(
                value
            )

            if day >= cutoff:

                all_dates.add(day)

    ordered = sorted(
        all_dates
    )

    consecutive_pairs = []

    for left, right in zip(
        ordered,
        ordered[1:],
    ):

        if right == left + timedelta(days=1):

            consecutive_pairs.append(
                (left, right)
            )

    relevant_pairs = [

        pair

        for pair in consecutive_pairs

        if pair[1] >= cutoff
    ]

    new_pair = any(

        right in current_dates

        or left in current_dates

        for left, right in relevant_pairs
    )

    if (
        new_pair

        and len(relevant_pairs)
            > MAX_CONSECUTIVE_NIGHT_PAIRS_PER_WEEK
    ):

        add_finding(
            findings,

            "CABIN_CONSECUTIVE_NIGHT_FREQUENCY_EXCEEDED",

            "BLOCK",

            "NIGHT_DUTY",

            "CAR_10_PLANNING_PROXY",

            len(relevant_pairs),

            MAX_CONSECUTIVE_NIGHT_PAIRS_PER_WEEK,
        )

    # Do not schedule a third consecutive night.

    for day in current_dates:

        left = day

        right = day

        while (
            left - timedelta(days=1)
            in all_dates
        ):

            left -= timedelta(days=1)

        while (
            right + timedelta(days=1)
            in all_dates
        ):

            right += timedelta(days=1)

        run = (
            right - left
        ).days + 1

        if run > MAX_CONSECUTIVE_NIGHTS:

            add_finding(
                findings,

                "CABIN_CONSECUTIVE_NIGHT_LIMIT_EXCEEDED",

                "BLOCK",

                "NIGHT_DUTY",

                "CAR_10_PLANNING_PROXY",

                run,

                MAX_CONSECUTIVE_NIGHTS,
            )

            break

    return {
        "proposed_night_dates": sorted(
            day.isoformat()
            for day in current_dates
        ),

        "consecutive_night_pairs":
            len(relevant_pairs),

        "exceptional_extensions_applied":
            False,
    }


# ============================================================
# SECTION 23 - REST AND WEEKLY REST
# ============================================================

def check_cabin_rest(
    state,
    metrics,
    findings,
):

    weekly_anchor = (
        state.last_weekly_rest_end
    )

    rest_end = (
        metrics.report

        - metrics.inbound_transport_minutes
        * MINUTE
    )

    weekly_deadline = (
        weekly_anchor
        + WEEKLY_REST_INTERVAL_HOURS * HOUR
    )

    if not state.history:

        rest_start = (
            state.available_from
        )

        available = max(
            0.0,

            duration_hours(
                rest_start,
                rest_end,
            ),
        )

        local_nights = count_cabin_local_nights(
            rest_start,
            rest_end,
            state.home_timezone,
        )

        # Initial pre-dataset rest is assumed.
        # A long initial idle period may renew the
        # weekly anchor while the crew is at home.

        if (
            state.location == state.home_base

            and available >= WEEKLY_REST_HOURS

            and local_nights
                >= WEEKLY_REST_LOCAL_NIGHTS
        ):

            weekly_anchor = rest_end

        elif (
            metrics.release

            + metrics.outbound_transport_minutes
            * MINUTE

            > weekly_deadline
        ):

            add_finding(
                findings,

                "CABIN_WEEKLY_REST_DEADLINE_EXCEEDED",

                "BLOCK",

                "WEEKLY_REST",

                "CAR_7.4",
            )

        return (
            {
                "initial_rest_assumed":
                    True,

                "rest_location":
                    state.location,

                "weekly_rest_reset": (
                    weekly_anchor
                    != state.last_weekly_rest_end
                ),

                "minimum_rest_hours":
                    None,

                "available_rest_hours":
                    None,

                "next_weekly_rest_deadline":
                    iso(
                        weekly_anchor
                        + 168 * HOUR
                    ),
            },

            weekly_anchor,
        )

    previous_record = (
        state.history[-1]
    )

    previous = (
        previous_record.metrics
    )

    rest_start = (
        previous.release

        + previous.outbound_transport_minutes
        * MINUTE
    )

    available = max(
        0.0,

        duration_hours(
            rest_start,
            rest_end,
        ),
    )

    if metrics.report < previous.release:

        add_finding(
            findings,

            "CABIN_DUTY_OVERLAP",

            "BLOCK",

            "CHRONOLOGY",

            "CONTINUITY",
        )

    base_rest = minimum_cabin_rest(
        previous_record
    )

    required = base_rest[
        "minimum_rest_hours"
    ]

    required_nights = base_rest[
        "minimum_local_nights"
    ]

    at_home = (
        state.location == state.home_base
    )

    if at_home:

        required = max(
            required,

            state.pending_home_rest_hours,
        )

        required_nights = max(
            required_nights,

            state.pending_home_rest_nights,
        )

    local_nights = count_cabin_local_nights(
        rest_start,

        rest_end,

        previous.destination_timezone,
    )

    if available + EPSILON < required:

        add_finding(
            findings,

            "CABIN_INSUFFICIENT_REST",

            "BLOCK",

            "REST",

            "CAR_7.1_7.2_7.5_PLANNING",

            available,

            required,
        )

    if local_nights < required_nights:

        add_finding(
            findings,

            "CABIN_INSUFFICIENT_LOCAL_NIGHTS",

            "BLOCK",

            "REST",

            "CAR_7.2_7.5_PLANNING",

            local_nights,

            required_nights,
        )

    # --------------------------------------------------------
    # Weekly-rest calculation
    # --------------------------------------------------------

    weekly_required = WEEKLY_REST_HOURS

    # Conservative simultaneous recovery policy:
    # add half the home-recovery hours when a
    # weekly-rest reset is claimed concurrently.

    if at_home and state.pending_home_rest_hours > 0:

        weekly_required += (
            state.pending_home_rest_hours * 0.5
        )

    weekly_nights = max(
        WEEKLY_REST_LOCAL_NIGHTS,
        required_nights,
    )

    qualifies_as_weekly_rest = (

        at_home

        and available + EPSILON
            >= weekly_required

        and local_nights
            >= weekly_nights
    )

    weekly_reset = False

    if qualifies_as_weekly_rest:

        if rest_start > weekly_deadline + EPSILON:

            add_finding(
                findings,

                "CABIN_WEEKLY_REST_STARTED_TOO_LATE",

                "BLOCK",

                "WEEKLY_REST",

                "CAR_7.4",
            )

        else:

            weekly_anchor = rest_end

            weekly_reset = True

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

                "CABIN_WEEKLY_REST_DEADLINE_EXCEEDED",

                "BLOCK",

                "WEEKLY_REST",

                "CAR_7.4",
            )

    return (
        {
            "initial_rest_assumed":
                False,

            "rest_location":
                state.location,

            "rest_start_utc":
                iso(rest_start),

            "rest_end_utc":
                iso(rest_end),

            "available_rest_hours":
                rounded(available),

            "minimum_rest_hours":
                rounded(required),

            "available_local_nights":
                local_nights,

            "required_local_nights":
                required_nights,

            "weekly_rest_hours_required":
                weekly_required,

            "weekly_rest_reset":
                weekly_reset,

            "next_weekly_rest_deadline":
                iso(
                    weekly_anchor
                    + 168 * HOUR
                ),

            "transport_excluded_from_rest":
                True,
        },

        weekly_anchor,
    )


# ============================================================
# SECTION 24 - CUMULATIVE WORKLOAD SCREENING
# ============================================================

def check_cabin_cumulative_limits(
    state,
    metrics,
    findings,
):

    result = {}

    periods = sorted(
        set(CUMULATIVE_FLIGHT_LIMITS)
        | set(CUMULATIVE_DUTY_LIMITS)
    )

    for days in periods:

        cutoff = (
            metrics.report
            - days * DAY
        )

        flight_total = (
            metrics.flight_hours
        )

        duty_total = (
            metrics.duty_hours
        )

        # Conservative boundary accounting:
        # count complete records intersecting
        # the look-back horizon.

        for record in reversed(state.history):

            if record.metrics.release <= cutoff:

                break

            flight_total += (
                record.metrics.flight_hours
            )

            duty_total += (
                record.metrics.duty_hours
            )

        flight_max = (
            CUMULATIVE_FLIGHT_LIMITS.get(days)
        )

        duty_max = (
            CUMULATIVE_DUTY_LIMITS.get(days)
        )

        result[str(days)] = {
            "flight_hours":
                rounded(flight_total),

            "maximum_flight_hours":
                flight_max,

            "remaining_flight_hours": (

                rounded(flight_max - flight_total)

                if flight_max is not None

                else None
            ),

            "duty_hours":
                rounded(duty_total),

            "maximum_duty_hours":
                duty_max,

            "remaining_duty_hours": (

                rounded(duty_max - duty_total)

                if duty_max is not None

                else None
            ),
        }

        if (
            flight_max is not None

            and flight_total > flight_max + EPSILON
        ):

            add_finding(
                findings,

                f"CABIN_FLIGHT_{days}D_EXCEEDED",

                "BLOCK",

                "CUMULATIVE_FLIGHT_TIME",

                "CAR_6.2_PLANNING",

                flight_total,

                flight_max,
            )

        if (
            duty_max is not None

            and duty_total > duty_max + EPSILON
        ):

            add_finding(
                findings,

                f"CABIN_DUTY_{days}D_EXCEEDED",

                "BLOCK",

                "CUMULATIVE_DUTY_TIME",

                "CAR_6.3_PLANNING",

                duty_total,

                duty_max,
            )

    return result


# ============================================================
# SECTION 25 - ROLLING 24-HOUR SCREENING
# ============================================================

def check_cabin_rolling_24_hours(
    state,
    current_record,
    findings,
):

    current = current_record.metrics

    cutoff = (
        current.report - DAY
    )

    records = []

    for record in reversed(state.history):

        if record.metrics.release <= cutoff:

            break

        records.append(
            record
        )

    records.append(
        current_record
    )

    boundaries = {
        current.report,
        current.release,
    }

    for record in records:

        item = record.metrics

        points = [
            item.report,
            item.release,
            *item.landing_times,
        ]

        if item.fdp_end is not None:

            points.append(
                item.fdp_end
            )

        for start, end in item.flight_intervals:

            points.extend(
                (start, end)
            )

        for point in points:

            for value in (
                point,
                point + DAY,
            ):

                if (
                    current.report
                    <= value
                    <= current.release
                ):

                    boundaries.add(value)

                    if value - 0.001 >= current.report:

                        boundaries.add(
                            value - 0.001
                        )

    maximum_observed = {
        "flight_hours": 0.0,

        "fdp_hours": 0.0,

        "duty_hours": 0.0,

        "landing_count": 0,
    }

    violations = set()

    for end in sorted(boundaries):

        start = end - DAY

        ft = 0.0

        fdp = 0.0

        duty_hours = 0.0

        landings = 0

        applicable_records = []

        for record in records:

            item = record.metrics

            overlap = interval_overlap(
                start,
                end,
                item.report,
                item.release,
            )

            if overlap <= 0:
                continue

            duty_hours += overlap / HOUR

            if item.fdp_end is not None:

                fdp_overlap = interval_overlap(
                    start,
                    end,
                    item.report,
                    item.fdp_end,
                )

                fdp += (
                    fdp_overlap / HOUR
                )

                if fdp_overlap > 0:

                    applicable_records.append(
                        record
                    )

            for left, right in item.flight_intervals:

                ft += (
                    interval_overlap(
                        start,
                        end,
                        left,
                        right,
                    )
                    / HOUR
                )

            landings += sum(

                start < value <= end

                for value in item.landing_times
            )

        maximum_observed["flight_hours"] = max(
            maximum_observed["flight_hours"],
            ft,
        )

        maximum_observed["fdp_hours"] = max(
            maximum_observed["fdp_hours"],
            fdp,
        )

        maximum_observed["duty_hours"] = max(
            maximum_observed["duty_hours"],
            duty_hours,
        )

        maximum_observed["landing_count"] = max(
            maximum_observed["landing_count"],
            landings,
        )

        # For a window intersecting a supported long
        # operating duty, retain its applicable band.
        # This avoids classifying a partial long duty
        # solely from its elapsed flying hours.

        reference_ft = max(
            [ft]
            + [
                record.metrics.flight_hours

                for record in applicable_records
            ]
        )

        band = flight_limit_band(
            reference_ft
        )

        fdp_max = band[
            "maximum_fdp_hours"
        ]

        landing_max = band[
            "maximum_landings"
        ]

        # Conservative WOCL adjustment using
        # the full reference FDP of overlapping duties.

        reduction = max(
            (
                min(
                    record.wocl_hours,
                    2.0,
                )

                for record in applicable_records
            ),

            default=0.0,
        )

        fdp_max -= reduction

        checks = (
            (
                "CABIN_ROLLING_24H_FLIGHT_EXCEEDED",

                ft,

                MAX_SUPPORTED_OPERATING_FLIGHT_HOURS,
            ),
            (
                "CABIN_ROLLING_24H_FDP_EXCEEDED",

                fdp,

                fdp_max,
            ),
            (
                "CABIN_ROLLING_24H_LANDINGS_EXCEEDED",

                landings,

                landing_max,
            ),
            (
                "CABIN_ROLLING_24H_DUTY_EXCEEDED",

                duty_hours,

                MAX_PLANNING_TOTAL_DUTY_HOURS,
            ),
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

                    "CAR_6.1_CONSERVATIVE_PLANNING",

                    actual,

                    limit,
                )

    return {
        key: rounded(value)

        for key, value
        in maximum_observed.items()
    }


# ============================================================
# SECTION 26 - PAYROLL CALIBRATION INTEGRATION
# ============================================================

def payroll_planning_target(
    target,
    capacity_factor=1.0,
):

    if target is None:
        return None

    if (
        target.get("target_status")
        != "VALIDATED_TARGET"
    ):

        return None

    factor = finite_number(
        capacity_factor
    )

    if not 0 <= factor <= 1:

        raise ValueError(
            "CAPACITY_FACTOR_MUST_BE_BETWEEN_0_AND_1"
        )

    result = target.copy()

    original = finite_number(
        target["target_flying_hours"]
    )

    if original < 0:

        raise ValueError(
            "INVALID_PAYROLL_FLYING_HOUR_TARGET"
        )

    result[
        "original_payroll_flying_hours"
    ] = original

    result[
        "capacity_adjusted_flying_hours"
    ] = rounded(
        original * factor
    )

    result[
        "capacity_factor"
    ] = factor

    result[
        "target_type"
    ] = "SOFT_OPTIMIZATION_TARGET"

    return result


def cabin_payroll_progress(
    target,
    actual,
    capacity_factor=1.0,
):

    adjusted = payroll_planning_target(
        target,
        capacity_factor,
    )

    if adjusted is None:

        return {
            "status":
                "NO_VALIDATED_PAYROLL_TARGET"
        }

    comparison = compare_with_payroll(
        target,
        actual,
    )

    achieved = actual.get(
        "flying_hours"
    )

    remaining = None

    if achieved is not None:

        achieved = finite_number(
            achieved
        )

        if achieved < 0:

            raise ValueError(
                "NEGATIVE_ALLOCATED_FLYING_HOURS"
            )

        remaining = rounded(

            adjusted[
                "capacity_adjusted_flying_hours"
            ]

            - achieved
        )

    return {
        "status":
            "PAYROLL_COMPARISON_AVAILABLE",

        "original_payroll_flying_hours":

            adjusted[
                "original_payroll_flying_hours"
            ],

        "adjusted_planning_flying_hours":

            adjusted[
                "capacity_adjusted_flying_hours"
            ],

        "allocated_flying_hours":
            achieved,

        "adjusted_remaining_flying_hours":
            remaining,

        "capacity_factor":
            adjusted["capacity_factor"],

        "original_payroll_comparison":
            comparison,

        "affects_safety_screen":
            False,
    }


# ============================================================
# SECTION 27 - CABIN STATE UPDATE
# ============================================================

def create_next_cabin_state(
    state,
    record,
    acclimatization,
    weekly_anchor,
):

    metrics = record.metrics

    crossing = maximum_timezone_difference(
        metrics,
        state.home_timezone,
    )

    rotation_difference = max(
        state.rotation_timezone_difference,
        crossing,
    )

    pending_hours = 0.0

    pending_nights = 0

    if metrics.final_destination == state.home_base:

        (
            pending_hours,

            pending_nights,

        ) = home_recovery_requirement(
            rotation_difference
        )

        rotation_difference = 0.0

        acclimatization = CabinAcclimatization(
            timezone_name=state.home_timezone,

            reference_since=metrics.release,

            away_from_home_since=None,
        )

    cutoff = (
        metrics.release
        - 366 * DAY
    )

    history = tuple(

        old

        for old in state.history

        if old.metrics.release > cutoff

    ) + (record,)

    return CabinState(
        iga=state.iga,

        category=state.category,

        home_base=state.home_base,

        home_timezone=state.home_timezone,

        location=metrics.final_destination,

        available_from=metrics.release,

        allowed_fleets=state.allowed_fleets,

        last_weekly_rest_end=weekly_anchor,

        acclimatization=acclimatization,

        history=history,

        rotation_timezone_difference=
            rotation_difference,

        pending_home_rest_hours=
            pending_hours,

        pending_home_rest_nights=
            pending_nights,

        used_flight_ids=(

            state.used_flight_ids

            | frozenset(
                metrics.movement_ids
            )
        ),

        initialization_provenance=(
            state.initialization_provenance
        ),
    )


# ============================================================
# SECTION 28 - MAIN CABIN CREW SCREENING FUNCTION
# ============================================================

def screen_cabin_duty(
    state,
    duty,
    payroll_target=None,
    actual_monthly=None,
    capacity_factor=1.0,
):

    findings = []

    try:

        metrics = calculate_cabin_duty_metrics(
            duty
        )

    except (
        ValueError,
        TypeError,
        OverflowError,
        KeyError,
    ) as exc:

        detail = str(exc)

        structural_errors = {
            "DUPLICATE_FLIGHT_IN_DUTY",
            "AIRPORT_DISCONTINUITY_IN_DUTY",
            "OVERLAPPING_MOVEMENTS",
            "TURNAROUND_TOO_SHORT",
            "STANDBY_DURATION_LIMIT_EXCEEDED",
            "STANDBY_DUTY_OVERLAP",
        }

        severity = (

            "BLOCK"

            if detail in structural_errors

            else "REVIEW"
        )

        add_finding(
            findings,

            "CABIN_DUTY_INPUT_INVALID",

            severity,

            "INPUT_VALIDATION",

            "SUPPORTED_MODEL",

            detail=detail,
        )

        return CabinScreeningResult(
            status=(

                "PLANNING_SCREEN_FAILED"

                if severity == "BLOCK"

                else "REVIEW_REQUIRED"
            ),

            findings=findings,

            prior_state=state,
        )

    duty_date = local_datetime(
        metrics.report,

        metrics.origin_timezone,
    ).date()

    context = regulatory_period(
        duty_date
    )

    if not context[
        "date_supported_by_baseline"
    ]:

        add_finding(
            findings,

            "CABIN_HISTORICAL_RULE_REVIEW_REQUIRED",

            "REVIEW",

            "REGULATORY_CONTEXT",

            "ISSUE_IV_EFFECTIVE_DATE",
        )

    # --------------------------------------------------------
    # Persistent location and chronology
    # --------------------------------------------------------

    if state.location != metrics.first_origin:

        add_finding(
            findings,

            "CABIN_LOCATION_DISCONTINUITY",

            "BLOCK",

            "LOCATION",

            "SIMULATION_CONSTRAINT",

            detail=(
                f"Current location: {state.location}; "
                f"required: {metrics.first_origin}"
            ),
        )

    if metrics.report < state.available_from:

        add_finding(
            findings,

            "CABIN_ALREADY_ON_DUTY",

            "BLOCK",

            "CHRONOLOGY",

            "SIMULATION_CONSTRAINT",
        )

    if set(metrics.movement_ids) & state.used_flight_ids:

        add_finding(
            findings,

            "CABIN_DUPLICATE_FLIGHT_ASSIGNMENT",

            "BLOCK",

            "ASSIGNMENT",

            "SIMULATION_CONSTRAINT",
        )

    # Home standby must be at home base.

    if (
        duty.standby is not None

        and norm(duty.standby.location_type)
            == "HOME"

        and norm(duty.standby.airport)
            != state.home_base
    ):

        add_finding(
            findings,

            "HOME_STANDBY_OUTSIDE_HOME_BASE",

            "BLOCK",

            "STANDBY",

            "SIMULATION_CONSTRAINT",
        )

    # --------------------------------------------------------
    # Aircraft qualification
    # --------------------------------------------------------

    if (
        metrics.operating_sectors > 0

        and metrics.fleet
            not in state.allowed_fleets
    ):

        add_finding(
            findings,

            "CABIN_FLEET_QUALIFICATION_NOT_ESTABLISHED",

            "BLOCK",

            "QUALIFICATION",

            "DIRECTORY_PLANNING_CONSTRAINT",
        )

    # --------------------------------------------------------
    # Acclimatization and night exposure
    # --------------------------------------------------------

    acclimatization = resolve_acclimatization(
        state,

        metrics,
    )

    crossing = max(

        maximum_timezone_difference(
            metrics,

            state.home_timezone,
        ),

        maximum_timezone_difference(
            metrics,

            acclimatization.timezone_name,
        ),
    )

    night_information = classify_cabin_night(
        metrics,

        acclimatization,

        state.home_timezone,
    )

    limits = cabin_duty_limits(
        metrics,

        night_information,
    )

    limits["night_duty"] = (
        night_information["night_duty"]
    )

    limits["night_exposure"] = (
        night_information
    )

    limits["acclimatized_timezone"] = (
        acclimatization.timezone_name
    )

    limits["maximum_timezone_difference"] = (
        rounded(crossing)
    )

    check_individual_limits(
        metrics,

        limits,

        findings,
    )

    if duty.standby is not None:

        limits["standby_accounting"] = (
            cabin_standby_credit(
                duty.standby,

                activated=bool(
                    duty.movements
                ),
            )
        )

    limits["consecutive_night_analysis"] = (
        check_consecutive_nights(
            state,

            metrics,

            night_information,

            findings,
        )
    )

    # --------------------------------------------------------
    # Minimum rest and weekly rest
    # --------------------------------------------------------

    (
        rest_analysis,

        weekly_anchor,

    ) = check_cabin_rest(
        state,

        metrics,

        findings,
    )

    # --------------------------------------------------------
    # Cumulative screening
    # --------------------------------------------------------

    current_record = CabinHistoryRecord(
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

        maximum_timezone_difference=
            crossing,

        wocl_hours=(
            night_information[
                "maximum_wocl_hours"
            ]
        ),
    )

    cumulative = (
        check_cabin_cumulative_limits(
            state,

            metrics,

            findings,
        )
    )

    cumulative["24_hours"] = (
        check_cabin_rolling_24_hours(
            state,

            current_record,

            findings,
        )
    )

    # --------------------------------------------------------
    # Optional payroll analysis.
    #
    # Never use payroll shortfalls to override
    # a failed scheduling or rest check.
    # --------------------------------------------------------

    payroll_analysis = {}

    if (
        payroll_target is not None

        and actual_monthly is not None
    ):

        expected_month = local_datetime(
            metrics.report,

            state.home_timezone,

        ).strftime("%Y-%m")

        if (
            norm(payroll_target.get("iga"))
            != state.iga

            or payroll_target.get("month")
            != expected_month

            or norm(
                payroll_target.get("crew_category")
            ) != state.category
        ):

            payroll_analysis = {
                "status":
                    "PAYROLL_TARGET_KEY_MISMATCH"
            }

        else:

            try:

                payroll_analysis = (
                    cabin_payroll_progress(
                        payroll_target,

                        actual_monthly,

                        capacity_factor,
                    )
                )

            except (
                ValueError,
                TypeError,
                KeyError,
            ) as exc:

                payroll_analysis = {
                    "status":
                        "PAYROLL_REVIEW_REQUIRED",

                    "detail":
                        str(exc),
                }

    # --------------------------------------------------------
    # Evidence limitations
    # --------------------------------------------------------

    advisories = (
        (
            "APPROVED_CABIN_OPERATOR_SCHEME_NOT_VERIFIED",

            "REGULATORY_EVIDENCE",

            "CAR_4.1_4.2",
        ),
        (
            "ESTIMATED_CABIN_DUTY_TIMELINE",

            "TIMING_EVIDENCE",

            "SOURCE_DATA",
        ),
        (
            "PRE_DATASET_CABIN_HISTORY_NOT_AUTHENTICATED",

            "HISTORICAL_EVIDENCE",

            "INITIAL_SIMULATION_STATE",
        ),
        (
            "DATE_SPECIFIC_REVISION_NOT_FULLY_VERIFIED",

            "REGULATORY_CONTEXT",

            "ISSUE_IV_BASELINE_PROXY",
        ),
    )

    for code, category, reference in advisories:

        add_finding(
            findings,

            code,

            "ADVISORY",

            category,

            reference,
        )

    if metrics.positioning_sectors > 0:

        add_finding(
            findings,

            "POSITIONING_BOOKING_NOT_AUTHENTICATED",

            "ADVISORY",

            "POSITIONING",

            "SOURCE_DATA",
        )

    if state.location != state.home_base:

        add_finding(
            findings,

            "OUTSTATION_REST_ACCOMMODATION_NOT_VERIFIED",

            "ADVISORY",

            "REST_EVIDENCE",

            "SOURCE_DATA",
        )

    if crossing > 3:

        add_finding(
            findings,

            "CABIN_ACCLIMATIZATION_PLANNING_PROXY",

            "ADVISORY",

            "TIMEZONE",

            "CAR_3.15_7.5",
        )

    # --------------------------------------------------------
    # Final planning decision
    # --------------------------------------------------------

    if any(
        item.severity == "BLOCK"
        for item in findings
    ):

        status = (
            "PLANNING_SCREEN_FAILED"
        )

    elif any(
        item.severity == "REVIEW"
        for item in findings
    ):

        status = (
            "REVIEW_REQUIRED"
        )

    else:

        status = (
            "PLANNING_SCREEN_PASSED"
        )

    next_state = None

    if status == "PLANNING_SCREEN_PASSED":

        next_state = create_next_cabin_state(
            state,

            current_record,

            acclimatization,

            weekly_anchor,
        )

    return CabinScreeningResult(
        status=status,

        findings=findings,

        metrics=metrics,

        regulatory_context=context,

        calculated_limits=limits,

        rest_analysis=rest_analysis,

        cumulative_analysis=cumulative,

        payroll_analysis=payroll_analysis,

        next_state=next_state,

        prior_state=state,
    )


# ============================================================
# SECTION 29 - SAFE CABIN STATE COMMIT
# ============================================================

def commit_cabin_duty(
    state,
    screening_result,
):

    if not screening_result.passed:

        raise RuntimeError(
            "CANNOT_COMMIT_FAILED_CABIN_DUTY"
        )

    if screening_result.prior_state is not state:

        raise RuntimeError(
            "STALE_CABIN_SCREENING_RESULT"
        )

    if screening_result.next_state is None:

        raise RuntimeError(
            "UPDATED_CABIN_STATE_UNAVAILABLE"
        )

    return screening_result.next_state


# ============================================================
# SECTION 30 - COMPLETE CABIN TEAM SCREENING
# ============================================================

def screen_cabin_team(
    senior_states,
    ordinary_states,
    duty,
    required_senior,
    required_ordinary,
):

    senior_states = tuple(
        senior_states
    )

    ordinary_states = tuple(
        ordinary_states
    )

    # The optimizer must supply the required
    # staffing counts from File 2.

    if (
        not isinstance(required_senior, int)

        or not isinstance(required_ordinary, int)

        or required_senior < 0

        or required_ordinary < 0

        or required_senior + required_ordinary == 0
    ):

        return {
            "passed": False,

            "status":
                "INVALID_REQUIRED_TEAM_COUNTS",
        }

    if len(senior_states) != required_senior:

        return {
            "passed": False,

            "status":
                "SENIOR_CABIN_COUNT_MISMATCH",
        }

    if len(ordinary_states) != required_ordinary:

        return {
            "passed": False,

            "status":
                "ORDINARY_CABIN_COUNT_MISMATCH",
        }

    if any(
        state.category != "SENIOR"
        for state in senior_states
    ):

        return {
            "passed": False,

            "status":
                "INVALID_SENIOR_CABIN_DESIGNATION",
        }

    if any(
        state.category != "ORDINARY"
        for state in ordinary_states
    ):

        return {
            "passed": False,

            "status":
                "INVALID_ORDINARY_CABIN_DESIGNATION",
        }

    states = (
        senior_states
        + ordinary_states
    )

    identifiers = [
        state.iga
        for state in states
    ]

    if len(identifiers) != len(set(identifiers)):

        return {
            "passed": False,

            "status":
                "DUPLICATE_CABIN_TEAM_MEMBER",
        }

    results = {

        state.iga: screen_cabin_duty(
            state,
            duty,
        )

        for state in states
    }

    passed = all(
        result.passed

        for result in results.values()
    )

    return {
        "passed": passed,

        "status": (

            "CABIN_TEAM_SCREEN_PASSED"

            if passed

            else "CABIN_TEAM_SCREEN_FAILED"
        ),

        "required_senior":
            required_senior,

        "required_ordinary":
            required_ordinary,

        "total_team_members":
            len(states),

        "member_results":
            results,

        "capacity_reservation_completed":
            False,

        "dgca_compliance":
            COMPLIANCE_STATUS,
    }


# ============================================================
# SECTION 31 - RULE REFERENCE REPORT
# ============================================================

def rules_report(duty_date):

    return {
        "version": VERSION,

        "module":
            "dgca_cabin_rules_v58",

        "regulatory_context":
            regulatory_period(duty_date),

        "flight_time_fdp_landings_table":
            CABIN_FLIGHT_LIMITS,

        "ulr_reference": {
            "flight_time": "Above 14 hours",

            "maximum_fdp_hours": 22,

            "maximum_landings": 1,

            "supported": False,
        },

        "cumulative_flight_limits":
            CUMULATIVE_FLIGHT_LIMITS,

        "cumulative_duty_limits":
            CUMULATIVE_DUTY_LIMITS,

        "weekly_rest": {
            "minimum_hours": WEEKLY_REST_HOURS,

            "minimum_local_nights":
                WEEKLY_REST_LOCAL_NIGHTS,

            "maximum_interval_hours":
                WEEKLY_REST_INTERVAL_HOURS,

            "at_home_base":
                True,
        },

        "standby": {
            "airport_maximum_hours":
                AIRPORT_STANDBY_MAX_HOURS,

            "home_hotel_maximum_hours":
                HOME_STANDBY_MAX_HOURS,

            "unactivated_home_credit_fraction":
                0.25,
        },

        "planning_assumptions": {
            "report_minutes":
                REPORT_MINUTES,

            "cabin_post_flight_minutes":
                CABIN_POST_FLIGHT_MINUTES,

            "minimum_turnaround_minutes":
                MIN_TURNAROUND_MINUTES,

            "transport_minutes_each_way":
                DEFAULT_TRANSPORT_MINUTES,

            "maximum_supported_total_duty_hours":
                MAX_PLANNING_TOTAL_DUTY_HOURS,

            "night_window":
                "00:00-05:00",

            "wocl_window":
                "02:00-06:00",

            "local_night_proxy":
                "22:00-06:00",

            "maximum_consecutive_nights":
                MAX_CONSECUTIVE_NIGHTS,

            "maximum_consecutive_night_pairs":
                MAX_CONSECUTIVE_NIGHT_PAIRS_PER_WEEK,

            "full_standby_credit_for_planning":
                True,

            "capacity_adjusted_payroll_targets":
                True,
        },

        "unsupported_operations": [
            "Augmented cabin crew operations",

            "ULR operations",

            "Split-duty extensions",

            "Unforeseen duty extensions",

            "Reserve notification scheduling",

            "Operator-specific approved variations",
        ],

        "references": {
            "issue_iv":
                CAR_URL,

            "issue_v_draft":
                DRAFT_URL,
        },

        "dgca_compliance":
            COMPLIANCE_STATUS,
    }


# ============================================================
# SECTION 32 - SELF-TEST HELPERS
# ============================================================

def test_state(
    iga="TEST-CABIN-01",
    designation="Cabin Attendant",
    start="2026-01-01T00:00:00",
):

    return initialize_cabin_state(
        iga=iga,

        home_base="DEL",

        home_timezone="Asia/Kolkata",

        simulation_start=test_time(start),

        allowed_fleets={
            "A320_A321"
        },

        designation=designation,
    )


def test_payroll():
    return {
        "iga": "TEST-CABIN-01",

        "month": "2026-01",

        "crew_category": "ORDINARY",

        "target_status": "VALIDATED_TARGET",

        "target_flying_hours": 60.0,

        "target_duty_hours": 90.0,

        "target_deadheads": 2,

        "target_airport_standby": 1,

        "target_home_standby": 1,

        "target_domestic_layover_days": 2,

        "target_international_layovers": 0,
    }


def test_monthly_actual():

    return {
        "flying_hours": 30.0,

        "duty_hours": 50.0,

        "deadheads": 1,

        "airport_standby": 0,

        "home_standby": 0,

        "domestic_layover_days": 1,

        "international_layovers": 0,
    }


# ============================================================
# SECTION 33 - BUILT-IN SELF-TEST
# ============================================================

def run_self_test():

    from dataclasses import replace

    print("=" * 70)

    print(
        "6E CREWSAFE v5.8 CABIN CREW FDTL SELF-TEST"
    )

    print("=" * 70)

    # --------------------------------------------------------
    # TEST 1 - Crew categories
    # --------------------------------------------------------

    assert crew_category(
        "Cabin Attendant"
    ) == "ORDINARY"

    assert crew_category(
        "Senior Cabin Attendant"
    ) == "SENIOR"

    assert crew_category(
        "Captain"
    ) == "OTHER"

    print("[PASS] Cabin crew category identification")

    # --------------------------------------------------------
    # TEST 2 - Regulatory effective date
    # --------------------------------------------------------

    assert regulatory_period(
        "2025-09-01"
    )["date_supported_by_baseline"]

    assert not regulatory_period(
        "2018-10-31"
    )["date_supported_by_baseline"]

    assert not regulatory_period(
        "2026-09-30"
    )["draft_issue_v_applied"]

    print("[PASS] Date-specific regulatory context")

    # --------------------------------------------------------
    # TEST 3 - Two-sector base-return operation
    # --------------------------------------------------------

    first = test_movement(
        "CAB-F1",

        "DEL",
        "BOM",

        "2026-01-02T08:00:00",

        "2026-01-02T10:00:00",
    )

    second = test_movement(
        "CAB-F2",

        "BOM",
        "DEL",

        "2026-01-02T11:00:00",

        "2026-01-02T13:00:00",
    )

    duty = CabinDuty(
        movements=(first, second)
    )

    state = test_state()

    result = screen_cabin_duty(
        state,
        duty,
    )

    assert result.passed, result.to_dict()

    assert result.metrics.flight_hours == 4.0

    assert result.metrics.operating_sectors == 2

    assert result.metrics.final_destination == "DEL"

    updated = commit_cabin_duty(
        state,
        result,
    )

    print("[PASS] Two-sector base-return duty")

    # --------------------------------------------------------
    # TEST 4 - Cabin-specific post-flight FDP
    # --------------------------------------------------------

    assert result.metrics.fdp_hours == 6.5

    assert result.metrics.duty_hours == 6.5

    assert result.metrics.fdp_end == (
        second.arrival + 30 * MINUTE
    )

    print("[PASS] Cabin 30-minute post-flight FDP")

    # --------------------------------------------------------
    # TEST 5 - Correct flight-time bands
    # --------------------------------------------------------

    assert flight_limit_band(
        8.0
    )["maximum_fdp_hours"] == 12

    assert flight_limit_band(
        9.0
    )["maximum_fdp_hours"] == 15

    assert flight_limit_band(
        12.0
    )["maximum_landings"] == 1

    print("[PASS] Cabin flight-time and FDP bands")

    # --------------------------------------------------------
    # TEST 6 - Outstation layover
    # --------------------------------------------------------

    outward = test_movement(
        "CAB-F3",

        "DEL",
        "BLR",

        "2026-01-03T09:00:00",

        "2026-01-03T11:30:00",
    )

    result = screen_cabin_duty(
        updated,

        CabinDuty(
            movements=(outward,)
        ),
    )

    assert result.passed, result.to_dict()

    away = commit_cabin_duty(
        updated,
        result,
    )

    assert away.home_base == "DEL"

    assert away.location == "BLR"

    print("[PASS] Outstation location retained")

    # --------------------------------------------------------
    # TEST 7 - Next-day onward duty
    # --------------------------------------------------------

    onward = test_movement(
        "CAB-F4",

        "BLR",
        "HYD",

        "2026-01-04T10:00:00",

        "2026-01-04T11:30:00",
    )

    result = screen_cabin_duty(
        away,

        CabinDuty(
            movements=(onward,)
        ),
    )

    assert result.passed, result.to_dict()

    print("[PASS] Next-day outstation duty")

    # --------------------------------------------------------
    # TEST 8 - Geographical discontinuity
    # --------------------------------------------------------

    wrong_origin = test_movement(
        "CAB-F5",

        "DEL",
        "BOM",

        "2026-01-04T10:00:00",

        "2026-01-04T12:00:00",
    )

    result = screen_cabin_duty(
        away,

        CabinDuty(
            movements=(wrong_origin,)
        ),
    )

    assert not result.passed

    assert "CABIN_LOCATION_DISCONTINUITY" in (
        finding_codes(result)
    )

    print("[PASS] Geographical discontinuity rejected")

    # --------------------------------------------------------
    # TEST 9 - Valid three-sector night duty
    # --------------------------------------------------------

    night_one = test_movement(
        "CAB-N1",

        "DEL",
        "JAI",

        "2026-01-02T02:00:00",

        "2026-01-02T03:00:00",
    )

    night_two = test_movement(
        "CAB-N2",

        "JAI",
        "BOM",

        "2026-01-02T04:00:00",

        "2026-01-02T05:30:00",
    )

    night_three = test_movement(
        "CAB-N3",

        "BOM",
        "DEL",

        "2026-01-02T06:30:00",

        "2026-01-02T08:30:00",
    )

    result = screen_cabin_duty(
        test_state(),

        CabinDuty(
            movements=(
                night_one,
                night_two,
                night_three,
            )
        ),
    )

    assert result.passed, result.to_dict()

    assert result.metrics.operating_sectors == 3

    assert result.calculated_limits["night_duty"]

    assert result.calculated_limits[
        "maximum_landings"
    ] == 6

    print("[PASS] Cabin three-sector night duty permitted")

    # --------------------------------------------------------
    # TEST 10 - WOCL reduction
    # --------------------------------------------------------

    reduction = cabin_wocl_reduction(
        test_time(
            "2026-01-02T03:00:00"
        ),

        test_time(
            "2026-01-02T08:00:00"
        ),

        "Asia/Kolkata",
    )

    assert reduction == 2.0

    print("[PASS] Cabin WOCL reduction")

    # --------------------------------------------------------
    # TEST 11 - Augmented operation withheld
    # --------------------------------------------------------

    long_flight = test_movement(
        "CAB-LONG",

        "DEL",
        "LHR",

        "2026-01-02T07:00:00",

        "2026-01-02T19:00:00",

        destination_timezone="Europe/London",
    )

    result = screen_cabin_duty(
        test_state(),

        CabinDuty(
            movements=(long_flight,)
        ),
    )

    assert not result.passed

    assert "AUGMENTATION_OR_ULR_REVIEW_REQUIRED" in (
        finding_codes(result)
    )

    print("[PASS] Augmented operation withheld")

    # --------------------------------------------------------
    # TEST 12 - Insufficient rest
    # --------------------------------------------------------

    early_next = test_movement(
        "CAB-EARLY",

        "DEL",
        "PNQ",

        "2026-01-02T21:00:00",

        "2026-01-02T23:00:00",
    )

    result = screen_cabin_duty(
        updated,

        CabinDuty(
            movements=(early_next,)
        ),
    )

    assert not result.passed

    assert "CABIN_INSUFFICIENT_REST" in (
        finding_codes(result)
    )

    print("[PASS] Insufficient rest rejected")

    # --------------------------------------------------------
    # TEST 13 - Pre-duty deadheading
    # --------------------------------------------------------

    pre = replace(
        first,

        fid="CAB-PRE",

        movement_type="POSITIONING",
    )

    result = screen_cabin_duty(
        test_state(),

        CabinDuty(
            movements=(pre, second)
        ),
    )

    assert result.passed, result.to_dict()

    assert result.metrics.flight_hours == 2.0

    assert result.metrics.positioning_sectors == 1

    assert result.metrics.fdp_hours == 6.5

    print("[PASS] Pre-duty deadheading accounting")

    # --------------------------------------------------------
    # TEST 14 - Post-duty deadheading
    # --------------------------------------------------------

    post = replace(
        second,

        fid="CAB-POST",

        movement_type="POSITIONING",
    )

    result = screen_cabin_duty(
        test_state(),

        CabinDuty(
            movements=(first, post)
        ),
    )

    assert result.passed, result.to_dict()

    assert result.metrics.fdp_hours == 3.5

    assert result.metrics.duty_hours == 6.5

    assert result.metrics.flight_hours == 2.0

    print("[PASS] Post-duty deadheading accounting")

    # --------------------------------------------------------
    # TEST 15 - Standalone positioning
    # --------------------------------------------------------

    result = screen_cabin_duty(
        test_state(),

        CabinDuty(
            movements=(pre,)
        ),
    )

    assert result.passed, result.to_dict()

    assert result.metrics.flight_hours == 0

    assert result.metrics.fdp_hours == 0

    assert result.next_state.location == "BOM"

    print("[PASS] Standalone positioning duty")

    # --------------------------------------------------------
    # TEST 16 - Airport standby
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

        location_type="AIRPORT",
    )

    result = screen_cabin_duty(
        test_state(),

        CabinDuty(
            standby=airport_standby
        ),
    )

    assert result.passed, result.to_dict()

    assert result.metrics.duty_hours == 4.0

    print("[PASS] Airport standby")

    # --------------------------------------------------------
    # TEST 17 - Home standby accounting
    # --------------------------------------------------------

    home_standby = replace(
        airport_standby,

        end=test_time(
            "2026-01-02T16:00:00"
        ),

        location_type="HOME",
    )

    credit = cabin_standby_credit(
        home_standby
    )

    assert credit[
        "baseline_cumulative_credit_hours"
    ] == 2.0

    assert credit[
        "planning_duty_credit_hours"
    ] == 8.0

    print("[PASS] Home standby credit accounting")

    # --------------------------------------------------------
    # TEST 18 - Excessive standby rejected
    # --------------------------------------------------------

    excessive_standby = replace(
        airport_standby,

        end=test_time(
            "2026-01-02T17:00:00"
        ),
    )

    result = screen_cabin_duty(
        test_state(),

        CabinDuty(
            standby=excessive_standby
        ),
    )

    assert not result.passed

    print("[PASS] Excessive airport standby rejected")

    # --------------------------------------------------------
    # TEST 19 - Local nights
    # --------------------------------------------------------

    nights = count_cabin_local_nights(
        test_time(
            "2026-01-01T21:00:00"
        ),

        test_time(
            "2026-01-03T07:00:00"
        ),

        "Asia/Kolkata",
    )

    assert nights == 2

    print("[PASS] Cabin local-night calculation")

    # --------------------------------------------------------
    # TEST 20 - Weekly rest reset
    # --------------------------------------------------------

    weekly_return = test_movement(
        "CAB-WEEKLY",

        "DEL",
        "BOM",

        "2026-01-04T09:00:00",

        "2026-01-04T11:00:00",
    )

    result = screen_cabin_duty(
        updated,

        CabinDuty(
            movements=(weekly_return,)
        ),
    )

    assert result.passed, result.to_dict()

    assert result.rest_analysis[
        "weekly_rest_reset"
    ]

    print("[PASS] Weekly rest reset")

    # --------------------------------------------------------
    # TEST 21 - Consecutive night restrictions
    # --------------------------------------------------------

    fixture_state = test_state()

    fixture = []

    for day_number in (2, 3):

        movement = test_movement(
            f"CAB-CN-{day_number}",

            "DEL",
            "DEL",

            f"2026-01-{day_number:02d}T02:00:00",

            f"2026-01-{day_number:02d}T04:00:00",
        )

        metrics = calculate_cabin_duty_metrics(
            CabinDuty(
                movements=(movement,)
            )
        )

        fixture.append(
            CabinHistoryRecord(
                metrics=metrics,

                night_duty=True,

                night_fdp=True,

                night_dates=(
                    f"2026-01-{day_number:02d}",
                ),

                reference_timezone="Asia/Kolkata",

                maximum_timezone_difference=0.0,

                wocl_hours=2.5,
            )
        )

    fixture_state = replace(
        fixture_state,

        history=tuple(fixture),
    )

    third_night = test_movement(
        "CAB-CN-4",

        "DEL",
        "BOM",

        "2026-01-04T02:00:00",

        "2026-01-04T04:00:00",
    )

    result = screen_cabin_duty(
        fixture_state,

        CabinDuty(
            movements=(third_night,)
        ),
    )

    assert not result.passed

    assert (
        "CABIN_CONSECUTIVE_NIGHT_LIMIT_EXCEEDED"

        in finding_codes(result)
    )

    print("[PASS] Third consecutive night rejected")

    # --------------------------------------------------------
    # TEST 22 - Fleet qualification
    # --------------------------------------------------------

    wrong_fleet = replace(
        first,

        fleet="ATR72",
    )

    result = screen_cabin_duty(
        test_state(),

        CabinDuty(
            movements=(wrong_fleet,)
        ),
    )

    assert (
        "CABIN_FLEET_QUALIFICATION_NOT_ESTABLISHED"

        in finding_codes(result)
    )

    print("[PASS] Aircraft qualification constraint")

    # --------------------------------------------------------
    # TEST 23 - Duplicate flight prevention
    # --------------------------------------------------------

    result = screen_cabin_duty(
        updated,
        duty,
    )

    assert (
        "CABIN_DUPLICATE_FLIGHT_ASSIGNMENT"

        in finding_codes(result)
    )

    print("[PASS] Duplicate assignment prevention")

    # --------------------------------------------------------
    # TEST 24 - Monthly payroll calibration
    # --------------------------------------------------------

    target = test_payroll()

    progress = cabin_payroll_progress(
        target,

        test_monthly_actual(),

        capacity_factor=0.7,
    )

    assert progress[
        "original_payroll_flying_hours"
    ] == 60.0

    assert progress[
        "adjusted_planning_flying_hours"
    ] == 42.0

    assert progress[
        "adjusted_remaining_flying_hours"
    ] == 12.0

    assert target[
        "target_flying_hours"
    ] == 60.0

    print("[PASS] Capacity-adjusted payroll comparison")

    # --------------------------------------------------------
    # TEST 25 - Payroll cannot override safety
    # --------------------------------------------------------

    result = screen_cabin_duty(
        updated,

        CabinDuty(
            movements=(early_next,)
        ),

        payroll_target=target,

        actual_monthly=test_monthly_actual(),

        capacity_factor=0.7,
    )

    assert not result.passed

    print("[PASS] Payroll cannot override safety screen")

    # --------------------------------------------------------
    # TEST 26 - Complete cabin team
    # --------------------------------------------------------

    seniors = [
        test_state(
            iga="TEST-SENIOR-01",

            designation="Senior Cabin Attendant",
        )
    ]

    ordinary = [

        test_state(
            iga=f"TEST-ORDINARY-{index:02d}"
        )

        for index in range(1, 5)
    ]

    team = screen_cabin_team(
        seniors,

        ordinary,

        duty,

        required_senior=1,

        required_ordinary=4,
    )

    assert team["passed"]

    assert team["total_team_members"] == 5

    print("[PASS] Complete cabin team screening")

    # --------------------------------------------------------
    # TEST 27 - Cabin staffing mismatch
    # --------------------------------------------------------

    team = screen_cabin_team(
        seniors,

        ordinary[:3],

        duty,

        required_senior=1,

        required_ordinary=4,
    )

    assert not team["passed"]

    print("[PASS] Cabin staffing mismatch rejected")

    # --------------------------------------------------------
    # TEST 28 - Duplicate team member
    # --------------------------------------------------------

    team = screen_cabin_team(
        seniors,

        [ordinary[0]] * 4,

        duty,

        required_senior=1,

        required_ordinary=4,
    )

    assert not team["passed"]

    assert team["status"] == (
        "DUPLICATE_CABIN_TEAM_MEMBER"
    )

    print("[PASS] Duplicate team member rejected")

    # --------------------------------------------------------
    # TEST 29 - Timezone recovery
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

    print("[PASS] International home recovery")

    # --------------------------------------------------------
    # TEST 30 - Cumulative flight-time limit
    # --------------------------------------------------------

    fixture = []

    for day_number in range(1, 6):

        movement = test_movement(
            f"CAB-CUM-{day_number}",

            "DEL",
            "BOM",

            f"2026-01-{day_number:02d}T08:00:00",

            f"2026-01-{day_number:02d}T15:30:00",
        )

        metrics = calculate_cabin_duty_metrics(
            CabinDuty(
                movements=(movement,)
            )
        )

        fixture.append(
            CabinHistoryRecord(
                metrics=metrics,

                night_duty=False,

                night_fdp=False,

                night_dates=(),

                reference_timezone="Asia/Kolkata",

                maximum_timezone_difference=0.0,

                wocl_hours=0.0,
            )
        )

    cumulative_state = replace(
        test_state(),

        history=tuple(fixture),
    )

    candidate = test_movement(
        "CAB-CUM-NEW",

        "DEL",
        "BOM",

        "2026-01-06T08:00:00",

        "2026-01-06T12:00:00",
    )

    metrics = calculate_cabin_duty_metrics(
        CabinDuty(
            movements=(candidate,)
        )
    )

    findings = []

    cumulative = check_cabin_cumulative_limits(
        cumulative_state,

        metrics,

        findings,
    )

    assert cumulative["7"][
        "flight_hours"
    ] == 41.5

    assert any(

        item.code == "CABIN_FLIGHT_7D_EXCEEDED"

        for item in findings
    )

    print("[PASS] Cabin cumulative flight-hour limit")

    # --------------------------------------------------------
    # TEST 31 - Cabin rolling 24-hour limit
    # --------------------------------------------------------

    old_flight = test_movement(
        "CAB-ROLLING-OLD",

        "DEL",
        "BOM",

        "2026-01-02T08:00:00",

        "2026-01-02T16:00:00",
    )

    new_flight = test_movement(
        "CAB-ROLLING-NEW",

        "BOM",
        "DEL",

        "2026-01-03T01:00:00",

        "2026-01-03T05:00:00",
    )

    old_metrics = calculate_cabin_duty_metrics(
        CabinDuty(
            movements=(old_flight,)
        )
    )

    new_metrics = calculate_cabin_duty_metrics(
        CabinDuty(
            movements=(new_flight,)
        )
    )

    old_record = CabinHistoryRecord(
        metrics=old_metrics,

        night_duty=False,

        night_fdp=False,

        night_dates=(),

        reference_timezone="Asia/Kolkata",

        maximum_timezone_difference=0.0,

        wocl_hours=0.0,
    )

    new_record = CabinHistoryRecord(
        metrics=new_metrics,

        night_duty=True,

        night_fdp=True,

        night_dates=("2026-01-03",),

        reference_timezone="Asia/Kolkata",

        maximum_timezone_difference=0.0,

        wocl_hours=3.5,
    )

    rolling_state = replace(
        test_state(),

        history=(old_record,),
    )

    findings = []

    observed = check_cabin_rolling_24_hours(
        rolling_state,

        new_record,

        findings,
    )

    assert observed[
        "flight_hours"
    ] > 11.0

    assert any(

        item.code
        == "CABIN_ROLLING_24H_FLIGHT_EXCEEDED"

        for item in findings
    )

    print("[PASS] Cabin rolling 24-hour screen")

    # --------------------------------------------------------
    # TEST 32 - Stale result protection
    # --------------------------------------------------------

    original = test_state()

    decision = screen_cabin_duty(
        original,
        duty,
    )

    committed = commit_cabin_duty(
        original,
        decision,
    )

    rejected = False

    try:

        commit_cabin_duty(
            committed,
            decision,
        )

    except RuntimeError:

        rejected = True

    assert rejected

    print("[PASS] Stale screening result rejected")

    # --------------------------------------------------------
    # TEST 33 - Unsupported certification prevention
    # --------------------------------------------------------

    result = screen_cabin_duty(
        test_state(),
        duty,
    )

    assert result.passed

    assert result.dgca_compliance == (
        "DGCA_COMPLIANCE_NOT_ESTABLISHED"
    )

    assert result.next_state is not None

    assert not state.history

    print("[PASS] Unsupported DGCA certification prevented")

    print("\n" + "=" * 70)

    print(
        "ALL CREWSAFE v5.8 CABIN CREW "
        "FDTL SELF-TESTS PASSED"
    )

    print("=" * 70)


# ============================================================
# SECTION 34 - DEMONSTRATION
# ============================================================

def run_demo():

    state = test_state()

    first = test_movement(
        "DEMO-CABIN-F1",

        "DEL",
        "BOM",

        "2026-01-02T08:00:00",

        "2026-01-02T10:00:00",
    )

    second = test_movement(
        "DEMO-CABIN-F2",

        "BOM",
        "DEL",

        "2026-01-02T11:00:00",

        "2026-01-02T13:00:00",
    )

    duty = CabinDuty(
        movements=(first, second)
    )

    # Illustrative payroll values only.

    result = screen_cabin_duty(
        state,

        duty,

        payroll_target=test_payroll(),

        actual_monthly=test_monthly_actual(),

        capacity_factor=0.7,
    )

    print(
        json.dumps(
            result.to_dict(),

            indent=2,

            ensure_ascii=False,
        )
    )


# ============================================================
# SECTION 35 - COMMAND LINE APPLICATION
# ============================================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description=(
            "6E CrewSafe AI v5.8 "
            "Cabin Crew FDTL Screening Engine"
        )
    )

    parser.add_argument(
        "--self-test",

        action="store_true",

        help="Run isolated cabin screening tests",
    )

    parser.add_argument(
        "--rules",

        action="store_true",

        help="Display cabin FDTL reference limits",
    )

    parser.add_argument(
        "--date",

        default=date.today().isoformat(),

        help="Reference date YYYY-MM-DD",
    )

    parser.add_argument(
        "--demo",

        action="store_true",

        help="Run an illustrative cabin crew duty",
    )

    args = parser.parse_args()

    if args.self_test:

        run_self_test()

    elif args.demo:

        run_demo()

    else:

        try:

            selected_date = date.fromisoformat(
                args.date
            )

        except ValueError:

            parser.error(
                "--date must use YYYY-MM-DD"
            )

        print(
            json.dumps(
                rules_report(selected_date),

                indent=2,

                ensure_ascii=False,
            )
        )


# ============================================================
# END OF CABIN CREW FDTL SCREENING ENGINE v5.8
# ============================================================
