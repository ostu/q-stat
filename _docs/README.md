# Q-Stat documentation

These are the working documents of the 2026 modernisation, written while each study was audited, redesigned,
rebuilt and validated. Most of them are in Russian. The status line at the top of each document (for example
"OWNER-HOLD") shows the state at the time it was written; the published result is the site
[q-stat.ru](https://q-stat.ru/) and the code in this repository.

Рабочие документы модернизации 2026 года, в основном на русском языке. Статус в начале документа отражает момент
его написания; итоговый результат — сайт [q-stat.ru](https://q-stat.ru/) и код этого репозитория.

## Per study

Each study has the same set of documents: **audit** of the historical Power BI report and data, **data sources**
(provenance, licences, checksums), **report design** (questions, metrics, layout), **implementation report** and
**validation report** (checks, tests, reconciliations).

| Study | Audit | Sources | Design | Implementation | Validation |
|---|---|---|---|---|---|
| COVID-19 | [audit](CORONAVIRUS_AUDIT.md) | [sources](CORONAVIRUS_DATA_SOURCES.md) | [design](CORONAVIRUS_REPORT_DESIGN.md) | [implementation](CORONAVIRUS_IMPLEMENTATION_REPORT.md) | [validation](CORONAVIRUS_VALIDATION_REPORT.md) |
| Road traffic crashes | [audit](DTP_AUDIT.md) | [sources](DTP_DATA_SOURCES.md) | [design](DTP_REPORT_DESIGN.md) | [implementation](DTP_IMPLEMENTATION_REPORT.md) | [validation](DTP_VALIDATION_REPORT.md) |
| Elections 2018 | [audit](VOTING2018_AUDIT.md) | [sources](VOTING2018_DATA_SOURCES.md) | [design](VOTING2018_REPORT_DESIGN.md) | [implementation](VOTING2018_IMPLEMENTATION_REPORT.md) | [validation](VOTING2018_VALIDATION_REPORT.md) |
| Delayed housing projects | [audit](LONG_TERM_CONSTRUCTIONS_AUDIT.md) | [sources](LONG_TERM_CONSTRUCTIONS_DATA_SOURCES.md) | [design](LONG_TERM_CONSTRUCTIONS_REPORT_DESIGN.md) | [implementation](LONG_TERM_CONSTRUCTIONS_IMPLEMENTATION_REPORT.md) | [validation](LONG_TERM_CONSTRUCTIONS_VALIDATION_REPORT.md) |
| Waste in Primorsky Krai | [audit](WASTE_AUDIT.md) | [sources](WASTE_DATA_SOURCES.md) | [design](WASTE_REPORT_DESIGN.md) | [implementation](WASTE_IMPLEMENTATION_REPORT.md) | [validation](WASTE_VALIDATION_REPORT.md) |
| Waste in Russia | [audit](WASTERUSSIA_AUDIT.md) | [sources](WASTERUSSIA_DATA_SOURCES.md) | [design](WASTERUSSIA_REPORT_DESIGN.md) | [implementation](WASTERUSSIA_IMPLEMENTATION_REPORT.md) | [validation](WASTERUSSIA_VALIDATION_REPORT.md) |
| Hearthstone Duels | [audit](HS_DUELS_AUDIT.md) | [sources](HS_DUELS_DATA_SOURCES.md) | [design](HS_DUELS_REPORT_DESIGN.md) | [implementation](HS_DUELS_IMPLEMENTATION_REPORT.md) | [validation](HS_DUELS_VALIDATION_REPORT.md) |
| Google Street View | [audit](PANORAMAS_AUDIT.md) | [sources](PANORAMAS_DATA_SOURCES.md) | [design](PANORAMAS_REPORT_DESIGN.md) | [implementation](PANORAMAS_IMPLEMENTATION_REPORT.md) | [validation](PANORAMAS_VALIDATION_REPORT.md) |
| CS2 tournaments | [audit](CS2_MODERNIZATION_AUDIT.md) | — | [plan](CS2_MODERNIZATION_PLAN.md) | [implementation](CS2_MODERNIZATION_IMPLEMENTATION.md) | [validation](CS2_MODERNIZATION_VALIDATION.md) |
| Air quality in Almaty (new, 2026) | — | [sources](ALMATY_AIR_DATA_SOURCES.md) | [methodology](ALMATY_AIR_METHODOLOGY.md) | [implementation and validation](ALMATY_AIR_IMPLEMENTATION_REPORT.md) | ← |

Additional study documents: [COVID-19 metric specification](CORONAVIRUS_METRIC_SPEC.md),
[COVID-19 data quality](CORONAVIRUS_DATA_QUALITY.md), [COVID-19 comparison with the historical report](CORONAVIRUS_LEGACY_COMPARISON.md),
[Street View catalogue audit](PANORAMAS_CATALOG_AUDIT.md) and the extended Street View report
([design](PANORAMAS_EXTENDED_REPORT_DESIGN.md), [implementation](PANORAMAS_EXTENDED_IMPLEMENTATION_REPORT.md),
[validation](PANORAMAS_EXTENDED_VALIDATION_REPORT.md)), [Rosprirodnadzor section II audit](WASTE_RPN_SECTION2_AUDIT.md),
[CS2 rating methodology review](CS2_METHODOLOGY_REVIEW.md), [shared reference data audit](COMMON_DATA_AUDIT.md).

## Architecture, build and site

- **[Report design standard](REPORT_DESIGN_STANDARD.md)** — the common look, structure and technical rules every new report follows (with a checklist and the list of known differences between reports)
- [Architecture of the HTML reports](QSTAT_ARCHITECTURE.md) and [of the site](QSTAT_WEBSITE_ARCHITECTURE.md)
- [One public build](QSTAT_SIMPLIFIED_BUILD_PLAN.md): how the site is generated from public folders only
- [Site design](QSTAT_WEBSITE_DESIGN.md), [content migration](QSTAT_CONTENT_MIGRATION_PLAN.md),
  [URL preservation and redirects](QSTAT_SEO_MIGRATION_PLAN.md)
- Implementation and validation of the site: [implementation](WEBSITE_IMPLEMENTATION_REPORT.md),
  [content migration report](WEBSITE_CONTENT_MIGRATION_REPORT.md), [reports integration](WEBSITE_REPORTS_INTEGRATION.md),
  [integration validation](WEBSITE_INTEGRATION_VALIDATION.md), [site validation](WEBSITE_VALIDATION_REPORT.md)
- [Study covers and authorship line](REPORT_COVERS_IMPLEMENTATION_REPORT.md) (covers and the authorship line on study
  cards, social previews; screenshots in `screenshots/report-covers/`)
- [Source licences and terms](QSTAT_SOURCE_LICENSES.md)
- [Automated deployment to q-stat.ru](DEPLOYMENT.md) (`deploy-production.ps1`: SSH, atomic switch, checks, rollback;
  the standard way to publish since 2026-12-05) and its [implementation report](DEPLOYMENT_IMPLEMENTATION_REPORT.md);
  the publication workflow for agents is in [AGENTS.md](../AGENTS.md)

## Screenshots

`screenshots/` holds the screenshots taken by the browser tests and validation runs of each report and of the site.
