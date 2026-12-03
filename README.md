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


## 🛡️ CrewSafe AI — Airline Crew Operations & FDTL Intelligence

**CrewSafe AI** is a Python-based airline crew operations intelligence application built using **Flask, SQLite, Python, JavaScript, and machine learning**.

The platform integrates a historical proposed crew roster with interactive flight and employee exploration, crew positioning analysis, and conditional Flight Duty Time Limitations (FDTL) screening.

It is designed to investigate crew allocation patterns, reconstruct duty sequences, examine operational constraints, identify potential rule-limit exceedances, and highlight records requiring further review.

The current dashboard is configured to use the **V6 proposed crew roster** and its associated full-population screening database.

### ⚙️ Core Technologies

| Technology | Application |
|---|---|
| Python | Crew analytics, duty reconstruction, and screening logic |
| Flask | Web application and REST API |
| SQLite | Roster, flight, crew, and screening-result storage |
| HTML, CSS & JavaScript | Interactive operations dashboard |
| Pandas / Data Processing | Supporting data preparation and analysis workflows |
| Scikit-learn | Isolation Forest-based workload anomaly analysis |
| DGCA Rule Modules | Conditional pilot and cabin-crew FDTL planning checks |

---

## 🖥️ CrewSafe AI — Operations Command Center

The CrewSafe AI Operations Command Center brings together flight operations, crew assignments, employee profiles, crew positioning, and FDTL investigations in a single web interface.

### 1. 📊 Operations Overview

The **Operations Overview** provides a consolidated view of the proposed airline crew roster and its operational coverage.

**Key capabilities:**

- Total flights with completed proposed crew assignments.
- Flights held without a complete proposed roster.
- Total recorded operating crew positions.
- Proposed deadheading and positioning movements.
- Overall proposed flight-roster coverage percentage.
- Major departure airports and operating hubs.
- Aircraft family and fleet distribution.
- High-level operational performance indicators.

The overview helps users assess crew allocation coverage and identify the scale of the proposed airline operation.

![CrewSafe Operations Overview](screenshots/crewsafe-overview.png)

*CrewSafe AI Operations Overview — proposed roster coverage, operating crew positions, positioning movements, major airports, and aircraft distribution.*

---

### 2. ✈️ Flight Roster Explorer

The **Flight Roster Explorer** enables detailed investigation of individual proposed flight assignments.

**Key capabilities:**

- Search flights by flight number, airport code, or source record.
- Filter flights using scheduled operating dates.
- Examine origin and destination airports.
- View aircraft type and fleet information.
- Explore scheduled departure and arrival details.
- Inspect the complete proposed operating crew complement.
- Identify assigned Captains, First Officers, and cabin-crew members.
- Examine associated crew positioning movements.
- Navigate flight records using pagination.
- Access flight-level details through an interactive panel.

Each completed flight record links its operational information to the associated proposed crew assignments.

![CrewSafe Flight Roster](screenshots/crewsafe-flight-roster.png)

*Interactive flight roster exploration with flight search, aircraft information, airport routes, and proposed operating crew assignments.*

---

### 3. 👨‍✈️ Crew Directory & Workforce Intelligence

The **Crew Directory** provides searchable employee profiles and recorded crew movement histories.

**Key capabilities:**

- Search employees using unique IGA identification codes.
- Search crew members by employee name or home base.
- Filter crew by designation and operational role.
- Examine Captain and First Officer profiles.
- Explore Senior Cabin Crew and Cabin Attendant profiles.
- Review assigned crew bases.
- View aircraft fleet endorsements and qualifications.
- Inspect individual roster movement histories.
- Examine operating and non-operating flight movements.

The directory connects crew profile information with the proposed operational roster, supporting employee-specific investigations.

![CrewSafe Crew Directory](screenshots/crewsafe-crew-directory.png)

*Crew workforce directory with employee identification, designation, home base, fleet endorsements, and individual movement records.*

---

### 4. 🔄 Crew Positioning & Deadheading

The **Crew Positioning** module examines proposed non-operating crew movements used to support airline roster connectivity.

**Key capabilities:**

- Explore proposed deadheading assignments.
- Identify crew members travelling as non-operating personnel.
- Examine origin and destination airports.
- View associated flight numbers.
- Review scheduled positioning times.
- Analyze movement patterns across airport stations.
- Investigate crew positioning requirements between assignments.

Positioning information is relevant to understanding crew availability, airport continuity, and the potential duty implications of non-operating travel.

**Important:** A proposed positioning movement represents an analytical roster record. It does not independently confirm that a passenger seat, ticket, or operational travel authorization was issued.

![CrewSafe Positioning](screenshots/crewsafe-positioning.png)

*Crew positioning and deadheading intelligence showing proposed non-operating movements and airport connectivity.*

---

### 5. 🛡️ Duty & FDTL Review

The **Duty & FDTL Review** module connects the proposed crew roster to individual duty screening and full-population flight findings.

It integrates two major analytical components:

1. **AI Crew Investigation**
2. **Screening Findings**

Together, these components support both employee-specific investigations and broader analysis of flights requiring attention.

---

## 🔍 DGCA FDTL Intelligence & AI Crew Investigation

The **AI Crew Investigation** module provides conditional duty and Flight Duty Period (FDP) analysis for individual crew members.

It uses the project's pilot and cabin-crew rule engines to examine reconstructed duties against supported planning constraints.

### 1. Crew Duty Reconstruction

The application reconstructs provisional crew duty sequences from recorded operating and positioning movements.

**Capabilities include:**

- Chronological reconstruction of individual crew movements.
- Grouping consecutive flight sectors into provisional duty periods.
- Airport continuity checks between movements.
- Detection of overlapping movement timelines.
- Identification of missing or invalid movement timestamps.
- Separation of operating and positioning sectors.
- Reconstruction of duty start and end times.
- Identification of unresolved structural and historical evidence.

The current reconstruction groups connected movements when the next departure occurs at the previous arrival airport and the intervening gap is no greater than three hours.

**Note:** This grouping is an application heuristic, not an independently verified airline duty roster or a DGCA-defined duty-boundary rule.

### 2. Pilot & Cabin Crew FDTL Screening

CrewSafe AI uses separate rule-screening modules for pilots and cabin crew.

**Supported analytical checks include:**

- Operating-sector and landing-count limits.
- Flight Duty Period calculations.
- Duty-period duration limits.
- Flight-time limits.
- Selected rolling 24-hour workload checks.
- Rest-period and cumulative workload checks supported by the rule implementation.
- Airport continuity and duty-input validation.
- Unresolved historical-duty dependencies.
- Crew-specific role and qualification checks where supported.

The application distinguishes between calculated threshold findings and records requiring further verification.

### 3. Flight Duty Period (FDP) Intelligence

For supported reconstructed duties, the engine calculates:

| Metric | Description |
|---|---|
| Estimated Flight Hours | Total modeled flight time within the reconstructed duty |
| Estimated FDP | Calculated Flight Duty Period |
| FDP Limit | Applicable limit selected by the planning-rule engine |
| FDP Headroom | Difference between the modeled FDP limit and calculated FDP |
| Duty Period | Estimated report-to-release duration |
| Operating Sectors | Number of operating flight legs within the duty |
| Finding Codes | Recorded screening conditions and evidence gaps |

These calculations help identify duties where the modeled workload approaches or exceeds a supported planning threshold.

Duty reporting and release times are estimated from the available records and may differ from actual airline reporting and release times.

### 4. Longitudinal Duty History Review

CrewSafe AI attempts to analyze duties sequentially rather than treating every flight as an isolated event.

**Capabilities include:**

- Individual duty-by-duty assessment.
- Sequential screening using the previous supported duty state.
- Identification of historical duty and rest dependencies.
- Examination of cumulative flight-hour patterns.
- Descriptive 7-day and 28-day workload summaries.
- Detection of unresolved prior-duty screening histories.

When an earlier duty cannot establish a valid continuation state, the application records the later longitudinal assessment as unresolved.

An independently screened duty is not automatically considered fully cleared when its prior duty history remains uncertain.

### 5. Explainable Findings & Evidence Gaps

The AI Crew Investigation interface displays technical screening results alongside interpretable reasons requiring further investigation.

Examples of supported finding codes include:

| Finding Code | Interpretation |
|---|---|
| `OPERATING_SECTOR_LIMIT_EXCEEDED` | Modeled operating-sector threshold exceeded |
| `ROLLING_24H_LANDINGS_LIMIT_EXCEEDED` | Modeled rolling 24-hour landing limit exceeded |
| `FDP_LIMIT_EXCEEDED` | Calculated FDP exceeds the selected planning limit |
| `FLIGHT_TIME_LIMIT_EXCEEDED` | Calculated flight time exceeds the selected limit |
| `ESTIMATED_DUTY_TIMELINE` | Duty calculations depend on estimated timing inputs |
| `PRE_DATASET_HISTORY_NOT_AUTHENTICATED` | Duty/rest evidence before the available dataset is unverified |
| `APPROVED_OPERATOR_SCHEME_NOT_VERIFIED` | The applicable operator-approved scheme has not been independently verified |
| `PRIOR_DUTY_HISTORY_UNRESOLVED` | Earlier duty-screening continuity remains unresolved |

These findings help distinguish potentially blocking rule conditions from incomplete operational evidence.

### 6. Machine Learning — Workload Anomaly Detection

CrewSafe AI incorporates an unsupervised machine learning component using **Isolation Forest** from Scikit-learn.

The model examines reconstructed duty characteristics such as:

- Flight hours.
- Estimated FDP duration.
- Total duty duration.
- Number of operating sectors.
- Recent 7-day flight-hour workload.
- Recent 28-day flight-hour workload.

For crew members with sufficient recorded duties, the application identifies comparatively unusual workload patterns within that employee's reconstructed history.

