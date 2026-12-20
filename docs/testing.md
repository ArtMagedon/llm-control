# Testing strategy

## Automated tests

GitHub Actions runs three jobs:

- Backend: Python compileall and pytest for password hashing, API token authentication, session protection, offline node status and API Gateway offline errors.
- Agent: Python compileall and pytest for URL/path safety and protocol behavior.
- Frontend: Vitest unit tests and TypeScript/Vite production build.

## Manual hardware integration tests

These require the actual Windows PC, Ollama and LAN:

1. Verify the Agent connects only outbound and Ollama is reachable from the Agent at localhost.
2. List models and compare with ollama list.
3. Activate model A, verify it appears in /api/ps, then activate model B and verify model A is unloaded.
4. Send streaming and non-streaming chat completions with an API token.
5. Test an OpenCode session with the configured /v1 base URL and token.
6. Power off the Windows PC. Confirm the Dashboard stays reachable, reports OFFLINE and the Gateway responds with 503.
7. Wake the PC with Wake-on-LAN. Confirm the Agent reconnects after Windows starts the scheduled task.
8. Import a small public GGUF from Hugging Face and a direct URL.
9. Import a GGUF from an Agent-approved folder.
10. Upload a GGUF through the browser and verify the one-time transfer is removed.
11. Try localhost/private-address URLs and filesystem traversal attempts; they must be rejected.
12. Confirm ports 8000, 8085, 11434 are not publicly reachable.

## Test evidence

CI status is the automated verification source. Passing unit tests do not prove that GPU telemetry, model import, external TLS routing, Wake-on-LAN or OpenCode tool calling work in the user's network. These require the manual tests above.
