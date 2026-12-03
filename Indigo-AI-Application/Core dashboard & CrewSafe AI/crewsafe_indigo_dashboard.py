
from flask import Flask, request, jsonify, Response
from pathlib import Path
from contextlib import contextmanager
from functools import lru_cache
import sqlite3

# ==========================================================
# CREWSAFE AI - INDIGO-STYLE OPERATIONS DASHBOARD
# Read-only frontend for completed V3 proposed assignments
# ==========================================================

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "generated_datasets"

ROSTER = (
    DATA / "CREWSAFE_FAST_ROSTER_V6"
    / "roster_v6_20261129.sqlite3"
)

FLIGHTS = (
    DATA / "flight_validation_v58"
    / "flight_validation_v58.sqlite3"
)

CREW = (
    DATA / "CREWSAFE_PHASE3"
    / "crew_safety.sqlite3"
)

app = Flask(__name__)


@contextmanager
def database():
    for path in (ROSTER, FLIGHTS, CREW):
        if not path.is_file():
            raise FileNotFoundError(
                f"Required database not found: {path}"
            )

    # Read-only connection.
    db = sqlite3.connect(
        ROSTER.resolve().as_uri() + "?mode=ro",
        uri=True,
        timeout=30
    )
    db.row_factory = sqlite3.Row

    try:
        db.execute(
            "ATTACH DATABASE ? AS source",
            (FLIGHTS.resolve().as_uri() + "?mode=ro",)
        )
        db.execute(
            "ATTACH DATABASE ? AS personnel",
            (CREW.resolve().as_uri() + "?mode=ro",)
        )
        yield db
    finally:
        db.close()


def rows_to_dict(cursor):
    return [dict(row) for row in cursor.fetchall()]


def table_exists(db, name):
    return db.execute(
        "SELECT 1 FROM main.sqlite_master "
        "WHERE type='table' AND name=?",
        (name,)
    ).fetchone() is not None


@app.get("/api/overview")
def overview():
    return jsonify(cached_overview())


@lru_cache(maxsize=1)
def cached_overview():
    with database() as db:
        proposed = db.execute(
            "SELECT COUNT(*) FROM main.proposed_flights"
        ).fetchone()[0]

        held = db.execute(
            "SELECT COUNT(*) FROM main.held_flights"
        ).fetchone()[0]

        positions = db.execute("""
            SELECT COUNT(*)
            FROM main.crew_movements
            WHERE UPPER(movement_type) IN ('OPERATE','OPERATING')
        """).fetchone()[0]

        deadheads = db.execute("""
            SELECT COUNT(*)
            FROM main.crew_movements
            WHERE UPPER(movement_type)
                  IN ('DEADHEAD','POSITIONING')
        """).fetchone()[0]

        hubs = rows_to_dict(db.execute("""
            SELECT f.origin AS airport, COUNT(*) AS flights
            FROM main.proposed_flights p
            JOIN source.flights f
                ON f.source_line=p.source_line
            GROUP BY f.origin
            ORDER BY flights DESC
            LIMIT 8
        """))

        fleets = rows_to_dict(db.execute("""
            SELECT
                COALESCE(f.aircraft_type,f.fleet,'Unknown')
                    AS aircraft,
                COUNT(*) AS flights
            FROM main.proposed_flights p
            JOIN source.flights f
                ON f.source_line=p.source_line
            GROUP BY COALESCE(
                f.aircraft_type,f.fleet,'Unknown'
            )
            ORDER BY flights DESC
            LIMIT 6
        """))

    return {
        "proposed": proposed,
        "held": held,
        "positions": positions,
        "deadheads": deadheads,
        "coverage": round(
            proposed * 100 / max(1, proposed + held), 2
        ),
        "hubs": hubs,
        "fleets": fleets,
        "status": "HISTORICAL_PROPOSED_ROSTER"
    }


@app.get("/api/flights")
def flights_list():
    q = request.args.get("q", "").strip()[:80]
    day = request.args.get("day", "").strip()[:20]
    page = max(1, min(
        int(request.args.get("page", 1)), 100000
    ))
    size = max(1, min(
        int(request.args.get("size", 30)), 100
    ))

    filters = []
    params = []

    if q:
        filters.append("""
            (f.flight_no LIKE ?
             OR f.origin LIKE ?
             OR f.dest LIKE ?
             OR CAST(f.source_line AS TEXT) LIKE ?)
        """)
        params.extend([f"%{q}%"] * 4)

    if day:
        filters.append("f.day LIKE ?")
        params.append(f"{day}%")

    where = (
        " WHERE " + " AND ".join(filters)
        if filters else ""
    )

    sql = """
        SELECT
            f.source_line, f.fid, f.day, f.flight_no,
            f.origin, f.dest, f.fleet, f.aircraft_type,
            f.dep, f.arr, f.ft, f.seat_capacity
        FROM main.proposed_flights p
        JOIN source.flights f
            ON f.source_line=p.source_line
    """ + where + """
        ORDER BY f.dep DESC, f.source_line DESC
        LIMIT ? OFFSET ?
    """

    params.extend([size, (page - 1) * size])

    with database() as db:
        result = rows_to_dict(
            db.execute(sql, params)
        )

    return jsonify({
        "items": result,
        "page": page,
        "size": size,
        "has_more": len(result) == size
    })


@app.get("/api/flight/<int:source_line>")
def flight_detail(source_line):
    with database() as db:
        flight = db.execute("""
            SELECT f.*
            FROM main.proposed_flights p
            JOIN source.flights f
                ON f.source_line=p.source_line
            WHERE p.source_line=?
        """, (source_line,)).fetchone()

        if flight is None:
            return jsonify({
                "error": "This flight is not in the completed roster."
            }), 404

        manifest = rows_to_dict(db.execute("""
            SELECT
                m.iga, m.movement_type, m.origin, m.dest,
                m.dep_utc, m.arr_utc,
                c.name, c.role, c.kind, c.base
            FROM main.crew_movements m
            LEFT JOIN personnel.profiles c
                ON c.iga=m.iga
            WHERE m.source_line=?
            ORDER BY
                CASE UPPER(c.role)
                    WHEN 'CAPTAIN' THEN 1
                    WHEN 'FIRST_OFFICER' THEN 2
                    WHEN 'SENIOR' THEN 3
                    WHEN 'CABIN' THEN 4
                    ELSE 5
                END, c.name
        """, (source_line,)))

    return jsonify({
        "flight": dict(flight),
        "crew": manifest,
        "assignment_status": "COMPLETE_PROPOSAL"
    })


@app.get("/api/crew")
def crew_list():
    q = request.args.get("q", "").strip()[:80]
    role = request.args.get("role", "").strip().upper()[:40]
    page = max(1, min(
        int(request.args.get("page", 1)), 10000
    ))

    filters = []
    params = []

    if q:
        filters.append("(name LIKE ? OR iga LIKE ? OR base LIKE ?)")
        params.extend([f"%{q}%"] * 3)

    if role:
        role_expr = (
            "UPPER(REPLACE(TRIM(COALESCE(role, '')), '_', ' '))"
        )

        if role == "CAPTAIN":
            filters.append(
                f"{role_expr} LIKE '%CAPTAIN%'"
            )

        elif role == "FIRST_OFFICER":
            filters.append(
                "("
                f"{role_expr} LIKE '%FIRST OFFICER%' "
                f"OR {role_expr} LIKE '%COPILOT%' "
                f"OR {role_expr} LIKE '%CO-PILOT%'"
                ")"
            )

        elif role == "SENIOR":
            filters.append(
                "("
                f"{role_expr} = 'SENIOR' "
                f"OR {role_expr} LIKE '%SENIOR CABIN%' "
                f"OR {role_expr} LIKE '%LEAD CABIN%' "
                f"OR {role_expr} LIKE '%PURSER%' "
                f"OR {role_expr} LIKE '%CHIEF CABIN%' "
                f"OR {role_expr} LIKE '%CABIN SUPERVISOR%'"
                ")"
            )

        elif role == "CABIN":
            filters.append(
                "("
                f"({role_expr} = 'CABIN' "
                f"OR {role_expr} = 'CABIN CREW' "
                f"OR {role_expr} LIKE '%CABIN ATTENDANT%') "
                f"AND {role_expr} NOT LIKE '%SENIOR%' "
                f"AND {role_expr} NOT LIKE '%LEAD%' "
                f"AND {role_expr} NOT LIKE '%CHIEF%'"
                ")"
            )

    where = (
        "WHERE " + " AND ".join(filters)
        if filters else ""
    )

    params.extend([30, (page - 1) * 30])

    with database() as db:
        items = rows_to_dict(db.execute(f"""
            SELECT iga, name, role, base, kind, endorsements
            FROM personnel.profiles
            {where}
            ORDER BY name
            LIMIT ? OFFSET ?
        """, params))

    return jsonify({
        "items": items,
        "page": page,
        "has_more": len(items) == 30
    })


@app.get("/api/crew/<iga>")
def crew_detail(iga):
    with database() as db:
        profile = db.execute("""
            SELECT iga, name, role, base, kind,
                   endorsements, issues
            FROM personnel.profiles
            WHERE iga=?
        """, (iga,)).fetchone()

        if profile is None:
            return jsonify({
                "error": "Crew member not found"
            }), 404

        movements = rows_to_dict(db.execute("""
            SELECT
                m.source_line, m.movement_type,
                m.origin, m.dest, m.dep_utc, m.arr_utc,
                f.flight_no, f.day
            FROM main.crew_movements m
            LEFT JOIN source.flights f
                ON f.source_line=m.source_line
            WHERE m.iga=?
            ORDER BY m.dep_utc DESC
            LIMIT 60
        """, (iga,)))

    return jsonify({
        "profile": dict(profile),
        "movements": movements
    })


