# CloudBackend ↔ CloudGateway HTTP contract v1

Status: not yet implemented. Provider-specific responses are normalized by the Gateway into the [common DecisionResponse](inference.md).
In this Gateway-mediated placement, the device does not store the provider API key.
The direct-connection settings implemented at the user's request follow the [settings app contract](settings.md) and are distinct from this Gateway API. The Gateway scopes a request to the principal obtained from device authentication.
An identical task, request, or artifact ID alone cannot be used to access another principal's data.

## Transport

- HTTPS. JSON uses `Content-Type: application/json`. Secrets are not placed in the query string.
- Use `Authorization: Bearer <short-lived-device-token>`. Token issuance and registration are an administration API of the deployment environment and are not exposed as a model tool.
- Mutating requests send `Idempotency-Key: <request_id>`. If it differs from request_id in the JSON body (for inference, decision_request.request_id), the response is 400. A binary PUT is validated against the header ID and the reserved upload_id and hash.
- The same principal, request_id, and canonical payload return the same result or job. A different payload is 409 IDEMPOTENCY_CONFLICT.
- v1 has no endpoint by which the server pushes an instruction to capture or execute input to the device.

## Endpoints

| Method and path | Body / success response | Meaning |
| --- | --- | --- |
| GET /v1/capabilities | GatewayCapabilities, 200 | model_alias in the models array, and BackendCapabilities |
| POST /v1/artifact-uploads | ArtifactUploadRequest → ArtifactUploadReceipt, 201 | Reserve an upload and return upload_id and expires_in_ms |
| PUT /v1/artifact-uploads/{upload_id}/content | Exact binary → Gateway ArtifactRef, 200 | Readable after hash and length are validated |
| POST /v1/decisions | CloudDecisionRequest → CloudJob, 202 | Accept inference; PENDING or RUNNING, or the existing state of a repeated request |
| GET /v1/decisions/{job_id} | CloudJob, 200 | PENDING/RUNNING/COMPLETED/FAILED/CANCELLED |
| DELETE /v1/decisions/{job_id} | CloudCancelRequest → CloudJob, 202 | Best-effort cancellation |

CloudDecisionRequest wraps `model_alias` and the common `decision_request`.
ArtifactUploadRequest has protocol_version, request_id, mime_type, byte_length, and sha256.
CloudCancelRequest has protocol_version, request_id, and timeout_ms.
CloudJob has job_id, inference_id, state, response, error, and retry_after_ms.
response is present only when COMPLETED, and error is present only when FAILED. A combination of state and payload that differs from that is a protocol error.
A response that includes FINISH is a model decision, not a command to end the task.

The default polling interval starts at 250 ms and grows to a maximum of 2 seconds, following the server retry_after_ms and the remaining deadline.
Realtime token streaming is outside the v1 scope. Even if it is added later, only a completed and validated DecisionResponse becomes an execution candidate.

## Artifact mapping

CloudBackend opens a device ArtifactRef read-only and uploads only the bytes that are needed.
Before transmission to the provider, the registered screenshot and UI-scope policy is applied.
A screenshot reference in the common DTO is converted to a new ArtifactRef with `location=GATEWAY`, and observation_id and the hash are preserved so they remain traceable.
The Gateway does not accept a `location=DEVICE` reference, a device-local path or FD, or an arbitrary download URL.
Inference does not start if the upload is incomplete or if hash or byte_length does not match.
An image or file ID from the provider API is internal to the Gateway and is not returned as an Android action target.

## Deadlines, retries, and errors

decision_request.timeout_ms is the remaining inference budget at receipt. The server converts it to an internal monotonic deadline.
A cloud response cannot extend the device deadline. After timeout, the job can still be queried or cancelled, but the action from a late response is not executed.
An HTTP retransmission uses the same inference_id and request_id. Remote job deduplication is separate from an exactly-once guarantee for device input.

| HTTP | Example error |
| --- | --- |
| 400 | INVALID_ARGUMENT, INCOMPATIBLE_VERSION |
| 401/403 | Authentication expired, PERMISSION_DENIED |
| 404/410 | NOT_FOUND, expired job or artifact |
| 409 | IDEMPOTENCY_CONFLICT |
| 413 | Input or image size limit exceeded |
| 429 | RESOURCE_EXHAUSTED, use Retry-After |
| 502/503 | Provider error, UNAVAILABLE |
| 504 | DEADLINE_EXCEEDED |

The error body is the common Error. A 401 refresh is attempted once. 429 and 5xx are retried with backoff within the remaining budget.
A 4xx is not automatically rewritten into a different action. The device does not re-execute a Bridge action because of a network retry.

Job results and idempotency keys are kept for at least 24 hours after termination. Image uploads expire after 1 hour by default, and are pinned until termination if an in-progress job refers to them.
Provider log and storage policy, and per-deployment authentication, must be configured before release. This document does not mean that a real server exists.

Examples: [CloudDecisionRequest](../examples/cloud-request.json), [CloudJob](../examples/cloud-job.json).
