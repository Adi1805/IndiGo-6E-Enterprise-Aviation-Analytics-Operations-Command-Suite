
"""
CREWSAFE AI - DGCA FDTL INTELLIGENCE V1

Read-only retrospective screening of V3 crew duties.
Uses the existing DGCA pilot and cabin rules modules.

IMPORTANT:
- Historical proposed crew assignments, not verified rosters.
- Flight arrival timestamps are estimated.
- Duty grouping is reconstructed, not recorded.
- Initial rest and location may be assumed.
- A passed planning screen is NOT proof of DGCA compliance.
"""

import json
import sqlite3
from collections import Counter
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from flask import Flask, jsonify, request, Response

import flight_data_validation_v58 as F
import dgca_pilot_rules_v58 as P
import dgca_cabin_rules_v58 as C


BASE = Path(__file__).resolve().parent
DATA = BASE / "generated_datasets"

ROSTER = (
    DATA / "CREWSAFE_FAST_ROSTER_V3"
    / "roster_v3_20261124_103944_083121.sqlite3"
)

FLIGHTS = (
    DATA / "flight_validation_v58"
    / "flight_validation_v58.sqlite3"
)

CREW = (
    DATA / "CREWSAFE_PHASE3"
    / "crew_safety.sqlite3"
)

IST = timezone(timedelta(hours=5, minutes=30))
HOUR = 3600.0
DAY = 86400.0

app = Flask(__name__)


def readonly(path):
    if not path.is_file():
        raise FileNotFoundError(str(path))

    db = sqlite3.connect(
        path.resolve().as_uri() + "?mode=ro",
        uri=True
    )
    db.row_factory = sqlite3.Row
    return db


def ist(ts):
    return datetime.fromtimestamp(
        float(ts), IST
    ).strftime("%d %b %Y, %H:%M")


def crew_type(role):
    role = str(role or "").upper().replace("_", " ")

    if "FIRST OFFICER" in role or "CAPTAIN" in role:
        return "PILOT"

    if any(x in role for x in (
        "CABIN", "SENIOR", "PURSER",
        "LEAD", "ORDINARY"
    )):
        return "CABIN"

    return None


def load_employee(iga):
    db = readonly(CREW)

    row = db.execute("""
        SELECT iga, name, role, base, endorsements
        FROM profiles
        WHERE UPPER(iga)=?
    """, (iga.upper(),)).fetchone()

    db.close()

    if row is None:
        raise ValueError("Employee IGA not found.")

    employee = dict(row)
    employee["kind"] = crew_type(employee["role"])

    if employee["kind"] is None:
        raise ValueError("Unsupported crew designation.")

    employee["fleets"] = F.endorsements(
        employee["endorsements"]
    )

    if not employee["fleets"]:
        raise ValueError(
            "Aircraft endorsements could not be established."
        )

    return employee


def load_movements(iga):
    db = readonly(ROSTER)

    db.execute(
        "ATTACH DATABASE ? AS flight_source",
        (FLIGHTS.resolve().as_uri() + "?mode=ro",)
    )

    rows = db.execute("""
        SELECT
            m.source_line,
            m.iga,
            m.assignment_role,
            m.movement_type,
            m.origin,
            m.dest,
            m.dep_utc,
            m.arr_utc,
            m.operating_flight_hours,

            f.fid,
            f.flight_no,
            f.fleet,
            f.pilot_count,
            f.ft,
            f.origin_timezone,
            f.destination_timezone

        FROM crew_movements AS m

        LEFT JOIN flight_source.flights AS f
            ON f.source_line=m.source_line

        WHERE m.iga=?

        ORDER BY m.dep_utc, m.source_line

        LIMIT 1501
    """, (iga,)).fetchall()

    db.close()

    if len(rows) > 1500:
        raise ValueError(
            "More than 1,500 movements found. "
            "Full historical reconstruction needs "
            "a larger processing window."
        )

    return [dict(row) for row in rows]


