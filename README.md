# Arizona Construction Intelligence

The first collector covers Phoenix. City of Phoenix permits carrying the Commercial New scope code and an explicit issue date, limited to permit types that include structural work. Includes structural shells. Residential permits and trade-only records are outside this source configuration.

Tucson coverage includes verified commercial buildings, single-family homes and duplexes from the city GIS. The collector requires an official issue date and consistent work class, structure and permit status. The GIS stores the local issue date as midnight UTC. Tucson record IDs stay separate from Phoenix records. [Commercial source](https://gis.tucsonaz.gov/arcgis/rest/services/PublicMaps/PermitsCode/MapServer/81) · [Residential source](https://gis.tucsonaz.gov/arcgis/rest/services/PublicMaps/PermitsCode/MapServer/85)

Mesa coverage includes detached new single-family homes and a narrow set of new commercial office and warehouse buildings with official issue dates. Detached homes match the Residential Permit record type, detached single-family work type, and new-residential flag. Commercial descriptions must establish the full new primary building or structural shell. Foundation-only work, accessory structures, tenant improvements and other commercial uses are excluded. [Mesa source](https://data.mesaaz.gov/Development-Services/Building-Permits-Commercial-Residential-and-Signs-/m2kk-w2hz)

- [Dashboard](https://destrynielsen-maker.github.io/Arizona_Construction_Intelligence/)
- [Permit JSON](https://destrynielsen-maker.github.io/Arizona_Construction_Intelligence/data/permits.json)
- [Permit CSV](https://destrynielsen-maker.github.io/Arizona_Construction_Intelligence/data/permits.csv)
- [Source health](https://destrynielsen-maker.github.io/Arizona_Construction_Intelligence/data/sources.json)
- [Source health CSV](https://destrynielsen-maker.github.io/Arizona_Construction_Intelligence/data/source-health.csv)
- [New construction RSS](https://destrynielsen-maker.github.io/Arizona_Construction_Intelligence/feeds/new-construction.xml)

Read source health for the latest official issue date, last collection attempt, and last successful refresh. The dashboard shows issuer-level coverage. Stable identities use state, issuing jurisdiction, and the official permit number.

Pull requests run read-only source checks. Production runs persist retained data and report collection failures without clearing history.
