# CausalityGUI layer graph and I/O

How the 20 instrumented layers connect, and which values each boundary consumes and emits.
Operations and collection commands live in [GUI instrumentation](gui-tracing.md). Field-level audit detail is in `instrumentation/pipeline-audit.json`. The host linker is `scripts/analyze-gui-pipeline.py`.

## Common log shape

Every `CausalityGUI` line shares:

| Field | Role |
| --- | --- |
| `schema`, `layer`, `op`, `phase` (`IN` / `DATA` / `OUT`) | Boundary identity |
| `span`, `mono_ns`, `pid`, `tid`, `duration_ns` | Scope key and timing |
| `id_kind`, `id`, `aux` | Primary ID for this boundary |
| `out_known`, `out_id`, `result_known`, `result` | Explicit output / return; `*_known=0` means unrecorded, not failure |

Layers do **not** share one global ID. The analyzer joins them with the correlation keys below.

## End-to-end graph

Two entry paths reach InputDispatcher: raw Linux events through InputReader, or `adb` / API injection that skips InputReader. App handling can update UI state; drawing then walks HWUI → Surface → SurfaceFlinger → RenderEngine. Display completion is a separate observation (`presentFence` / `reportTimeline`), not the CPU `OUT` of RenderEngine.

```mermaid
flowchart TB
  subgraph entry["Input entry"]
    EV["Linux evdev / sendevent"]
    INJ["ADB / API inject"]
    IR["InputReader<br/>readBatch → notifyMotion/Key"]
    ID["InputDispatcher<br/>inject · notify · drop · split · focus · publish · ack"]
    EV --> IR --> ID
    INJ --> ID
  end

  subgraph app["App input and UI"]
    IRC["InputReceiver<br/>dispatchInput · finishInput · reportTimeline"]
    VR["ViewRoot<br/>enqueue · deliver · finish · windowFocus · traversal"]
    V["View<br/>dispatchTouch · performClick · performLongClick"]
    IC["InputConnection<br/>commit / compose / delete"]
    TV["TextView<br/>textChanged"]
    CH["Choreographer<br/>doFrame"]
  end

  subgraph draw["Client draw and buffer"]
    HW["HWUI<br/>syncAndDraw · drawFrame · render · surfaceStats"]
    SK["Skia<br/>renderFrame"]
    SU["Surface<br/>queueBuffer"]
    BQ["BufferQueue<br/>queue · acquire"]
    SC["SurfaceControl<br/>setBuffer · apply"]
  end

  subgraph compose["Composition and present"]
    SF["SurfaceFlinger<br/>transaction · latch · commit · composite · presentFence"]
    RE["RenderEngine<br/>submitLayers"]
  end

  subgraph window["Window / system apps"]
    WM["WindowManager<br/>relayout · surfacePlacement"]
    WS["WMShell<br/>taskAppeared · taskChanged"]
    SYS["SystemUI / Launcher / Settings<br/>dispatchTouch · draw"]
  end

  ID -->|"event_id + dispatch_seq<br/>window / pid / package / coords"| IRC
  IRC -->|"event_id + seq"| VR
  VR -->|"event_id + local/raw coords"| V
  V -->|"handled"| VR
  VR -->|"handled"| IRC
  IRC -->|"ack: seq → event_id, handled"| ID
  V --> IC --> TV
  ID -.->|"focusChanged ↔ windowFocus"| VR

  VR -->|"vsync schedule"| CH
  CH -->|"vsync_id"| VR
  VR -->|"vsync_id"| HW
  HW -->|"input_id ↔ vsync"| SK
  HW -->|"did_swap + frame_number"| SU
  SU --> BQ
  HW -->|"buffer_id + layer_id + frame"| SC
  SC -->|"transaction_id + frame + buffer"| SF
  BQ -->|"queue_id + frame"| SF
  SF -->|"latched buffer + sf vsync"| RE
  SF -.->|"present_time_known"| SF
  HW -.->|"gpu_completed_known"| HW
  IRC -.->|"gpu_completed_ns + present_ns"| IRC

  WM -->|"transaction / size"| SC
  WS -->|"task / display"| WM
  SYS -.->|"same ViewRoot / HWUI path when those UIs draw"| VR
```

Dashed edges are asynchronous or optional (focus linkage, GPU/present completion). Solid edges are the usual causal order for a touch that causes a new buffer.

## Correlation keys between layers

