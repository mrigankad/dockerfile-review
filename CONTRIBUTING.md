# Contributing

## Adding a check
1. Write a function in `scripts/check_dockerfile.py` that returns `(status, message)` and add it to `run()`.
2. If a failure is a security issue that should cost 5 points, make its message contain one of the words in `SEVERE`.
3. Add the rule with a before and after example to `references/layer-order-and-cache.md` or `references/runtime-hardening.md`.
4. Confirm `scripts/examples/good/Dockerfile` still scores 100.

## Parsing limits
The checker joins continuation lines and reads instructions one at a time. It does not expand build arguments, follow `COPY --from` into other stages, or read the base image's own config. Say so in the review when a finding depends on the base image.

## Testing the checker
```sh
python -I scripts/check_dockerfile.py scripts/examples/good/Dockerfile
python -I scripts/check_dockerfile.py scripts/examples/bad/Dockerfile
```
The good sample must score 100 and the bad one must score under 30. The good sample keeps its `.dockerignore` beside it, so the ignore check passes.

## Style
Plain words, no em or en dashes, no company or person names. Samples use placeholder digests of the right shape and an example domain.