def group_duties(rows):
    """
    Reconstruct provisional duty groups.

    Connected sectors at the same airport,
    with at most three hours between movements,
    are grouped together.

    This is a planning heuristic, NOT a DGCA rule.
    """
    duties = []
    current = []
    issues = []

    for row in rows:
        if row["dep_utc"] is None or row["arr_utc"] is None:
            issues.append("MISSING_MOVEMENT_TIMESTAMPS")
            continue

        if float(row["arr_utc"]) <= float(row["dep_utc"]):
            issues.append("INVALID_MOVEMENT_TIMELINE")
            continue

        if not current:
            current = [row]
            continue

        previous = current[-1]

        gap = (
            float(row["dep_utc"])
            - float(previous["arr_utc"])
        )

        connected = (
            str(previous["dest"]).upper()
            == str(row["origin"]).upper()
        )

        if gap < 0:
            issues.append("OVERLAPPING_MOVEMENTS")

        if not connected:
            issues.append("AIRPORT_CONTINUITY_UNRESOLVED")

        if 0 <= gap <= 3 * HOUR and connected:
            current.append(row)
        else:
            duties.append(current)
            current = [row]

    if current:
        duties.append(current)

    return duties, issues


def make_state(employee, first):
    """
    Initialize a conditional planning state.

    Pre-history rest and initial positioning
    are NOT independently verified.
    """
    start = float(first["dep_utc"]) - 4 * DAY

    home = str(employee["base"]).upper()

    if first["origin_timezone"] is None:
        raise ValueError("Missing origin timezone.")

    # Home timezone must be established from the
    # validated source, not guessed from the home IATA.
    db = readonly(FLIGHTS)

    zone = db.execute("""
        SELECT origin_timezone
        FROM flights
        WHERE origin=?
          AND origin_timezone IS NOT NULL
        LIMIT 1
    """, (home,)).fetchone()

    db.close()

    if zone is None:
        raise ValueError(
            "Home-base timezone not established."
        )

    if employee["kind"] == "PILOT":
        state = P.initialize_pilot_state(
            iga=employee["iga"],
            home_base=home,
            home_timezone=zone[0],
            simulation_start=start,
            allowed_fleets=employee["fleets"]
        )
    else:
        state = C.initialize_cabin_state(
            iga=employee["iga"],
            home_base=home,
            home_timezone=zone[0],
            simulation_start=start,
            allowed_fleets=employee["fleets"],
            designation=employee["role"]
        )

    first_origin = str(first["origin"]).upper()

    if first_origin != home:
        # Explicit assumption for a reconstruction
        # with incomplete pre-roster positioning.
        state = replace(
            state,
            location=first_origin,
            initialization_provenance=(
                "FIRST_RECORDED_ORIGIN_ASSUMED"
            )
        )

    return state


def build_movement(row):
    raw_type = str(
        row["movement_type"] or ""
    ).upper()

    if raw_type in ("OPERATE", "OPERATING"):
        movement_type = "OPERATING"
    elif raw_type in (
        "DEADHEAD", "POSITIONING", "POSITION"
    ):
        movement_type = "POSITIONING"
    else:
        raise ValueError(
            "Unsupported movement type: " + raw_type
        )

    for required in (
        "origin_timezone",
        "destination_timezone",
        "fleet"
    ):
        if not row.get(required):
            raise ValueError(
                "Missing source field: " + required
            )

    hours = row.get("ft")

    if hours is None:
        hours = row.get("operating_flight_hours")

    if hours is None or float(hours) <= 0:
        hours = (
            float(row["arr_utc"]) -
            float(row["dep_utc"])
        ) / HOUR

    return P.Movement(
        fid=str(row["fid"] or row["source_line"]),
        flight_number=str(
            row["flight_no"] or row["source_line"]
        ),
        origin=str(row["origin"]).upper(),
        destination=str(row["dest"]).upper(),
        departure=float(row["dep_utc"]),
        arrival=float(row["arr_utc"]),
        flight_hours=float(hours),
        origin_timezone=row["origin_timezone"],
        destination_timezone=row["destination_timezone"],
        fleet=str(row["fleet"]).upper(),
        movement_type=movement_type,
        pilot_count=int(row["pilot_count"] or 2),
        timing_provenance="ESTIMATED_SCHEDULE_TIMELINE"
    )


