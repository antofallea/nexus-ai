# Contributing

Start with the [local development steps](README.md#development). Keep the demo runnable without keys. Introduce new policies through configuration and test both acceptance and rejection cases. Submit only synthetic or redistributable fixtures.

For router changes, run the Python suite with and without the native extensions. For dashboard changes, run `npm ci`, `npx prettier --check src` and `npm run build` inside `dashboard`. Test with a narrow viewport and an authenticated server.

For new benchmark claims, document the checkpoint revision, hardware, sampling method, quality metric, refusals, token accounting and all competing configurations. Store new runs separately from the frozen replication. Include raw outputs and a deterministic replay script.
