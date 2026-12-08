# Base images and digests

## Choosing a base

| Variant | Typical size | Has a shell | Has a package manager | Use when |
|---------|--------------|-------------|-----------------------|----------|
| Full OS image | 300 to 1,000 MB | Yes | Yes | Build stage only, or a tool needs many OS libraries |
| Slim (Debian slim) | 70 to 150 MB | Yes | Yes, minimal | Default runtime for interpreted languages |
| Alpine | 5 to 60 MB | Yes (busybox) | Yes (apk) | Small runtime, when the libraries you need have musl builds |
| Distroless | 2 to 30 MB | No | No | Static binaries, or runtimes with no shell need |

Sizes are typical ranges for current releases and change over time. Measure the image you actually build before writing a size in a review.

Rules:
- Choose the smallest variant that runs the service. Test the choice, because musl and glibc differ.
- Do not use a full OS image in the final stage unless the review says which library needs it.
- Pin the major and minor version, for example `node:20-slim`, so a major upgrade is a reviewed change.

## Reading a digest

A digest is a SHA-256 of the image manifest. It fixes the bytes, while the tag can move.

```text
FROM python:3.12-slim@sha256:<64 hex characters>
     |        |          |
  name     tag       digest (what is actually used)
```

The checker looks for `@sha256:` followed by 64 hex characters. A digest with fewer characters is a typo and fails the build.

## Updating the base

1. Once a week, a scheduled job resolves the tag to its current digest and opens a pull request if it changed.
2. The pull request runs the full build, tests and the image scan.
3. The reviewer reads the base release notes for the tag, not only the digest change.
4. The merged digest is the one that ships. Roll back by reverting the digest line, not by moving the tag.

## Things that are not digests

- `FROM python:latest` has no version and no digest. It fails the check.
- `FROM python:3.12` has a version but no digest. It is a WARN in review, because the tag can still move.
- `FROM python:3.12-slim@sha256:...` pins both. This is the target.

## Inherited users and entrypoints

Read the base image's `USER` and `ENTRYPOINT` before writing your own. A base that already sets a non-root user is reused, and a later `USER root` silently removes that protection. Run `docker image inspect --format '{{.Config.User}}' <base>` to see the user the base sets.
