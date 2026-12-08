# Maintainer documentation

This folder is for people who **change** fi-geo-mcp. If you want to **use** it, start with the
user documentation instead:

| User documentation | What it covers |
| --- | --- |
| [Start in 5 minutes](https://david-adegbola.github.io/fi-geo-mcp/start.html) | Install, connect a client, first question |
| [Worked examples](https://david-adegbola.github.io/fi-geo-mcp/examples.html) | Recorded questions, tool calls, answers and maps |
| [Tool reference](https://david-adegbola.github.io/fi-geo-mcp/tools.html) | Every tool's parameters, limits and returned fields |
| [Dataset reference](https://david-adegbola.github.io/fi-geo-mcp/datasets.html) | Freshness, accuracy, gaps and citation per source |
| [Guides](https://david-adegbola.github.io/fi-geo-mcp/guides.html) | QGIS, geopandas, hosting for a team |
| [Limits, privacy and versioning](https://david-adegbola.github.io/fi-geo-mcp/limits.html) | Caps, quotas, logging, keys, stability promise |
| [README](../README.md) | Install snippets for every client |

## Maintainer documents

| Document | Use it for |
| --- | --- |
| [PRD.md](PRD.md) | Product scope, personas, non-goals |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Module boundaries, transports, clients |
| [API_SPEC.md](API_SPEC.md) | Shared tool rules, error codes and each tool's upstream behaviour (wins on conflicts); field-level schemas are in `src/fi_geo_mcp/schemas/` |
| [DOMAIN_TAXONOMY.md](DOMAIN_TAXONOMY.md) | CRS codes, bounds, axis order, Finnish terms |
| [COMPLIANCE_LEGAL.md](COMPLIANCE_LEGAL.md) | Licences, attribution, privacy rules |
| [SECURITY_AND_THREAT_MODEL.md](SECURITY_AND_THREAT_MODEL.md) | Threat model, secret handling |
| [TESTING_STRATEGY.md](TESTING_STRATEGY.md) | Test layers, mocks, reference places |
| [DEVOPS_AND_GIT.md](DEVOPS_AND_GIT.md) | Docker-only workflow, CI, releases, stability rules |
| [DOCS_SITE_AND_SEO.md](DOCS_SITE_AND_SEO.md) | The `site/` pages and which are generated |
| [DEPLOYMENT_HANDOFF.md](DEPLOYMENT_HANDOFF.md) | Hosted endpoint deployment notes |
| [TASKS.md](TASKS.md) | Phase checklist |
| [../evals/README.md](../evals/README.md) | The 30-question agent evaluation set, run per release |

Rules for AI coding agents are in [AGENTS.md](../AGENTS.md).