@app.get("/api/positioning")
def positioning():
    page = max(1, min(
        int(request.args.get("page", 1)), 10000
    ))

    with database() as db:
        items = rows_to_dict(db.execute("""
            SELECT
                m.source_line, m.iga,
                m.origin, m.dest,
                m.dep_utc, m.arr_utc,
                f.flight_no,
                c.name, c.role
            FROM main.crew_movements m
            LEFT JOIN source.flights f
                ON f.source_line=m.source_line
            LEFT JOIN personnel.profiles c
                ON c.iga=m.iga
            WHERE UPPER(m.movement_type)
                IN ('DEADHEAD','POSITIONING')
            ORDER BY m.dep_utc DESC
            LIMIT 40 OFFSET ?
        """, ((page - 1) * 40,)))

    return jsonify({
        "items": items,
        "page": page,
        "has_more": len(items) == 40
    })


@app.get("/api/audit")
def audit():
    with database() as db:
        if not table_exists(db, "rule_checks"):
            return jsonify({
                "available": False,
                "total": 0,
                "statuses": [],
                "findings": []
            })

        statuses = rows_to_dict(db.execute("""
            SELECT
                screening_status AS status,
                COUNT(*) AS count
            FROM main.rule_checks
            GROUP BY screening_status
            ORDER BY count DESC
        """))

        findings = rows_to_dict(db.execute("""
            SELECT iga, role, first_source_line,
                   screening_status, findings_json
            FROM main.rule_checks
            WHERE screening_status IN (
                'PLANNING_SCREEN_FAILED',
                'REVIEW_REQUIRED',
                'RULE_ENGINE_REVIEW_REQUIRED'
            )
            LIMIT 25
        """))

    return jsonify({
        "available": True,
        "total": sum(x["count"] for x in statuses),
        "statuses": statuses,
        "findings": findings,
        "compliance": "NOT_ESTABLISHED"
    })