def check_duty(employee, state, rows, delay=0):
    """
    Conditional DGCA planning screen.

    For ground-delay scenarios, shift the last
    flight's departure AND arrival together.

    Do not move the crew's original report time.
    """
    try:
        movements = [
            build_movement(row) for row in rows
        ]

        if not movements:
            raise ValueError("EMPTY_DUTY")

        delay = int(delay)

        if not 0 <= delay <= 360:
            raise ValueError("INVALID_DELAY")

        if delay:
            last = movements[-1]
            dt = delay * 60

            movements[-1] = replace(
                last,
                departure=last.departure + dt,
                arrival=last.arrival + dt
            )

        report = float(rows[0]["dep_utc"]) - HOUR
        release = movements[-1].arrival + 1800

        if employee["kind"] == "PILOT":
            duty = P.PilotDuty(
                movements=tuple(movements),
                report=report,
                release=release
            )

            result = P.screen_pilot_duty(
                state, duty
            )

        elif employee["kind"] == "CABIN":
            duty = C.CabinDuty(
                movements=tuple(movements),
                report=report,
                release=release
            )

            result = C.screen_cabin_duty(
                state, duty
            )

        else:
            raise ValueError("UNKNOWN_CREW_CATEGORY")

        findings = []

        for finding in result.findings:
            findings.append({
                "code": finding.code,
                "severity": finding.severity,
                "reference": finding.reference,
                "category": getattr(
                    finding, "category", None
                ),
                "actual": getattr(
                    finding, "actual", None
                ),
                "limit": getattr(
                    finding, "limit", None
                ),
                "detail": str(
                    getattr(finding, "detail", "") or ""
                )
            })

        metrics = result.metrics
        limits = result.calculated_limits or {}

        def metric(name):
            if metrics is None:
                return None
            value = getattr(metrics, name, None)
            return (
                round(float(value), 3)
                if value is not None else None
            )

        def limit(name):
            value = limits.get(name)
            return (
                round(float(value), 3)
                if value is not None else None
            )

        flight_hours = metric("flight_hours")
        fdp_hours = metric("fdp_hours")
        duty_hours = metric("duty_hours")

        fdp_limit = limit("maximum_fdp_hours")
        flight_limit = limit("maximum_flight_hours")
        duty_limit = limit("maximum_duty_hours")

        headroom = (
            round(fdp_limit - fdp_hours, 3)
            if (
                fdp_limit is not None
                and fdp_hours is not None
            )
            else None
        )

        return {
            "status": result.status,
            "findings": findings,
            "flight_hours": flight_hours,
            "fdp_hours": fdp_hours,
            "duty_hours": duty_hours,
            "fdp_limit_hours": fdp_limit,
            "flight_limit_hours": flight_limit,
            "duty_limit_hours": duty_limit,
            "fdp_headroom_hours": headroom,
            "rule_reference": limits.get("reference"),
            "delay_minutes": delay,
            "next_state": result.next_state
        }

    except Exception as exc:
        return {
            "status": "REVIEW_REQUIRED",
            "findings": [{
                "code": "SCREENING_INPUT_UNRESOLVED",
                "severity": "REVIEW",
                "reference": "DATA_VALIDATION",
                "category": "DATA_QUALITY",
                "actual": None,
                "limit": None,
                "detail": str(exc)
            }],
            "flight_hours": None,
            "fdp_hours": None,
            "duty_hours": None,
            "fdp_limit_hours": None,
            "flight_limit_hours": None,
            "duty_limit_hours": None,
            "fdp_headroom_hours": None,
            "rule_reference": None,
            "delay_minutes": delay,
            "next_state": None
        }


def public_result(result):
    return {
        key: value
        for key, value in result.items()
        if key != "next_state"
    }


