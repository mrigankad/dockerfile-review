# Layer order and cache

## How the cache decides

Docker reuses a layer when the instruction text and the inputs it reads are unchanged. Once one layer is rebuilt, every layer after it is rebuilt too. So the order of instructions sets how much work each code change costs.

Rule of thumb: put the things that change least at the top, and the things that change most at the bottom.

## Python

Before:

```dockerfile
FROM python:3.12-slim@sha256:<64 hex>
WORKDIR /app
COPY . .
RUN pip install -r requirements.txt
CMD ["python", "-m", "app"]
```

After:

```dockerfile
FROM python:3.12-slim@sha256:<64 hex>
WORKDIR /app
COPY requirements.lock ./
RUN pip install --no-cache-dir --require-hashes -r requirements.lock
COPY . .
CMD ["python", "-m", "app"]
```

Effect: a change to one Python file rebuilds only the final `COPY`. A service with around 40 packages can drop from a rebuild of tens of seconds to a few seconds on a warm cache. That range is an expectation, not a result. Measure your own image and record the numbers in the review.

## Node.js

```dockerfile
FROM node:20-slim@sha256:<64 hex> AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --omit=dev

FROM node:20-slim@sha256:<64 hex> AS runtime
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
USER node
CMD ["node", "server.js"]
```

The `deps` stage keeps development dependencies out of the runtime image. The `USER node` line is supplied by the base image, so it is reused rather than created.

## Go

```dockerfile
FROM golang:1.23@sha256:<64 hex> AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 go build -o /out/app ./cmd/app

FROM gcr.io/distroless/static-debian12@sha256:<64 hex>
COPY --from=build /out/app /app
USER 65532:65532
ENTRYPOINT ["/app"]
```

Go with `CGO_ENABLED=0` produces a static binary, so the runtime needs no shell and no package manager.

## Cache behaviour to remember

- `COPY . .` before an install invalidates the install on every edit. This is the most common cause of slow builds.
- `RUN apt-get update` in its own line is cached and goes stale. Combine it with the install in one `RUN`, and pin the packages.
- A `--mount=type=cache` line keeps the package manager cache across builds without putting it in a layer. Use it for `pip`, `npm` and `apt`.
- Build with `docker buildx build --cache-from` in CI, so a fresh runner starts with the previous layers.

## Measuring

```text
Before: docker build -t app:before . (cold cache), record seconds and size
After:  docker build -t app:after . (cold cache), record seconds and size
Source-only edit: touch one .py file, rebuild, record seconds
```

Report all three numbers. A layer change that improves the warm rebuild but makes the cold build slower is still a trade-off, and the review should say which case matters more for the service.
