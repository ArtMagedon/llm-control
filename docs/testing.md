# Testing strategy

## Automated verification

GitHub Actions runs three independent jobs on every push to \`main\` and on pull requests.

### Backend

- Python 3.12 bytecode compilation and pytest.
- Administrator login, password changes, Origin validation and per-client login throttling behind Nginx.
- Session protection and API-token creation, disablement and revocation.
- Offline compute-node behavior and expected API Gateway errors.
- Model configuration validation and persistence while the compute PC is offline.
- Import-job lifecycle and recovery after a Backend restart.
- Browser GGUF upload, temporary transfer and SHA-256 metadata.
- OpenAI-compatible streaming and non-streaming chat responses, including function tool calls.

### Windows Agent

- Python bytecode compilation and pytest.
- Public URL validation and rejection of local/private network targets.
- Filesystem root restrictions and rejection of paths outside configured import directories.
- GGUF header checks and Modelfile parameter validation.
- Ollama model activation, non-streaming load/unload requests and long-running HTTP timeout configuration.
- Streaming responses without a short read timeout.

### Frontend

- Vitest unit tests for formatting helpers.
- Playwright E2E test in Chromium: administrator login, Dashboard and Models navigation while the compute PC is offline, API-token creation and expiry selection.
- TypeScript checking and production Vite build.

A green CI run verifies the automated checks above. It does not prove that the Windows Ollama process, GPU drivers, external DNS/TLS or LAN routing work on the deployment machines.

## Manual hardware and network integration tests

These checks require the actual Windows PC, installed Ollama, the Ubuntu server and the local network:

1. Verify the Agent connects outbound over WSS and Ollama is reachable from the Agent at \`127.0.0.1:11434\`.
2. Compare the model inventory in LLM Control with the output of \`ollama list\`.
3. Activate model A, verify it appears in \`/api/ps\`, then activate model B and confirm model A is unloaded.
4. Send streaming and non-streaming chat completions with an API token.
5. Test OpenCode using the configured \`/v1\` base URL, API token and function/tool calls.
6. Power off the Windows PC. Confirm the Dashboard remains reachable, reports \`OFFLINE\` and the Gateway responds with HTTP 503.
7. Send Wake-on-LAN. Confirm that the PC powers on and the Agent reconnects after its scheduled task starts.
8. Import a small public GGUF from Hugging Face and from a direct HTTPS URL.
9. Import a GGUF from a directory allowed by \`LLM_AGENT_ALLOWED_ROOTS\`.
10. Upload a GGUF through the browser and verify that the temporary server-side file is removed after the Agent transfer completes.
11. Try localhost/private-address URLs and filesystem traversal attempts; they must be rejected.
12. Confirm that ports 8000, 8085 and Ollama's 11434 are not reachable from the public Internet.

## Operational caveats

The default Windows Scheduled Task starts the Agent at user logon. Wake-on-LAN can start the PC, but the control panel may continue to report \`OFFLINE\` until the Windows user signs in and the Agent task starts. Unattended operation requires a separately configured startup mechanism for both the Agent and Ollama. See [windows-agent.md](windows-agent.md).

## Test evidence

The GitHub Actions workflow is the automated verification source. GPU telemetry, real GGUF downloads, Ollama model loading, external TLS routing, Wake-on-LAN and OpenCode behavior on the target network must be checked manually. Passing unit or browser tests does not replace those infrastructure checks.
