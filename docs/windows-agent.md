# Windows Agent installation

## 1. Prerequisites

- Windows 10/11.
- Python 3.12.
- Ollama installed and running on the PC.
- The Ollama API reachable at http://127.0.0.1:11434.
- A server-side AGENT_TOKEN copied from deploy/.env.

Do not configure Ollama to listen on 0.0.0.0. The Agent uses localhost.

## 2. Install

Open PowerShell in the repository's agent directory:

    Copy-Item .env.example .env
    notepad .env

Set LLM_AGENT_TOKEN to the exact same secret as the server. Set LLM_AGENT_ALLOWED_ROOTS to the directories from which GGUF files may be imported. Use semicolon-separated absolute paths, for example:

    LLM_AGENT_ALLOWED_ROOTS=C:\Users\YourUser\Downloads;D:\AI\Models

Then run:

    .\install-agent.ps1

The installer creates a Python virtual environment, installs dependencies and registers a Scheduled Task at the current user's logon. The task starts the Agent automatically after the user signs into Windows.

## 3. Verify

Run:

    .\run-agent.ps1

The Agent should connect to wss://llm.mikosmart.opik.net/agent/ws. The Dashboard should report ONLINE and show the Ollama version, installed models and hardware telemetry.

## 4. Wake-on-LAN caveat

Wake-on-LAN can power on the PC at the network adapter/firmware level. The Agent task configured by default starts at user logon, so the control plane may continue to report STARTING/OFFLINE until Windows has a logged-in session. For unattended operation, configure an appropriate startup service/task and make Ollama available before interactive login. Test the exact S5/sleep behavior of the PC and Ethernet adapter.

## 5. Allowed file roots

The web file browser exposes only LLM_AGENT_ALLOWED_ROOTS. Do not set this to an entire system drive unless that is an intentional administrative decision. The Agent refuses paths outside the configured roots.
