# Server deployment

## Prerequisites

- Ubuntu Server on MikoServer.
- Docker Engine and the Docker Compose plugin.
- Nginx installed on the host.
- A public DNS A/AAAA record for llm.mikosmart.opik.net pointing to MikoServer.
- Router/firewall forwarding TCP 80 and 443 to MikoServer.

## Install

1. Copy .env.example to .env.
2. Generate a unique ADMIN_PASSWORD (at least 14 characters) and AGENT_TOKEN (at least 32 random characters). Do not use the example placeholders.
3. Set WAKE_MAC and WAKE_BROADCAST for the Windows PC's wired network adapter. If WOL is not configured, leave the MAC blank; the UI will report that WOL is unavailable.
4. Obtain the TLS certificate. One option, if host Nginx currently occupies port 80, is to stop it briefly and use Certbot standalone:
   
       sudo systemctl stop nginx
       sudo certbot certonly --standalone -d llm.mikosmart.opik.net
       sudo systemctl start nginx

5. Install the LLM Control Nginx site:

       sudo ./install-nginx.sh

6. Review the Nginx config, then reload:

       sudo systemctl reload nginx

7. Build and start the application:

       ./deploy.sh

8. Verify https://llm.mikosmart.opik.net/ and the Backend health endpoint locally:

       curl -fsS http://127.0.0.1:8000/health

The application publishes no public Docker ports. Backend runs with host networking solely so it can send LAN Wake-on-LAN broadcasts, but Uvicorn binds to 127.0.0.1:8000. Frontend publishes 127.0.0.1:8085. Do not expose port 8000, 8085 or Ollama's 11434 to the Internet. Host Nginx is the only public entry point.

The certificate must exist before installing the TLS server block. Configure and test Certbot renewal after deployment. Keep deploy/.env out of version control and back it up separately.