| From → To | Join key | Notes |
| --- | --- | --- |
| InputReader → InputDispatcher | normalized motion/key event ID | `sendevent` path only |
| InputDispatcher.inject → publish / ack | `source_event_id` / `entry_id` lineage; split adds parent→child event IDs | Injection bypasses InputReader |
| InputDispatcher.publish → InputReceiver → ViewRoot → View | `event_id` + `dispatch_seq` (+ target `pid`) | Publish also carries window/package/coords |
| InputReceiver.finish → InputDispatcher.ack | `dispatch_seq` ↔ `event_id`, `handled` | App processing ACK, not goal success |
| View → InputConnection → TextView | View instance / ID inside one `pid` | Lengths only; no text body |
| ViewRoot.traversal / Choreographer → HWUI | `vsync_id` | Frame schedule |
| HWUI.drawFrame / render | `input_id` (event) ↔ `vsync_id` ↔ `frame_number` / `surface_id` | Attribution of a draw attempt to input |
| HWUI.render → Surface / BufferQueue / SurfaceControl | successful `did_swap` + `frame_number` | `out_id` is frame only when swap/draw succeeded |
| SurfaceControl.apply → SurfaceFlinger.transaction | `transaction_id` (+ merged IDs), `frame_number`, `buffer_id` | Often also keyed with app `vsync_id` |
| SurfaceFlinger.latch → commit/composite → RenderEngine | `layer_id` + `frame` + `buffer_id`, then SF `vsync_id` | Latch must follow the matching transaction |
| HWUI.surfaceStats | `pid` + `frame` + `surfaceControlId`, optional `vsync_id`/`input_id` | Async GPU/acquire; needs `gpu_completed_known=1` |
| SurfaceFlinger.presentFence / InputReceiver.reportTimeline | SF `vsync` / input event + fence times | Unsupported or pending → not treated as display completion |

## Per-layer inputs and outputs

Each row is what that layer’s scopes typically take in (`IN` / join keys) and publish out (`DATA` / `OUT` / `out_id`). Common envelope fields are omitted.

### Input path

| Layer | Ops | Inputs | Outputs / correlation emissions |
| --- | --- | --- | --- |
| **InputReader** | `readBatch`, `notifyMotion`, `notifyKey` | Raw batch: `raw_time_ns`, `device_id`, `type`, `code`, `value` | Normalized motion/key event ID; `action`, pointers, `key_code` |
| **InputDispatcher** | `inject` | Injected event ID, `sync_mode` | `event_type`, device/source/`display_id`, coords or `key_code`, `source_event_id`/`entry_id`, `injection_result` |
| | `notifyMotion` / `notifyKey` | Reader-normalized event | Continues into policy / publish |
| | `drop` | Event ID, `DropReason` | `drop_reason`, injected flag, reason hex |
| | `splitMotion` | Parent event ID, pointer count | `parent_event_id` → `child_event_id` when `split_valid=1` |
| | `focusChanged` | Focus change | old/new `window_id`, `target_pid`/`uid`, package/window hex, reason |
| | `publish` | Event ID + dispatch seq | Target `window_id`/`pid`/`uid`/`display_id`, package, channel, action, entry coords / `key_code`, publisher status |
| | `ack` | Dispatch seq from app | `out_id=event_id`, `result=handled`, `consume_ns`/`finish_ns` |
| **InputReceiver** | `dispatchInput` | Event ID, `aux=dispatch_seq` | App-side receive of the published channel event |
| | `finishInput` | Same seq, `handled` | Feeds dispatcher ACK |
| | `reportTimeline` | `inputEventId`, present via aux | `gpu_completed_ns`, `present_ns` when the path runs |
| **ViewRoot** | `enqueueInput`, `deliverInput`, `finishInput` | Event ID / time | Package, root instance, window type/display/focus/bounds, motion or key fields; finish `handled` |
| | `windowFocus` | Focus apply | Package, a11y window, `window_focus`, root class; links to dispatcher focus |
| | `traversal` | Vsync / schedule | Window identity; drives later HWUI frame |
| **View** | `dispatchTouch` | Event ID / time | View instance/resource/class, a11y IDs, state flags, screen bounds, local/raw coords; `handled` |
| | `performClick` / `performLongClick` | View identity | Listener/context-menu result; long-click `anchor_x`/`anchor_y` |
| **InputConnection** | commit / compose / delete ops | Target View ID; cursor or delete lengths in aux | `view_instance`, `fallback`, lengths only; boolean API return (**no text body**) |
| **TextView** | `textChanged` | View ID / identity | `new_length`, `change_start`, removed/added counts (**no text body**) |

### Draw and composition path

