# OpenRouter settings app interface

Status: settings app implemented. The AgentService and inference execution loop are not yet implemented.
At the user's request, a **direct-connection setting** was added so an OpenRouter key can be registered on the device.
The existing [Gateway contract](cloud.md) remains a separate path for a later server-mediated deployment.

## Components and connections

| Caller → target | Interface | Data passed |
| --- | --- | --- |
| Launcher → SettingsActivity | Explicit Android Activity | The intent does not receive key or model values |
| SettingsActivity → SettingsRepository | Internal call, serial IO executor | Key save, delete, and decrypt; read the selected model |
| SettingsActivity → OpenRouterClient | Background HTTPS GET /api/v1/key | Bearer authentication with the stored key; checks key validity only |
| SettingsActivity → ModelPickerActivity | Private Activity in the same APK | After selection, the repository is read again |
| ModelPickerActivity → OpenRouterClient | Background HTTPS GET /api/v1/models | Public model list; the key is not sent |
| ModelPickerActivity → SettingsRepository | Internal call, serial IO executor | model_id/name, image support and whether it was confirmed, context_length |
| Future AgentService in the same APK → SettingsRepository | Planned internal call | Reads the actual user settings when inference starts |

The API base is fixed at `https://openrouter.ai/api/v1`. The Bearer key is not sent to an arbitrary URL or redirect.
Key verification is a metadata query and does not call chat/completions. The settings app does not start automation tasks.
No Binder, ContentProvider, broadcast, or deep link is provided for other apps to read or write the key.
`SettingsActivity` is exported only so the launcher can open it, and settings values in the intent are not trusted.

## Storage and state

- Key: AES-GCM ciphertext in a per-user credential-encrypted no-backup directory. The AES key is managed by the Android Keystore.
- The raw key is not placed in SharedPreferences, a Bundle, logs, or saved UI state. Screen capture is blocked while the input field is non-empty.
- The raw input is cleared after save and when leaving the screen. An unsaved key draft is also discarded on rotation and when moving to the background.
- Deleting the key deletes the local ciphertext and the Keystore entry. It does not revoke the key itself on the OpenRouter server.
- Whether an API key exists, whether save succeeded, and whether server authentication succeeded are distinct states. Saving a key is not displayed as authentication success.
- Model: stored in CE private preferences. A directly entered model is marked as having unconfirmed capabilities, and image support is not assumed.
- Catalog: app-private cache with an 8 MiB limit. On request failure, the UI indicates that the list is the previous one, and direct entry remains available.
- Network: 10-second connect and 20-second read timeouts, TLS verification left at the default, redirects forbidden, and error bodies not shown. 401/403, 429, 5xx, and network errors are distinguished.

The user chooses the selected model; there is no fixed default. The list shows models that can produce text output and
provides search and an image-input filter. Catalog capabilities are informational. When inference later runs, actual model support must be checked again.

If the product switches to a server-mediated mode, the provider key moves to the Gateway and device authentication is configured separately.
The key setting added now is not interpreted as a Gateway token.

Official API references: [model list](https://openrouter.ai/docs/api/api-reference/models/list-all-models-and-their-properties),
[current key check](https://openrouter.ai/docs/api/api-reference/api-keys/get-current-api-key).
