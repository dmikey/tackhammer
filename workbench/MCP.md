# MCP in Tackhammer

Open **Settings → Plugins** or **+ → Plugins**. Name the connection and choose Streamable HTTP for a server address or Local executable for a trusted server already installed on the Mac. Enter each local argument on its own line. Choose **Add server**, then **Tools** to review the connection request and discover tools. **Call…** takes a tool name and JSON arguments. Saving a connection does not run the server. The minus button forgets the bookmark. Remote removal also clears the worker’s session credentials.

Tackhammer saves connection details in plain text. Do not include secrets. Use browser sign-in when offered. The app does not download arbitrary plugin executables.

You can also enter these requests in chat.

| Request | Result |
| --- | --- |
| `/mcp workspace tools` | List the read-only tools for the selected project |
| `/mcp workspace call git_status {}` | Show working tree status |
| `/mcp https://example.org/mcp tools` | Discover remote tools |
| `/mcp https://example.org/mcp call lookup {"query":"example"}` | Call a tool with JSON arguments |
| `/mcp https://example.org/mcp resources` | List resources |
| `/mcp https://example.org/mcp read example://resource` | Read a resource |
| `/mcp https://example.org/mcp templates` | List resource templates |
| `/mcp https://example.org/mcp prompts` | List prompts |
| `/mcp https://example.org/mcp get review {"topic":"example"}` | Get a prompt |
| `/mcp https://example.org/mcp disconnect` | Forget in-process credentials for this URL |
| `/mcp stdio tools {"command":"/absolute/path/to/server","args":[]}` | Launch a trusted local executable |
| `/mcp stdio call {"command":"/absolute/path/to/server","args":[],"request":"lookup {}"}` | Invoke a tool on a trusted local server |

Replace example.org with your endpoint. List actions accept a cursor after the action. The app opens a fresh transport for each approved command. Preview only blocks external tools. Local stdio commands run with your Mac account permissions, outside the guest VM. Only approve programs and servers you trust. The bridge displays responses as data and limits output to 24,000 characters. Tool results are part of local chat history. Keep secrets out of prompts, URLs, commands, arguments and elicitation fields.

Streamable HTTP uses the official MCP Python SDK 2.3.0 with version negotiation, JSON and event streams. Remote servers must use HTTPS. HTTP is available on loopback for development. OAuth uses a system browser, dynamic client registration, PKCE and a loopback callback. The worker holds tokens in memory only and exits after 90 idle seconds. Disconnect clears the local session without revoking a grant at the provider. A provider requiring pre-provisioned client credentials may need additional setup. There is no general-purpose OAuth server in Tackhammer.

The client supports basic form elicitation. It does not grant sampling, arbitrary roots, URL elicitation, durable subscriptions or unattended tool execution. It does not claim complete MCP conformance. The built-in workspace server exposes six tools through stdio. Start it with the bundled .venv/bin/python and workbench/mcp_server.py --workspace /absolute/project from Contents/Resources/Runtime.

## Loopback tests

From the packaged runtime run `.venv/bin/python -B workbench/mcp_http_test.py` and `.venv/bin/python -B workbench/mcp_auth_test.py`. Both use ephemeral local servers and test credentials. No external account is contacted.