| Layer | Ops | Inputs | Outputs / correlation emissions |
| --- | --- | --- | --- |
| **Choreographer** | `doFrame` | Vsync ID, frame time | Callback/traversal return; schedules ViewRoot/HWUI |
| **HWUI** | `syncAndDraw`, `drawFrame` | `vsync_id` | `input_id`, `can_draw`, `skip_reason`, `texture_only`; sync result |
| | `render` | Vsync, RenderNode count | `did_draw`/`did_swap`/`error`, dirty bounds, `input_id`, `frame_number`, `surface_id`, queue/swap CPU times; `out_id=frame` only on successful swap/draw |
| | `surfaceStats` | Frame number, surfaceControlId | `buffer_acquire_ns`, `gpu_completed_known` / `gpu_completed_ns`, optional `vsync_id`/`input_id` |
| **Skia** | `renderFrame` | Vsync, RenderNode list | Draw attempt tied to same frame/input attribution as HWUI |
| **Surface** | `queueBuffer` | Frame / fence | Recorded return; `out_id=frame` on success paths |
| **BufferQueue** | `queue`, `acquire` | Queue ID, frame / slot / expectedPresent | Frame number on success; producer/consumer link |
| **SurfaceControl** | `setBuffer`, `apply` | Transaction ID | `buffer_id`, `layer_id`, `producer_id`; apply status / frame |
| **SurfaceFlinger** | `transaction` | Transaction ID, state count | `vsync_id`, merged transaction IDs, `frame_number`s |
| | `latch` | Layer ID, modern vsync aux | `new_buffer_latched`, `active_buffer_id`, candidate frame, owner pid/uid; `out_id=frame` when latched |
| | `commit`, `composite` | Vsync | `must_composite` / `will_composite`, `present_fences_supported`, physical output count; `completion=cpu_composition` |
| | `presentFence` | Vsync, display aux | `present_fence_valid`, `present_time_known` / `present_time_ns` |
| **RenderEngine** | `submitLayers` | Target buffer ID, layer count | Per-input `input_buffer_id`, `gpu_fence_fd`; **CPU submit**, not GPU or display done |

### Window and system-app branch

| Layer | Ops | Inputs | Outputs / correlation emissions |
| --- | --- | --- | --- |
| **WindowManager** | `relayout`, `surfacePlacement` | Client session / layout request | `client_pid`, requested size, visibility, `transaction_id`, relayout flags |
| **WMShell** | `taskAppeared`, `taskChanged` | Task info | Task ID, display ID |
| **SystemUI** | `dispatchTouch`, `draw` | Shade touch / draw | `event_time`/`action`, `handled`, draw size |
| **Launcher** | `dispatchTouch`, `draw` | Home touch / draw | Same pattern as SystemUI |
| **Settings** | `homeTouch`, `dispatchTouch` | Settings UI touch | Same pattern; then continues on the normal ViewRoot/HWUI path when the UI redraws |

## Pipeline stages the analyzer claims

`analyze-gui-pipeline.py` collapses the graph into these evidence stages for one input lineage:

```mermaid
flowchart LR
  A[input_origin] --> B[app_delivery_and_ack]
  B --> C[hwui_frame_attribution]
  C --> D[successful_swap]
  D --> E[surface_transaction]
  E --> F[surfaceflinger_transaction]
  F --> G[new_buffer_latched]
  G --> H[renderengine_submission]
  H --> I[present_fence_observation]
```

| Stage | Minimum recorded facts |
| --- | --- |
| `input_origin` | Reader notify or inject scope for the root event ID |
| `app_delivery_and_ack` | Publish/receive/finish/ack for a leaf event ID and app `pid` |
| `hwui_frame_attribution` | `drawFrame` with matching `input_id` and `vsync_id` |
| `successful_swap` | `HWUI.render` with successful swap and `frame_number` |
| `surface_transaction` | Matching `SurfaceControl.apply` transaction |
| `surfaceflinger_transaction` | SF transaction covering that transaction/frame/vsync |
| `new_buffer_latched` | Latch with `new_buffer_latched` for that layer/frame/buffer |
| `renderengine_submission` | `submitLayers` using that buffer inside the composite |
| `present_fence_observation` | Fence capability/state for that SF vsync; time only if `present_time_known=1` |

Missing a later stage is a partial chain, not automatic task failure. An input may be delivered with no new frame. CPU `OUT`, dirty regions, and accessibility-tree stability are not rewritten as display presentation.

## Related files

| Path | Role |
| --- | --- |
| [gui-tracing.md](gui-tracing.md) | Enable/collect/test the logs |
| `instrumentation/probes.json` | Source path per layer/op |
| `instrumentation/pipeline-audit.json` | Per-step field audit |
| `scripts/analyze-gui-pipeline.py` | ID-chain linker used above |
| [evidence-and-storage.md](../interfaces/evidence-and-storage.md) | Target evidence contract over these logs |