HTML = r'''
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>CrewSafe AI | Operations Command Center</title>
<style>
:root {
    --navy:#08162f;
    --navy2:#10254a;
    --blue:#1649c7;
    --blue2:#2467ed;
    --ink:#152641;
    --muted:#71809a;
    --border:#e4eaf4;
    --bg:#f3f6fc;
    --green:#10826b;
    --amber:#bb7a17;
}
* { box-sizing:border-box; }
body {
    margin:0;
    background:var(--bg);
    color:var(--ink);
    font-family:Inter,"Segoe UI",Arial,sans-serif;
    font-size:14px;
}
button,input,select { font:inherit; }
button { cursor:pointer; }
.shell { min-height:100vh; display:flex; }
.sidebar {
    width:252px; flex-shrink:0;
    background:#2C3A9C;
    color:#fff; padding:26px 17px;
    display:flex; flex-direction:column;
    position:sticky; top:0; height:100vh;
}
.brand {
    display:flex; align-items:center; gap:11px;
    padding:6px 10px 25px;
    border-bottom:1px solid #ffffff22;
}
.brand-symbol {
    width:43px; height:43px; border-radius:14px;
    display:grid; place-items:center;
    background:linear-gradient(145deg,#3b7bff,#1744a8);
    font-size:23px; box-shadow:0 8px 24px #0003;
}
.brand-name { font-size:19px; font-weight:800; letter-spacing:-.7px; }
.brand-small { font-size:10px; color:#aebddd; margin-top:3px; }
.nav-label {
    padding:23px 13px 10px;
    font-size:10px; font-weight:800;
    letter-spacing:1.8px; color:#d1dbff;
}
.nav-item {
    width:100%; border:0; color:#e8edff;
    background:transparent; text-align:left;
    border-radius:11px; padding:13px 14px;
    display:flex; align-items:center; gap:13px;
    margin:3px 0; transition:.2s;
}
.nav-item span:first-child { font-size:17px; width:22px; }
.nav-item:hover { background:#ffffff15; color:white; }
.nav-item.active {
    background:#3060d6;
    box-shadow:0 9px 24px #0002;
    color:white; font-weight:700;
}
.sidebar-bottom { margin-top:auto; padding:16px 10px 2px; }
.system-indicator {
    padding:13px; border:1px solid #ffffff24;
    border-radius:13px; background:#ffffff0a;
}
.system-indicator strong { display:block; font-size:12px; }
.system-indicator small {
    color:#b0c0dc; line-height:1.6; display:block;
    margin-top:6px;
}
.green-dot {
    display:inline-block; width:8px; height:8px;
    border-radius:50%; background:#42d7a9;
    margin-right:7px;
}
.main { flex:1; min-width:0; }
.topbar {
    height:78px; background:white;
    border-bottom:1px solid var(--border);
    padding:0 32px; display:flex;
    align-items:center; justify-content:space-between;
}
.breadcrumb { color:#8b99af; font-size:12px; }
.breadcrumb b { color:#223858; }
.topright { display:flex; align-items:center; gap:13px; }
.pill {
    font-size:11px; font-weight:700;
    color:#2452a0; background:#eaf1ff;
    padding:8px 11px; border-radius:30px;
}
.avatar {
    width:37px; height:37px; border-radius:50%;
    color:white; background:var(--navy2);
    display:grid; place-items:center; font-weight:800;
}
.content {
    max-width:1560px; margin:auto;
    padding:30px 32px 50px;
}
.headline {
    display:flex; justify-content:space-between;
    gap:15px; align-items:flex-start; margin-bottom:24px;
}
h1 { margin:0; font-size:29px; letter-spacing:-1px; }
h2 { margin:0; font-size:17px; letter-spacing:-.4px; }
.subtitle { color:var(--muted); margin:7px 0 0; }
.eyebrow {
    font-size:11px; color:#7c8aa5;
    font-weight:800; text-transform:uppercase;
    letter-spacing:1.2px;
}
.section { display:none; }
.section.active { display:block; }
.hero {
    background:linear-gradient(115deg,#0c2460,#164ab6 70%,#2574ef);
    border-radius:21px; padding:27px 31px;
    color:white; display:flex; justify-content:space-between;
    align-items:center; gap:20px; margin-bottom:22px;
    box-shadow:0 13px 28px #103a931b;
    overflow:hidden; position:relative;
}
.hero:after {
    content:"✈"; font-size:174px; color:#ffffff12;
    position:absolute; right:70px; top:-44px;
    transform:rotate(-18deg);
}
.hero h2 { font-size:25px; max-width:480px; z-index:1; }
.hero p {
    color:#d7e5ff; margin:10px 0 0;
    line-height:1.7; max-width:485px;
    position:relative; z-index:1;
}
.hero-tag {
    border:1px solid #ffffff50;
    padding:10px 14px; border-radius:25px;
    background:#ffffff18; white-space:nowrap;
    position:relative; z-index:1; font-size:12px;
}
.kpis {
    display:grid; grid-template-columns:repeat(4,minmax(0,1fr));
    gap:17px; margin-bottom:22px;
}
.kpi,.panel {
    background:white; border:1px solid var(--border);
    border-radius:17px; box-shadow:0 4px 15px #173b7908;
}
.kpi { padding:20px; min-width:0; }
.kpi-icon {
    background:#eef3ff; color:var(--blue);
    width:36px; height:36px; border-radius:10px;
    display:grid; place-items:center; font-size:17px;
    margin-bottom:16px;
}
.kpi small { display:block; color:var(--muted); font-size:12px; }
.kpi strong {
    display:block; font-size:27px; letter-spacing:-1px;
    margin-top:7px; white-space:nowrap;
}
.kpi .foot { font-size:11px; color:#8c98ac; margin-top:8px; }
.two-col {
    display:grid; grid-template-columns:1.1fr .9fr;
    gap:20px; margin-bottom:22px;
}
.panel { overflow:hidden; }
.panel-head {
    padding:20px 22px; display:flex;
    justify-content:space-between; align-items:center;
    gap:12px; border-bottom:1px solid #edf0f6;
}
.panel-body { padding:22px; }
.muted { color:var(--muted); }
.small { font-size:12px; }
.track {
    height:11px; background:#eaf0fa;
    border-radius:20px; overflow:hidden; margin:12px 0;
}
.fill {
    height:100%; background:linear-gradient(90deg,#2150c8,#5892ff);
    border-radius:20px;
}
.metric-line {
    display:flex; justify-content:space-between;
    font-size:12px; gap:10px; margin-bottom:8px;
}
.bar-row {
    display:grid; grid-template-columns:55px 1fr 72px;
    align-items:center; gap:12px; margin:13px 0;
    font-size:12px;
}
.bar-row .track { margin:0; height:8px; }
.bar-row .count { text-align:right; color:#596c87; }
.toolbar {
    display:flex; gap:11px; flex-wrap:wrap; margin-bottom:18px;
}
.field {
    height:42px; border:1px solid #dae3f1;
    border-radius:10px; background:white;
    padding:0 13px; color:var(--ink); outline:none;
}
.field:focus {
    border-color:#467be8;
    box-shadow:0 0 0 3px #467be815;
}
.search { min-width:260px; flex:1; }
.btn {
    border:none; border-radius:10px;
    padding:11px 16px; font-weight:700;
    background:#eaf1ff; color:#2355b5;
}
.btn.primary { color:white; background:#1d50cc; }
.btn:hover { filter:brightness(.97); }
.table-wrap { width:100%; overflow-x:auto; }
table {
    width:100%; border-collapse:collapse;
    white-space:nowrap;
}
th {
    background:#f8faff; color:#75849e;
    font-size:11px; text-transform:uppercase;
    letter-spacing:.6px; padding:14px 19px;
    text-align:left; font-weight:800;
}
td {
    padding:15px 19px; border-top:1px solid #edf1f7;
    font-size:13px;
}
tr.clickable:hover { background:#f1f6ff; cursor:pointer; }
.flightcode { font-weight:800; color:#163fa3; }
.tag {
    display:inline-block; border-radius:30px;
    background:#e7f7ef; color:#107755;
    font-size:11px; font-weight:800; padding:6px 10px;
}
.tag.amber { color:#986514; background:#fff2dc; }
.tag.neutral { color:#54667f; background:#eef1f6; }
.table-foot {
    padding:14px 19px; display:flex;
    justify-content:space-between; align-items:center;
    border-top:1px solid var(--border);
}
.table-foot .btn { padding:8px 12px; }
.empty { padding:35px; text-align:center; color:#7c8ba1; }
.drawer-overlay {
    position:fixed; inset:0; background:#08162fa6;
    z-index:20; display:none;
}
.drawer-overlay.open { display:block; }
.drawer {
    position:fixed; right:0; top:0; bottom:0;
    width:min(590px,100vw);
    background:#f7f9fe; z-index:21;
    transform:translateX(105%); transition:.25s;
    overflow-y:auto; box-shadow:-18px 0 42px #071b3633;
}
.drawer.open { transform:translateX(0); }
.drawer-top {
    background:linear-gradient(120deg,#0c2455,#2157cb);
    color:white; padding:28px;
}
.drawer-top button {
    float:right; border:1px solid #ffffff66;
    background:#ffffff15; color:white;
    width:35px; height:35px; border-radius:9px;
}
.drawer-content { padding:22px; }
.detail-grid {
    display:grid; grid-template-columns:1fr 1fr;
    gap:12px; margin-bottom:15px;
}
.detail-box {
    background:white; border:1px solid var(--border);
    padding:15px; border-radius:12px;
}
.detail-box span {
    color:var(--muted); display:block;
    font-size:11px; margin-bottom:6px;
}
.detail-box strong { font-size:13px; }
.person {
    display:flex; align-items:center; gap:12px;
    padding:13px 0; border-bottom:1px solid var(--border);
}
.person-face {
    width:37px; height:37px; border-radius:11px;
    background:#e5edff; color:#1e4ab0;
    display:grid; place-items:center; font-weight:800;
}
.person-name { font-weight:750; }
.person-meta { color:#75859c; font-size:11px; margin-top:3px; }
.timeline-item {
    position:relative; padding:0 0 19px 23px;
    border-left:2px solid #dce6f8; margin-left:9px;
}
.timeline-item:before {
    content:""; position:absolute; left:-6px; top:1px;
    width:10px; height:10px; background:#3b70df;
    border-radius:50%;
}
.timeline-item strong { font-size:13px; }
.timeline-item p {
    color:#7b89a1; font-size:12px; margin:5px 0 0;
}
.alert {
    padding:14px 16px; border-radius:12px;
    background:#fff6e6; color:#906018;
    font-size:12px; line-height:1.6;
    margin-bottom:17px;
}
.audit-grid {
    display:grid; grid-template-columns:repeat(4,1fr);
    gap:15px; margin-bottom:19px;
}
.audit-item {
    padding:20px; border-radius:15px;
    border:1px solid var(--border); background:white;
}
.audit-item b { font-size:25px; display:block; margin-top:10px; }
.audit-item span { font-size:11px; color:var(--muted); }
.footer-note {
    color:#9ba7ba; text-align:center; font-size:11px;
    margin-top:35px;
}
@media(max-width:1100px) {
    .kpis { grid-template-columns:repeat(2,1fr); }
    .two-col { grid-template-columns:1fr; }
}
@media(max-width:780px) {
    .shell { display:block; }
    .sidebar {
        width:100%; height:auto; position:static;
        padding:12px; overflow-x:auto;
    }
    .brand { padding:8px; border:none; }
    .nav-label,.sidebar-bottom { display:none; }
    .nav {
        display:flex; width:max-content; gap:4px;
    }
    .nav-item { width:auto; margin:2px; padding:10px; }
    .topbar { padding:0 17px; height:57px; }
    .topright .pill { display:none; }
    .content { padding:20px 14px; }
    h1 { font-size:24px; }
    .hero { padding:22px; }
    .hero h2 { font-size:20px; }
    .hero-tag { display:none; }
    .kpis { gap:10px; }
    .kpi { padding:14px; }
    .kpi strong { font-size:21px; }
    .audit-grid { grid-template-columns:repeat(2,1fr); }
    .headline { display:block; }
}

/* CREWSAFE_UI_CLEANUP_V2 */

.headline > .tag.neutral {
    display: none !important;
}

.topright .pill {
    display: none !important;
}

.sidebar-bottom {
    display: none !important;
}

</style>

<style>
#view-overview > :not(#crewsafe-copilot-host) {
    display: none !important;
}

.content:has(#view-overview.active) .headline { margin-bottom: 6px; }
#crewsafe-copilot-host {
    display: block !important;
    width: 100%;
    min-width: 0;
}

#crewsafe-copilot-frame {
    width: 100%;
    height: clamp(380px, calc(100vh - 225px), 900px);
    border: 0;
    border-radius: 14px;
    background: #f4f7fc;
}
</style>

</head>

<body>
<div class="shell">
<aside class="sidebar">
    <div class="brand" style="justify-content:center;">
        <img id="indigo-sidebar-logo" src="data:image/webp;base64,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" alt="IndiGo" style="display:block;width:100%;max-width:200px;height:auto;object-fit:contain;border-radius:5px;">
    </div>

    <div class="nav-label">WORKSPACE</div>
    <nav class="nav">
        <button class="nav-item active" data-view="overview"><span>&#10022;</span> 6E Copilot</button>
        <button class="nav-item" data-view="flights">
            <span>✈</span> Flight Roster
        </button>
        <button class="nav-item" data-view="crew">
            <span>♙</span> Crew Directory
        </button>
        <button class="nav-item" data-view="audit">
            <span>⬡</span> FDP &amp; FDTL Review
        </button>
        <button class="nav-item" data-view="catering">
            <span>&#127860;</span> AI Catering Optimizer
        </button>
    </nav>

    <div class="sidebar-bottom">
        <div class="system-indicator">
            <strong><span class="green-dot"></span>V3 roster selected</strong>
            <small>Read-only local dataset</small>
            <small>Historical proposed assignments</small>
        </div>
    </div>
</aside>

<div class="main">
    <header class="topbar">
        <div class="breadcrumb">
            Crew Operations / <b id="breadcrumb">Overview</b>
        </div>
        <div class="topright">
            <span class="pill">V3 · COMPLETED ASSIGNMENTS</span>
            <div class="avatar">AI</div>
        </div>
    </header>

    <main class="content">
        <div class="headline">
            <div>
                <div class="eyebrow">OPERATIONS COMMAND CENTER</div>
                <h1 id="page-title">6E Copilot</h1>
                <p class="subtitle" id="page-subtitle">Conversational airline operations and analytics intelligence.</p>
            </div>
            <span class="tag neutral">● Historical dataset</span>
        </div>

        <!-- OVERVIEW -->
        <section class="section active" id="view-overview">
    <!-- CREWSAFE_6E_COPILOT_INTEGRATION_V1 -->
    <div id="crewsafe-copilot-host">
        <iframe
            id="crewsafe-copilot-frame"
            src="http://127.0.0.1:8501/?embed=true"
            title="6E Copilot - Conversational Analytics"
            loading="eager">
        </iframe>
    </div>

            <div class="hero">
                <div>
                    <h2>One view of your entire crew operation.</h2>
                </div>
                <div class="hero-tag">CREWSAFE · FLIGHT OPERATIONS</div>
            </div>

            <div class="kpis">
                <div class="kpi">
                    <div class="kpi-icon">✈</div>
                    <small>Complete proposed flights</small>
                    <strong id="k-flights">—</strong>
                    <div class="foot">Active roster records</div>
                </div>
                <div class="kpi">
                    <div class="kpi-icon">♙</div>
                    <small>Operating crew positions</small>
                    <strong id="k-positions">—</strong>
                    <div class="foot">Recorded flight assignments</div>
                </div>
                <div class="kpi">
                    <div class="kpi-icon">⇄</div>
                    <small>Proposed deadheads</small>
                    <strong id="k-deadheads">—</strong>
                    <div class="foot">Non-operating movements</div>
                </div>
                <div class="kpi">
                    <div class="kpi-icon">◉</div>
                    <small>Proposed coverage</small>
                    <strong id="k-coverage">—</strong>
                    <div class="foot">Of eligible source flights</div>
                </div>
            </div>

            <div class="two-col">
                <div class="panel">
                    <div class="panel-head">
                        <h2>Top departure stations</h2>
                        <span class="muted small">By staffed flights</span>
                    </div>
                    <div class="panel-body" id="hub-bars">
                        Loading airport distribution...
                    </div>
                </div>
                <div class="panel">
                    <div class="panel-head">
                        <h2>Roster completeness</h2>
                        <span class="tag">V3 proposal</span>
                    </div>
                    <div class="panel-body">
                        <div class="metric-line">
                            <span>Complete crew teams</span>
                            <b id="coverage-label">—</b>
                        </div>
                        <div class="track">
                            <div id="coverage-fill" class="fill"
                                 style="width:0%"></div>
                        </div>
                        <p class="small muted">
                            The operational flight list includes complete
                            proposed teams only. Held flights are excluded.
                        </p>
                        <hr style="border:0;border-top:1px solid #edf0f6;
                                   margin:22px 0">
                        <div class="eyebrow">AIRCRAFT DISTRIBUTION</div>
                        <div id="fleet-bars"></div>
                    </div>
                </div>
            </div>

            <div class="panel">
                <div class="panel-head">
                    <h2>Recent scheduled roster entries</h2>
                    <button class="btn" onclick="go('flights')">
                        Explore all flights
                    </button>
                </div>
                <div class="table-wrap">
                    <table>
                        <thead>
                            <tr>
                                <th>Flight</th><th>Route</th>
                                <th>Departure (IST)</th>
                                <th>Aircraft</th><th>Assignment</th>
                            </tr>
                        </thead>
                        <tbody id="overview-rows"></tbody>
                    </table>
                </div>
            </div>
        </section>

        <!-- FLIGHT ROSTER -->
        <section class="section" id="view-flights">
            <div class="toolbar">
                <input id="flight-q" class="field search"
                    placeholder="Search flight number, airport or record ID">
                <input id="flight-day" class="field" type="date">
                <button class="btn primary" onclick="loadFlights(1)">
                    Search flights
                </button>
                <button class="btn" onclick="exportVisible()">
                    Export visible CSV
                </button>
            </div>
            <div class="panel">
                <div class="panel-head">
                    <h2>Assigned flight manifest</h2>
                    <span class="tag">Complete team only</span>
                </div>
                <div class="table-wrap">
                    <table>
                        <thead>
                            <tr>
                                <th>Flight</th><th>Route</th>
                                <th>Scheduled departure (IST)</th>
                                <th>Arrival (IST)</th>
                                <th>Aircraft</th><th>Status</th>
                            </tr>
                        </thead>
                        <tbody id="flight-rows"></tbody>
                    </table>
                </div>
                <div class="table-foot">
                    <span id="flight-page-info" class="muted small"></span>
                    <div>
                        <button class="btn" onclick="loadFlights(flightPage-1)">
                            Previous
                        </button>
                        <button class="btn" onclick="loadFlights(flightPage+1)">
                            Next
                        </button>
                    </div>
                </div>
            </div>
        </section>

        <!-- CREW DIRECTORY -->
        <section class="section" id="view-crew">
            <div class="toolbar">
                <input id="crew-q" class="field search"
                    placeholder="Search employee name, IGA code or base">
                <select id="crew-role" class="field">
                    <option value="">All roles</option>
                    <option value="CAPTAIN">Captains</option>
                    <option value="FIRST_OFFICER">First Officers</option>
                    <option value="SENIOR">Senior cabin</option>
                    <option value="CABIN">Cabin attendants</option>
                </select>
                <button class="btn primary" onclick="loadCrew(1)">
                    Search crew
                </button>
            </div>
            <div class="panel">
                <div class="panel-head">
                    <h2>Crew source directory</h2>
                    <span class="muted small">Select a crew member for movements</span>
                </div>
                <div class="table-wrap">
                    <table>
                        <thead>
                            <tr>
                                <th>Employee</th><th>IGA ID</th>
                                <th>Position</th><th>Home Base</th>
                                <th>Fleet endorsements</th>
                            </tr>
                        </thead>
                        <tbody id="crew-rows"></tbody>
                    </table>
                </div>
                <div class="table-foot">
                    <span id="crew-page-info" class="muted small"></span>
                    <div>
                        <button class="btn" onclick="loadCrew(crewPage-1)">
                            Previous
                        </button>
                        <button class="btn" onclick="loadCrew(crewPage+1)">
                            Next
                        </button>
                    </div>
                </div>
            </div>
        </section>

        <!-- AUDIT -->
        <section class="section" id="view-audit">
            <div class="alert">
                Your DGCA planning-screen results are provisional.
                A planning pass is not operator approval or regulatory
                certification. Duties marked unresolved were not
                individually cleared.
            </div>
            <div class="audit-grid" id="audit-cards"></div>
            <div class="panel">
                <div class="panel-head">
                    <h2>Rule-screening findings</h2>
                    <span class="tag amber">Review required</span>
                </div>
                <div class="table-wrap">
                    <table>
                        <thead>
                            <tr>
                                <th>IGA</th><th>Role</th>
                                <th>Flight source line</th>
                                <th>Finding status</th><th>Reason</th>
                            </tr>
                        </thead>
                        <tbody id="audit-rows"></tbody>
                    </table>
                </div>
            </div>
        </section>

        
        <!-- AI CATERING OPTIMIZER -->
        <section class="section" id="view-catering">
            <iframe
                src="/catering-optimizer"
                title="6E AI Catering Optimizer"
                loading="lazy"
                style="
                    width:100%;
                    height:1150px;
                    border:0;
                    border-radius:16px;
                    background:white;
                "
            ></iframe>
        </section>

<div class="footer-note">
            CrewSafe AI · Local planning prototype ·
            No live dispatch, booking or DGCA approval connection
        </div>
    </main>
</div>
</div>

<!-- DETAILS DRAWER -->
<div id="overlay" class="drawer-overlay" onclick="closeDrawer()"></div>
<div id="drawer" class="drawer">
    <div class="drawer-top">
        <button onclick="closeDrawer()">✕</button>
        <div class="eyebrow" style="color:#c4d7ff">RECORD DETAILS</div>
        <h1 id="drawer-title" style="margin:9px 0">Loading...</h1>
        <div id="drawer-subtitle" style="color:#d7e5ff"></div>
    </div>
    <div id="drawer-body" class="drawer-content"></div>
</div>

<script>

// Flight roster status based on scheduled arrival
function flightStatus(f) {
    const arrival = Number(f.arr) * 1000;

    if (!Number.isFinite(arrival) || arrival <= 0) {
        return "Roster Assigned";
    }

    if (arrival < Date.now()) {
        return "Historical Roster";
    }

    return "Upcoming Roster";
}

const $ = id => document.getElementById(id);
const N = value => Number(value || 0).toLocaleString("en-IN");

function safe(value) {
    return String(value ?? "—")
        .replace(/&/g,"&amp;")
        .replace(/</g,"&lt;")
        .replace(/>/g,"&gt;")
        .replace(/"/g,"&quot;")
        .replace(/'/g,"&#39;");
}

function timeIST(value) {
    if (value === null || value === undefined || value === "") {
        return "—";
    }
    const date = new Date(Number(value) * 1000);
    if (isNaN(date.getTime())) return "—";
    return date.toLocaleString("en-IN", {
        timeZone:"Asia/Kolkata",
        day:"2-digit",month:"short",year:"numeric",
        hour:"2-digit",minute:"2-digit",hour12:false
    });
}

async function api(path) {
    const response = await fetch(path);
    const data = await response.json();
    if (!response.ok) {
        throw new Error(data.error || "Unable to load data");
    }
    return data;
}

function showError(message) {
    alert("CrewSafe AI: " + message);
}

const titles = {
    catering:["AI Catering Optimizer",
        "Demand forecasting, uplift and waste intelligence."],

    overview:["6E Copilot","Conversational airline operations and analytics intelligence."],
    flights:["Flight Roster Explorer","Find a flight and inspect its complete operating team."],
    crew:["Crew Directory","Search source crew profiles and their roster movements."],
    audit:["FDP & FDTL Review","Examine available provisional planning-screen findings."]
};

let flightPage=1, crewPage=1;
let visibleFlights=[];

function go(view) {
    window.scrollTo(0, 0);
    document.querySelectorAll(".section").forEach(el =>
        el.classList.toggle("active",el.id==="view-"+view)
    );
    document.querySelectorAll(".nav-item").forEach(el =>
        el.classList.toggle("active",el.dataset.view===view)
    );
    $("page-title").textContent=titles[view][0];
    $("page-subtitle").textContent=titles[view][1];
    $("page-subtitle").style.display = titles[view][1] ? "" : "none";
    $("breadcrumb").textContent=titles[view][0];

    if(view==="flights") loadFlights(1);
    if(view==="crew") loadCrew(1);
    if(view==="audit") loadAudit();
}

document.querySelectorAll(".nav-item").forEach(el =>
    el.addEventListener("click",()=>go(el.dataset.view))
);

function flightTr(f) {
    return `
    <tr class="clickable" onclick="openFlight(${Number(f.source_line)})">
      <td><span class="flightcode">${safe(f.flight_no)}</span></td>
      <td><b>${safe(f.origin)}</b> → <b>${safe(f.dest)}</b></td>
      <td>${timeIST(f.dep)}</td>
      <td>${timeIST(f.arr)}</td>
      <td>${safe(f.aircraft_type || f.fleet)}</td>
      <td><span class="tag">${safe(flightStatus(f))}</span></td>
    </tr>`;
}

async function loadOverview() {
    try {
        const [d, flights] = await Promise.all([
            api("/api/overview"),
            api("/api/flights?size=8")
        ]);

        $("k-flights").textContent=N(d.proposed);
        $("k-positions").textContent=N(d.positions);
        $("k-deadheads").textContent=N(d.deadheads);
        $("k-coverage").textContent=d.coverage+"%";

        $("coverage-label").textContent=d.coverage+"%";
        $("coverage-fill").style.width=d.coverage+"%";

        const maxHub=Math.max(1,...d.hubs.map(x=>x.flights));
        $("hub-bars").innerHTML=d.hubs.map(x=>`
            <div class="bar-row">
                <b>${safe(x.airport)}</b>
                <div class="track">
                    <div class="fill"
                         style="width:${100*x.flights/maxHub}%"></div>
                </div>
                <span class="count">${N(x.flights)}</span>
            </div>`).join("");

        const maxFleet=Math.max(1,...d.fleets.map(x=>x.flights));
        $("fleet-bars").innerHTML=d.fleets.map(x=>`
            <div style="margin-top:17px">
                <div class="metric-line">
                    <span>${safe(x.aircraft)}</span>
                    <b>${N(x.flights)}</b>
                </div>
                <div class="track">
                    <div class="fill"
                         style="width:${100*x.flights/maxFleet}%"></div>
                </div>
            </div>`).join("");

        $("overview-rows").innerHTML=flights.items.map(f=>`
            <tr class="clickable" onclick="openFlight(${Number(f.source_line)})">
                <td class="flightcode">${safe(f.flight_no)}</td>
                <td>${safe(f.origin)} → ${safe(f.dest)}</td>
                <td>${timeIST(f.dep)}</td>
                <td>${safe(f.aircraft_type || f.fleet)}</td>
                <td><span class="tag">Complete proposal</span></td>
            </tr>
        `).join("");
    } catch(error) {
        showError(error.message);
    }
}

async function loadFlights(page) {
    if(page<1) return;
    const q=encodeURIComponent($("flight-q").value);
    const day=encodeURIComponent($("flight-day").value);

    try {
        const d=await api(
            `/api/flights?page=${page}&size=30&q=${q}&day=${day}`
        );

        if(page>1 && !d.items.length) return;

        flightPage=page;
        visibleFlights=d.items;

        $("flight-rows").innerHTML=d.items.length
            ? d.items.map(flightTr).join("")
            : `<tr><td colspan="6" class="empty">
                No complete proposed flight matches this search.
              </td></tr>`;

        $("flight-page-info").textContent=
            `Page ${page} · ${d.items.length} records shown`;

    } catch(error) {
        showError(error.message);
    }
}

async function loadCrew(page) {
    if(page<1) return;
    const q=encodeURIComponent($("crew-q").value);
    const role=encodeURIComponent($("crew-role").value);

    try {
        const d=await api(
            `/api/crew?page=${page}&q=${q}&role=${role}`
        );
        if(page>1 && !d.items.length) return;

        crewPage=page;
        $("crew-rows").innerHTML=d.items.length
          ? d.items.map(c=>`
            <tr class="clickable"
                onclick='openCrew(${JSON.stringify(c.iga)})'>
                <td><b>${safe(c.name)}</b></td>
                <td class="flightcode">${safe(c.iga)}</td>
                <td>${safe(c.role)}</td>
                <td>${safe(c.base)}</td>
                <td>${safe(c.endorsements)}</td>
            </tr>`).join("")
          : `<tr><td colspan="5" class="empty">
              No source-directory crew member found.
             </td></tr>`;

        $("crew-page-info").textContent=`Page ${page}`;
    } catch(error) {
        showError(error.message);
    }
}

async function loadAudit() {
    try {
        const d=await api("/api/audit");

        if(!d.available) {
            $("audit-cards").innerHTML=
                `<div class="alert">No rule_checks table is present.
                Run your V3 planning-rule audit first.</div>`;
            $("audit-rows").innerHTML="";
            return;
        }

        $("audit-cards").innerHTML=d.statuses.map(x=>`
            <div class="audit-item">
                <span>${safe(x.status.replaceAll("_"," "))}</span>
                <b>${N(x.count)}</b>
            </div>
        `).join("");

        $("audit-rows").innerHTML=d.findings.map(x=>`
            <tr>
                <td class="flightcode">${safe(x.iga)}</td>
                <td>${safe(x.role)}</td>
                <td>${safe(x.first_source_line)}</td>
                <td><span class="tag amber">
                    ${safe(x.screening_status)}
                </span></td>
                <td style="white-space:normal;max-width:380px">
                    ${safe(x.findings_json)}
                </td>
            </tr>
        `).join("") || `<tr><td colspan="5" class="empty">
            No initial failure/review records available.
        </td></tr>`;

    } catch(error) {
        showError(error.message);
    }
}

function openDrawer(title, subtitle) {
    $("drawer-title").textContent=title;
    $("drawer-subtitle").textContent=subtitle;
    $("drawer-body").innerHTML="<p>Loading record...</p>";
    $("overlay").classList.add("open");
    $("drawer").classList.add("open");
}

function closeDrawer() {
    $("overlay").classList.remove("open");
    $("drawer").classList.remove("open");
}

function personHtml(c) {
    const initials=(c.name || c.iga || "?")
        .split(" ").filter(Boolean)
        .slice(0,2).map(x=>x[0]).join("").toUpperCase();

    return `
    <div class="person">
        <div class="person-face">${safe(initials)}</div>
        <div style="flex:1">
            <div class="person-name">${safe(c.name || c.iga)}</div>
            <div class="person-meta">
                ${safe(c.iga)} · ${safe(c.role)}
                · Base ${safe(c.base)}
            </div>
        </div>
        <span class="tag neutral">
            ${safe(c.movement_type)}
        </span>
    </div>`;
}

async function openFlight(id) {
    openDrawer("Flight manifest","Source record #"+id);

    try {
        const d=await api(`/api/flight/${id}`);
        const f=d.flight;

        $("drawer-title").textContent=f.flight_no || "Flight";
        $("drawer-subtitle").textContent=
            `${f.origin} → ${f.dest} · Complete proposed crew`;

        const operating=d.crew.filter(c=>
            ["OPERATE","OPERATING"].includes(String(c.movement_type).toUpperCase())
        );
        const positioning=d.crew.filter(c=>
            ["DEADHEAD","POSITIONING"].includes(
                String(c.movement_type).toUpperCase()
            )
        );

        $("drawer-body").innerHTML=`
            
            <div class="detail-grid">
                <div class="detail-box">
                    <span>Origin → destination</span>
                    <strong>${safe(f.origin)} → ${safe(f.dest)}</strong>
                </div>
                <div class="detail-box">
                    <span>Aircraft</span>
                    <strong>${safe(f.aircraft_type || f.fleet)}</strong>
                </div>
                <div class="detail-box">
                    <span>Scheduled departure · IST</span>
                    <strong>${timeIST(f.dep)}</strong>
                </div>
                <div class="detail-box">
                    <span>Estimated arrival · IST</span>
                    <strong>${timeIST(f.arr)}</strong>
                </div>
                <div class="detail-box" style="grid-column:1/-1">
                    <span>Flight duration</span>
                    <strong>${safe(f.ft)} hours</strong>
                </div>
                
            </div>

            <div class="panel">
                <div class="panel-head">
                    <h2>Operating crew (${operating.length})</h2>
                    <span class="tag">Proposed assignment</span>
                </div>
                <div class="panel-body">
                    ${operating.map(personHtml).join("")
                      || '<p class="muted">No movement records found.</p>'}
                </div>
            </div>

            ${positioning.length ? `
            <div class="panel" style="margin-top:15px">
                <div class="panel-head">
                    <h2>Positioning passengers</h2>
                </div>
                <div class="panel-body">
                    ${positioning.map(personHtml).join("")}
                </div>
            </div>` : ""}
        `;
    } catch(error) {
        $("drawer-body").textContent=error.message;
    }
}

async function openCrew(iga) {
    openDrawer(iga,"Crew source profile");

    try {
        const d=await api("/api/crew/"+encodeURIComponent(iga));
        const p=d.profile;

        $("drawer-title").textContent=p.name || iga;
        $("drawer-subtitle").textContent=
            `${p.iga} · ${p.role} · ${p.base}`;

        $("drawer-body").innerHTML=`
            <div class="detail-grid">
                <div class="detail-box">
                    <span>Employee ID</span>
                    <strong>${safe(p.iga)}</strong>
                </div>
                <div class="detail-box">
                    <span>Designation</span>
                    <strong>${safe(p.role)}</strong>
                </div>
                <div class="detail-box">
                    <span>Home base</span>
                    <strong>${safe(p.base)}</strong>
                </div>
                <div class="detail-box">
                    <span>Endorsements from source</span>
                    <strong>${safe(p.endorsements)}</strong>
                </div>
            </div>
            <div class="panel">
                <div class="panel-head">
                    <h2>Recent recorded roster movements</h2>
                </div>
                <div class="panel-body">
                    ${d.movements.map(m=>`
                        <div class="timeline-item">
                            <strong>
                                ${safe(m.flight_no)} ·
                                ${safe(m.origin)} → ${safe(m.dest)}
                            </strong>
                            <p>
                                ${timeIST(m.dep_utc)} ·
                                ${safe(m.movement_type)}
                            </p>
                        </div>
                    `).join("")
                    || '<p class="muted">No movements recorded.</p>'}
                </div>
            </div>
        `;
    } catch(error) {
        $("drawer-body").textContent=error.message;
    }
}

function exportVisible() {
    if(!visibleFlights.length) {
        alert("No visible flight rows to export.");
        return;
    }

    const fields=[
        "flight_no","origin","dest","day",
        "dep","arr","aircraft_type","source_line"
    ];

    const csv=[
        fields.join(","),
        ...visibleFlights.map(r=>
            fields.map(f=>
                `"${String(r[f]??"").replaceAll('"','""')}"`
            ).join(",")
        )
    ].join("\r\n");

    const blob=new Blob([csv],{
        type:"text/csv;charset=utf-8"
    });
    const link=document.createElement("a");
    link.href=URL.createObjectURL(blob);
    link.download="crewsafe_visible_flights.csv";
    link.click();
    URL.revokeObjectURL(link.href);
}

let searchTimer;
$("flight-q").addEventListener("input",()=>{
    clearTimeout(searchTimer);
    searchTimer=setTimeout(()=>loadFlights(1),400);
});
$("flight-day").addEventListener("change",()=>loadFlights(1));
$("crew-q").addEventListener("keydown",e=>{
    if(e.key==="Enter") loadCrew(1);
});
$("crew-role").addEventListener("change",()=>loadCrew(1));
document.addEventListener("keydown",e=>{
    if(e.key==="Escape") closeDrawer();
});

// Copilot is the landing view; legacy overview is hidden.
</script>
</body>
</html>
'''