The resulting anomaly percentile supports exploratory investigation and workload-pattern analysis.

**The Isolation Forest output is not a medical fatigue prediction, crew fitness assessment, or regulatory compliance score.**

### AI Crew Investigation Dashboard

![CrewSafe FDTL Intelligence](screenshots/crewsafe-fdtl-intelligence.png)

*Crew-specific FDTL intelligence covering reconstructed duty history, pilot and cabin screening findings, estimated FDP limits, longitudinal review, and workload anomaly analysis.*

---

## 📊 Full-Population FDTL Screening & Crew Attention Intelligence

In addition to individual crew investigation, CrewSafe AI provides a **Full-Population Screening Findings** interface.

The current integration reads the generated V6 screening-results database using read-only SQLite connections and Flask REST APIs.

Unlike the earlier limited screening-sample view, the full-population explorer is designed to retrieve findings across the complete set of flight results stored in the connected screening database.

### 1. All Flight Findings

The **All Flight Findings** interface supports:

- Viewing the complete indexed population of screened proposed flights.
- Flight-level screening outcome classification.
- Searching by flight number or source record.
- Searching flights associated with an IGA employee code.
- Filtering by screening outcome.
- Viewing operating crew positions per flight.
- Identifying crew positions with blocking screening findings.
- Identifying crew positions requiring additional review.
- Inspecting individual crew findings linked to a flight.
- Server-side pagination for efficient exploration of large datasets.

Each flight can be classified according to the results available for its proposed operating crew.

The application retrieves **50 flight records per page**, with search and filtering performed against the connected SQLite database.

### 2. Crew Requiring Attention

The **Crew Requiring Attention** interface prioritizes employees with recorded screening concerns or unresolved evidence.

**Key capabilities:**

- IGA-based employee search.
- Ranking employees by blocking findings and review-required assignments.
- Total recorded movements per employee.
- Number of reconstructed duty groups.
- Number of screened operating assignments.
- Count of assignments associated with blocking findings.
- Count of review-required assignments.
- Structural movement issues requiring investigation.
- Employee-specific screening history exploration.

This helps identify crew members whose proposed assignments warrant closer examination.

### 3. Crew Screening History

The **Crew Screening History** view provides a detailed breakdown of an individual employee's screening records.

Each record includes:

- Flight source record.
- Reconstructed duty group number.
- Screening outcome.
- Associated technical finding codes.

The interface retrieves the latest 50 records by source-line order and reports the total number of assignments available for the selected employee.

A reconstructed duty may contain multiple flight sectors. Consequently, the same duty-level finding can appear against several flight assignments.

**Flight-level flags, unique duty-level findings, and distinct affected crew members are different measures and should not be interpreted as interchangeable counts of violations.**

### 4. Screening Outcome Classification

| Screening Outcome | Meaning |
|---|---|
| `ATTENTION_REQUIRED` | At least one crew screening result contains a modeled blocking finding |
| `REVIEW_REQUIRED` | The assignment has unresolved planning, historical, or supporting evidence |
| `CONDITIONAL_PASS` | Available planning checks passed under the implemented assumptions |
| `INCOMPLETE_SCREENING` | One or more required assignment-screening results are unavailable |
| `CREW_COMPLEMENT_REVIEW` | Crew counts or designations require reconciliation |
| `SOURCE_DATA_REVIEW` | Supporting flight or crew data requires validation |
| `NOT_ESTABLISHED` | Regulatory compliance has not been demonstrated |

The first three outcomes are the principal flight-level categories displayed by the current findings explorer. Additional categories are supported by the filtering logic when present in the screening database.

### Previously Validated V3 Screening Benchmark

An earlier full-population V3 planning-screening run produced the following reconciled results:

| Metric | V3 Screening Result |
|---|---:|
| Proposed flights with screening summaries | 557,992 |
| Crew members processed | 15,626 |
| Flights classified as `ATTENTION_REQUIRED` | 40,345 |
| Flights classified as `REVIEW_REQUIRED` | 513,369 |
| Flights classified as `CONDITIONAL_PASS` | 4,278 |
| Crew members with attention/review findings | 15,460 |

These figures describe the **earlier V3 screening dataset**. They are not automatically the results of the current V6 roster or V6 screening database.

The screening classifications are provisional and must not be interpreted as independently confirmed breaches of flight-duty regulations.

---

## ⏱️ FDTL Delay Impact Simulator

The **Delay Impact Simulator** explores how selected ground-delay scenarios could affect the final reconstructed duty in an individual crew member's analyzed history.

### Available Scenarios

| Scenario | Simulated Ground Delay |
|---|---|
| Baseline | 0 minutes |
| Scenario A | +30 minutes |
| Scenario B | +60 minutes |
| Scenario C | +90 minutes |

### Simulation Capabilities

- Applies the selected delay to the final reconstructed duty.
- Shifts the final flight's departure and estimated arrival together.
- Retains the original modeled crew reporting time.
- Recalculates the estimated FDP.
- Reassesses supported planning-rule checks.
- Displays the applicable modeled FDP limit.
- Calculates updated FDP headroom.
- Highlights changes in conditional screening outcomes.

