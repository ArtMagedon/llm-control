# Connect OpenCode

The Gateway implements OpenAI Chat Completions at:

    https://llm.mikosmart.opik.net/v1

Create an API token in LLM Control > API tokens. The full value is shown once.

## Current OpenCode configuration format

The current OpenCode provider configuration uses the top-level providers map and the built-in OpenAI-compatible runtime. Add this to opencode.json or opencode.jsonc:

    {
      "$schema": "https://opencode.ai/config.json",
      "providers": {
        "miko-llm": {
          "name": "Miko LLM Control",
          "env": ["LLM_CONTROL_API_KEY"],
          "package": "@opencode/ai/providers/openai-compatible",
          "settings": {
            "baseURL": "https://llm.mikosmart.opik.net/v1",
            "headerTimeout": 60000,
            "chunkTimeout": 900000
          },
          "discovery": {
            "format": "openai"
          }
        }
      }
    }

Set LLM_CONTROL_API_KEY in the environment of the OpenCode process to the token created in the web interface.

Linux/macOS shell:

    export LLM_CONTROL_API_KEY='sk-your-token'
    opencode

Windows PowerShell:

    $env:LLM_CONTROL_API_KEY = "sk-your-token"
    opencode

For a desktop application, make sure the environment variable is available to the process before launching it. Alternatively, use the custom provider connection flow in OpenCode and enter the token there.

The Gateway returns only the currently active model from GET /v1/models. In OpenCode, choose the discovered model under the provider prefix, for example:

    miko-llm/<model-id-returned-by-v1-models>

The model ID must match the Ollama tag exactly. Switching the active model in LLM Control changes the result of /v1/models; OpenCode refreshes custom-provider discovery periodically. Restart OpenCode or refresh its model list if it continues to display the previous model.

## Verify the connection

    curl https://llm.mikosmart.opik.net/v1/models \
      -H "Authorization: Bearer $LLM_CONTROL_API_KEY"

Then test a chat request:

    curl https://llm.mikosmart.opik.net/v1/chat/completions \
      -H "Authorization: Bearer $LLM_CONTROL_API_KEY" \
      -H "Content-Type: application/json" \
      -d '{
        "model": "active",
        "messages": [{"role": "user", "content": "Reply with OK"}],
        "stream": true
      }'

The response should be an SSE stream ending with data: [DONE].

## Notes

- Use the Gateway's /v1 base URL, not the domain root.
- Never put an API token into a repository or a shared config file.
- The Gateway accepts only the active model. A different model ID returns HTTP 409.
- A powered-off compute PC causes HTTP 503; the web interface remains available.
- Tool calls use OpenAI tools and tool_calls fields. The Agent passes them to Ollama's /api/chat endpoint.
