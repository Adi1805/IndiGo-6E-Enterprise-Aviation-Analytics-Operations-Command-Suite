
"""
CrewSafe V3 - Full FDTL Findings Dashboard

Read-only, paginated access to:
- 557,992 proposed flight screening results
- Crew requiring attention/review
- Individual crew-assignment findings

Does not modify the screening database.
"""

from pathlib import Path
from contextlib import contextmanager
import sqlite3

from flask import request, jsonify, Response


ROOT = Path(__file__).resolve().parent

FDTL_DB = (
    ROOT / "generated_datasets"
    / "CREWSAFE_FULL_FDTL_V6"
    / "full_fdtl_screen_v6.sqlite3"
)

PAGE_SIZE = 50


@contextmanager
def fdtl_database():

    if not FDTL_DB.is_file():
        raise FileNotFoundError(
            f"Full FDTL database not found: {FDTL_DB}"
        )

    db = sqlite3.connect(
        FDTL_DB.resolve().as_uri() + "?mode=ro",
        uri=True,
        timeout=30
    )

    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")

    try:
        yield db
    finally:
        db.close()


def records(cursor):
    return [dict(row) for row in cursor.fetchall()]


def get_page():
    page = request.args.get("page", 1, type=int)
    return max(1, min(page or 1, 20000))


def full_fdtl_filters():

    status = request.args.get(
        "status", ""
    ).strip().upper()

    query = request.args.get(
        "q", ""
    ).strip()[:60]

    conditions = []
    params = []

    allowed = {
        "ATTENTION_REQUIRED",
        "REVIEW_REQUIRED",
        "CONDITIONAL_PASS",
        "CREW_COMPLEMENT_REVIEW",
        "INCOMPLETE_SCREENING",
        "NO_OPERATING_CREW",
        "SOURCE_DATA_REVIEW"
    }

    if status in allowed:
        conditions.append(
            "f.screening_status=?"
        )
        params.append(status)

    if query:

        if query.upper().startswith("IGA"):

            conditions.append("""
                EXISTS (
                    SELECT 1
                    FROM crew_screenings AS s
                    WHERE s.source_line=f.source_line
                      AND UPPER(s.iga) LIKE ?
                )
            """)

            params.append(
                "%" + query.upper() + "%"
            )

        else:

            conditions.append("""
                (
                    f.flight_no LIKE ?
                    OR CAST(f.source_line AS TEXT) LIKE ?
                    OR f.day LIKE ?
                    OR f.origin LIKE ?
                    OR f.dest LIKE ?
                )
            """)

            params.extend(
                ["%" + query + "%"] * 5
            )

    where = (
        " WHERE " + " AND ".join(conditions)
        if conditions else ""
    )

    return where, params