The simulator supports scenario-based analysis of the effect of a flight delay on an individual reconstructed duty.

It is a **counterfactual planning tool**, not a prediction of actual flight delays, live crew fatigue, or operational dispatch eligibility.

![CrewSafe FDTL Delay Simulator](screenshots/crewsafe-delay-simulator.png)

*FDTL Delay Impact Simulator — baseline and +30, +60, and +90-minute delay scenarios with recalculated FDP and provisional screening outcomes.*

---

## 🏗️ CrewSafe AI — Technical Architecture

The integrated application uses a modular Python architecture.

### Application Components

| Python Module | Responsibility |
|---|---|
| `crewsafe_indigo_dashboard.py` | Main Flask Operations Command Center |
| `crewsafe_full_fdtl_dashboard.py` | Full-population flight findings, crew attention explorer, and read-only APIs |
| `crewsafe_dgca_intelligence_v2.py` | Crew investigation, duty reconstruction, FDP analysis, anomaly detection, and delay simulation |
| `dgca_pilot_rules_v58.py` | Pilot planning-rule screening |
| `dgca_cabin_rules_v58.py` | Cabin-crew planning-rule screening |
| `flight_data_validation_v58.py` | Supporting validated flight-data utilities |

### Data Architecture

The current application configuration references:

**V6 Proposed Crew Roster**
- `generated_datasets/CREWSAFE_FAST_ROSTER_V6/roster_v6_20261129.sqlite3`

**V6 Full FDTL Screening Results**
- `generated_datasets/CREWSAFE_FULL_FDTL_V6/full_fdtl_screen_v6.sqlite3`

**Validated Flight Data**
- `generated_datasets/flight_validation_v58/flight_validation_v58.sqlite3`

**Crew Profile Database**
- `generated_datasets/CREWSAFE_PHASE3/crew_safety.sqlite3`

The roster, flight, crew, and full-screening databases are accessed through read-only connections in the dashboard.

The full-population screening-results database is generated separately from the web interface.

### Running the Application

From the project directory:

```powershell
python -m pip install flask scikit-learn tzdata
python -u crewsafe_indigo_dashboard.py
```

Open the application locally:

**http://127.0.0.1:5070**

The dashboard requires the supporting Python modules and compatible local SQLite datasets to be present. The listed installation command covers the primary web and machine-learning dependencies; additional dependencies may be required by the data-validation and screening modules.

The full FDTL results explorer is also available through:

**http://127.0.0.1:5070/fdtl-v3**

The `/fdtl-v3` URL and `/api/fdtl-v3/` API prefixes are retained for compatibility, even though the current configured screening-results database is V6.

---

## ⚠️ Regulatory & Data Limitations

CrewSafe AI is an **independent aviation analytics and planning prototype**.

Its outputs are subject to several important limitations:

1. **Proposed assignments:** Crew rosters are generated or reconstructed analytical records, not independently verified airline operating rosters.
2. **Estimated duty times:** Flight arrivals, crew reporting times, and release times may be estimated.
3. **Reconstructed duty groups:** Duty boundaries depend on the application's movement-grouping assumptions.
4. **Incomplete operational history:** Previous rest, standby, leave, actual positioning, and other operational records may be unavailable.
5. **Rule-version dependency:** Planning-rule implementations must be checked against the DGCA provisions applicable to the relevant operational date and crew category.
6. **Provisional findings:** A blocking planning finding is not automatically a confirmed regulatory infringement.
7. **Conditional passes:** A planning-screen pass does not establish complete regulatory compliance.
8. **Machine-learning limitations:** Workload anomaly analysis does not establish actual crew fatigue or medical fitness.
9. **No operational authorization:** The application cannot approve crew duties, certify rosters, or authorize airline dispatch.

CrewSafe AI is not certified or endorsed by the Directorate General of Civil Aviation (DGCA), IndiGo, or any airline operator. Its analytical findings are intended for research, portfolio demonstration, and further validation rather than operational decision-making.



---

## 🤖 AI Copilot and Predictive Analytics

The wider aviation analytics project also explores other AI applications.

These are separate project components and may be published independently of the CrewSafe repository.

### 1. CrewSafe AI

A locally hosted aviation operations and crew management decision-support application.

Key capabilities include:

- Flight-level pilot and cabin crew assignment.
- Crew workforce directory and operational records.
- Aircraft and crew qualification screening.
- Flight Duty Period (FDP) and Flight Duty Time Limitation (FDTL) analysis.
- Multi-sector duty and rest-period screening.
- Crew fatigue-risk identification.
- Airport continuity and crew movement analysis.
- Regulatory rule-based decision support.

The application is designed as an independent planning prototype and is not an approved airline dispatch, crew scheduling or regulatory compliance system.

### 2. 6E Copilot — Generative AI Aviation Analytics

