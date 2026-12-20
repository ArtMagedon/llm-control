# Security model

## Network boundaries

- Public TCP 443 terminates at Nginx.
- Backend and Frontend host ports bind to loopback only.
- Ollama binds to 127.0.0.1:11434 on Windows.
- Windows Agent makes an outbound WSS connection; no inbound Windows firewall rule is required.
- The Agent-to-server transfer endpoint requires the Agent bearer secret.
- The Linux Backend uses host networking only to send Wake-on-LAN broadcasts and binds Uvicorn to 127.0.0.1.

## Authentication

- Administrator password is stored as an Argon2id hash.
- Browser session IDs are random; only SHA-256 digests are stored.
- Session cookies are HttpOnly, SameSite=Strict and Secure in production.
- Browser state-changing requests validate Origin when provided.
- API tokens are random, shown once and stored as SHA-256 digests; revocation and expiry are checked per request.
- Agent authentication is separate from browser sessions and client API tokens.

## Import security

- Only HTTP/HTTPS URLs are accepted.
- localhost, private, loopback, link-local, reserved and other non-global IP addresses are rejected after DNS resolution.
- Redirect locations are checked again. Authorization headers are stripped after redirects.
- GGUF uploads are size-limited, staged temporarily, and checked for the GGUF magic header on the compute PC.
- Local file browsing and local imports are confined to configured Agent roots.
- Model names are restricted to a safe character set.
- No arbitrary command execution, arbitrary Modelfile template execution or user-controlled filesystem destination is exposed.

## Deployment requirements

- Never commit deploy/.env or agent/.env.
- Generate separate high-entropy ADMIN_PASSWORD and AGENT_TOKEN values.
- Keep host firewall rules limited to required public ports.
- Do not publish Ollama, the Backend, or Frontend container ports publicly.
- Back up SQLite and secret material using a protected storage location.