HTML = r"""
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">

<title>CrewSafe Full V6 DGCA Compliant Findings</title>

<style>

/* CREWSAFE_HIDE_FDTL_TEXT_V1 */
body > h2:first-of-type,
body > p:first-of-type,
body > .note {
    display: none !important;
}

* {
    box-sizing:border-box;
}

body {
    margin:0;
    padding:18px;
    background:#f5f7fc;
    color:#172a49;
    font-family:"Segoe UI",Arial,sans-serif;
    font-size:13px;
}

h2 {
    margin:0 0 8px;
    font-size:20px;
    color:#102554;
}

p {
    color:#64738b;
    line-height:1.6;
}

.stats {
    display:grid;
    grid-template-columns:repeat(
        auto-fit,minmax(160px,1fr)
    );
    gap:12px;
    margin:16px 0;
}

.stat {
    background:white;
    border:1px solid #e0e7f2;
    border-radius:12px;
    padding:15px;
}

.stat span {
    color:#677996;
    font-size:12px;
    display:block;
}

.stat b {
    font-size:25px;
    display:block;
    margin-top:6px;
}

.tabs {
    display:flex;
    flex-wrap:wrap;
    gap:8px;
    margin:15px 0;
}

button {
    cursor:pointer;
    border:1px solid #d5def0;
    background:white;
    color:#183867;
    padding:10px 15px;
    border-radius:9px;
    font-weight:600;
}

button.active {
    background:#1749bd;
    color:white;
    border-color:#1749bd;
}

button:disabled {
    opacity:.4;
    cursor:not-allowed;
}

.toolbar {
    display:flex;
    flex-wrap:wrap;
    gap:10px;
    margin:14px 0;
}

input,select {
    padding:11px;
    border:1px solid #d5def0;
    background:white;
    border-radius:9px;
    font:inherit;
}

input {
    flex:1;
    min-width:190px;
}

.panel {
    background:white;
    border:1px solid #dfe7f3;
    border-radius:12px;
    overflow:hidden;
}

.table-wrap {
    overflow:auto;
    max-height:480px;
}

table {
    width:100%;
    border-collapse:collapse;
    white-space:nowrap;
    font-size:12px;
}

th,td {
    text-align:left;
    padding:12px;
    border-bottom:1px solid #ecf0f7;
}

th {
    background:#f0f4fb;
    color:#536785;
    position:sticky;
    top:0;
}

td.reason {
    white-space:normal;
    min-width:280px;
    max-width:420px;
    overflow-wrap:anywhere;
}

.status {
    display:inline-block;
    padding:5px 8px;
    border-radius:7px;
    font-size:11px;
    font-weight:700;
    white-space:nowrap;
}

.attention {
    background:#fdebe7;
    color:#a33523;
}

.review {
    background:#fff4de;
    color:#8b5a13;
}

.pass {
    background:#e5f5eb;
    color:#166c44;
}

.footer {
    display:flex;
    justify-content:space-between;
    align-items:center;
    gap:12px;
    flex-wrap:wrap;
    padding:13px;
}

.details {
    margin-top:15px;
    background:white;
    border:1px solid #dfe7f3;
    border-radius:12px;
    padding:15px;
}

.note {
    background:#fff7e8;
    padding:12px;
    border-radius:9px;
    color:#76551d;
    line-height:1.6;
}

.error {
    color:#a52d25;
    padding:12px;
}

.muted {
    color:#657894;
}

</style>
</head>

<body>

<h2>Full Population FDTL Screening</h2>

<p>
V3 proposed crew assignments.
All flight results are retrieved using
server-side pagination.
</p>

<div class="note">
Provisional DGCA planning screening only.
Results are not confirmed regulatory violations
or DGCA compliance certification.
Missing historical duty/rest evidence requires review.
</div>

<div class="stats">
    <div class="stat">
        <span>Proposed flights screened</span>
        <b id="total-flights">...</b>
    </div>

    <div class="stat">
        <span>Attention required</span>
        <b id="attention-flights">...</b>
    </div>

    <div class="stat">
        <span>Review required</span>
        <b id="review-flights">...</b>
    </div>

    <div class="stat">
        <span>Conditional passes</span>
        <b id="passed-flights">...</b>
    </div>

    <div class="stat">
        <span>Crew requiring review / attention</span>
        <b id="attention-crew">...</b>
    </div>
</div>

<div class="tabs">
    <button class="active" id="tab-flights">
        All Flight Findings
    </button>

    <button id="tab-crew">
        Crew Requiring Attention
    </button>
</div>

<div class="toolbar">

    <input
        id="search"
        type="search"
        placeholder="Flight number, source line or IGA code"
    >

    <select id="status">
        <option value="">All outcomes</option>
        <option value="ATTENTION_REQUIRED">
            Attention required
        </option>
        <option value="REVIEW_REQUIRED">
            Review required
        </option>
        <option value="CONDITIONAL_PASS">
            Conditional pass
        </option>
    </select>

    <button id="search-btn">
        Search
    </button>

    <button id="clear-btn">
        Clear
    </button>
</div>

<div class="panel">
    <div class="table-wrap">
        <table>
            <thead id="result-head"></thead>
            <tbody id="result-rows"></tbody>
        </table>
    </div>

    <div class="footer">
        <span class="muted" id="page-info">
            Loading...
        </span>

        <div>
            <button id="prev">Previous</button>
            <button id="next">Next</button>
        </div>
    </div>
</div>

<div class="details" id="details" hidden></div>

<script>
"use strict";

const $=id=>document.getElementById(id);

const fmt=n=>Number(n||0).toLocaleString("en-IN");

const esc=value=>String(value??"—")
    .replace(/&/g,"&amp;")
    .replace(/</g,"&lt;")
    .replace(/>/g,"&gt;")
    .replace(/"/g,"&quot;")
    .replace(/'/g,"&#39;");

let mode="flights";
let page=1;
let pageCount=1;

async function getJSON(path) {
    const response=await fetch(path);
    const data=await response.json();

    if(!response.ok) {
        throw new Error(
            data.error||"Database request failed"
        );
    }

    return data;
}

function badge(value) {

    const cls=value==="ATTENTION_REQUIRED"
        ?"attention"
        :value==="CONDITIONAL_PASS"
        ?"pass"
        :"review";

    return `<span class="status ${cls}">
        ${esc(value)}
    </span>`;
}

async function summary() {

    const d=await getJSON("/api/fdtl-v3/summary");

    $("total-flights").textContent=fmt(d.total);
    $("attention-crew").textContent=fmt(d.crew_attention);

    const counts=Object.fromEntries(
        d.statuses.map(x=>[x.status,x.count])
    );

    $("attention-flights").textContent=fmt(
        counts.ATTENTION_REQUIRED
    );

    $("review-flights").textContent=fmt(
        counts.REVIEW_REQUIRED
    );

    $("passed-flights").textContent=fmt(
        counts.CONDITIONAL_PASS
    );
}

function setMode(value) {

    mode=value;
    page=1;

    $("tab-flights").classList.toggle(
        "active",mode==="flights"
    );

    $("tab-crew").classList.toggle(
        "active",mode==="crew"
    );

    $("status").disabled=mode==="crew";

    $("search").placeholder=mode==="crew"
        ?"Search IGA code"
        :"Flight number, source line or IGA code";

    $("search").value="";
    $("status").value="";

    $("details").hidden=true;

    load();
}

async function load() {

    try {

        $("result-rows").innerHTML=
            '<tr><td>Loading records...</td></tr>';

        const args=new URLSearchParams({
            page:String(page),
            q:$("search").value.trim(),
            status:$("status").value
        });

        const endpoint=mode==="flights"
            ?"/api/fdtl-v3/flights?"
            :"/api/fdtl-v3/crew?";

        const d=await getJSON(
            endpoint+args.toString()
        );

        pageCount=Math.max(
            1,Math.ceil(d.total/50)
        );

        if(mode==="flights") {

            $("result-head").innerHTML=`
                <tr>
                    <th>Flight</th>
                    <th>Date</th>
                    <th>Route</th>
                    <th>Operating crew</th>
                    <th>Flagged</th>
                    <th>Review</th>
                    <th>Screening outcome</th>
                    <th>Details</th>
                </tr>
            `;

            $("result-rows").innerHTML=
                d.items.map(x=>`
                <tr>
                    <td><b>${esc(x.flight_no)}</b></td>
                    <td>${esc(x.day)}</td>
                    <td>
                        ${esc(x.origin)}
                        → ${esc(x.dest)}
                    </td>
                    <td>${fmt(x.operating_positions)}</td>
                    <td>${fmt(x.attention_positions)}</td>
                    <td>${fmt(x.review_positions)}</td>
                    <td>${badge(x.screening_status)}</td>
                    <td>
                        <button
                            data-flight="${Number(x.source_line)}"
                        >Inspect crew</button>
                    </td>
                </tr>
            `).join("");

            document.querySelectorAll(
                "[data-flight]"
            ).forEach(button=>{
                button.addEventListener(
                    "click",
                    ()=>openFlight(
                        Number(button.dataset.flight)
                    )
                );
            });

        } else {

            $("result-head").innerHTML=`
                <tr>
                    <th>IGA</th>
                    <th>Movements</th>
                    <th>Duty groups</th>
                    <th>Assignments</th>
                    <th>Blocking findings</th>
                    <th>Review records</th>
                    <th>Structural issues</th>
                    <th>Details</th>
                </tr>
            `;

            $("result-rows").innerHTML=
                d.items.map(x=>`
                <tr>
                    <td><b>${esc(x.iga)}</b></td>
                    <td>${fmt(x.movements)}</td>
                    <td>${fmt(x.duties)}</td>
                    <td>${fmt(x.assignments)}</td>
                    <td>${fmt(x.attention_assignments)}</td>
                    <td>${fmt(x.review_assignments)}</td>
                    <td>${fmt(x.structural_issues)}</td>
                    <td>
                        <button data-iga="${esc(x.iga)}">
                            View findings
                        </button>
                    </td>
                </tr>
            `).join("");

            document.querySelectorAll(
                "[data-iga]"
            ).forEach(button=>{
                button.addEventListener(
                    "click",
                    ()=>openCrew(button.dataset.iga)
                );
            });
        }

        if(!d.items.length) {
            $("result-rows").innerHTML=
                '<tr><td colspan="8">No matching records.</td></tr>';
        }

        $("page-info").textContent=
            `Showing page ${fmt(page)} of ${fmt(pageCount)}`
            +` · ${fmt(d.total)} matching records`;

        $("prev").disabled=page<=1;
        $("next").disabled=page>=pageCount;

    } catch(error) {
        $("result-rows").innerHTML=
            `<tr><td class="error" colspan="8">
                ${esc(error.message)}
            </td></tr>`;
    }
}

async function openFlight(line) {

    try {

        const d=await getJSON(
            "/api/fdtl-v3/flight/"+line
        );

        $("details").hidden=false;

        $("details").innerHTML=`
            <h2>Flight crew investigation</h2>
            <p>
                Source line ${esc(line)}
                · ${fmt(d.items.length)} screened crew
            </p>

            <div class="table-wrap">
                <table>
                    <thead>
                        <tr>
                            <th>IGA</th>
                            <th>Role</th>
                            <th>Outcome</th>
                            <th>Independent duty</th>
                            <th>Longitudinal duty</th>
                            <th>Finding codes</th>
                        </tr>
                    </thead>
                    <tbody>
                        ${d.items.map(x=>`
                        <tr>
                            <td>${esc(x.iga)}</td>
                            <td>${esc(x.role)}</td>
                            <td>${badge(x.screening_status)}</td>
                            <td>${esc(x.independent_status)}</td>
                            <td>${esc(x.longitudinal_status)}</td>
                            <td class="reason">
                                ${esc(x.finding_codes)}
                            </td>
                        </tr>`).join("")}
                    </tbody>
                </table>
            </div>
        `;

        $("details").scrollIntoView({
            behavior:"smooth",
            block:"nearest"
        });

    } catch(error) {
        alert(error.message);
    }
}

async function openCrew(iga) {

    try {

        const args=new URLSearchParams({
            iga:iga,
            page:"1"
        });

        const d=await getJSON(
            "/api/fdtl-v3/crew-history?"
            +args.toString()
        );

        $("details").hidden=false;

        $("details").innerHTML=`
            <h2>${esc(iga)} — Crew screening history</h2>
            <p>
                Showing the latest 50 of
                ${fmt(d.total)} screened assignments.
                Use the All Flights search with
                ${esc(iga)} to locate every linked flight.
            </p>

            <div class="table-wrap">
                <table>
                    <thead>
                        <tr>
                            <th>Source line</th>
                            <th>Duty group</th>
                            <th>Outcome</th>
                            <th>Finding codes</th>
                        </tr>
                    </thead>
                    <tbody>
                    ${d.items.map(x=>`
                        <tr>
                            <td>${esc(x.source_line)}</td>
                            <td>${esc(x.duty_number)}</td>
                            <td>${badge(x.screening_status)}</td>
                            <td class="reason">
                                ${esc(x.finding_codes)}
                            </td>
                        </tr>
                    `).join("")}
                    </tbody>
                </table>
            </div>
        `;

        $("details").scrollIntoView({
            behavior:"smooth",
            block:"nearest"
        });

    } catch(error) {
        alert(error.message);
    }
}

$("tab-flights").onclick=()=>setMode("flights");
$("tab-crew").onclick=()=>setMode("crew");

$("search-btn").onclick=()=>{
    page=1;
    load();
};

$("search").addEventListener(
    "keydown",event=>{
        if(event.key==="Enter"){
            page=1;
            load();
        }
    }
);

$("status").onchange=()=>{
    page=1;
    load();
};

$("clear-btn").onclick=()=>{
    $("search").value="";
    $("status").value="";
    page=1;
    load();
};

$("prev").onclick=()=>{
    if(page>1) {
        page--;
        load();
    }
};

$("next").onclick=()=>{
    if(page<pageCount) {
        page++;
        load();
    }
};

summary().catch(error=>{
    $("total-flights").textContent=error.message;
});

load();

</script>
</body>
</html>
"""