@app.get("/")
def index():
    return Response(HTML, mimetype="text/html")



@app.get("/favicon.ico")
def favicon():
    return "", 204


from werkzeug.exceptions import HTTPException

@app.errorhandler(Exception)
def error_handler(error):
    if isinstance(error, HTTPException):
        return error
    # Show a useful message when the local database is missing.
    if request.path.startswith("/api/"):
        return jsonify({
            "error": str(error)
        }), 500
    raise error



# CREWSAFE_DGCA_INTELLIGENCE_INTEGRATION

import importlib.util as _dgca_import
from functools import lru_cache as _dgca_cache
from pathlib import Path as _DGCA_Path
from flask import (
    jsonify as _dgca_jsonify,
    request as _dgca_request,
    Response as _dgca_Response
)

_DGCA_MODULE_PATH = (
    _DGCA_Path(__file__).resolve().parent
    / "crewsafe_dgca_intelligence_v2.py"
)


@_dgca_cache(maxsize=1)
def _dgca_engine():
    spec = _dgca_import.spec_from_file_location(
        "_crewsafe_dgca_embedded",
        _DGCA_MODULE_PATH
    )

    if spec is None or spec.loader is None:
        raise RuntimeError(
            "DGCA Intelligence module unavailable."
        )

    module = _dgca_import.module_from_spec(spec)
    spec.loader.exec_module(module)

    return module