def analyze(iga):
    employee = load_employee(iga)
    rows = load_movements(iga)

    if not rows:
        raise ValueError(
            "No V3 movements recorded for this employee."
        )

    groups, structural_issues = group_duties(rows)

    if not groups:
        raise ValueError("No valid movement timelines found.")

    # Longitudinal screening uses persistent history.
    # Stop after the first non-passing duty;
    # do not invent a crew-history reset.
    state = make_state(employee, groups[0][0])
    chain_valid = True

    outputs = []
    counters = Counter()

    for index, group in enumerate(groups, 1):
        # Independent duty screen:
        # useful for duty structure and FDP assessment,
        # but assumes unverified prior rest.
        conditional_state = make_state(
            employee, group[0]
        )

        independent = check_duty(
            employee, conditional_state, group
        )

        if chain_valid:
            sequential = check_duty(
                employee, state, group
            )

            longitudinal_status = sequential["status"]
            longitudinal_findings = public_result(
                sequential
            )["findings"]

            if (
                longitudinal_status
                == "PLANNING_SCREEN_PASSED"
                and sequential["next_state"] is not None
            ):
                state = sequential["next_state"]
            else:
                chain_valid = False
        else:
            longitudinal_status = (
                "NOT_EVALUATED_PRIOR_UNRESOLVED_DUTY"
            )
            longitudinal_findings = []

        counters[independent["status"]] += 1

        output = {
            "duty_number": index,
            "start": ist(group[0]["dep_utc"]),
            "end": ist(group[-1]["arr_utc"]),
            "first_dep": group[0]["dep_utc"],
            "last_arr": group[-1]["arr_utc"],
            "origin": group[0]["origin"],
            "destination": group[-1]["dest"],
            "sectors": len(group),
            "operating_sectors": sum(
                str(row["movement_type"]).upper()
                in ("OPERATE", "OPERATING")
                for row in group
            ),
            "route": " → ".join(
                [group[0]["origin"]]
                + [r["dest"] for r in group]
            ),
            "flight_numbers": [
                str(r["flight_no"] or r["source_line"])
                for r in group
            ],
            "screen": public_result(independent),
            "longitudinal_status": longitudinal_status,
            "longitudinal_findings": longitudinal_findings
        }

        outputs.append(output)

    # Compute empirical flight-hour workload windows.
    # These are descriptive totals, not automatic
    # regulatory violation determinations.
    for current in outputs:
        ts = current["first_dep"]

        for days in (7, 28):
            total = sum(
                previous["screen"]["flight_hours"] or 0
                for previous in outputs
                if (
                    ts - days * DAY
                    <= previous["first_dep"]
                    <= ts
                )
            )

            current[f"hours_{days}d"] = round(total, 2)

    # Unsupervised anomaly detection within this
    # individual's reconstructed duty history.
    # ML score is NOT a DGCA compliance score.
    ml_status = "Not enough duties for ML comparison"

    if len(outputs) >= 20:
        try:
            from sklearn.ensemble import IsolationForest

            features = []

            for duty in outputs:
                result = duty["screen"]

                features.append([
                    result["flight_hours"] or 0,
                    result["fdp_hours"] or 0,
                    result["duty_hours"] or 0,
                    duty["operating_sectors"],
                    duty["hours_7d"],
                    duty["hours_28d"]
                ])

            model = IsolationForest(
                n_estimators=60,
                max_samples=min(128, len(features)),
                random_state=42,
                n_jobs=1
            )

            model.fit(features)

            anomaly = -model.score_samples(features)

            ranked = sorted(
                range(len(anomaly)),
                key=lambda i: anomaly[i]
            )

            for rank, idx in enumerate(ranked):
                outputs[idx]["ml_unusual_percentile"] = round(
                    100 * rank / max(1, len(ranked) - 1),
                    1
                )

            ml_status = (
                "Isolation Forest: unusual duty patterns"
            )

        except ImportError:
            ml_status = "Install scikit-learn to enable ML"

    # Counterfactual screening of the final duty.
    latest = groups[-1]
    scenarios = []

    for delay in (0, 30, 60, 90):
        conditional_state = make_state(
            employee, latest[0]
        )

        result = check_duty(
            employee,
            conditional_state,
            latest,
            delay=delay
        )

        scenarios.append({
            "delay_minutes": delay,
            **public_result(result)
        })

    flagged = sum(
        d["screen"]["status"]
        != "PLANNING_SCREEN_PASSED"
        for d in outputs
    )

    return {
        "employee": {
            "iga": employee["iga"],
            "name": employee["name"],
            "role": employee["role"],
            "home_base": employee["base"]
        },
        "summary": {
            "duties_reconstructed": len(outputs),
            "movements": len(rows),
            "duties_requiring_attention": flagged,
            "conditional_screen_counts": dict(counters),
            "structural_issues": dict(
                Counter(structural_issues)
            ),
            "longitudinal_compliance": "NOT_ESTABLISHED",
            "ml_model": ml_status
        },
        "duties": outputs[-100:],
        "delay_scenarios": scenarios,
        "limitations": [
            "V3 assignments are proposed, not verified airline rosters.",
            "Connected-sector duty groups are reconstructed.",
            "Arrival timestamps are estimated, not actual block times.",
            "Initial rest, standby, leave and positioning evidence is incomplete.",
            "Independent duty screens assume an initial state.",
            "Longitudinal screening stops after unresolved duty history.",
            "A passed planning screen does not certify DGCA compliance."
        ]
    }


