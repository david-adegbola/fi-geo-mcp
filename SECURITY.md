# Security policy

## Reporting a vulnerability

Please report security issues privately through
[GitHub's private vulnerability reporting](https://github.com/david-adegbola/fi-geo-mcp/security/advisories/new),
not in a public issue. Include the version you run (`/health`, or `pip show fi-geo-mcp`), how to
reproduce the issue, and its impact. You should get a reply within a week.

## Supported versions

Fixes are made on the latest minor release (currently 1.3.x). See the
[versioning policy](https://david-adegbola.github.io/fi-geo-mcp/limits.html#versioning).

## Scope

In scope: the `fi-geo-mcp` package, its Docker image and Claude Desktop bundle, and the
handling of callers' keys (NLS, Copernicus) and bearer tokens. The upstream data services
are run by their providers; report problems with them to the provider.

How keys are handled and what is logged:
[limits and privacy](https://david-adegbola.github.io/fi-geo-mcp/limits.html#privacy).
The maintainer threat model is in [docs/SECURITY_AND_THREAT_MODEL.md](docs/SECURITY_AND_THREAT_MODEL.md).