@app.get("/api/dgca-intelligence/audit")
def _dgca_integrated_audit():
    iga = _dgca_request.args.get(
        "iga", ""
    ).strip()

    if not iga:
        return _dgca_jsonify({
            "error": "Enter crew IGA."
        }), 400

    try:
        result = _dgca_engine().analyze(iga)
        return _dgca_jsonify(result)

    except ValueError as exc:
        return _dgca_jsonify({
            "error": str(exc)
        }), 400

    except Exception as exc:
        app.logger.exception(
            "DGCA intelligence analysis failed."
        )

        return _dgca_jsonify({
            "error": (
                "DGCA screening unavailable: "
                + type(exc).__name__
            )
        }), 500


@app.get("/dgca-intelligence")
def _dgca_integrated_screen():
    module = _dgca_engine()

    html = module.HTML

    # Do not call the original dashboard's
    # existing /api/audit endpoint.
    original_api = "/api/audit?iga="
    integrated_api = (
        "/api/dgca-intelligence/audit?iga="
    )

    if original_api not in html:
        raise RuntimeError(
            "FDTL interface API endpoint not found."
        )

    html = html.replace(
        original_api, integrated_api
    )

    # Improve labels in the existing interface.
    html = html.replace(
        "<th>FDP hours</th>",
        "<th>FDP / Limit / Headroom</th>"
    )

    html = html.replace(
        "<th>7-day flight hours</th>",
        "<th>Estimated 7-day flying</th>"
    )

    html = html.replace(
        "<td>${safe(d.screen.fdp_hours)}</td>",
        """<td>
          <strong>${safe(d.screen.fdp_hours)}</strong>
          <div class="muted">
           Limit: ${safe(
             d.screen.fdp_limit_hours ?? "N/A"
           )} h
          </div>
          <div class="muted">
           Headroom: ${safe(
             d.screen.fdp_headroom_hours ?? "N/A"
           )} h
          </div>
         </td>"""
    )

    html = html.replace(
        "ML unusual percentile:",
        "ML anomaly percentile (not fatigue risk):"
    )

    html = html.replace(
        "<body>",
        """<body>
        <div style="
           background:#fff5df;
           padding:12px 22px;
           color:#71501a;
           border-bottom:1px solid #eed29a;
           font:13px Segoe UI,Arial,sans-serif;
        ">
         Conditional DGCA planning screening only.
         V3 assignments and arrival times are
         estimated. Full-history compliance
         is not established.
        </div>""",
        1
    )

    return _dgca_Response(
        html, mimetype="text/html"
    )


