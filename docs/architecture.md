# Architecture

## 1. Scope

LLM Control separates the always-on Control Plane from the intermittently available Compute Plane.

The Control Plane is deployed on MikoServer. It authenticates administrators and API clients, stores settings and conversations, serves the UI, and converts OpenAI-compatible requests to Ollama chat requests.

The Compute Plane is the Windows PC. Its Agent makes an outbound WSS connection to the Control Plane, so no inbound port or port-forward is required on the PC. Ollama remains bound to 127.0.0.1:11434.

## 2. Logical topology

Internet clients
  -> Nginx on MikoServer (HTTPS)
     -> Frontend container for /
     -> Backend container for /api, /v1, /agent/ws and /internal/transfers
        <- outbound authenticated WebSocket from Windows Agent
           -> Ollama on 127.0.0.1:11434
           -> local GGUF staging and approved import directories

The Backend uses host networking in the Linux deployment so Wake-on-LAN broadcast packets leave through the server's LAN interface. Uvicorn binds to 127.0.0.1:8000; Nginx is the public entry point. The Frontend container publishes only 127.0.0.1:8085.

## 3. Agent command protocol

A single Agent connection is authenticated with a dedicated shared secret. The Agent sends hello and heartbeat messages containing node identity, Ollama availability, installed/loaded model inventory and hardware metrics.

The Backend sends commands with a unique request_id:
- command: command name and JSON payload
- result: final success/error response
- stream_chunk: progress or Ollama generation fragment
- stream_end: end of a streaming operation

Commands are multiplexed by request_id. Disconnects fail pending operations instead of leaving callers waiting until a long timeout. Only one model generation is allowed at a time; model activation takes the same generation lock.

## 4. Model state

The Control Plane stores last-known inventory and selected active_model. The Agent is the source of truth for actual installed and loaded models. When the Agent reconnects, its snapshot is synchronized. Cached inventory is marked stale while the node is offline.

active_model is the model selected for new requests. Ollama's /api/ps inventory represents models actually resident in memory. Selecting a model unloads the other resident model and preloads the selected one.

## 5. Generation path

OpenCode -> HTTPS /v1/chat/completions -> API token validation -> active-model validation -> serialized Agent command -> Ollama /api/chat -> Agent WebSocket stream -> OpenAI SSE stream -> OpenCode.

The Backend converts Ollama message chunks and tool_calls to OpenAI chat completion chunks. Nginx buffering is disabled on /v1 so tokens are forwarded as they arrive.

## 6. Import path

Hugging Face repository discovery is performed by the Agent. The user selects a specific GGUF file; the Agent downloads it directly from the public source, validates the GGUF magic header and SHA-256 digest, then creates the Ollama model with a generated Modelfile.

A direct URL is downloaded by the Agent after HTTP/HTTPS, DNS and public-IP validation. Redirect targets are validated independently; authorization headers are removed after the first redirect.

For browser uploads the Backend stores a temporary file and gives the Agent a short-lived, authenticated one-time transfer URL. The Agent pulls the file over HTTPS. The temporary server-side file is removed after the operation finishes.

The local-PC file browser exposes only Agent-configured import roots. It does not expose arbitrary filesystem paths.

## 7. Availability

The Agent sends heartbeat data every 10 seconds by default. The Backend marks the node offline after 30 seconds without a heartbeat. These values are configurable.

The UI remains available in OFFLINE state. Configuration, login and token management are server-side. Generation and operations requiring the physical model store return an unavailable error.

Wake-on-LAN sends a magic packet from the MikoServer host network. Successful packet transmission does not prove that Windows has booted; the UI waits for the Agent to reconnect. The Agent startup mechanism runs at user logon by default, so a no-login/headless boot requires a separately configured startup task/service and an Ollama process available before login.

## 8. Current limitations

- One compute node and one active model.
- Concurrent generation is serialized.
- Text chat only; no image, audio or video.
- No arbitrary command execution on the Windows host.
- Model-specific parameters are stored server-side and passed as Ollama request options; they do not rewrite the original model weights.
- Long-running model imports currently run as Agent commands; the UI displays an import-in-progress state but does not yet expose a durable resumable job queue.