A conversational analytics assistant that enables users to explore aviation datasets through natural-language questions.The Copilot connects to 15 analytical datasets and combines Generative AI with validated local analytical queries.

Key capabilities include:

- Natural-language business questions.
- Automatic dataset and analytical measure selection.
- Validated SQL-based calculations using DuckDB.
- Context-aware follow-up questions.
- Automatic selection of appropriate visualizations.
- Revenue, network, fleet, catering, crew and cargo analytics.
- Cross-dataset analytical requests.
- Indian currency and number formatting.
- Business insights derived from calculated dataset results.

The Copilot automatically selects suitable visualizations, including bar charts, line charts, pie charts and analytical tables, wherever supported by the question and available data.Users are not required to explicitly specify a chart type.

Example questions:

- Which are the top 10 revenue-generating routes?
- How have monthly meal sales and food wastage changed?
- What percentage of flights is operated by each aircraft model?
- Which crew bases have the highest number of pilots and cabin crew?
- How has monthly cargo revenue performed throughout 2026?

The project explores LLM-powered responses alongside data-backed statistical analysis.

<img width="1917" height="916" alt="Copilot Image 1" src="https://github.com/user-attachments/assets/366d7f1e-3bb6-4d8f-81da-86ba94b2b88a" />
<img width="1915" height="912" alt="Copilot Image 2" src="https://github.com/user-attachments/assets/f511c23d-c8be-4186-8a3e-a30666474018" />
<img width="1907" height="911" alt="Copilot Image 3" src="https://github.com/user-attachments/assets/897d2a2d-5316-4683-a058-d0b960f69b60" />
<img width="1876" height="696" alt="Copilot Image 4" src="https://github.com/user-attachments/assets/2a12b134-ea99-4181-92b4-07960e451f98" />

### 3. Catering Waste Optimizer

An integrated catering decision-support application combining Machine Learning, passenger purchase simulation, inventory optimization and commercial analytics.

The catering platform contains six analytical sections:

- AI Demand Planner
- Performance Cockpit
- Commercial & Suppliers
- Flight Catering Explorer
- Inventory & Business Impact
- Historical Demand Analysis

#### AI Demand Planner

Users can enter a flight number, departure date, route, aircraft model and total passenger count to generate a flight-specific catering plan.

The system evaluates:

- Estimated purchasing passengers.
- Passenger purchase behaviour.
- Additional snack purchases.
- Super Bowl and Munchies demand.
- Hot and cold beverage demand.
- Estimated pre-booked and fare-included meal beverage requirements.
- Aircraft-specific service eligibility.
- Meal-period and seasonal beverage preferences.
- Recommended food and beverage inventory.

#### Beverage Preparation & Galley Inventory Intelligence

The system distinguishes between finished food products, onboard beverage servings and the physical materials required to prepare beverages.

The preparation engine calculates:

- Tea and coffee preparation ingredients.
- Hot chocolate and cappuccino mixes.
- Tea bag requirements.
- Cold beverage volumes.
- Supplier pack and container quantities.
- Serving cups and stirrers.
- Estimated hot preparation water requirements.

#### Catering Inventory & Commercial Optimization

The optimization engine evaluates:

- Product availability.
- Expected inventory shortages.
- Whole-pack procurement expenditure.
- Inventory recovery assumptions.
- Aircraft-specific modeled storage allowances.
- Inventory weight and volume.
- Cabin crew service workload.
- Conditional packaged snack replenishment.

Three configurable commercial strategies are supported:

1. Profit Focused
2. Balanced Catering
3. Service Focused

Balanced Catering is used as the default strategy.

<img width="1897" height="912" alt="Catering Image 1" src="https://github.com/user-attachments/assets/5594107d-b020-4290-ac64-4a3676cbab8d" />
<img width="1912" height="912" alt="Catering Image 2" src="https://github.com/user-attachments/assets/3908b063-22ad-4794-8e58-c5c52beab6b7" />
<img width="1917" height="912" alt="Catering Image 3" src="https://github.com/user-attachments/assets/608385fe-aca9-4c84-9bfa-bd0b6ca5f5f9" />
<img width="1907" height="642" alt="Catering Image 4" src="https://github.com/user-attachments/assets/9b5a7ca4-018d-41ee-bba1-f98bc4f3fb3f" />
<img width="1856" height="686" alt="Catering Image 5" src="https://github.com/user-attachments/assets/c8aaffe2-7772-4ab7-9ed9-78c2817a9dc0" />
<img width="1896" height="847" alt="Catering Image 6" src="https://github.com/user-attachments/assets/8ee4a75b-1e9f-43c7-83ea-d3c1b82df081" />

Any waste-reduction percentage or financial saving should be supported by a clearly documented evaluation before being described as a measured result.

---

## 📁 Project Structure

The repository follows a modular structure, organizing the Enterprise Aviation Analytics Dashboard and AI-powered aviation application into distinct functional components.