@app.get("/api/audit")
def api_audit():
    iga = request.args.get("iga", "").strip()

    if not iga:
        return jsonify({
            "error": "Enter an employee IGA."
        }), 400

    try:
        return jsonify(analyze(iga))
    except (ValueError, FileNotFoundError) as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        app.logger.exception("FDTL audit error")

        return jsonify({
            "error": (
                "Audit could not be completed: "
                + type(exc).__name__
            )
        }), 500


HTML = r"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>6E FDTL Intelligence</title>
<style>
*{box-sizing:border-box}
body{
 margin:0;background:#f2f5fb;
 font:14px "Segoe UI",Arial,sans-serif;
 color:#132449
}
header{
 padding:27px 36px;color:white;
 background:linear-gradient(110deg,#0c2056,#235bc8)
}
header h1{margin:0;font-size:27px}
header p{color:#d3dfff;margin:8px 0 0}
main{max-width:1500px;margin:auto;padding:28px}
.panel,.metric{
 background:white;border:1px solid #e2e8f4;
 border-radius:14px;padding:21px
}
.search{
 display:flex;flex-wrap:wrap;gap:12px;
 margin-bottom:20px
}
input,button{
 font:inherit;border-radius:9px;
 padding:13px;border:1px solid #d5dcec
}
input{flex:1;min-width:220px}
button{
 color:white;background:#2456c7;
 border:0;cursor:pointer;font-weight:650
}
h2{margin:0 0 15px;font-size:18px}
.metrics{
 display:grid;grid-template-columns:repeat(4,1fr);
 gap:13px;margin:18px 0
}
.label{color:#657699;font-size:12px}
.value{font-size:24px;font-weight:750;margin-top:8px}
.layout{
 display:grid;grid-template-columns:1.5fr 1fr;
 gap:18px
}
table{border-collapse:collapse;width:100%}
th,td{
 border-bottom:1px solid #e8edf6;
 text-align:left;padding:11px 8px;
 font-size:12px;vertical-align:top
}
th{color:#627391}
.ok{color:#08784f}
.fail{color:#bb2938}
.review{color:#9b6600}
.muted{color:#6b7b99}
.issue{
 background:#f5f7fc;padding:12px;
 border-radius:10px;margin:9px 0
}
footer{margin-top:18px;color:#687793;font-size:12px}
@media(max-width:1000px){
 .layout{grid-template-columns:1fr}
 .metrics{grid-template-columns:repeat(2,1fr)}
}
</style>
</head>
<body>
<header>
<h1>6E FDTL Screening & Intelligence V2</h1>
<p>DGCA Screening • Duty Reconstruction • ML Workload Analysis • Delay Impact</p>
</header>
<main>
<div class="panel search">
 <input id="iga" value="IGA 02646"
        placeholder="Enter crew IGA">
 <button onclick="runAudit()">Analyze DGCA Duties</button>
</div>

<div id="message" class="muted">
 Enter a pilot or cabin-crew IGA to begin screening.
</div>

<div id="results" style="display:none">
 <div class="metrics">
  <div class="metric">
   <div class="label">Reconstructed duties</div>
   <div class="value" id="duties">—</div>
  </div>
  <div class="metric">
   <div class="label">Duties requiring attention</div>
   <div class="value" id="attention">—</div>
  </div>
  <div class="metric">
   <div class="label">Recorded movements</div>
   <div class="value" id="movements">—</div>
  </div>
  <div class="metric">
   <div class="label">Longitudinal validation</div>
   <div class="value" style="font-size:16px"
        id="validation">Not established</div>
  </div>
 </div>

 <div class="layout">
  <div class="panel">
   <h2 id="employee">Crew Duty Screening</h2>
   <p class="muted" id="model"></p>
   <div style="overflow:auto">
   <table>
    <thead>
     <tr>
      <th>Duty / route</th>
      <th>Sectors</th>
      <th>FDP / Limit / Headroom</th>
      <th>Estimated 7-day flying</th>
      <th>Screening outcome</th>
     </tr>
    </thead>
    <tbody id="dutyRows"></tbody>
   </table>
   </div>
  </div>

  <div class="panel">
   <h2>DGCA Rule Findings & Evidence Gaps</h2>
   <div id="findings"></div>

   <h2 style="margin-top:24px">
    Delay Impact Simulator
   </h2>
   <p class="muted">
    Exploratory arrival-delay extensions for
    the employee's last reconstructed duty.
   </p>
   <div id="scenarios"></div>
  </div>
 </div>
</div>
<footer>
Academic retrospective screening only.
Duty boundaries, pre-duty rest, positioning,
actual block times and operator approval are not
independently authenticated. Not a DGCA
compliance certification or dispatch clearance.
</footer>
</main>
<script>
const $=id=>document.getElementById(id);

function safe(v){
 return String(v??"").replace(/[&<>"']/g,c=>({
  "&":"&amp;","<":"&lt;",">":"&gt;",
  '"':"&quot;","'":"&#39;"
 })[c]);
}

function statusClass(status){
 if(status==="PLANNING_SCREEN_PASSED")return "ok";
 if(status==="PLANNING_SCREEN_FAILED")return "fail";
 return "review";
}

async function runAudit(){
 const iga=$("iga").value.trim();

 $("message").textContent="Screening stored crew duties...";
 $("results").style.display="none";

 try{
  const response=await fetch(
   "/api/audit?iga="+encodeURIComponent(iga)
  );

  const data=await response.json();

  if(!response.ok)throw Error(data.error||"Audit failed");

  $("results").style.display="block";
  $("message").textContent=
    "Completed retrospective planning analysis.";

  $("employee").textContent=
    data.employee.name+" · "+data.employee.role;

  $("duties").textContent=
    data.summary.duties_reconstructed;

  $("attention").textContent=
    data.summary.duties_requiring_attention;

  $("movements").textContent=
    data.summary.movements;

  $("validation").textContent=
    "Not established";

  $("model").textContent=data.summary.ml_model;

  $("dutyRows").innerHTML=data.duties.slice()
   .reverse().map(d=>`
    <tr>
     <td>
      <strong>${safe(d.start)}</strong>
      <div class="muted">${safe(d.route)}</div>
      <div class="muted">
       ${safe(d.flight_numbers.join(", "))}
      </div>
     </td>
     <td>${d.operating_sectors}</td>
     <td>
       <strong>${safe(d.screen.fdp_hours)}</strong>
       <div class="muted">
        Limit: ${safe(d.screen.fdp_limit_hours)} h
       </div>
       <div class="muted">
        Headroom: ${safe(d.screen.fdp_headroom_hours)} h
       </div>
       <div class="muted">
        Rule: ${safe(d.screen.rule_reference)}
       </div>
      </td>
     <td>${safe(d.hours_7d)}</td>
     <td class="${statusClass(d.screen.status)}">
      ${safe(d.screen.status)}
      <div class="muted">
       Longitudinal:
       ${safe(d.longitudinal_status)}
      </div>
      <div class="muted">
       ML unusual percentile:
       ${safe(d.ml_unusual_percentile??"N/A")}
      </div>
     </td>
    </tr>
   `).join("");

const grouped = new Map();

  for(const d of data.duties){
   for(const f of d.screen.findings){
    const key = [
      f.code, f.reference, f.severity
    ].join("|");

    if(!grouped.has(key)){
     grouped.set(key,{
      ...f,
      count:0
     });
    }

    grouped.get(key).count++;
   }
  }

  let historyPanel = "";

  const stoppedDuty = data.duties.find(d=>
    d.longitudinal_status!=="PLANNING_SCREEN_PASSED"
    && d.longitudinal_status!==
      "NOT_EVALUATED_PRIOR_UNRESOLVED_DUTY"
  );

  if(stoppedDuty){
   historyPanel = `
    <div class="issue">
      <strong>Continuous history unresolved</strong>
      <p>
       Duty ${safe(stoppedDuty.duty_number)}
       ? ${safe(stoppedDuty.start)}
      </p>
      <p class="muted">
       ${safe(stoppedDuty.longitudinal_status)}
      </p>
      ${(stoppedDuty.longitudinal_findings||[])
        .map(f=>`
          <p>${safe(f.code)}:
          ${safe(f.detail)}</p>
        `).join("")}
    </div>`;
  }

  const findingsPanel = [...grouped.values()]
    .sort((a,b)=>b.count-a.count)
    .map(f=>`
      <div class="issue">
       <strong>${safe(f.code)}</strong>
       <div class="muted">
        ${safe(f.count)} occurrences
       </div>
       <div class="muted">
        Severity: ${safe(f.severity)}
       </div>
       <div class="muted">
        Reference: ${safe(f.reference)}
       </div>
       <div>${safe(f.detail)}</div>
      </div>
    `).join("");

  const structural = data.summary.structural_issues||{};

  const structuralPanel = Object.entries(structural)
    .map(([name,count])=>`
      <div class="issue">
       ${safe(name)}:
       ${safe(count)} occurrences
      </div>
    `).join("");

  $("findings").innerHTML =
    historyPanel +
    structuralPanel +
    findingsPanel;


$("scenarios").innerHTML =
   data.delay_scenarios.map(s=>`
    <div class="issue">
     <strong>+${safe(s.delay_minutes)} minutes</strong>

     <div class="${statusClass(s.status)}">
       ${safe(s.status)}
     </div>

     <p class="muted">
      Last-sector ground departure delay.
      Original crew report time is preserved.
     </p>

     <div>
      FDP:
      <strong>${safe(s.fdp_hours)} h</strong>
     </div>

     <div>
      Applicable FDP limit:
      <strong>${safe(s.fdp_limit_hours)} h</strong>
     </div>

     <div>
      FDP headroom:
      <strong>${safe(s.fdp_headroom_hours)} h</strong>
     </div>

     <div class="muted">
      Rule: ${safe(s.rule_reference)}
     </div>

     ${s.findings
       .filter(f=>f.severity==="BLOCK"
         || f.code==="SCREENING_INPUT_UNRESOLVED")
       .map(f=>`
         <p>${safe(f.code)}:
          ${safe(f.detail)}</p>
       `).join("")}
    </div>
   `).join("");


 }catch(error){
  $("message").textContent="Error: "+error.message;
 }
}

$("iga").addEventListener("keydown",e=>{
 if(e.key==="Enter")runAudit();
});
</script>
</body>
</html>
"""


@app.get("/")
def index():
    return Response(HTML, mimetype="text/html")


if __name__ == "__main__":
    print("\n6E CREWSAFE — DGCA FDTL INTELLIGENCE")
    print("Roster: V3 read-only")
    print("Open: http://127.0.0.1:5073")

    app.run(
        host="127.0.0.1",
        port=5073,
        debug=False,
        threaded=True
    )
