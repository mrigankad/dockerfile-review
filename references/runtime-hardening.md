# Runtime hardening

Hardening is the set of choices that limit what a compromised process can do. Each item below is written as a setting the image or the run command must state.

## User and permissions

- Run as a numeric UID, for example `USER 10001`. A name is resolved at run time and can map to a different user on another base.
- Own only the directories the process writes to: `COPY --chown=10001:10001` for those paths and nothing else.
- Remove setuid binaries you do not need. Check with `find / -perm -4000 -type f` in a test stage and record the result.

```dockerfile
RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --no-create-home app
COPY --chown=app:app ./cache-dir /var/cache/app
USER 10001
```

## Filesystem

- Run with a read-only root filesystem where the service allows it: `docker run --read-only`, or `readOnlyRootFilesystem: true` in the orchestrator.
- Name every writable path and mount it as a volume or `tmpfs`.
- Set `/tmp` as a `tmpfs` mount when the process needs temporary files.

Review line: "Writable paths: /var/cache/app (volume, 2 GB), /tmp (tmpfs, 256 MB). Root filesystem read-only."

## Signals and shutdown

- Use exec form for `CMD` and `ENTRYPOINT`, so PID 1 is the process and receives SIGTERM.
- If the process spawns children, use a minimal init such as `tini` (`ENTRYPOINT ["tini", "--", "app"]`), so zombie processes are reaped.
- Set the stop grace period to the longest in-flight request plus a margin. State it in seconds, for example 30 s.

## Healthchecks

Two checks serve different purposes:

| Check | Question | Typical endpoint | Failure action |
|-------|----------|------------------|----------------|
| Liveness | Is the process stuck? | `/livez`, cheap, no dependencies | Restart the container |
| Readiness | Can it serve traffic now? | `/readyz`, checks dependencies | Remove from load balancer |

A `HEALTHCHECK` in the image covers the liveness case only. Readiness belongs to the orchestrator, which reads the same endpoint.

## Secrets at run time

- Read secrets from files mounted at a known path, or from the orchestrator's secret injection, not from environment variables that appear in `docker inspect` output.
- Never bake a secret into the image or the build context. The `.dockerignore` file excludes `*.pem`, `.env` and credential files.
- If a secret must be an environment variable, say so in the review and set a rotation date.

## Network

- Expose only the ports the service serves. `EXPOSE` is documentation, but it is the first thing a reviewer reads.
- Do not bind to `0.0.0.0` inside the container unless the port mapping requires it, and then bind only the service port.
- Run the container on a network that can reach only its dependencies.

## Hardening checklist for the review

- [ ] Numeric non-root UID set in the final stage
- [ ] Writable paths named, with size or mount type
- [ ] Root filesystem read-only, or the reason it cannot be
- [ ] Exec-form entrypoint, grace period in seconds
- [ ] Liveness endpoint named, readiness owned by the orchestrator
- [ ] No secret in ENV, ARG or the build context
- [ ] Exposed ports listed and match the service
