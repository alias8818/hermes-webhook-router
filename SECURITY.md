# Security policy

This project is pre-1.0. Report security issues privately to the repository owner rather than opening a public issue with exploit details.

## Supported versions

| Version | Supported |
| --- | --- |
| 0.1.x | yes |

## Security-sensitive areas

- Signature verification over raw request bodies.
- Script filter execution and timeouts.
- Audit logging and redaction.
- Forwarding behavior and retry semantics.

## Deployment reminder

Bind to loopback by default, terminate TLS in a reverse proxy, and use provider signatures whenever available.