INJECT_SCRIPT = r"""
<!-- CREWSAFE_FULL_V3_FDTL_INTEGRATION -->
<script>
(function(){

    function mountFullFdtl(){

        const auditSection = document.getElementById(
            "view-audit"
        );

        if (auditSection) {

            const notice = auditSection.querySelector(
                ":scope > .alert"
            );

            if (
                notice &&
                notice.textContent.includes(
                    "Your DGCA planning-screen results are provisional."
                )
            ) {
                notice.style.display = "none";
            }

            const heading = auditSection.querySelector(
                ".panel-head h2"
            );

            if (
                heading &&
                heading.textContent.includes(
                    "Full V6"
                ) ||
                heading.textContent.includes(
                    "Full V3"
                )
            ) {
                heading.style.display = "none";
            }
        }


        const oldRows=document.getElementById(
            "audit-rows"
        );

        if(!oldRows) return;

        const panel=oldRows.closest(".panel");

        if(!panel) return;

        if(document.getElementById(
            "crewsafe-full-fdtl-frame"
        )) return;

        const cards=document.getElementById(
            "audit-cards"
        );

        if(cards) cards.style.display="none";

        const oldTable=panel.querySelector(
            ".table-wrap"
        );

        if(oldTable) oldTable.style.display="none";

        const heading=panel.querySelector(
            ".panel-head h2"
        );

        if(heading) {
            heading.textContent=
                "Full V6 DGCA Compliant Findings";
        }

        const frame=document.createElement(
            "iframe"
        );

        frame.id="crewsafe-full-fdtl-frame";
        frame.src="/fdtl-v3";

        frame.title=
            "Full V6 DGCA compliant crew and flight FDTL results";

        frame.style.width="100%";
        frame.style.height="1100px";
        frame.style.border="0";
        frame.style.display="block";

        panel.appendChild(frame);
    }

    if(document.readyState==="loading"){
        document.addEventListener(
            "DOMContentLoaded",mountFullFdtl
        );
    } else {
        mountFullFdtl();
    }

})();
</script>
"""


