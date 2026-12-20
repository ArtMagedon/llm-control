# LLM Control

Self-hosted control plane for local Ollama models. The web UI and OpenAI-compatible API Gateway run on an always-on Ubuntu server; a Windows Agent maintains an outbound authenticated WebSocket connection to the server and executes model operations against local Ollama.

- Public URL: https://llm.mikosmart.opik.net
- Compute runtime: Ollama on Windows
- Control plane: FastAPI + React, Docker Compose
- Primary client: OpenCode

## Architecture

- Control Plane: authentication, API tokens, model configuration, Playground, operation logs and OpenAI-compatible API.
- Compute Agent: outbound WSS, Ollama requests, model downloads/imports, file browsing and hardware telemetry.
- Ollama: expected at 127.0.0.1:11434 on the Windows PC; never publish it to the Internet.
- Nginx: TLS termination and reverse proxy on MikoServer.

The UI remains available while the PC is powered off. The server reports the compute node as OFFLINE and returns HTTP 503 for generation requests.

## Repository layout

- apps/backend — FastAPI control plane and API Gateway.
- apps/frontend — React/TypeScript administration UI.
- agent — Windows compute agent.
- deploy — Docker Compose, Nginx template and deployment scripts.
- docs — architecture, API, security, testing and installation instructions.

## Quick start

- Server deployment: docs/development.md and deploy/README.md.
- Windows Agent: docs/windows-agent.md.
- OpenCode: docs/opencode.md.
- API reference: docs/api.md.

Never commit .env files, API keys, Agent tokens or model weights.

## API

Configure a custom OpenAI-compatible provider with base URL https://llm.mikosmart.opik.net/v1 and an API token created in the web interface.

Implemented endpoints:
- GET /v1/models
- GET /v1/models/{id}
- POST /v1/chat/completions (streaming and non-streaming; text and function tool calls)
- POST /v1/completions (legacy prompt adapter)

Only one active model is exposed and used at a time.

## Current implementation scope

The repository contains a runnable MVP covering authentication, API tokens, the OpenAI-compatible Gateway, one active model, Windows Agent connectivity, model inventory/activation/deactivation, GGUF imports, import-job progress/cancellation, Playground, hardware telemetry, Wake-on-LAN, Docker deployment and automated CI tests.

System-level Ollama environment tuning (Flash Attention, KV cache, process restart policy), arbitrary Modelfile editing, resumable downloads, automated Agent upgrades, backup/restore and the full hardware-bound end-to-end suite remain follow-up work. See docs/testing.md for the distinction between automated and infrastructure-dependent verification.
