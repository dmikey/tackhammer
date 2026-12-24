# MCP in Tackhammer

Open **Settings → MCP Servers**. Choose **Official** for Impulse, Linear, Notion or Sentry. **Connect** saves the endpoint before asking to list its tools. Finish sign-in in your browser if prompted. A saved connection can still need authorization. Look for the verification result and expand **Available tools** to inspect the names returned by the server.

**Discover** searches the public MCP Registry when you press Search or Browse. Only the search term and paging parameters go to the directory. Listings come from their publishers. Review the server URL before connecting. Tackhammer shows active, latest HTTPS Streamable HTTP endpoints that need no URL substitution or required custom headers. It does not install packages or grant permissions from directory metadata.

**Installed** includes saved connections. **Refresh** reads the current tool list without executing tools. Chat retrieves fresh tool definitions on demand and checks the selected tool again before calling it. No restart is needed. Reset approvals to forget saved permissions. Removing a remote server requests deletion of its local credentials. To revoke the upstream grant, use the provider’s account settings.

### Opening results

In main and side chats, supported records show a compact card. Select a linked row to open its HTTPS destination in the side browser, or right-click to copy the link. Expand **Technical details** to inspect the returned data within the existing 24,000-character response limit. Lists show up to five records. Plain text, errors and unrecognized results keep their regular presentation. Ask for JSON explicitly for a raw response.

### Answering follow-up questions

Use the question card to supply missing fields. Tackhammer keeps your previous answers while the request is open. Medium and Heavy can make one additional local pass to extract missing text from the original request. Corrected drafts still require review. Cancelling ends the draft. If a creation response lacks an item ID or returns a different title, check the destination before trying again.

### Reviewing a tool request

When creating an item, Tackhammer can check teams, projects, workspaces and folders using a compatible list tool on the same connection. Choose a destination from the returned records. Only the first 100 records in the first provider response are considered. If there is no compatible list tool, enter the exact name or ID.

Chat shows the action, server and fields before you approve. Expand **Technical details** to inspect the exact request. Cancel skips the call.

In **Auto**, when you explicitly ask for a new item with a fixed destination and simple text fields, the card may offer to remember your choice. For example, you can allow new Linear issues for one team in this chat. The box starts unchecked. Changing the server, tool definition, destination or chat requires a new decision. This permission ends when Tackhammer quits. Use **Reset approvals** on the installed connection to revoke it sooner. Updates, deletions and sends are outside this permission. Saved read permissions can last across launches.

**Add custom…** accepts a Streamable HTTP endpoint or a trusted local executable. Enter local arguments one per line. Use **Call…** to supply a tool name and JSON arguments.

Bookmarks contain plain-text names, addresses and launch arguments. Saved OAuth credentials use the macOS login Keychain. Do not include secrets. Use browser sign-in when offered. The app does not download arbitrary plugin executables.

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
