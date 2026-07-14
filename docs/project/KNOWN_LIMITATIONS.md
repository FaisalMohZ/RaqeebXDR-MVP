# Known Limitations

Raqeeb XDR is an enterprise-style MVP and technical reference implementation.

## Current limitations

- The local Compose deployment is single-node.
- Production authentication and RBAC are not fully enabled.
- Internal traffic is not protected with TLS or mTLS by default.
- Response execution is simulated.
- Archive snapshots are not yet fully incremental.
- Archive restore and Kafka replay are not productized.
- ML feedback supports offline evaluation, not automatic production retraining.
- Model promotion is manual and governed.
- Multi-tenancy is not production-ready.
- Horizontal autoscaling is not enabled in the local deployment.
- Disaster recovery is not implemented as a multi-region service.
- Some older implementation files remain monolithic and require controlled modularization.
- Historical development naming remains in Git history for traceability.

## Explicitly not claimed

The current release does not claim:

- autonomous destructive containment;
- uncontrolled online learning;
- production certification;
- full commercial XDR feature parity;
- internet-facing hardening;
- multi-region high availability.

## Engineering approach

Limitations should be resolved through small, test-gated and compatibility-preserving changes rather than broad rewrites.
