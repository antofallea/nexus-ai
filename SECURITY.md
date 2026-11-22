# Security and operating limits

NEXUS AI is a single-workspace research service. Use a separate deployment, key and state directory for each trust boundary. Anyone with access to the gateway can use its configured providers, modify shared memory and inspect activity. There is no tenant isolation, quota system or per-user authorization.

- Keep demo and monitoring ports on loopback. The Compose demo is unauthenticated. The console, OpenAPI schemas and health endpoint are public wherever the HTTP listener is reachable.
- Use TLS, a trusted ingress with request size limits, rate limits and provider-side spending caps. Preflight prices and latency are estimates. Timeouts, rejected intermediate calls and partial failures can incur charges. The gateway may undercount failed calls.
- Supply secrets through the runtime. Never commit keys, local policies, prompts or memory files. The browser holds a gateway key in tab memory until reload. Use trusted MCP clients and a local gRPC connection.
- Disable cloud routes in sensitive environments. A cloud call can include complete conversations, retrieved evidence, generated drafts and reviews. The local-only flag trusts operator labels. The gateway has no data loss prevention layer.
- Memory files contain plaintext. Evidence and retrieved text can contain malicious instructions. Check sources and restrict writes. The gateway includes an instruction to treat excerpts as data, which cannot prevent every prompt injection.
- Cache entries hold request text and model outputs in process memory. Lookup expires entries lazily. Disable reuse for time-sensitive or sensitive requests. Activity is shared and may reveal route choices or timing.
- Load only trusted shared libraries and local model files. Keep a single writer per state directory. Avoid placing untrusted content in the dashboard build directory.

Report vulnerabilities privately through [GitHub private vulnerability reporting](https://github.com/antofallea/nexus-ai/security/advisories/new). Include a minimal reproduction with dummy data. Do not post private information in public issues.