```text
IndiGo-6E-Enterprise-Aviation-Analytics-Operations-Command-Suite/
│
├── Indigo-AI-Application/
│   │
│   ├── 6E Copilot/
│   ├── AI Catering Optimizer/
│   ├── Configuration Files/
│   ├── Core dashboard & CrewSafe AI/
│   ├── Testing & validation/
│   └── Training & inventory pipeline/
│
├── Indigo_Data_Analytics (Power BI Portfolio)
└── README.md
```

### Module Description

| Module | Description |
|---|---|
| 6E Copilot | Generative AI-powered conversational aviation analytics assistant integrating 15 analytical datasets, natural-language query planning, validated local calculations and automatic data visualization. |
| AI Catering Optimizer | Machine Learning and simulation-based catering demand planning, passenger purchase behaviour, food and beverage inventory optimization, beverage preparation intelligence and commercial performance analysis. |
| Configuration Files | Configurable passenger purchase assumptions, beverage preparation recipes, supplier packaging specifications, cost parameters and modeled aircraft resource constraints. |
| Core dashboard & CrewSafe AI | Main Flask-based aviation operations application integrating flight rosters, crew workforce management, Flight Duty Period (FDP) and Flight Duty Time Limitation (FDTL) screening. |
| Testing & validation | Automated validation scripts, analytical calculation tests, inventory reconciliation, passenger demand simulation tests and catering scenario audits. |
| Training & inventory pipeline | Historical demand model training, data preprocessing, product-level inventory simulation, stock policy optimization and conditional aircraft inventory replenishment analysis. |
| Power BI Portfolio | Comprehensive enterprise aviation business intelligence dashboard covering executive performance, network and fleet strategy, crew operations, catering, ancillary revenue, ground handling, crew layovers and cargo analytics. |
| README.md | Project documentation, technical architecture, application capabilities, implementation methodology and setup instructions. |

### Repository Scope

The repository showcases selected source code, analytical methodologies, configuration parameters and the technical implementation of the aviation analytics ecosystem.

Large-scale datasets, local databases, trained model binaries, authentication credentials and generated analytical caches are excluded from public distribution.

The application was developed and executed locally using a unified Python environment. Source files are organized into functional directories in this repository for documentation, readability and technical review.

Running the complete application requires compatible local datasets, generated model artifacts and appropriate configuration of Python imports and file paths.
---

## 🚀 Installation and Setup

The IndiGo 6E Enterprise Aviation Analytics & Operations Command Suite consists of a Microsoft Power BI analytics portfolio and an integrated Python-based aviation operations and artificial intelligence application.

The AI application combines CrewSafe AI, 6E Copilot and AI Catering Optimizer within a unified operations dashboard.


### Requirements

#### Software and Development Environment

- Python 3.11 or compatible version
- Git
- Microsoft Power BI Desktop
- Windows PowerShell
- Google Gemini API key for Generative AI functionality

#### Python Libraries and Frameworks

- Flask
- Streamlit
- Pandas
- NumPy
- Scikit-learn
- DuckDB
- PyArrow
- Plotly
- Google Gen AI SDK
- Joblib
- Threadpoolctl
- Timezone data support (tzdata)

#### Data and Model Requirements

- SQLite databases matching the CrewSafe application schemas.
- Compatible CSV and Parquet aviation datasets.
- Trained Machine Learning model artifacts.
- Catering inventory optimization outputs.
- Passenger purchase and beverage preparation configuration files.


### 1. Clone the Repository

```bash
git clone https://github.com/Adi1805/IndiGo-6E-Enterprise-Aviation-Analytics-Operations-Command-Suite.git

cd IndiGo-6E-Enterprise-Aviation-Analytics-Operations-Command-Suite
```


### 2. Prepare the Application Directory

The Python source files are organized into six functional directories for readability, documentation and technical review.

```text
Indigo-AI-Application/
│
├── 6E Copilot/
├── AI Catering Optimizer/
├── Configuration Files/
├── Core dashboard & CrewSafe AI/
├── Testing & validation/
└── Training & inventory pipeline/
```

The original local application uses direct Python imports and shared file paths.

Before running the application, copy the required Python modules and configuration files from these directories into a common local working directory, preserving their original filenames.

Alternatively, the Python imports and file paths may be refactored to support the published directory structure.

The published repository is primarily intended for portfolio demonstration and technical review.


### 3. Create a Virtual Environment

Open a terminal inside the prepared local application directory.

#### Windows PowerShell

```powershell
python -m venv .venv

.\.venv\Scripts\Activate.ps1
```

#### macOS / Linux

```bash
python3 -m venv .venv

source .venv/bin/activate
```

The application was primarily developed in a Windows environment. Additional file-path configuration may be required on other operating systems.


### 4. Install Dependencies

Upgrade pip:

```bash
python -m pip install --upgrade pip
```

If a compatible `requirements.txt` file is available, execute:

```bash
python -m pip install -r requirements.txt
```

Alternatively, install the principal application dependencies:

```bash
python -m pip install flask streamlit pandas numpy scikit-learn duckdb pyarrow plotly google-genai joblib threadpoolctl tzdata
```