_DGCA_LAUNCHER_HTML = r"""
<!-- CREWSAFE_DGCA_NAVIGATION -->
<button
 id="crewsafe-dgca-launch"
 type="button"
 style="
   display:block;
   width:calc(100% - 24px);
   margin:12px;
   padding:13px 10px;
   border:1px solid #8798e9;
   border-radius:10px;
   background:#2c3a9b;
   color:white;
   cursor:pointer;
   font:600 13px Segoe UI,Arial,sans-serif;
 ">
 DGCA FDTL Intelligence
</button>

<div
 id="crewsafe-dgca-panel"
 style="
   display:none;
   position:fixed;
   inset:0;
   background:#f1f4fa;
   z-index:2147483000;
 ">
 <div style="
   height:58px;
   display:flex;
   align-items:center;
   justify-content:space-between;
   gap:15px;
   background:#132c77;
   color:white;
   padding:0 24px;
 ">
  <strong style="
   font:650 17px Segoe UI,Arial,sans-serif;
  ">
   6E CrewSafe AI - DGCA FDTL Intelligence
  </strong>

  <button
   id="crewsafe-dgca-back"
   type="button"
   style="
    padding:10px 15px;
    border:1px solid #98a9e5;
    background:#294bb2;
    color:white;
    border-radius:8px;
    cursor:pointer;
   ">
   Back to Dashboard
  </button>
 </div>

 <iframe
  id="crewsafe-dgca-frame"
  title="DGCA FDTL Screening"
  src="/dgca-intelligence"
  style="
   display:block;
   border:0;
   width:100%;
   height:calc(100% - 58px);
   background:#f3f6fb;
  ">
 </iframe>
</div>

<script>
(function(){
  const launch = document.getElementById(
    "crewsafe-dgca-launch"
  );

  const panel = document.getElementById(
    "crewsafe-dgca-panel"
  );

  const back = document.getElementById(
    "crewsafe-dgca-back"
  );


  // Keep the original FDTL Review sidebar entry.
  // Hide the duplicate DGCA Intelligence sidebar item.
  launch.style.display = "none";
  document.body.appendChild(launch);

  function mountIntegratedFdtl() {
    const headings = Array.from(
      document.querySelectorAll("h1,h2,h3")
    );

    const heading = headings.find(element =>
      element.getClientRects().length > 0 &&
      /Duty\s*&\s*FDTL\s*Review/i.test(
        element.textContent || ""
      )
    );

    if (!heading) return;

    if (
      document.getElementById(
        "crewsafe-fdtl-integrated-ai"
      )
    ) return;

    const section = document.createElement("details");

    section.id = "crewsafe-fdtl-integrated-ai";

    section.style.cssText = [
      "margin:20px 0",
      "border:1px solid #d6e0f3",
      "border-radius:14px",
      "background:#ffffff",
      "overflow:hidden",
      "box-shadow:0 3px 14px rgba(25,49,100,.05)"
    ].join(";");

    const summary = document.createElement("summary");

    summary.textContent =
      "? AI Intelligence ? DGCA Duty Analysis & Delay Impact";

    summary.style.cssText = [
      "cursor:pointer",
      "padding:20px 23px",
      "background:#eaf0ff",
      "color:#173c95",
      "font:650 15px Segoe UI,Arial,sans-serif"
    ].join(";");

    const description = document.createElement("p");

    description.textContent =
      "Investigate crew-specific duties, FDP limits, " +
      "headroom, regulatory findings and delay scenarios. " +
      "All results remain provisional.";

    description.style.cssText = [
      "margin:15px 20px",
      "color:#627391",
      "font:13px Segoe UI,Arial,sans-serif"
    ].join(";");

    section.appendChild(summary);
    section.appendChild(description);

    // Load the AI screen only when its section opens.
    section.addEventListener("toggle", function() {
      if (
        !section.open ||
        section.querySelector("iframe")
      ) return;

      const frame = document.createElement("iframe");

      frame.title =
        "CrewSafe DGCA AI Intelligence";

      frame.src = "/dgca-intelligence";

      frame.style.cssText = [
        "display:block",
        "width:100%",
        "height:850px",
        "border:0",
        "background:#f4f6fb"
      ].join(";");

      section.appendChild(frame);
    });

    // Integrate the AI panel directly into the
    // EXISTING Duty & FDTL Review content.
    heading.insertAdjacentElement(
      "afterend", section
    );
  }

  mountIntegratedFdtl();

  // Handles dashboards that change pages dynamically.
  let mounting = false;

  const observer = new MutationObserver(function() {
    if (mounting) return;
    mounting = true;

    requestAnimationFrame(function() {
      mounting = false;
      mountIntegratedFdtl();
    });
  });

  observer.observe(document.body, {
    childList:true,
    subtree:true,
    characterData:true
  });

  launch.addEventListener("click",function(){
    panel.style.display = "block";
    document.body.style.overflow = "hidden";
  });

  back.addEventListener("click",function(){
    panel.style.display = "none";
    document.body.style.overflow = "";
  });
})();
</script>

<script>
/* CREWSAFE_HIDE_FDTL_SUMMARY_CARDS */
(function(){

  const labels = [
    "PRIOR DUTY UNRESOLVED",
    "PLANNING SCREEN PASSED",
    "PLANNING SCREEN FAILED",
    "REVIEW REQUIRED"
  ];

  function normalize(value){
    return String(value || "")
      .replace(/[_\s]+/g, " ")
      .trim()
      .toUpperCase();
  }

  function hideFdtlCards(){

    const activePage = Array.from(
      document.querySelectorAll("h1,h2,h3")
    ).some(element =>
      element.getClientRects().length > 0 &&
      /Duty\s*&\s*FDTL\s*Review/i.test(
        element.textContent || ""
      )
    );

    if(!activePage) return;

    const candidates = Array.from(
      document.querySelectorAll(
        "div,section,article"
      )
    ).filter(element => {

      if(
        element.hasAttribute(
          "data-fdtl-summary-hidden"
        )
      ) return false;

      const value = normalize(
        element.textContent
      );

      if(value.length > 500) return false;

      return labels.every(label =>
        value.includes(label)
      );
    });

    if(!candidates.length) return;

    candidates.sort(
      (a,b) =>
        a.textContent.length -
        b.textContent.length
    );

    const container = candidates[0];

    container.setAttribute(
      "data-fdtl-summary-hidden",
      "true"
    );

    container.style.setProperty(
      "display",
      "none",
      "important"
    );
  }

  let scheduled = false;

  function scheduleUpdate(){
    if(scheduled) return;

    scheduled = true;

    requestAnimationFrame(function(){
      scheduled = false;
      hideFdtlCards();
    });
  }

  if(document.readyState === "loading"){
    document.addEventListener(
      "DOMContentLoaded",
      scheduleUpdate
    );
  }else{
    scheduleUpdate();
  }

  const observer = new MutationObserver(
    scheduleUpdate
  );

  observer.observe(document.body,{
    childList:true,
    subtree:true,
    characterData:true
  });

})();
</script>


<style>
/* CREWSAFE_FDTL_UNIFIED_UI_V3 */

#crewsafe-fdtl-tabs-v3 {
 display:flex;
 flex-wrap:wrap;
 gap:8px;
 margin:18px 0 20px;
 padding:7px;
 border:1px solid #dce4f1;
 border-radius:14px;
 background:#eaf0fa;
 width:100%;
}

#crewsafe-fdtl-tabs-v3 button {
 flex:1 1 220px;
 border:0;
 background:transparent;
 color:#485c83;
 padding:14px 17px;
 border-radius:10px;
 font:600 14px "Segoe UI",Arial,sans-serif;
 cursor:pointer;
}

#crewsafe-fdtl-tabs-v3 button.active {
 background:#2857c5;
 color:white;
 box-shadow:0 3px 10px #142e701f;
}

#crewsafe-fdtl-integrated-ai {
 width:100% !important;
 max-width:none !important;
 border:0 !important;
 box-shadow:none !important;
 background:transparent !important;
 overflow:visible !important;
 margin:0 0 20px !important;
}

#crewsafe-fdtl-integrated-ai > summary {
 display:none !important;
}

.crewsafe-fdtl-chip {
 display:inline-block;
 margin:3px 5px 3px 0;
 padding:6px 9px;
 border-radius:8px;
 background:#edf2fc;
 color:#28447f;
 font:500 12px "Segoe UI",Arial,sans-serif;
 line-height:1.4;
}

.crewsafe-fdtl-chip.block {
 background:#fff0e9;
 color:#a23e23;
}

.crewsafe-fdtl-chip.evidence {
 background:#f0f2f7;
 color:#56667f;
}

.crewsafe-fdtl-chip.review {
 background:#fff5de;
 color:#936000;
}

.crewsafe-fdtl-result {
 display:inline-block;
 padding:7px 10px;
 border-radius:9px;
 font:650 12px "Segoe UI",Arial,sans-serif;
 white-space:normal;
}

.crewsafe-fdtl-result.block {
 color:#a63d21;
 background:#fff0e9;
}

.crewsafe-fdtl-result.review {
 color:#956400;
 background:#fff3d9;
}

.crewsafe-fdtl-result.passed {
 color:#08784e;
 background:#e8f6ee;
}

.crewsafe-fdtl-toolbar {
 display:flex;
 flex-wrap:wrap;
 gap:10px;
 align-items:center;
 margin:12px 0 17px;
}

.crewsafe-fdtl-toolbar input,
.crewsafe-fdtl-toolbar select {
 border:1px solid #d5dff0;
 border-radius:9px;
 padding:11px 12px;
 font:13px "Segoe UI",Arial,sans-serif;
 background:white;
 color:#18305d;
}

.crewsafe-fdtl-toolbar input {
 min-width:210px;
 flex:1;
}

.crewsafe-fdtl-note {
 color:#6a7895;
 font:12px/1.6 "Segoe UI",Arial,sans-serif;
 margin:12px 0;
}

.crewsafe-fdtl-table-scroll {
 overflow-x:auto;
}
</style>

<script>
/* CREWSAFE_FDTL_UNIFIED_UI_V3 */
(function () {
 "use strict";

 const FRIENDLY = {
  "ROLLING_24H_LANDINGS_LIMIT_EXCEEDED":
   "24-hour landings threshold flagged",

  "WEEKLY_REST_DEADLINE_EXCEEDED":
   "Weekly rest deadline flagged",

  "CABIN_WEEKLY_REST_DEADLINE_EXCEEDED":
   "Cabin weekly rest deadline flagged",

  "APPROVED_OPERATOR_SCHEME_NOT_VERIFIED":
   "Operator-approved scheme not verified",

  "ESTIMATED_DUTY_TIMELINE":
   "Estimated flight and duty times",

  "PRE_DATASET_HISTORY_NOT_AUTHENTICATED":
   "Previous duty/rest history not authenticated",

  "DUTY_INPUT_REVIEW_REQUIRED":
   "Duty input requires verification",

  "FDP_LIMIT_EXCEEDED":
   "Calculated FDP exceeds planning limit",

  "FLIGHT_TIME_LIMIT_EXCEEDED":
   "Calculated flying time exceeds planning limit",

  "DUTY_PERIOD_LIMIT_EXCEEDED":
   "Calculated duty period exceeds planning limit"
 };

 function readable(code) {
  if (FRIENDLY[code]) return FRIENDLY[code];

  return String(code)
   .replaceAll("_"," ")
   .toLowerCase()
   .replace(/\b\w/g, c=>c.toUpperCase());
 }

 function parseReasons(value) {
  const raw = String(value||"").trim();

  if(!raw) return [];

  try {
   const parsed = JSON.parse(raw);

   if(Array.isArray(parsed)) {
    return parsed.map(String);
   }
  } catch (_) {}

  const matches = raw.match(
   /\b[A-Z][A-Z0-9_]{4,}\b/g
  );

  return matches ? [...new Set(matches)] : [raw];
 }

 function resultInfo(code) {
  const value = String(code||"").trim();

  const map = {
   "PLANNING_SCREEN_FAILED":
    ["Planning screen blocked","block"],

   "PRIOR_DUTY_UNRESOLVED":
    ["Earlier duty unresolved","review"],

   "PLANNING_SCREEN_PASSED":
    ["Conditional planning pass","passed"],

   "REVIEW_REQUIRED":
    ["Further verification needed","review"]
  };

  return map[value] || [
   readable(value),"review"
  ];
 }

 function locateFindingCard() {
  const headings = Array.from(
   document.querySelectorAll("h1,h2,h3,h4")
  );

  const heading = headings.find(el =>
   /Rule.screening findings/i.test(
    el.textContent.trim()
   )
  );

  if(!heading) return null;

  let node = heading.parentElement;

  for(let i=0;i<7 && node;i++) {
   if(
    node.querySelector("table") &&
    node !== document.body &&
    !node.contains(
     document.getElementById(
      "crewsafe-fdtl-integrated-ai"
     )
    )
   ) {
    return node;
   }

   node = node.parentElement;
  }

  return null;
 }

 function enhanceTable(card) {
  const table = card.querySelector("table");

  if(!table) return;
  if(table.dataset.fdtlEnhancedV3) return;

  const headers = Array.from(
   table.querySelectorAll("thead th")
  );

  const names = headers.map(th =>
   th.textContent.trim().toUpperCase()
  );

  const reasonIndex = names.findIndex(
   name=>name==="REASON"
  );

  const statusIndex = names.findIndex(
   name=>name.includes("FINDING STATUS")
  );

  if(reasonIndex<0 || statusIndex<0) return;

  headers[reasonIndex].textContent =
   "Findings and evidence gaps";

  headers[statusIndex].textContent =
   "Planning screen result";

  const sourceIndex = names.findIndex(
   name=>name.includes("FLIGHT SOURCE LINE")
  );

  if(sourceIndex>=0) {
   headers[sourceIndex].textContent =
    "Source record";
  }

  const rows = Array.from(
   table.querySelectorAll("tbody tr")
  );

  rows.forEach(tr=>{
   const cells = Array.from(tr.cells);

   if(
    cells.length<=reasonIndex ||
    cells.length<=statusIndex
   ) return;

   const statusCell = cells[statusIndex];
   const reasonCell = cells[reasonIndex];

   const originalStatus =
    statusCell.textContent.trim();

   const originalReasons =
    reasonCell.textContent.trim();

   const codes = parseReasons(originalReasons);
   const info = resultInfo(originalStatus);

   tr.dataset.fdtlSearch = (
    tr.textContent+" "+codes.join(" ")
    +" "+codes.map(readable).join(" ")
   ).toLowerCase();

   statusCell.replaceChildren();

   const badge=document.createElement("span");

   badge.className =
    "crewsafe-fdtl-result "+info[1];

   badge.textContent=info[0];
   badge.title=originalStatus;

   statusCell.appendChild(badge);

   reasonCell.replaceChildren();

   codes.forEach(code=>{
    const chip=document.createElement("span");

    let category="evidence";

    if(code.includes("EXCEEDED")) {
     category="block";
    } else if(
     code.includes("REVIEW_REQUIRED")
    ) {
     category="review";
    }

    chip.className =
     "crewsafe-fdtl-chip "+category;

    chip.textContent=readable(code);
    chip.title="Technical finding: "+code;

    reasonCell.appendChild(chip);
   });

   if(codes.length===0) {
    reasonCell.textContent=
     "No detailed reason recorded";
   }
  });

  const toolbar=document.createElement("div");
  toolbar.className="crewsafe-fdtl-toolbar";

  const search=document.createElement("input");
  search.type="search";
  search.placeholder=
   "Search IGA, role, status, or finding";

  search.setAttribute(
   "aria-label","Search screening findings"
  );

  const filter=document.createElement("select");

  [
   ["","All screening outcomes"],
   ["block","Planning blocks"],
   ["review","Review / unresolved"],
   ["passed","Conditional passes"]
  ].forEach(([value,label])=>{
   const option=document.createElement("option");
   option.value=value;
   option.textContent=label;
   filter.appendChild(option);
  });

  const count=document.createElement("div");
  count.className="crewsafe-fdtl-note";

  toolbar.appendChild(search);
  toolbar.appendChild(filter);

  function applyFilter() {
   let visible=0;
   const term=search.value.trim().toLowerCase();

   rows.forEach(tr=>{
    const badge=tr.querySelector(
     ".crewsafe-fdtl-result"
    );

    const category=badge
     ?badge.className.split(" ").pop()
     :"";

    const matchesText=
     !term ||
     (tr.dataset.fdtlSearch||"").includes(term);

    const matchesStatus=
     !filter.value || category===filter.value;

    const show=matchesText && matchesStatus;

    tr.style.display=show?"":"none";

    if(show) visible++;
   });

   count.textContent=
    "Showing "+visible+" of "+rows.length+
    " currently loaded screening records. "+
    "This extract is not a complete full-year "+
    "DGCA compliance audit.";
  }

  search.addEventListener("input",applyFilter);
  filter.addEventListener("change",applyFilter);

  const parent=table.parentNode;

  parent.insertBefore(toolbar,table);
  parent.insertBefore(count,table);

  table.dataset.fdtlEnhancedV3="1";

  applyFilter();
 }

 function styleIframe(ai) {
  const iframe=ai.querySelector("iframe");
  if(!iframe || iframe.dataset.integratedV3) return;

  iframe.dataset.integratedV3="1";

  iframe.style.width="100%";
  iframe.style.height=
   "min(1050px, calc(100vh - 150px))";
  iframe.style.minHeight="680px";

  iframe.addEventListener("load",()=>{
   try {
    const inner=iframe.contentDocument;

    if(!inner) return;

    const style=inner.createElement("style");

    style.textContent=`
     header {display:none !important}
     main {
       max-width:none !important;
       padding:18px !important;
     }
     body {background:#f2f5fb !important}
    `;

    inner.head.appendChild(style);
   }catch(_){}
  });
 }

 function mountUnifiedFdtl() {
  const heading=Array.from(
   document.querySelectorAll("h1,h2,h3")
  ).find(el=>
   /Duty\s*&\s*FDTL\s*Review/i.test(
    el.textContent||""
   )
  );

  if(!heading) return;

  const ai=document.getElementById(
   "crewsafe-fdtl-integrated-ai"
  );

  const findings=locateFindingCard();

  if(!ai || !findings) return;

  enhanceTable(findings);

  const existing=document.getElementById(
   "crewsafe-fdtl-tabs-v3"
  );

  if(existing) {
   styleIframe(ai);
   return;
  }

  const tabs=document.createElement("div");

  tabs.id="crewsafe-fdtl-tabs-v3";

  const aiButton=document.createElement("button");
  aiButton.type="button";
  aiButton.textContent="AI Crew Investigation";

  const findingsButton=document.createElement("button");
  findingsButton.type="button";
  findingsButton.textContent="Screening Findings";

  tabs.appendChild(aiButton);
  tabs.appendChild(findingsButton);

  ai.parentNode.insertBefore(tabs,ai);

  function activate(which) {
   const isAI=which==="ai";

   aiButton.classList.toggle("active",isAI);
   findingsButton.classList.toggle(
    "active",!isAI
   );

   aiButton.setAttribute(
    "aria-pressed",String(isAI)
   );

   findingsButton.setAttribute(
    "aria-pressed",String(!isAI)
   );

   ai.style.display=isAI?"block":"none";

   findings.style.display=isAI?"none":"";

   if(isAI) {
    ai.open=true;
    styleIframe(ai);
   }
  }

  aiButton.addEventListener(
   "click",()=>activate("ai")
  );

  findingsButton.addEventListener(
   "click",()=>activate("findings")
  );

  // Show AI Investigation by default.
  activate("ai");
 }

 let pending=false;

 function schedule() {
  if(pending) return;

  pending=true;

  requestAnimationFrame(()=>{
   pending=false;
   mountUnifiedFdtl();
  });
 }

 if(document.readyState==="loading"){
  document.addEventListener(
   "DOMContentLoaded",schedule
  );
 } else {
  schedule();
 }

 new MutationObserver(schedule).observe(
  document.body,{
   childList:true,
   subtree:true
  }
 );

})();
</script>

"""


