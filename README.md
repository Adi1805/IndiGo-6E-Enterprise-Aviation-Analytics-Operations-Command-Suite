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

*Power BI command suite covering airline performance, commercial intelligence and operational analytics.*

### CrewSafe AI — Airline Crew Operations Dashboard

*Python Flask dashboard for exploring proposed crew assignments, flight manifests and crew activity.*

### DGCA FDTL Screening & AI Intelligence

*Reconstructed duty analysis, conditional FDTL screening, explainable findings and delay-impact simulation.*

---

## 📑 Table of Contents

1. [Project Overview](#-project-overview)
2. [Technology Stack](#-technology-stack)
3. [Solution Architecture](#-solution-architecture)
3. [Power BI Enterprise Analytics](#-power-bi-enterprise-analytics)
4. [Cloud Data Engineering and Snowflake AI](#-cloud-data-engineering-and-snowflake-ai)
5. [CrewSafe AI — Crew Operations Intelligence](#-crewsafe-ai--crew-operations-intelligence)
6. [AI Copilot and Predictive Analytics](#-ai-copilot-and-predictive-analytics)
7. [Project Structure](#-project-structure)
8. [Installation and Setup](#-installation-and-setup)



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

 
## 📈 Power BI Enterprise Analytics

The **IndiGo 6E: Enterprise Aviation Analytics & Operations Command Suite** is a multi-domain Power BI solution designed to provide a unified view of airline operations, fleet strategy, workforce management, commercial performance, and cost optimization.

**Reporting Period:** September 2025 – September 2026

The interactive dashboards combine KPI scorecards, geographic visualizations, trend analysis, financial breakdowns, and operational performance comparisons to support data-driven aviation decision-making.

The report is organized into **eight interconnected analytical modules**, with additional subpages for detailed exploration.

### 1. 🛫 Executive Cockpit — Airline Performance Overview

The **Executive Cockpit** provides a consolidated, high-level view of airline performance across operational, financial, and network dimensions.

**Key analytical capabilities:**
- Total revenue, active fleet size, daily flight activity, and network destinations.
- Monthly revenue trends compared with passenger load factors.
- Network on-time performance monitoring.
- Top 10 revenue-generating flight sectors.
- Revenue contribution from passenger tickets, ancillary services, and 6E CarGo.
- Year-based filtering for performance comparisons.

**Key metrics displayed in the report:**

| KPI | Dashboard Value |
|---|---|
| Total Revenue | ₹57,789.93 Cr |
| Total Active Fleet | 414 Aircraft |
| Average Daily Flights | 2,257 |
| Network Destinations | 138 |
| Network On-Time Performance | 85.00% |


<img width="2047" height="1177" alt="Indigo_Executive_Overview_Under_10MB" src="https://github.com/user-attachments/assets/945f7510-441c-4a7d-8a14-ec76fbde1531" />

*Executive airline performance monitoring, combining revenue trends, network KPIs, load factors, and route-level insights.*

---

### 2. ✈️ Network & Fleet — Fleet Strategy and Global Connectivity

The **Network & Fleet** module examines aircraft composition, utilization, fleet economics, network connectivity, and long-term expansion planning.

**Key analytical capabilities:**

**Fleet Economics**
- Active, operational, and grounded aircraft monitoring.
- Fleet composition by aircraft family and model.
- Aircraft age distribution and average fleet age.
- Greenhouse gas emissions per Available Seat Kilometre (ASK).
- Fuel-efficient and ICAO Chapter 14-compliant aircraft analysis.

**Order Book & Fleet Expansion**
- Aircraft order backlog and delivery schedules.
- Airbus A320neo, A321neo, A321XLR, and A350-900 order analysis.
- Current versus projected aircraft seating capacity.
- Fleet growth planning through 2035.

**Network Footprint**
- Domestic and international destination distribution.
- Interactive airport connectivity maps.
- Route distance segmentation.
- Major hub connectivity and daily departures.

**Turnaround & Codeshare Connectivity**
- Global codeshare partner networks.
- Codeshare destination distribution by geographic region.
- Alliance affiliations and partnership types.
- Evolution of the airline's codeshare portfolio.

**Key metrics displayed:**
- 414 active aircraft.
- 363 operational aircraft and 51 grounded aircraft.
- Average fleet age of 4.34 years.
- 863 pending aircraft orders.
- 13 codeshare partners and 98 codeshare destinations.

<img width="6919" height="3950" alt="Indigo_Data_Analytics-Network   Fleet-Fleet Economics_page-0001" src="https://github.com/user-attachments/assets/30db23ed-80c8-47dc-8037-2f0a6b95d537" />
<img width="6919" height="3950" alt="Indigo_Data_Analytics-Network   Fleet-Codeshare Partners_page-0001" src="https://github.com/user-attachments/assets/d1adfc9c-25cd-4dca-8690-14a250f866ff" />
<img width="6919" height="3950" alt="Indigo_Data_Analytics-Network   Fleet-Network Footprint_page-0001" src="https://github.com/user-attachments/assets/17cc351c-72e2-436f-bebf-ec2ff7b24682" />



*Fleet composition, aircraft economics, order-book planning, network connectivity, and international codeshare intelligence.*

---

### 3. 👨‍✈️ Crew Operations — Workforce, Qualifications & Payroll

The **Crew Operations** module provides workforce intelligence for pilots and cabin crew, with emphasis on qualifications, fleet allocation, crew basing, experience, and compensation.

**Key analytical capabilities:**

**Crew Workforce & Basing**
- Pilot and cabin-crew workforce distribution.
- Captain, Senior First Officer, First Officer, and Junior First Officer rank analysis.
- Cabin Attendant and Senior Cabin Attendant workforce segmentation.
- Pilot gender distribution.
- Crew base distribution across major operating stations.
- Fleet-specific pilot qualifications, type ratings, and line-release indicators.
- Pilot flight experience and aircraft-family endorsements.

**Crew Payroll & Compensation**
- Crew overtime expenditure by flying-hour bands.
- Relationship between experience, flying hours, and gross salary.
- Cabin-crew payroll cost composition.
- Basic pay and additional flying allowances.
- Domestic layover, standby, deadheading, and foreign-exchange allowances.

**Key metrics displayed:**

| KPI | Dashboard Value |
|---|---|
| Total Pilots | 5,786 |
| Total Cabin Crew | 11,287 |
| Cabin Attendants | 8,578 |
| Senior Cabin Attendants | 2,709 |
| Pilot-to-Aircraft Ratio | 13.98 |

<img width="6919" height="3950" alt="Indigo_Data_Analytics-Crew Workforce   Basing_page-0001" src="https://github.com/user-attachments/assets/15eafb8b-f7fa-49d7-b6af-df9ee3b0a491" />
<img width="6919" height="3950" alt="Indigo_Data_Analytics-Crew Payroll_page-0001" src="https://github.com/user-attachments/assets/c4556c0f-2a8a-4932-888c-a18ff1eb4a9f" />

*Pilot and cabin-crew workforce intelligence, including qualifications, crew basing, flying-hour trends, and compensation structures.*

---

### 4. 🍱 Catering & GSA — In-Flight Commerce, Sustainability & Sales

The **Catering & GSA** module integrates in-flight catering economics, food waste management, supplier performance, and General Sales Agent (GSA) intelligence.

**Key analytical capabilities:**

**Food Waste, ESG & Inventory Optimization**
- Monthly meals loaded, sold, and wasted.
- Food waste performance against service-level targets.
- Catering-related carbon spoilage indicators.
- High-volume catering uplift hubs.
- Gross food-and-beverage revenue versus procurement, handling, taxes, and spoilage costs.

**General Sales Agent Performance**
- Revenue contribution from international GSA partners.
- Regional GSA sales distribution.
- Sales growth drivers and detractors.
- Station-level quota achievement.
- GSA partner comparisons and market footprints.

**In-Flight Dining & Catering**
- Pre-booked versus buy-on-board revenue.
- Product-wise meal and beverage sales.
- Revenue contribution by food item.
- Product portfolio positioning based on contribution and sales volume.
- IndiGoStretch catering cost and meal-volume comparisons.

**Flight Kitchen Insights**
- Catering supplier cost and efficiency comparisons.
- Flight-kitchen service-level performance.
- Net catering cost per loaded unit.
- Domestic versus international catering cost trends.
- Supplier league tables covering catering volume and spending.

<img width="7169" height="4107" alt="Indigo_Data_Analytics-Food Waste_page-0001 (4)" src="https://github.com/user-attachments/assets/f85178b0-5c9b-4d83-adb0-9026971580d9" />
<img width="7169" height="4107" alt="Indigo_Data_Analytics-GSA Performance_page-0001" src="https://github.com/user-attachments/assets/4d8abeb0-497b-445c-a8f8-d64ee6cc857b" />
<img width="7169" height="4107" alt="Indigo_Data_Analytics-Inflight Dining   Catering_page-0001" src="https://github.com/user-attachments/assets/9fe43fd2-3950-41c1-a21a-5be86f1c2e95" />
<img width="7169" height="4107" alt="Indigo_Data_Analytics-Flight Kitchen Insights_page-0001" src="https://github.com/user-attachments/assets/2d5422d0-3917-48a5-82af-17539f8269a8" />

*Integrated catering cost intelligence, food waste and ESG monitoring, GSA sales performance, and in-flight product profitability analysis.*

---

### 5. 💺 Ancillary Revenue — Commercial Intelligence & Product Optimization

The **Ancillary Revenue** module analyzes non-ticket commercial revenue streams to identify product adoption patterns, revenue yields, and customer spending opportunities.

**Key analytical capabilities:**
- Ancillary revenue contribution across major product categories.
- Baggage, seat selection, 6E Prime bundles, assistance, insurance, and 6E Eats.
- Monthly revenue trends by ancillary product.
- Ancillary revenue per passenger.
- Ancillary revenue as a percentage of overall revenue.
- Digital direct bookings versus online travel agencies and other channels.
- Ancillary economics by route-distance category.
- Domestic versus international ancillary revenue.
- Product adoption and revenue-yield comparisons.
- Ancillary contribution by aircraft type.

**Key metrics displayed:**

| KPI | Dashboard Value |
|---|---|
| Total Ancillary Revenue (excluding cargo) | ₹6,608.50 Cr |
| Ancillary Revenue per Passenger | ₹573.49 |
| Ancillary Revenue Percentage | 8.09% |


<img width="6919" height="3950" alt="Indigo_Data_Analytics-Revenue Intelligence_page-0001" src="https://github.com/user-attachments/assets/55435916-e72f-432b-a7b8-ed9c0ce31a5e" />
<img width="6919" height="3950" alt="Indigo_Data_Analytics-Product Adoption   Route Optimization_page-0001" src="https://github.com/user-attachments/assets/a3052628-b2c4-4e54-a1a8-2f584dce9d6d" />

*Commercial revenue intelligence covering product mix, booking channels, passenger monetization, and route-level ancillary yield.*

---

### 6. 🧳 Ground Handling — Airport Operations & Vendor Performance

The **Ground Handling** module examines ground-service operations across domestic and international airport stations.

**Key analytical capabilities:**
- Global ground-handling partner network visualization.
- Self-handled versus outsourced ground-service operations.
- Regional airport station coverage.
- Number of ground handlers across international operating regions.
- Vendor comparisons across airport networks.
- Aircraft turnaround service-level targets.
- Last-baggage-delivery performance benchmarks.
- Ground handler SLA comparisons.

The dashboard includes comparisons involving ground-service providers such as Agile Airport Services, dnata, Menzies Aviation, Celebi Aviation, SATS, and other international airport-handling partners.

<img width="6919" height="3950" alt="Indigo_Data_Analytics-Ground Handling_page-0001" src="https://github.com/user-attachments/assets/7c3eda13-ffaf-4fb5-9689-d1fbbd63bbbe" />


*Airport ground-handling network analysis, vendor coverage, aircraft turnaround benchmarks, and baggage-delivery service-level monitoring.*

---

### 7. 🏨 Crew Layovers — Accommodation & Cost Intelligence

The **Crew Layovers** module focuses on crew accommodation expenditure, overnight-stay patterns, hotel costs, and geographical layover distribution.

**Key analytical capabilities:**

**Layover Cost Intelligence**
- Total crew layover expenditure.
- Monthly hotel, transport, and allowance cost trends.
- Average cost per crew layover.
- Domestic versus international layover cost composition.
- Pilot versus cabin-crew accommodation expenditure.

**Hotel & Accommodation Analytics**
- Hotel-wise layover spending rankings.
- Total room-night consumption.
- Hotel cost efficiency and average cost per room-night.
- Monthly accommodation demand by city.
- Comparison of domestic and international hotels.

**Layover Operations & Geographic Intelligence**
- Global crew layover destinations.
- Crew base-to-layover destination flows.
- Domestic versus international overnight-stay proportions.
- Most expensive layover destinations.
- Changes in the relative cost ranking of layover cities over time.

**Key metrics displayed:**

| KPI | Dashboard Value |
|---|---|
| Total Layover Spend | ₹612.01 Cr |
| Average Cost per Layover | ₹68,569.98 |
| Total Hotel Room-Nights | 4,07,482 |
| Layover Rate | 12.34% |

<img width="6871" height="3950" alt="Indigo_Data_Analytics-Layover Cost Intelligence_page-0001" src="https://github.com/user-attachments/assets/5f7e5951-e208-4b4c-9ffe-6674417cfd3d" />
<img width="6871" height="3950" alt="Indigo_Data_Analytics-Layover Operations   Geographic Intelligence_page-0001" src="https://github.com/user-attachments/assets/32bc6dc6-4cab-4ec5-8bec-bef2378ad8b1" />


*Crew accommodation and layover intelligence, combining expenditure analysis, hotel rankings, geographic movement patterns, and cost efficiency.*

---

### 8. 📦 6E CarGo — Freight Revenue, Network & Yield Intelligence

The **6E CarGo** module evaluates air-freight performance across cargo revenue, shipment demand, fleet utilization, network connectivity, and commodity categories.

**Key analytical capabilities:**

**Revenue & Yields**
- Cargo revenue and freight billing composition.
- Fuel surcharges, terminal handling, special handling, and promotional discounts.
- Express versus general cargo revenue trends.
- Monthly cargo demand and seasonality.
- Actual versus volumetric chargeable weight.
- Revenue yield by cargo product and commodity.

**Cargo Network & Hubs**
- Cargo gateway and hub connectivity.
- Regional bonded cargo movement.
- Domestic-to-international cargo network flows.
- Interline freight connectivity through major gateways.

**Fleet & Freighters**
- Passenger belly cargo versus dedicated freighter revenue.
- Cargo contribution by aircraft type.
- Aircraft-specific freight revenue and yield comparisons.
- Dedicated freighter route networks.
- Monthly freighter utilization.

**Commodities & Alliances**
- Cargo partner performance by gateway.
- Pharmaceutical and temperature-sensitive cargo.
- Dangerous goods and specialized freight.
- Perishables, valuable cargo, live animals, and aircraft-on-ground spares.
- Commodity volume versus pricing power.
- Interline partner revenue and international beyond-hub corridors.

**Key metrics displayed:**

| KPI | Dashboard Value |
|---|---|
| Total Cargo Revenue | ₹2,518.42 Cr |
| Total Freight Carried | 4,55,930 Metric Tonnes |
| Passenger Belly Cargo Revenue Share | 84.68% |
| Dedicated Freighter Revenue Share | 15.32% |

<img width="6919" height="3950" alt="Indigo_Data_Analytics-Revenue   Yields_page-0001" src="https://github.com/user-attachments/assets/e624434f-4945-4e70-a83a-a8b3c5864e1c" />
<img width="6919" height="3950" alt="Indigo_Data_Analytics-Network   Hubs_page-0001" src="https://github.com/user-attachments/assets/bb6c36ae-d272-4b6d-ba28-9cd579896e47" />
<img width="6919" height="3950" alt="Indigo_Data_Analytics-Fleet   Freighters_page-0001" src="https://github.com/user-attachments/assets/62f95633-ce38-43c0-a07b-66aea9229a3e" />
<img width="6919" height="3950" alt="Indigo_Data_Analytics-Commodities   Alliances_page-0001" src="https://github.com/user-attachments/assets/725eab77-7599-4f6a-985d-060ad1bbf458" />


*End-to-end air-cargo intelligence spanning freight revenue, shipment volumes, network performance, aircraft utilization, and commodity-level yields.*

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


## 📸 Additional Screenshots

<img width="1534" height="761" alt="Indigo Power BI AWS" src="https://github.com/user-attachments/assets/7d5436ce-fc41-458d-96d3-4876b0ce807a" />
<img width="1533" height="722" alt="Indigo AWS Image 2" src="https://github.com/user-attachments/assets/836e25f8-51a7-4d62-aedc-cbfa33dfb91f" />
<img width="1057" height="604" alt="IndiGo Project Snowflake Image" src="https://github.com/user-attachments/assets/4f366e47-91f7-4e7e-8110-95f1f902163a" />
<img width="1186" height="634" alt="IndiGo Project Snowflake Image 2" src="https://github.com/user-attachments/assets/d976ccdb-86d0-4add-b070-ab65efb31699" />


---

