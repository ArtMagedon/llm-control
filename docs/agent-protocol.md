# Windows Agent protocol

## Connection

The Agent opens wss://llm.mikosmart.opik.net/agent/ws and authenticates with:
Authorization: Bearer <AGENT_TOKEN>

The shared token must be at least 32 characters and must not be reused as a user API token. TLS is mandatory outside local development. The server checks the node_id against COMPUTE_NODE_ID.

## Server-to-Agent command

{
  "type": "command",
  "request_id": "uuid",
  "command": "ollama.tags",
  "payload": {}
}

Cancellation:
{
  "type": "cancel",
  "request_id": "uuid"
}

## Agent-to-server messages

hello / heartbeat:
{
  "type": "heartbeat",
  "data": {
    "node_id": "main-pc",
    "agent_version": "0.1.0",
    "hardware": {},
    "ollama": {"version": "…"},
    "models": [],
    "loaded_models": [],
    "ollama_available": true
  }
}

Non-streaming result:
{
  "type": "result",
  "request_id": "uuid",
  "ok": true,
  "data": {}
}

Streaming result:
{
  "type": "stream_chunk",
  "request_id": "uuid",
  "data": {}
}
{
  "type": "stream_end",
  "request_id": "uuid"
}

Errors use result with ok=false, or stream_error followed by stream_end. The Backend correlates replies by request_id.

## Initial command set

- system.snapshot
- ollama.tags
- ollama.ps
- ollama.activate
- ollama.unload
- ollama.delete
- ollama.show
- ollama.chat
- hf.list_files
- model.import.url
- model.import.local
- model.import.transfer
- fs.list

Commands are a fixed allow-list. The Agent does not expose arbitrary shell or PowerShell execution.

## Operational guidance

Keep Ollama on localhost. Configure allowed file roots explicitly with LLM_AGENT_ALLOWED_ROOTS. Store the Agent token in a local .env file readable only by the Windows user who runs the Agent. Use the same token in the server's deploy/.env.
