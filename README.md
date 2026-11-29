# ✈️ IndiGo 6E: Enterprise Aviation Analytics & Operations Command Suite

[![Power BI](https://img.shields.io/badge/Power_BI-Desktop_%26_Service-F2C811?logo=powerbi&logoColor=black&style=for-the-badge)](https://powerbi.microsoft.com/)
[![Snowflake](https://img.shields.io/badge/Snowflake-Data_Warehouse-29B5E8?logo=snowflake&logoColor=white&style=for-the-badge)](https://www.snowflake.com/)
[![AWS S3](https://img.shields.io/badge/AWS-S3_Data_Lake-569A31?logo=amazons3&logoColor=white&style=for-the-badge)](https://aws.amazon.com/s3/)
[![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white&style=for-the-badge)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-App_Framework-FF4B4B?logo=streamlit&logoColor=white&style=for-the-badge)](https://streamlit.io/)
[![scikit-learn](https://img.shields.io/badge/scikit--learn-Machine_Learning-F7931E?logo=scikitlearn&logoColor=white&style=for-the-badge)](https://scikit-learn.org/)
[![SQL](https://img.shields.io/badge/SQL-Advanced_Data_Modeling-CC292B?logo=microsoftsqlserver&logoColor=white&style=for-the-badge)]()
[![DAX](https://img.shields.io/badge/DAX-Time_Intelligence_%26_Measures-001F5B?style=for-the-badge)]()

An independent aviation analytics and AI portfolio project inspired by the operational complexity of **InterGlobe Aviation Limited (IndiGo 6E)**.

The project explores how business intelligence, cloud data warehousing, machine learning and crew-scheduling analytics can support decision-making across airline operations.

It brings together multiple project components:

- Enterprise airline analytics using Power BI
- Cloud data engineering with AWS S3 and Snowflake
- Natural-language business intelligence through an AI Copilot
- Crew rostering and FDTL planning analysis using CrewSafe AI
- Predictive catering demand and waste analysis

> **Project disclaimer:** This is an independent academic and portfolio project. It is not developed, endorsed, deployed or certified by IndiGo, InterGlobe Aviation Limited or the Directorate General of Civil Aviation (DGCA). Data outputs and crew assignments are historical, simulated or proposed unless explicitly identified otherwise.

---

## 📸 Project Preview

### Enterprise Aviation Analytics Command Suite

![IndiGo 6E Power BI Command Suite](screenshots/powerbi-overview.png)

*Power BI command suite covering airline performance, commercial intelligence and operational analytics.*

### CrewSafe AI — Airline Crew Operations Dashboard

![CrewSafe AI Dashboard](screenshots/crewsafe-overview.png)

*Python Flask dashboard for exploring proposed crew assignments, flight manifests and crew activity.*

### DGCA FDTL Screening & AI Intelligence

![CrewSafe FDTL Intelligence](screenshots/crewsafe-fdtl-intelligence.png)

*Reconstructed duty analysis, conditional FDTL screening, explainable findings and delay-impact simulation.*

---

## 📑 Table of Contents

1. [Project Overview](#-project-overview)
2. [Technology Stack](#-technology-stack)
3. [Solution Architecture](#-solution-architecture)
4. [Dataset and Project Scale](#-dataset-and-project-scale)
5. [Power BI Enterprise Analytics](#-power-bi-enterprise-analytics)
6. [Cloud Data Engineering and Snowflake AI](#-cloud-data-engineering-and-snowflake-ai)
7. [CrewSafe AI — Crew Operations Intelligence](#-crewsafe-ai--crew-operations-intelligence)
8. [AI Copilot and Predictive Analytics](#-ai-copilot-and-predictive-analytics)
9. [Project Structure](#-project-structure)
10. [Installation and Setup](#-installation-and-setup)
11. [Validation and Limitations](#-validation-and-limitations)
12. [Business Applications](#-business-applications)
13. [Future Enhancements](#-future-enhancements)
14. [Author and Acknowledgments](#-author-and-acknowledgments)

---

## 🌐 Project Overview

Airline operations involve multiple interconnected functions:

- Flight scheduling and punctuality
- Aircraft utilization and network planning
- Pilot and cabin-crew allocation
- Flight Duty Time Limitation (FDTL) management
- Catering procurement and meal demand
- Air cargo and ancillary revenue
- Ground handling and airport performance
- Crew layovers and workforce analytics

This project investigates how those functions can be analyzed through a unified data and AI architecture.

### Project Objectives

**1. Centralize operational analytics**

Organize aviation datasets into structured analytical models for reporting and comparison.

**2. Improve operational visibility**

Present flight, crew, fleet, catering and commercial metrics through interactive dashboards.

**3. Explore AI-assisted decision-making**

Apply machine learning and natural-language interfaces to selected analytical problems.

**4. Develop a crew-scheduling prototype**

Use a proposed roster to investigate crew assignments, operating movements, positioning and FDTL planning constraints.

**5. Make analytical findings explainable**

Present the reason behind a screening result, including data limitations and supporting evidence.

---

## 🧰 Technology Stack

| Category | Technologies |
|---|---|
| Programming | Python, SQL |
| Business Intelligence | Microsoft Power BI, DAX, Power Query |
| Cloud Storage | Amazon S3 |
| Cloud Data Warehousing | Snowflake |
| In-Database AI Exploration | Snowflake Cortex AI |
| Backend Development | Flask |
| AI Application Development | Streamlit |
| Machine Learning | scikit-learn, Isolation Forest, Random Forest |
| Data Processing | Pandas, NumPy, Python CSV utilities |
| Local Data Storage | SQLite |
| Frontend | HTML5, CSS3, JavaScript |
| Development | Windows 11, Python 3.11 |
| Version Control | Git, GitHub |

Different technologies are used across different project components. The Flask-based CrewSafe application can run locally without connecting to AWS S3 or Snowflake, provided its required databases are available.

---

## 🏗️ Solution Architecture

The broader project uses a combination of cloud analytics, business intelligence and local Python applications.

```mermaid
flowchart TD
    A["Aviation Project Datasets"] --> B["Data Cleaning and Validation"]

    B --> C["AWS S3 / Snowflake Analytics Pipeline"]
    C --> D["Enterprise Star Schema"]
    D --> E["Power BI Analytics"]
    D --> F["Snowflake Cortex AI Exploration"]

    B --> G["Validated Flight and Crew Data"]
    G --> H["V3 Proposed Crew Roster"]
    H --> I["CrewSafe AI Flask Dashboard"]

    G --> J["DGCA Pilot and Cabin Screening Modules"]
    H --> J
    J --> K["FDTL Intelligence and Delay Simulation"]
    K --> I

    B --> L["AI Copilot and Predictive ML Experiments"]
```

**Architecture note:** The diagram represents the overall project design. The cloud analytics pipeline, Power BI reports, AI applications and local CrewSafe prototype are separate components and should not be interpreted as a single live airline production system.

### Main Architectural Layers

**Data layer**

Flight operations, crew duties, employee profiles, fleet information, catering, cargo and related aviation datasets.

**Processing layer**

Data validation, normalization, timezone handling, reconciliation and analytical transformations.

**Analytics layer**

Power BI reporting, SQL-based analysis and cloud data warehouse exploration.

**Intelligence layer**

ML-assisted analysis, conversational interfaces, roster reconstruction and FDTL planning screens.

**Presentation layer**

Power BI dashboards and Python-based web interfaces.

---

## 📊 Dataset and Project Scale

The broader analytics project uses multiple airline-themed datasets.

Examples of documented dataset sizes include:

| Dataset | Approximate Records | Analytical Purpose |
|---|---:|---|
| Flight Daily Operations | 723,308 | Flight schedules, delays and operational performance |
| Crew Duty | 723,400 | Duty activity and workforce analysis |
| Cargo Analytics | 173,729 | Cargo movement and freight yield |
| Catering Analytics | 4 million+ | Meal demand and catering performance |
| Ground Handling | 138 station-level records | Ground-handling performance comparisons |

These are project-reported dataset sizes and are not live IndiGo production counts.

### CrewSafe AI — V3 Roster Results

The CrewSafe V3 simulation produced the following results:

| Metric | V3 Result |
|---|---:|
| Eligible flight records | 714,613 |
| Complete proposed flight assignments | 557,992 |
| Held flight records | 156,621 |
| Proposed roster coverage | 78.08% |
| Operating crew positions | 3,597,927 |
| Proposed deadheading movements | 11,978 |
| Eligible crew profiles | 16,562 |

These figures describe **the V3 proposed roster**, not actual IndiGo flight operations.

A complete proposed assignment does not automatically establish flight-readiness, FDTL compliance or dispatch authorization.

---

## 📈 Power BI Enterprise Analytics

The Power BI component focuses on transforming aviation datasets into interactive operational and commercial reports.

### 1. Flight Operations & On-Time Performance

Analytical areas include:

- Scheduled flight activity
- Airport and route performance
- Domestic versus international operations
- Departure delays and cancellation patterns
- Aircraft and route-level comparisons
- Passenger traffic and load factors

![Flight Operations Analytics](screenshots/powerbi-flight-operations.png)

*Flight operations analytics with interactive filters and performance measures.*

### 2. Crew Workforce & Compensation

This area explores:

- Pilot and cabin-crew workforce distribution
- Crew bases and designations
- Flying and duty-hour metrics
- Salary and allowance breakdowns
- Layover-related costs
- Workforce allocation patterns

![Crew Workforce Analytics](screenshots/powerbi-crew-workforce.png)

*Crew workforce and compensation analytics.*

### 3. Air Cargo & Freight Intelligence

The cargo component explores:

- Cargo movement and shipment volumes
- Freight yield
- Cargo revenue analysis
- Belly cargo versus dedicated freighter operations
- Weight and utilization metrics
- Route and shipment-category comparisons

![Air Cargo Analytics](screenshots/powerbi-cargo.png)

*Air cargo performance and freight analytics.*

### 4. In-Flight Catering Analytics

This component analyzes:

- Catering procurement and uplift
- Meal demand patterns
- Buy-on-board performance
- Menu contribution and profitability
- Waste and consumption trends
- Catering performance by route and flight duration

![Catering Analytics](screenshots/powerbi-catering.png)

*Catering operations and commercial performance.*

### 5. Airport Ground Handling

Analytical areas include:

- Airport turnaround performance
- Ground handler comparisons
- Service-level agreement indicators
- Baggage delivery metrics
- Domestic and international station performance
- Vendor performance analysis

![Ground Handling Dashboard](screenshots/powerbi-ground-handling.png)

*Airport station and ground-handling analytics.*

### 6. Network, Fleet & Aircraft Utilization

This component focuses on:

- Fleet composition
- Aircraft-family comparisons
- Network coverage
- Route distribution
- Capacity and utilization
- Fleet-planning analytics

![Network and Fleet Analytics](screenshots/powerbi-network-fleet.png)

*Network and aircraft fleet intelligence.*

---

## ❄️ Cloud Data Engineering and Snowflake AI

The broader project includes a cloud-oriented analytical architecture using AWS S3 and Snowflake.

### AWS S3

Amazon S3 serves as a potential staging layer for storing source files before ingestion into the analytical warehouse.

### Snowflake

The Snowflake component explores relational modeling and SQL-based analytics using:

- Fact and dimension tables
- Star-schema design
- Data transformations
- Analytical views
- Aggregations and business metrics

### Snowflake Cortex AI

The project also explores AI-assisted SQL analytics through functions such as:

- `SNOWFLAKE.CORTEX.COMPLETE`
- `SNOWFLAKE.CORTEX.CLASSIFY_TEXT`

Potential use cases include cancellation-reason classification and summarization of ground-handler performance.

Cortex features depend on the Snowflake account, available models, permissions and current function support.

This section describes the project's cloud analytics component. It does not imply that every workflow is deployed as a continuously running production service.

---

## 🛡️ CrewSafe AI — Crew Operations Intelligence

**CrewSafe AI** is a Python Flask application for exploring historical proposed airline crew assignments and performing conditional FDTL planning analysis.

The application uses the V3 roster as its primary assignment source.

### Main Dashboard Sections

#### 1. Operations Overview

The overview summarizes:

- Complete proposed flight assignments
- Operating crew positions
- Proposed deadheading movements
- Proposed roster coverage
- Major departure stations
- Aircraft distribution

![CrewSafe Operations Overview](screenshots/crewsafe-overview.png)

#### 2. Flight Roster

The Flight Roster module supports:

- Searching flights by number, airport or source record
- Viewing scheduled departures
- Examining route and aircraft details
- Inspecting proposed operating crew assignments
- Reviewing available positioning movements

![CrewSafe Flight Roster](screenshots/crewsafe-flight-roster.png)

#### 3. Crew Directory

The Crew Directory supports:

- Crew profile lookup
- Employee IGA-based search
- Role filtering
- Home-base information
- Fleet endorsements
- Individual recorded movements

![CrewSafe Crew Directory](screenshots/crewsafe-crew-directory.png)

#### 4. Crew Positioning

This module displays proposed non-operating movements, including deadheading.

It is designed to help examine crew connectivity and positioning patterns.

A proposed positioning movement does not confirm that a commercial passenger seat or ticket was booked.

![CrewSafe Positioning](screenshots/crewsafe-positioning.png)

---

## 🔍 DGCA FDTL Intelligence

The integrated FDTL Intelligence module provides crew-specific planning analysis using pilot and cabin screening engines.

### Key Capabilities

**Crew Duty Reconstruction**

Reconstructs provisional duty groups from the available movement history.

**Pilot and Cabin Screening**

Uses separate pilot and cabin-crew rule modules to evaluate supported planning constraints.

**Flight Duty Period Analysis**

Displays estimated FDP hours, applicable planning limits and remaining headroom where the calculation is available.

**Explainable Findings**

Presents rule findings, evidence gaps and reasons requiring further investigation.

**Longitudinal Duty Review**

Attempts sequential screening across recorded duties. When earlier history cannot be cleared, subsequent results are not represented as verified compliant.

**Machine Learning Workload Analysis**

Uses Isolation Forest to highlight unusual patterns within the reconstructed duty history.

The anomaly score is not a clinical fatigue prediction or a regulatory compliance score.

### FDTL Intelligence Dashboard

![FDTL Intelligence Dashboard](screenshots/crewsafe-fdtl-intelligence.png)

### Delay Impact Simulator

The simulator explores changes to the final reconstructed duty under selected ground-delay assumptions.

Available scenarios include:

| Scenario | Simulated Delay |
|---|---:|
| Baseline | 0 minutes |
| Scenario A | +30 minutes |
| Scenario B | +60 minutes |
| Scenario C | +90 minutes |

The simulator maintains the original crew reporting time while shifting the final flight's departure and estimated arrival together.

It can display changes in estimated FDP and calculated planning headroom.

![FDTL Delay Simulator](screenshots/crewsafe-delay-simulator.png)

### Understanding FDTL Results

| Result | Interpretation |
|---|---|
| Conditional planning pass | Supported checks passed under the available assumptions |
| Planning screen failed | The screening engine returned a blocking finding |
| Review required | The duty or evidence requires additional examination |
| Prior duty unresolved | Earlier duty/rest history has not been cleared |
| FDTL not established | Full regulatory compliance cannot be demonstrated from the available evidence |

**Regulatory limitation:** CrewSafe AI is not certified by DGCA or approved for airline dispatch. Its screening engines use documented planning-rule implementations that must be independently verified against the regulations applicable to the relevant date and operation.

---

## 🤖 AI Copilot and Predictive Analytics

The wider aviation analytics project also explores other AI applications.

These are separate project components and may be published independently of the CrewSafe repository.

### 1. IndiGo 6E AI Copilot

A conversational analytics application intended to make airline metrics easier to explore through natural-language questions.

Example questions:

- What is the average on-time performance across selected routes?
- How does ancillary revenue vary between flight segments?
- Which stations show higher turnaround times?
- How do aircraft families compare by utilization?

The project explores LLM-powered responses alongside data-backed statistical analysis.

![6E AI Copilot](screenshots/ai-copilot.png)

### 2. Catering Waste Optimizer

A predictive machine-learning component exploring catering demand estimation.

Potential model features include:

- Route and sector duration
- Passenger volume
- Departure time
- Meal service window
- Historical consumption patterns
- Catering uplift quantity

The project explores Random Forest regression as a forecasting approach.

![Catering Waste Optimizer](screenshots/catering-optimizer.png)

Any waste-reduction percentage or financial saving should be supported by a clearly documented evaluation before being described as a measured result.

---

## 📁 Project Structure

The current CrewSafe application uses the following core source files:

```text
6E-Aviation-Analytics/
│
├── crewsafe_indigo_dashboard.py
├── crewsafe_dgca_intelligence_v2.py
├── dgca_pilot_rules_v58.py
├── dgca_cabin_rules_v58.py
├── flight_data_validation_v58.py
├── payroll_calibration_v58.py
│
├── screenshots/
│   ├── powerbi-overview.png
│   ├── powerbi-flight-operations.png
│   ├── powerbi-crew-workforce.png
│   ├── powerbi-cargo.png
│   ├── powerbi-catering.png
│   ├── powerbi-ground-handling.png
│   ├── powerbi-network-fleet.png
│   ├── crewsafe-overview.png
│   ├── crewsafe-flight-roster.png
│   ├── crewsafe-crew-directory.png
│   ├── crewsafe-positioning.png
│   ├── crewsafe-fdtl-intelligence.png
│   ├── crewsafe-delay-simulator.png
│   ├── ai-copilot.png
│   └── catering-optimizer.png
│
├── sample_data/
│   └── README.md
│
├── requirements.txt
├── .gitignore
└── README.md
```

Only include files and screenshots that are actually being published.

The broader Power BI, cloud SQL, AI Copilot and catering modules can be added to the repository later if their source files are available and appropriate for public release.

---

## 🚀 Installation and Setup

### Requirements

- Python 3.11 or compatible version
- Git
- Flask
- scikit-learn
- Timezone data support for Windows
- SQLite databases matching the expected CrewSafe schemas

### 1. Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/6E-Aviation-Analytics.git
cd 6E-Aviation-Analytics
```

Replace `YOUR_USERNAME` with your GitHub username and use your actual repository name.

### 2. Create a Virtual Environment

For Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

For macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install Dependencies

```bash
python -m pip install -r requirements.txt
```

A minimal requirements file for the uploaded CrewSafe modules is:

```text
Flask
scikit-learn
tzdata
```

### 4. Configure Local Data

The current dashboard expects three local SQLite databases:

```text
generated_datasets/
├── CREWSAFE_FAST_ROSTER_V3/
│   └── roster_v3_20261124_103944_083121.sqlite3
│
├── flight_validation_v58/
│   └── flight_validation_v58.sqlite3
│
└── CREWSAFE_PHASE3/
    └── crew_safety.sqlite3
```

**These databases are not included in the public repository.**

A runnable public demonstration requires independently prepared, appropriately licensed or synthetic databases with compatible schemas.

Do not upload private employee data, payroll records, confidential operational datasets or unrestricted copies of internal databases.

### 5. Run the CrewSafe Dashboard

```bash
python crewsafe_indigo_dashboard.py
```

Open:

**http://127.0.0.1:5070**

### 6. Run the FDTL Intelligence Application Separately (Optional)

The FDTL Intelligence module can also run as a standalone local Flask application:

```bash
python crewsafe_dgca_intelligence_v2.py
```

Open:

**http://127.0.0.1:5073**

When launched through the master dashboard, the FDTL Intelligence module is integrated into the CrewSafe interface.

### Important Setup Note

The current published Python code is database-dependent. It cannot provide a complete interactive demonstration from source code alone until compatible demonstration data is configured.

---

## ✅ Validation and Limitations

CrewSafe AI is a decision-support and research prototype.

The following distinctions are important:

| Area | Current Scope |
|---|---|
| V3 roster | Proposed flight and crew assignments |
| Flight timing | Includes estimated arrival timestamps |
| Crew duties | Reconstructed from available movement records |
| Initial rest | May require assumptions |
| Pilot screening | Provisional rule-engine assessment |
| Cabin screening | Provisional rule-engine assessment |
| Longitudinal history | May remain unresolved |
| ML anomaly detection | Descriptive workload-pattern analysis |
| DGCA compliance certification | Not established |
| Real airline dispatch integration | Not available |

### Screening Coverage

The V3 roster accounts for 714,613 eligible flight records, including 557,992 complete proposed assignments and 156,621 held flights.

These population counts are **not equivalent to 714,613 completed DGCA screenings**.

The existing CrewSafe Intelligence module performs crew-specific duty analysis. Full-flight historical FDTL compliance has not been established for the entire population.

### Data Quality Considerations

- Estimated timings should not be represented as actual flight block times.
- Proposed rosters should not be represented as verified crew assignments.
- Missing rest or positioning history must remain visible as an evidence gap.
- An ML anomaly score must not be treated as a medical or operational fatigue determination.
- Rule-engine calculations require independent verification before any real-world safety use.

---

## 💼 Business Applications

The project illustrates how analytics and AI may support airline decision-making.

| Domain | Analytical Application | Potential Value |
|---|---|---|
| Flight Operations | Route and punctuality analysis | Better visibility into operational performance |
| Crew Scheduling | Proposed roster and duty reconstruction | Easier investigation of assignment patterns |
| FDTL Planning | Conditional pilot/cabin screening | Earlier identification of issues requiring review |
| Catering | Demand forecasting | Improved procurement and uplift planning |
| Cargo | Freight and revenue analytics | More informed cargo network analysis |
| Ground Handling | Airport SLA comparison | Better visibility into station-level performance |
| Commercial Analytics | Ancillary revenue and segmentation | More informed business decisions |

These benefits are **potential applications**, not independently measured financial outcomes.

---

## 🔮 Future Enhancements

Possible improvements include:

- Synthetic demonstration databases for fully reproducible GitHub setup
- Full-flight screening-result indexing
- Resumable crew-by-crew historical FDTL processing
- Independent DGCA rule-version verification
- More complete rest, standby and positioning evidence
- Improved historical duty reconstruction
- Automated unit and integration tests
- CSV and PDF report generation
- Better screening coverage and evidence-quality dashboards
- Modular frontend separation and containerized deployment
- Improved AI Copilot integration with documented analytical sources

---

## 📸 Adding Your Own Screenshots

To display the screenshots in this README:

1. Create a `screenshots` directory in the repository.
2. Upload PNG or JPG screenshots into that directory.
3. Use the exact filenames referenced in the Markdown images.
4. Commit the screenshots and README changes.
5. Refresh your GitHub repository page.

Example:

```markdown
![CrewSafe AI Overview](screenshots/crewsafe-overview.png)
```

Screenshots should use synthetic or privacy-safe records. Blur or replace any confidential employee, payroll or operational details before publishing.

You can remove screenshot sections for features that are not yet ready to publish.

---

## 👤 Author and Acknowledgments

**Project:** IndiGo 6E — Enterprise Aviation Analytics & Operations Command Suite

**Developer:** YOUR NAME

**Focus Areas:** Aviation Analytics, Business Intelligence, Data Engineering, Machine Learning, Generative AI and Crew Operations Research

### Acknowledgments

- Microsoft Power BI
- Snowflake
- Amazon Web Services
- Python and scikit-learn
- Directorate General of Civil Aviation (DGCA) — publicly available regulatory reference materials
- Publicly available aviation industry documentation and research

### Intellectual Property Notice

IndiGo and 6E are trademarks associated with InterGlobe Aviation Limited.

This project is an independent educational and portfolio demonstration and does not claim official company affiliation or endorsement.

All third-party datasets, trademarks, logos and referenced materials remain subject to their respective owners' rights.

---

### ⭐ Project Summary

This project demonstrates the application of:

**Business Intelligence + Data Engineering + Machine Learning + Generative AI + Crew Operations Analytics**

to build an integrated aviation-focused analytical portfolio.

Its primary objective is to demonstrate technical problem-solving, data modeling, explainable analytics and responsible AI-assisted decision support in a complex airline operations domain.