@app.after_request
def _dgca_inject_dashboard_navigation(response):
    if _dgca_request.path != "/":
        return response

    if response.mimetype != "text/html":
        return response

    html = response.get_data(as_text=True)

    if "CREWSAFE_DGCA_NAVIGATION" in html:
        return response

    lower = html.lower()
    index = lower.rfind("</body>")

    if index == -1:
        return response

    html = (
        html[:index]
        + _DGCA_LAUNCHER_HTML
        + html[index:]
    )

    response.set_data(html)

    return response

# Full V3 FDTL screening integration
from crewsafe_full_fdtl_dashboard import register_full_fdtl_dashboard

register_full_fdtl_dashboard(app)

from catering_optimizer_v5 import register_catering_optimizer
from catering_future_forecast import register_future_forecast


register_catering_optimizer(app)
register_future_forecast(app)


# CREWSAFE_CATERING_LOAD_DIAGNOSTICS_V1
# Report errors without changing the API or the historical model.
@app.after_request
def catering_load_diagnostics(response):
    if request.path != "/catering-optimizer" or response.mimetype != "text/html":
        return response
    page = response.get_data(as_text=True)
    marker = "CREWSAFE_CATERING_ERROR_DISPLAY_V1"
    if marker in page:
        return response
    script = r"""
<script>
/* CREWSAFE_CATERING_ERROR_DISPLAY_V1 */
(function(){
 const originalFetch = window.fetch.bind(window);
 function report(message){
  function display(){
   let box=document.getElementById('catering-load-diagnostic');
   if(!box){
    box=document.createElement('div'); box.id='catering-load-diagnostic';
    box.setAttribute('role','alert');
    box.style.cssText='margin:12px 0;padding:12px 16px;border:1px solid #e4c48b;border-radius:10px;background:#fff7e6;color:#85560b;font:13px Segoe UI,Arial,sans-serif;overflow-wrap:anywhere';
    document.body.prepend(box);
   }
   box.textContent='Catering loading issue: '+String(message).slice(0,500)+' — check the dashboard PowerShell output.';
  }
  if(document.body) display(); else document.addEventListener('DOMContentLoaded',display,{once:true});
 }
 window.fetch=async function(input,options){
  let url;
  try { url=new URL(typeof input==='string'||input instanceof URL?input:input.url,location.href); } catch(e){}
  const catering=url && url.origin===location.origin && url.pathname.startsWith('/api/catering/');
  try{
   const response=await originalFetch(input,options);
   if(catering && !response.ok){
    report(url.pathname+' (HTTP '+response.status+')');
    response.clone().json().then(d=>{if(d&&d.error)report(url.pathname+': '+d.error);}).catch(()=>{});
   }
   return response;
  }catch(error){if(catering)report(url.pathname+': '+error.message);throw error;}
 };
 window.addEventListener('error',e=>{if(e.message)report(e.message);});
 window.addEventListener('unhandledrejection',e=>report(e.reason&&e.reason.message||e.reason));
})();
</script>
"""
    index = page.lower().find("</head>")
    if index >= 0:
        response.set_data(page[:index] + script + page[index:])
    return response

if __name__ == "__main__":
    print("\nCREWSAFE AI - OPERATIONS COMMAND CENTER")
    print("Roster:", ROSTER)
    print("Flights:", FLIGHTS)
    print("Crew:", CREW)
    print("\nOpen: http://127.0.0.1:5070\n")

    app.run(
        host="127.0.0.1",
        port=5070,
        debug=False
    )
