---
name: dockerfile-review
description: |
  Reviews a Dockerfile for a small, safe, reproducible image: pinned base digest, multi-stage build, non-root user, layer order for cache, no secrets in ARG or ENV, a .dockerignore, a healthcheck and exec-form start.
  Lints the file with a dependency-free checker that reports OK, WARN and FAIL lines with line numbers and a score out of 100.
  Use when someone says "review this Dockerfile", "container image", "image is too big", "docker security", "build cache is slow", or asks whether an image is ready to ship.
metadata:
  version: "1.0.0"
---

# Dockerfile review

## Why it exists
A Dockerfile that works on a laptop often ships a 1.2 GB image with the build compiler, a root shell, a token in an ARG that lives in the image history, and a base tag that changed under it last week. None of that fails the build. It fails at the next security scan, the next slow deploy, or the next incident where nobody can say which bytes are running. This skill makes the agent read a Dockerfile as the image it produces: which layers are cached, which files come in, who runs the process, and what stays behind.

The thinking has three parts:
- **The image is the product.** Every instruction adds a layer that is shipped, cached and possibly leaked. Read each line for what it leaves behind.
- **Pin what you trust, scan what you do not.** A base image is pinned by digest, and every file copied in is one you meant to copy.
- **Findings point at lines.** A review says "line 3, FROM uses no digest", with the line quoted.

## Working rules
- Scope gate first: name the Dockerfile path, the service it builds, the base image in use, and where the image runs. If the service runs as root by design, say why in the review.
- Every finding cites the file, the line number and the quoted line. A finding without a line is an opinion.
- Image size is a number. Record the size in MB from `docker image ls` before and after a change.
- Do not add a stage, a tool or a package the image does not need. Subtract before adding.
- Never put a secret in a layer, even one that is deleted later. The layer keeps it.
- Read the build context as well as the file. A file that is copied in but not listed is a file the image ships.
- A change is judged by the image it produces: compare size, user and entrypoint before and after.
- Each fix is shown as a before and after diff, so a reviewer can apply them one at a time.

## How to work
1. **Scope gate.** Name the file, the service, the base image, the run target and the owner. Stop and ask if the run target is unknown, because the user and the entry point depend on it.
2. **Read top to bottom.** For each line, note which layer it creates and whether that layer is shipped to the final image.
3. **Check the base.** Confirm the tag, the digest, the variant (slim, alpine or distroless) and the last update date of that base.
4. **Check the layer order.** Dependency manifests are copied and installed before the source, so a code change does not rebuild the dependencies.
5. **Check the runtime.** The final stage has a non-root user, an exec-form entrypoint, a healthcheck and no build tools.
6. **Check and fix.** Run `python -I scripts/check_dockerfile.py Dockerfile`. Fix every FAIL, then decide each WARN. Run again until there are no FAILs and the score is at least 90.
7. **Measure.** Build before and after, record the image size in MB and the build time in seconds for a source-only change.
8. **Return** the findings, the checker output, the size numbers and the status line.

## Output spec
A review with these parts, in this order:
- **Scope**: Dockerfile path, service, base image and digest, run target, owner.
- **Findings**: numbered F1, F2, ..., each with severity, file and line, quoted line, and the fix.
- **Layer map**: each stage, its base, what it adds, and whether the layer ships.
- **Runtime**: user, entrypoint form, healthcheck, exposed ports, writable paths.
- **Size and build**: image size in MB before and after, rebuild time in seconds after a source-only change.
- **Check**: checker score, each WARN kept with the reason.
- **Status**: one line.

## 1. Pin the base image by digest
Trigger: every `FROM` line.
Do: pin the tag and the digest together, so the tag reads as the version and the digest fixes the bytes. Update the digest on a schedule through a reviewed pull request.
Good: `FROM python:3.12-slim@sha256:<64 hex>`.
Bad: `FROM python:latest`, which changes without a review.

## 2. Use a multi-stage build
Trigger: any image that needs a compiler, a package manager or test tools to build.
Do: build in a builder stage and copy only the artifacts into a slim runtime stage.
Good: builder installs wheels, runtime copies `/opt/venv` and nothing else.
Bad: a single stage with `build-essential` still installed in the image that runs in production.

## 3. Run as a non-root user
Trigger: every final stage.
Do: create a system user, set `USER` to it, and make only the needed paths writable.
Good: `RUN useradd --uid 10001 app` then `USER 10001`.
Bad: no `USER` line, so the process runs as root, or `USER root` at the end.

## 4. Order layers from least to most changed
Trigger: any build that copies source and installs dependencies.
Do: copy the lockfile or manifest first, install, then copy the source. A source edit then reuses the dependency layer.
Good: `COPY package-lock.json ./`, `RUN npm ci`, then `COPY . .`.
Bad: `COPY . .` followed by `RUN npm ci`, which reinstalls on every code change.