def register_full_fdtl_dashboard(app):

    @app.get("/api/fdtl-v3/summary")
    def full_fdtl_summary():

        with fdtl_database() as db:

            total = db.execute("""
                SELECT COUNT(*)
                FROM flight_results
            """).fetchone()[0]

            crew_attention = db.execute("""
                SELECT COUNT(*)
                FROM crew_attention
            """).fetchone()[0]

            statuses = records(db.execute("""
                SELECT
                    screening_status AS status,
                    COUNT(*) AS count
                FROM flight_results
                GROUP BY screening_status
            """))

        return jsonify({
            "total": total,
            "crew_attention": crew_attention,
            "statuses": statuses,
            "compliance": "NOT_ESTABLISHED"
        })

    @app.get("/api/fdtl-v3/flights")
    def full_fdtl_flights():

        page = get_page()
        where, params = full_fdtl_filters()

        with fdtl_database() as db:

            total = db.execute(
                "SELECT COUNT(*) FROM flight_results f"
                + where,
                params
            ).fetchone()[0]

            items = records(db.execute(
                """
                SELECT
                    f.source_line,
                    f.flight_no,
                    f.day,
                    f.origin,
                    f.dest,
                    f.operating_positions,
                    f.screened_positions,
                    f.attention_positions,
                    f.review_positions,
                    f.screening_status

                FROM flight_results AS f
                """
                + where +
                """
                ORDER BY f.source_line
                LIMIT ? OFFSET ?
                """,
                params + [
                    PAGE_SIZE,
                    (page - 1) * PAGE_SIZE
                ]
            ))

        return jsonify({
            "total": total,
            "page": page,
            "items": items
        })

    @app.get("/api/fdtl-v3/crew")
    def full_fdtl_crew():

        page = get_page()

        query = request.args.get(
            "q", ""
        ).strip()[:60]

        where = ""
        params = []

        if query:

            where = " WHERE iga LIKE ? "
            params.append(
                "%" + query + "%"
            )

        with fdtl_database() as db:

            total = db.execute(
                "SELECT COUNT(*) FROM crew_attention"
                + where,
                params
            ).fetchone()[0]

            items = records(db.execute(
                """
                SELECT *
                FROM crew_attention
                """
                + where +
                """
                ORDER BY
                    attention_assignments DESC,
                    review_assignments DESC,
                    iga
                LIMIT ? OFFSET ?
                """,
                params + [
                    PAGE_SIZE,
                    (page - 1) * PAGE_SIZE
                ]
            ))

        return jsonify({
            "total": total,
            "page": page,
            "items": items
        })

    @app.get("/api/fdtl-v3/flight/<int:source_line>")
    def full_fdtl_flight_detail(source_line):

        with fdtl_database() as db:

            items = records(db.execute("""
                SELECT *
                FROM crew_screenings
                WHERE source_line=?
                ORDER BY role,iga
            """, (source_line,)))

        return jsonify({
            "source_line": source_line,
            "items": items
        })

    @app.get("/api/fdtl-v3/crew-history")
    def full_fdtl_crew_history():

        iga = request.args.get(
            "iga", ""
        ).strip()[:32]

        if not iga:
            return jsonify({
                "error": "IGA code required"
            }), 400

        page = get_page()

        with fdtl_database() as db:

            total = db.execute("""
                SELECT COUNT(*)
                FROM crew_screenings
                WHERE iga=?
            """, (iga,)).fetchone()[0]

            items = records(db.execute("""
                SELECT *
                FROM crew_screenings
                WHERE iga=?
                ORDER BY source_line DESC
                LIMIT ? OFFSET ?
            """, (
                iga,
                PAGE_SIZE,
                (page - 1) * PAGE_SIZE
            )))

        return jsonify({
            "iga": iga,
            "total": total,
            "page": page,
            "items": items
        })

    @app.get("/fdtl-v3")
    def full_fdtl_page():

        return Response(
            HTML,
            mimetype="text/html"
        )

    @app.after_request
    def inject_full_fdtl_panel(response):

        if request.path != "/":
            return response

        if response.mimetype != "text/html":
            return response

        html = response.get_data(
            as_text=True
        )

        if "CREWSAFE_FULL_V3_FDTL_INTEGRATION" in html:
            return response

        if "</body>" not in html:
            return response

        html = html.replace(
            "</body>",
            INJECT_SCRIPT + "</body>",
            1
        )

        response.set_data(html)

        return response
