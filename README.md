<p align="center"><img src="assets/logo.png" width="88" alt="dockerfile-review logo"></p>
<h1 align="center">dockerfile-review</h1>
<p align="center">Reviews a Dockerfile: pinned base, multi-stage build, non-root user, cache-friendly layers, no secrets baked in.</p>
<p align="center"><a href="https://github.com/mrigankad/dockerfile-review/releases"><img src="https://img.shields.io/github/v/release/mrigankad/dockerfile-review?color=111111&label=release" alt="release"></a> <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-111111" alt="MIT"></a> <img src="https://img.shields.io/badge/python-3.8%2B-111111?logo=python&logoColor=white" alt="python"> <img src="https://img.shields.io/badge/Claude%20Code-skill-111111?logo=anthropic&logoColor=white" alt="Claude Code skill"></p>
<p align="center"><img src="assets/hero.png" alt="dockerfile-review"></p>
## What it does
Reviews a Dockerfile for a small, safe, reproducible image: pinned base digest, multi-stage build, non-root user, layer order for cache, no secrets in ARG or ENV, a .dockerignore, a healthcheck and exec-form start. Lints the file with a dependency-free checker that reports OK, WARN and FAIL lines with line numbers and a score out of 100. Use when someone says "review this Dockerfile", "container image", "image is too big", "docker security", "build cache is slow", or asks whether an image is ready to ship.

## How it works
1. **Scope gate.** Name the file, the service, the base image, the run target and the owner. Stop and ask if the run target is unknown, because the user and the entry point depend on it.
2. **Read top to bottom.** For each line, note which layer it creates and whether that layer is shipped to the final image.
3. **Check the base.** Confirm the tag, the digest, the variant (slim, alpine or distroless) and the last update date of that base.
4. **Check the layer order.** Dependency manifests are copied and installed before the source, so a code change does not rebuild the dependencies.
5. **Check the runtime.** The final stage has a non-root user, an exec-form entrypoint, a healthcheck and no build tools.
6. **Check and fix.** Run `python -I scripts/check_dockerfile.py Dockerfile`. Fix every FAIL, then decide each WARN. Run again until there are no FAILs and the score is at least 90.
7. **Measure.** Build before and after, record the image size in MB and the build time in seconds for a source-only change.
8. **Return** the findings, the checker output, the size numbers and the status line.

## Install
```sh
git clone https://github.com/mrigankad/dockerfile-review ~/.claude/skills/dockerfile-review
```
Restart Claude Code, then ask for it by name or run `/dockerfile-review`.

## Check the output
Every run ends with a checker pass. You can also run it yourself, no dependencies:
```sh
python scripts/check_dockerfile.py scripts/examples/bad
```

## The rules (14)
| # | Rule |
|---|---|
| 1 | Pin the base image by digest |
| 2 | Use a multi-stage build |
| 3 | Run as a non-root user |
| 4 | Order layers from least to most changed |
| 5 | Keep secrets out of ARG and ENV |
| 6 | Ship a .dockerignore |
| 7 | Add a healthcheck |
| 8 | Start with exec form |
| 9 | Keep the runtime image small |
| 10 | Do not fetch and execute remote scripts |
| 11 | Prefer COPY to ADD |
| 12 | Do not run with a writable root filesystem |
| 13 | Pin package versions and rebuild the same bytes |
| 14 | Scan the built image before it ships |

Full rules with examples are in [SKILL.md](SKILL.md).

## Repo layout
| Path | What |
|---|---|
| `SKILL.md` | the skill Claude loads |
| `references/base-images-and-digests.md` | base images and digests |
| `references/layer-order-and-cache.md` | layer order and cache |
| `references/runtime-hardening.md` | runtime hardening |
| `scripts/check_dockerfile.py` | output checker |

## Part of a set
One of a family of Claude Code skills that ship with a checker and a designed README. See also [humanize](https://github.com/mrigankad/humanize).

## Contributing
See [CONTRIBUTING.md](CONTRIBUTING.md).

## License
[MIT](LICENSE)