## 5. Keep secrets out of ARG and ENV
Trigger: any `ARG`, `ENV` or `COPY` that touches a credential.
Do: pass secrets at build time with `RUN --mount=type=secret`, or read them at runtime from the orchestrator. An `ARG` value is stored in the image history, even if a later line unsets it.
Good: `RUN --mount=type=secret,id=npm_token npm ci`.
Bad: `ARG NPM_TOKEN=abc123` followed by `RUN npm ci`, which leaves the token in the history.

## 6. Ship a .dockerignore
Trigger: any build with `COPY . .` or `ADD . .`.
Do: exclude `.git`, `.env`, local virtual environments, build output and editor files. Keep the file next to the Dockerfile.
Good: `.dockerignore` lists `.git`, `.env`, `node_modules`, `dist` and `*.pem`.
Bad: no `.dockerignore`, so the build context includes a 400 MB `.git` directory and a local `.env`.

## 7. Add a healthcheck
Trigger: any long-running service.
Do: add a `HEALTHCHECK` that calls a local endpoint with a short timeout, and set the interval and retries. Use a command already in the image.
Good: `HEALTHCHECK --interval=30s --timeout=3s --retries=3 CMD ["wget", "-qO-", "http://127.0.0.1:8080/healthz"]`.
Bad: no healthcheck, so the orchestrator restarts only after the process exits.

## 8. Start with exec form
Trigger: `CMD` or `ENTRYPOINT`.
Do: use the JSON array form, so the process receives signals and stops within the grace period.
Good: `CMD ["gunicorn", "app:app", "-b", "0.0.0.0:8080"]`.
Bad: `CMD gunicorn app:app`, which runs under a shell that swallows SIGTERM.

## 9. Keep the runtime image small
Trigger: any final stage.
Do: choose a slim or distroless base, install with no recommended packages, and remove package caches in the same `RUN`. Record the size in MB.
Good: `apt-get install -y --no-install-recommends ca-certificates` followed by `rm -rf /var/lib/apt/lists/*` in one `RUN`. Image 118 MB.
Bad: a full OS base with recommended packages, 980 MB.

## 10. Do not fetch and execute remote scripts
Trigger: any `RUN` that downloads something.
Do: download a pinned release, verify its checksum, then install it. Never pipe a download into a shell.
Good: `curl -fsSLo tool.tgz <url> && echo "<sha256>  tool.tgz" | sha256sum -c -`.
Bad: `RUN curl -fsSL https://example.test/install.sh | sh`.

## 11. Prefer COPY to ADD
Trigger: any `ADD` line.
Do: use `COPY` for local files. `ADD` fetches remote URLs and unpacks archives, which hides what enters the image.
Good: `COPY dist/ /app/`.
Bad: `ADD https://example.test/tool.tgz /opt/`, which fetches at build time with no checksum.

## 12. Do not run with a writable root filesystem
Trigger: any service that writes only to a known path.
Do: name the writable paths, mount them as volumes or tmpfs, and run the container with a read-only root filesystem.
Good: `VOLUME ["/var/cache/app"]` with the root filesystem read-only at run time.
Bad: the service writes logs and temp files all over `/`, so a read-only root is impossible.

## 13. Pin package versions and rebuild the same bytes
Trigger: any `apt-get install`, `pip install`, `npm install` or `go install` in a build.
Do: pin each package to a version, install from a lockfile or a requirements file with hashes, and keep the package index date fixed where the tool allows it.
Good: `pip install --no-cache-dir --require-hashes -r requirements.lock`.
Bad: `pip install requests flask`, which resolves to new versions on every build.

## 14. Scan the built image before it ships
Trigger: any image pushed to a registry.
Do: run an image vulnerability scanner in the pipeline on the built digest, and fail the build on a critical finding that has a fix. Record the scan date and the count per severity.
Good: scan of digest 9b1e on 2026-12-01 found 0 critical, 2 high with a fix, and the build failed on neither.
Bad: "We scan sometimes" with no record of the last run.

## When not to act
- The Dockerfile is a throwaway local tool that is never pushed to a registry. Note the gaps and stop.
- The image is a vendor-supplied base that you do not build. Review only your layers on top of it.
- The user only asks for a syntax fix. Fix the line and say which rule it breaks.
- The run target is unknown. Review the build, mark the runtime findings as blocked, and ask for the target.

## What to return
- The findings list with file, line, quoted line and fix, in F-number order.
- The checker output with the score, for example "Score: 94/100", and each WARN kept with one sentence on why.
- Image size in MB before and after, and the build time in seconds for a source-only change.
- The scanner result for the built digest, with the date, or "not scanned" with the reason.
- One status line: `Status: DONE`, `Status: DONE_WITH_CONCERNS` (name each concern) or `Status: BLOCKED` (name the missing input).

## References
- `references/layer-order-and-cache.md`: layer order patterns by language, cache behaviour, and a before and after build.
- `references/base-images-and-digests.md`: how to choose a base, how to read a digest, and the update routine.
- `references/runtime-hardening.md`: user, filesystem, signals, healthchecks and secrets at run time.
- `scripts/check_dockerfile.py`: dependency-free linter for a Dockerfile. Samples are in `scripts/examples/`.
