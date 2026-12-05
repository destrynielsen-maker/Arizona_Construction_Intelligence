# Arizona Construction Intelligence

The first collector covers Phoenix. City of Phoenix permits carrying the Commercial New scope code and an explicit issue date, limited to permit types that include structural work. Includes structural shells. Residential permits and trade-only records are outside this source configuration.

- [Dashboard](https://destrynielsen-maker.github.io/Arizona_Construction_Intelligence/)
- [Permit JSON](https://destrynielsen-maker.github.io/Arizona_Construction_Intelligence/data/permits.json)
- [Permit CSV](https://destrynielsen-maker.github.io/Arizona_Construction_Intelligence/data/permits.csv)
- [Source health](https://destrynielsen-maker.github.io/Arizona_Construction_Intelligence/data/sources.json)
- [Source health CSV](https://destrynielsen-maker.github.io/Arizona_Construction_Intelligence/data/source-health.csv)
- [New construction RSS](https://destrynielsen-maker.github.io/Arizona_Construction_Intelligence/feeds/new-construction.xml)

Read source health for the latest official issue date, last collection attempt, and last successful refresh. The dashboard shows issuer-level coverage. Stable identities use state, issuing jurisdiction, and the official permit number.

Pull requests run read-only source checks. Production runs persist retained data and report collection failures without clearing history.