Exact dependency versions should be aligned with the environment used to generate the trained Machine Learning model artifacts.


### 5. Configure CrewSafe AI Local Databases

The CrewSafe AI application requires compatible local SQLite databases supporting:

- Flight-level pilot and cabin crew assignments.
- Crew workforce information.
- Aircraft and crew qualification records.
- Flight data validation.
- Crew duty and rest-period records.
- FDP and FDTL screening.

The expected local database organization includes:

```text
generated_datasets/
│
├── CREWSAFE_FAST_ROSTER_V6/
│   └── Crew roster SQLite database
│
├── flight_validation_v58/
│   └── flight_validation_v58.sqlite3
│
└── CREWSAFE_PHASE3/
    └── crew_safety.sqlite3
```

The exact roster database filename and directory paths must match the configuration defined in the application source code.

**The complete local SQLite databases are not included in the public repository.**

A functional demonstration requires compatible synthetic or appropriately licensed datasets.


### 6. Configure the 6E Copilot Analytical Datasets

The 6E Copilot connects to 15 analytical datasets covering airline operations, commercial performance, workforce management, catering, network strategy and cargo intelligence.

```text
FACT_FLIGHT_OPERATIONS.csv
FACT_CREW_DUTY.csv
FACT_CREW_MONTHLY_PAYROLL.csv
FACT_CATERING.csv
FACT_CARGO.csv
FACT_CODESHARE_DESTINATIONS.csv
FACT_GROUND_HANDLER.csv

DIM_PILOT.csv
DIM_CABIN_CREW.csv
DIM_DATE.csv
DIM_DESTINATIONS.csv
DIM_FLEET.csv
DIM_FLEET_ORDER_BOOK.csv
DIM_GSA.csv
DIM_TURNAROUND.csv
```

Configure the local dataset directory according to the paths expected by `copilot15_engine.py`.

Generate the optimized analytical cache:

```powershell
python -u copilot15_engine.py --build
```

The analytical engine converts compatible CSV datasets into optimized Parquet files for efficient local query execution using DuckDB.

The generated analytical cache is maintained locally and is not included in the public repository.

This architecture supports:

- Natural-language aviation analytics.
- Validated analytical query execution.
- Cross-dataset business analysis.
- Automatic selection of appropriate visualizations.
- Context-aware conversational queries.
- Indian currency and number formatting.


### 7. Configure the Google Gemini API Key

The 6E Copilot uses Google Gemini for Generative AI-powered natural-language analytical planning.

Obtain an API key from:

