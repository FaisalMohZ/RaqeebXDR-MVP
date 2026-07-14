# Security Policy

## Intended environment

The default deployment is intended for isolated development, evaluation and controlled lab use.

It must not be exposed directly to the public internet without security hardening.

## Before shared or production use

- replace default credentials;
- use a secrets manager;
- enable authentication and authorization;
- configure TLS or mTLS;
- restrict OpenSearch, Kafka, PostgreSQL and MinIO ports;
- implement firewall and network-segmentation controls;
- enable backup and restore testing;
- configure audit retention;
- review Ansible playbooks;
- validate all response integrations;
- deploy highly available data services.

## Vulnerability reporting

Do not publish sensitive vulnerability details in a public issue.

Use GitHub Security Advisories or contact the repository owner privately.

## Response safety

The public implementation uses simulated response actions unless an explicitly reviewed integration is configured.

Telemetry generators cannot authorize destructive response.
