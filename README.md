# Arizona Construction Intelligence

Phoenix coverage includes structural Commercial New permits, including shells, and issued custom and standard detached single-family homes. The residential GIS publishes the issue day as midnight UTC. The collector uses the city's published permit type and issue date. Accessory dwellings, alterations and trade-only work are outside the collection scope. [Commercial source](https://maps.phoenix.gov/pub/rest/services/Public/Planning_Permit/MapServer/1) · [Residential source](https://mapportal.phoenix.gov/pds/rest/services/ShapePHX/ShapePHXPermitsPoints_DL/MapServer/0)

Tucson retains verified commercial buildings, single-family homes and duplexes from the City GIS. Scheduled GIS collection is on hold following the City's Dec. 11 access denial. The dashboard preserves the last actual attempt, the last successful collection and the published permits. The state's check continues to require the two known Tucson issue dates in retained history and official live controls for collecting issuers. [City permit activity reports](https://www.tucsonaz.gov/Departments/Planning-Development-Services/Development-Tools-Resources/Development-Activity-Reports/Permit-Activity)

Mesa coverage includes detached new single-family homes and a narrow set of new commercial office and warehouse buildings with official issue dates. Detached homes match the Residential Permit record type, detached single-family work type, and new-residential flag. Commercial descriptions must establish the full new primary building or structural shell. Foundation-only work, accessory structures, tenant improvements and other commercial uses are excluded. [Mesa source](https://data.mesaaz.gov/Development-Services/Building-Permits-Commercial-Residential-and-Signs-/m2kk-w2hz)

Tempe coverage includes permits currently marked Issued for new detached homes and primary commercial and industrial buildings, including structural shells. The city GIS publishes the issue day as midnight UTC. The collector requires a Tempe jobsite and reports the date of the latest qualifying issue separately from the refresh time. Completed permits and other work classes may fall outside the city layer's published scope. [Tempe source](https://services.arcgis.com/lQySeXwbBg53XWDi/ArcGIS/rest/services/building_permits/FeatureServer/0)

Peoria coverage includes City-issued new detached standard and custom homes. The City GIS issue date uses Arizona civil time, and the collector verifies the work class, jobsite and work description. [Peoria source](https://gis.peoriaaz.gov/arcgis/rest/services/Accela/Peoria_Building_Permit_All/MapServer/3)

Scottsdale coverage includes one-unit new custom, standard, and attached single-family homes from the legacy eServices issued report. The issue date, work class, and jobsite must match the public permit detail, which must show an active or final status. This is partial city coverage because projects managed in the separate Scottsdale SPUR portal fall outside the export. [Legacy report](https://eservices.scottsdaleaz.gov/bldgresources/BuildingPermit/Reports) · [Dec. 4 attached-home example](https://eservices.scottsdaleaz.gov/bldgresources/BuildingPermit/Details/324479) · [City portal coverage](https://www.scottsdaleaz.gov/planning-development/planning-and-permitting-portal)

Gilbert coverage includes Town-issued detached homes with Custom and Standardized residential building work classes at Gilbert site addresses. The Town's GIS publishes `IssuedDate` separately from application and final dates. Commercial and multifamily records need building-specific scope evidence before inclusion. The GIS may lag other Town listings. Arizona Construction Intelligence filters and normalizes the Town of Gilbert's Energov Permit Data under CC BY 4.0. [Town dataset](https://www.arcgis.com/home/item.html?id=cba4345453f94ca5881b7727f069a431) · [License](https://creativecommons.org/licenses/by/4.0/) · [Town standardized home guidance](https://www.gilbertaz.gov/departments/development-services/plan-review-inspection/plan-review) · [Official custom home example](https://maps.gilbertaz.gov/arcgis/rest/services/OD/Growth_Development_Tables_1/MapServer/3/query?where=PermitNumber%20%3D%20%27RESD-2026-00505%27&outFields=PermitNumber%2CPermitType%2CWorkClass%2CIssuedDate%2CApplyDate%2CFinalDate%2CAddressFull%2CAddressCity%2CPermitStatus&returnGeometry=false&f=html)

Queen Creek coverage uses the Town's public Building Safety Permits Issued workbook. It reconciles every report row against the Town's construction-code subtotals and official issue dates before selecting primary single-family homes, identified multifamily buildings, and the verified bank and restaurant work classes. Town-issued jobsites in both Maricopa and Pinal counties keep their county geography. Open the report and enter the issue-date window to find a permit ID. [Town Building Safety](https://www.queencreekaz.gov/government/development-services/building-safety) · [Official issued report](https://aca-prod.accela.com/QC/Report/ReportParameter.aspx?module=Permits&reportID=31206&reportType=LINK_REPORT_LIST)

- [Dashboard](https://destrynielsen-maker.github.io/Arizona_Construction_Intelligence/)
- [Permit JSON](https://destrynielsen-maker.github.io/Arizona_Construction_Intelligence/data/permits.json)
- [Permit CSV](https://destrynielsen-maker.github.io/Arizona_Construction_Intelligence/data/permits.csv)
- [Source health](https://destrynielsen-maker.github.io/Arizona_Construction_Intelligence/data/sources.json)
- [Source health CSV](https://destrynielsen-maker.github.io/Arizona_Construction_Intelligence/data/source-health.csv)
- [New construction RSS](https://destrynielsen-maker.github.io/Arizona_Construction_Intelligence/feeds/new-construction.xml)

Read source health for the latest official issue date, last collection attempt, and last successful refresh. The dashboard shows issuer-level coverage. Stable identities use state, issuing jurisdiction, and the official permit number.

Pull requests run read-only source checks. Production runs persist retained data and report collection failures without clearing history.
### Pima County residential planning hearings

The dashboard republishes the reviewed County agenda intake in a separate
JSON, CSV and reader. Add official meeting agendas to
`data/pima-county-planning-intake.json` after checking the agenda date,
site-specific residential case IDs and proposed dwelling counts against their
staff reports. Preserve the prior reviewed agendas and exact PDF evidence
pages. Keep an agenda with an empty case list when its published agenda has no
site-specific residential proposal. A listed hearing is a planning milestone.
