# API reference

Administrative routes use the browser session cookie. All /v1 routes require Authorization: Bearer <API_TOKEN>. The Agent protocol uses a separate AGENT_TOKEN and is not a user API.

## OpenAI-compatible API

### GET /v1/models

Returns the active model if configured. The model ID is the exact Ollama model tag. Returns an empty list when no model is active.

### GET /v1/models/{id}

Returns metadata for the active model ID.

### POST /v1/chat/completions

Supported request fields:
- model: active model ID, active or default.
- messages: OpenAI chat messages.
- stream: boolean.
- temperature, top_p, top_k, max_tokens, max_completion_tokens, seed, stop.
- tools: OpenAI function tool definitions; Ollama tool calls are converted to OpenAI tool_calls.
- response_format: json_object or json_schema adapter.
- keep_alive: Ollama keep-alive override.

Only the selected active model can be used. Other model IDs return HTTP 409. An offline compute node returns HTTP 503. Streaming uses text/event-stream and ends with data: [DONE].

### POST /v1/completions

Legacy prompt adapter. The prompt is sent as a user message to /api/chat. For new clients, prefer chat/completions.

## Administrative API

| Method | Path | Purpose |
|---|---|---|
| POST | /api/auth/login | Create browser session |
| POST | /api/auth/logout | Revoke browser session |
| POST | /api/auth/password | Change administrator password |
| GET | /api/auth/me | Current user |
| GET | /api/system/status | Compute node status |
| GET | /api/system/hardware | Hardware telemetry |
| POST | /api/system/wake | Send Wake-on-LAN and wait for Agent reconnect |
| GET | /api/models | Ollama inventory and loaded models |
| POST | /api/models/activate | Activate one installed model |
| POST | /api/models/deactivate | Unload models and clear active selection |
| DELETE | /api/models/{model} | Delete an inactive model |
| GET/PUT | /api/models/{model}/config | Read/update request defaults |
| POST | /api/models/import/huggingface/files | Discover GGUF files in a Hugging Face repository |
| POST | /api/models/import/url | Queue a direct URL import |
| POST | /api/models/import/local | Queue an import from an Agent-allowed path |
| POST | /api/models/import/upload | Upload GGUF from browser, then Agent pulls it |
| GET | /api/models/import/jobs/{id} | Read import status and progress |
| DELETE | /api/models/import/jobs/{id} | Cancel an active import |
| GET | /api/node/files | Browse Agent-approved directories |
| GET/POST/DELETE | /api/tokens | List/create/revoke API tokens |
| PUT | /api/tokens/{id}/status | Temporarily enable/disable an API token |
| GET/PUT | /api/settings | Read/update generation defaults and Ollama keep-alive |
| GET | /api/logs | Recent administrative log entries |
| GET | /api/conversations | Conversation list |
| GET | /api/conversations/{id}/messages | Conversation history |
| POST | /api/playground/chat | Session-authenticated streaming chat |

## Error behavior

- 401: missing/invalid browser session or API token.
- 403: invalid browser Origin or an unauthorized Agent.
- 409: model selection conflict, token status conflict, or inactive model.
- 413: browser upload exceeds configured size.
- 415: unsupported file type.
- 422: invalid request/settings.
- 429: too many failed login attempts.
- 503: compute node offline or unavailable.
- 502: upstream Agent/Ollama command failed.
