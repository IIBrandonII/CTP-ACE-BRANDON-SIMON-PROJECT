# Security and responsible use

Scholytics is a local academic project with a frozen aggregate evidence snapshot. Public safety rankings remain unapproved. Use evidence mode for private staging and research mode only for local evaluation.

Do not expose the raw data directory, SQLite files, environment files, secrets or test output containing personal information. Downloaded visit guides are plaintext. Address lookup requires explicit consent; the entered text is sent to NYC Planning GeoSearch only when invoked. External street tiles are requested directly by the browser. Configure redacted logging, TLS, rate limits, request-size limits and provider arrangements before public deployment.

If you find a vulnerability, contact the project maintainers through the private channel established by your project team. Do not publish sensitive data or exploit production systems. There is currently no verified public vulnerability-reporting address or security response SLA. Establish both before public launch.

See [architecture and release requirements](docs/ARCHITECTURE.md). Automated regression tests do not replace independent security review, dependency vulnerability scanning or operational monitoring.