[Google AI Studio](https://aistudio.google.com/apikey)

Configure the API key in the PowerShell session used to launch the Copilot:

```powershell
$env:GEMINI_API_KEY = Read-Host "Enter Gemini API key"
```

Enter a valid Gemini API key when prompted.

The API supports natural-language interpretation and analytical query planning, while numerical calculations are performed through the local validated analytical engine.

**Never publish API keys, authentication credentials or sensitive configuration information on GitHub.**


### 8. Configure AI Catering Optimizer V3.3

The AI Catering Optimizer requires compatible historical catering data, trained Machine Learning models, product-level inventory profiles and generated optimization artifacts.

The principal local data and model structure includes:

```text
Fact_Catering_Enhanced_IndiGo_Realistic.parquet

catering_models/
├── full_history_v1.joblib
└── demand_v2.joblib

catering_v3_phase2/
├── historical_menu_catalogue.csv
├── flight_manifest.parquet
├── sku_scenario_ledger.parquet
└── phase2_report.json

catering_v3_phase3/
├── optimized_group_stock_policy.csv
├── sku_comparison.csv
└── phase3_report.json

catering_v3_phase4_weekdayfix/
├── hypothetical_rotation_pairs.csv
├── sku_carryover_summary.csv
└── phase4_report.json
```

The application also uses configuration files containing:

- Passenger purchase behaviour assumptions.
- Meal-period and seasonal beverage preferences.
- Beverage preparation recipes.
- Supplier packaging specifications.
- Procurement cost assumptions.
- Aircraft-specific modeled inventory limits.
- Galley storage and weight allowances.
- Cabin crew service-time assumptions.

The catering platform was developed using:

- 723,400 modeled historical catering records.
- A 13-month analytical reference period.
- 21 modeled food and beverage products.
- Approximately 14.9 million simulated product-level inventory records.

The latest V3.3 planner combines historical forecasting infrastructure with passenger purchase simulation, beverage preparation intelligence and constrained inventory optimization.

The complete datasets, trained model binaries and generated inventory records are maintained locally and are not distributed with the public repository.

Only trusted and compatible Machine Learning model artifacts should be loaded.


### 9. Run the 6E Copilot

Open the first PowerShell terminal inside the prepared application directory.

Activate the virtual environment:

```powershell
.\.venv\Scripts\Activate.ps1
```

Ensure the Gemini API key has been configured in this terminal.

Launch the Streamlit-based conversational analytics application:

```powershell
python -m streamlit run crewsafe_6e_copilot_embed.py --server.address 127.0.0.1 --server.port 8501 --server.headless true
```

The standalone 6E Copilot interface is available at:

**http://127.0.0.1:8501**


### 10. Run the Main IndiGo AI Application

Open a second PowerShell terminal inside the same prepared application directory.

Activate the virtual environment:

```powershell
.\.venv\Scripts\Activate.ps1
```

Launch the main Flask application:

```powershell
python -u crewsafe_indigo_dashboard.py
```

Open the integrated aviation operations dashboard:

**http://127.0.0.1:5070**

Both terminal processes must remain running to enable the complete integrated application.


### 11. Application Navigation

The unified aviation operations dashboard provides five principal application sections.

| Application Section | Functionality |
|---|---|
| 6E Copilot | Generative AI-powered conversational analytics, natural-language queries and automatic visualizations |
| Flight Roster | Flight-level pilot and cabin crew assignments |
| Crew Directory | Crew profiles, workforce information and operational records |
| FDP & FDTL Review | Regulatory-informed crew duty, rest-period and fatigue-risk screening |
| AI Catering Optimizer | Passenger demand simulation, food and beverage planning, inventory optimization and commercial analytics |

The AI Catering Optimizer contains six dedicated analytical sections:

- AI Demand Planner
- Performance Cockpit
- Commercial & Suppliers
- Flight Catering Explorer
- Inventory & Business Impact
- Historical Demand Analysis

All these modules are accessible through the integrated application interface.


### 12. Local Application Ports

| Application | Framework | Local Port |
|---|---|---:|
| IndiGo AI Operations Dashboard | Flask | 5070 |
| 6E Copilot | Streamlit | 8501 |

The FDP & FDTL Review and AI Catering Optimizer are integrated into the main Flask application.

The Streamlit-based 6E Copilot is embedded within the unified operations dashboard.


### 13. Testing and Validation

The project includes automated validation scripts covering analytical calculations, automatic visualization selection, passenger purchase simulation, inventory optimization and beverage preparation.

Once compatible application files and local data are configured, run the available validation scripts:

```powershell
python selftest_copilot_chart_repair.py

python selftest_unified_planner.py

python selftest_beverage_supplies.py

python selftest_purchase_v33.py

python selftest_passenger_input.py
```

The latest catering scenario audit can be executed using:

```powershell
python -u audit_purchase_scenario_v33.py
```

The audit generates:

```text
catering_v33_scenario_audit.json
```

The audit evaluates modeled catering scenarios, including:

- Estimated purchasing passengers.
- Expected food and beverage demand.
- Recommended product inventory.
- Estimated product availability.
- Whole-pack procurement expenditure.
- Estimated commercial contribution.
- Galley inventory weight and storage requirements.
- Cabin crew service workload.

These tests evaluate software functionality and modeled scenario consistency. They do not establish predictive accuracy against actual IndiGo passenger transactions or operational records.


### 🔐 Data Privacy and Security

The following resources are excluded from public distribution:

- API keys and authentication credentials.
- Private employee and payroll information.
- Confidential operational datasets.
- Complete local SQLite databases.
- Large CSV and Parquet datasets.
- Generated analytical caches.
- Trained Machine Learning model binaries.
- Large product-level inventory simulation files.
- Sensitive environment-specific configuration.

Public demonstration datasets must be independently prepared, appropriately licensed or synthetic.


### 📌 Important Setup Note

This repository is an independent aviation analytics and artificial intelligence portfolio project intended to demonstrate analytical methodologies, software development, Machine Learning, Generative AI, data engineering and mathematical optimization capabilities.

The published source code is dependent on compatible local databases, analytical datasets, trained Machine Learning artifacts and generated optimization outputs.

Additionally, the source files have been organized into functional directories for technical review. Their imports and file paths must be appropriately configured before execution.

Consequently, cloning this repository alone does not provide a fully executable end-to-end demonstration.

All operational and commercial results are based on modeled or synthetic data and configurable simulation assumptions.

This project is not an official IndiGo application, is not connected to live airline operational systems and is not a DGCA-approved crew scheduling or regulatory compliance platform.

---


## 📸 Additional Screenshots

<img width="1534" height="761" alt="Indigo Power BI AWS" src="https://github.com/user-attachments/assets/7d5436ce-fc41-458d-96d3-4876b0ce807a" />
<img width="1533" height="722" alt="Indigo AWS Image 2" src="https://github.com/user-attachments/assets/836e25f8-51a7-4d62-aedc-cbfa33dfb91f" />
<img width="1057" height="604" alt="IndiGo Project Snowflake Image" src="https://github.com/user-attachments/assets/4f366e47-91f7-4e7e-8110-95f1f902163a" />
<img width="1186" height="634" alt="IndiGo Project Snowflake Image 2" src="https://github.com/user-attachments/assets/d976ccdb-86d0-4add-b070-ab65efb31699" />


---

