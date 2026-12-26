# Photo Master architecture

[Guide](README.md) · [Maintenance](AGENTS.md) · [Verification](TODO.md) · [History](CHANGELOG.md)

```yaml
source: .
baseline: "4.3.5"
bridge_protocol: 8
platform: Windows x64
python: ["3.10", "3.11", "3.12"]
ui: PySide6
transport: "ws://127.0.0.1:8765"
modes: [standalone, photoshop]
```

The repository root is the application root. Both launchers, Setup.cmd and the only PhotoMasterBridge/ live here.

## Ownership and data flow

| Stage | Owner | Contract |
| --- | --- | --- |
| Launch | Mode-specific .pyw, tools/launch_app.py, main.py, photomaster/bootstrap.py | Start the selected mode with its own single-instance guard. Setup manages the shared Python environment. |
| Input | core/image_source.py, image_normalizer.py, image_cache.py, photoshop/document_sync.py | Normalize pixels for analysis. A file identity identifies local input. Photoshop needs the document ID and history state because an unsaved edit may keep the same filename. |
| Editing | core/session.py, ui/edits.py, ui/automatic_tools.py | EditSession holds editing state. Recompute dependent previews after a source or parameter change. |
| Analysis | core/face_analysis.py, segmentation.py, matting.py, body_regions.py, layers.py | Derive landmarks, subject alpha and regional masks. Keep source masks in source coordinates until the frame transform. |
| Decisions | core/portrait_rules.py, portrait_tools.py, framing.py | Python interprets measurements and settings. Presets/PortraitRules.json supplies defaults, PortraitRules.local.json supplies local overrides. |
| Execution | standalone/renderer.py, photoshop/renderer.py and their portrait modules | Local operations use Python pixels. The Photoshop path transfers operations and masks to UXP for supported native edits. |
| Delivery | core/delivery.py, external_apps.py, project.py | Apply output settings and reserve names. A .pmproj stores project data. External application handoff is optional. |

Module paths starting with core/, ui/, caf/, standalone/ or photoshop/ are relative to photomaster/.

## Three render paths

1. **Quick preview** uses local pixels even in Photoshop mode. With CAF enabled, overlay orange on the missing target only. Skip synthesis and keep the overlay out of export.
2. **Standalone export** applies the frame and portrait settings locally. Ctrl+P uses the export renderer and retains one full-resolution proof for F2 while file identity, render settings and edit dependencies match. The CAF extractor returns an RGBA patch. Engines include Telea, patch approximation and optional LaMa ONNX. Verify model availability before comparing engines.
3. **Photoshop proof and export** run through PhotoMasterBridge/portrait_pipeline.js on a working copy. Native CAF reads merged pixels after edits and uses cafSelection and cafBlend to build the masked PM · CAF layer. A Python CAF engine in this path can require an additional proof to obtain pixels.

### CAF geometry

- Transform image coverage with the same geometry as the frame. A black or white source pixel is valid content.
- With background removal enabled, use the subject mask to decide which missing pixels need subject continuation. Check the 128 threshold and nearest-subject propagation in caf/core.py when inspecting shoulder edges.
- Distinguish the missing area, overlap used for synthesis and final blend. Check pixels outside the blend separately. A fully covered frame should need no fill.
- Compare outputs with the same source, crop, angle, background and overlap. Ctrl+P can retain raw RGB before the CAF layer mask. F2 replays it with the blend mask only for matching single-document jobs, history, settings and input file digests. A Bridge without this optional output recomputes native CAF.

## Bridge lifecycle

Python hosts the local WebSocket server. The UXP panel connects as a client. Keep document refresh separate from connection health. Automatic document reads depend on foreground activity. Explicit operations can request a document directly.

| Event | Behavior to trace |
| --- | --- |
| Restart Photo Master while PS remains open | Inspect PhotoMasterBridge/bridge_panel.js and photoshop/websocket_server.py. Connection timeout is 3.5 s, reconnect delay caps at 4 s. Negotiated idle checks use a 5 s interval and a 3 s pong deadline. A manual reconnect probes an OPEN socket. Otherwise it requests the saved launcher directly within the click, even during a passive handshake. Preserve launch errors across background retries until a new launch or a successful connection. The launch button sends show_app after a pong. Legacy trigger_run also only raises the window. Never trust sync_path as a launch target. |
| Photoshop is busy in Crop or Transform | Check modal handling before retrying. Keep source document identity across requests. |
| Proof stalls | The 45 s proof limit applies after loading. Do not apply it to F2 exports. |
| Cancel or lose the host | The UI can release after a 1.5 s grace period. Worker completion may occur later. Check job identity before accepting late results. |

### R3 capabilities on protocol 8

- The panel coalesces document notifications for 300 ms. A dirty message carries sync flags only. Foreground clients probe metadata on return and after events, with a 12 s safety check. Manual mode suppresses automatic probes. Older panels retain periodic checks.
- previewRGB enables BACKUP quick. UXP reads RGB up to 1280 px, falling back to a resized PNG on a copy. Python limits display input to 640 px. Only full snapshots enter ImageCache. Imports, edits, proof and export can request native pixels.
- maskExchange enables mask_start, mask_read and mask_finish. The panel binds the ticket to source and scratch documents, original history, layer and dimensions. Python prepares the change before confirming the full read revision. Cancel preserves edited copies. No pixel edits from the temporary document are imported.
- Progress and cancellation are request-scoped. Host operations can finish before cancellation is observed.

## Expanded window

Both modes share the five collapsible sections in ui/layout.py. ui/window.py switches the splitter to vertical below 850 logical pixels. ui/preferences.py persists panel_width and sections per profile. These layout choices stay outside image undo history and project files. Mini retains its separate 240 × 36 geometry.

ui/actions.py binds window shortcuts to existing buttons and session actions. It uses temporary QStatusBar messages for hover help. The status label retains the latest operation result. F2 keeps its mode-specific handling. On Windows, photoshop/hotkeys.py samples one action per F2 press in the foreground application. Shift+F2 only restores the Photoshop client. After a normal PS client exit, main.py may spawn --wait-shift-f2 while Photoshop remains open. This single listener loads no Qt, image engines or Bridge server. It exits on app return, Photoshop exit or launch. Shift at close opts out.

## Persistent state

- ui/preferences.py uses the Qt GenericConfigLocation under PhotoMaster. standalone.json and photoshop.json keep mode preferences separate. output.json stores shared output settings. external_apps.json records optional integrations.
- Check photomaster/paths.py before changing resource lookup. Moving the source folder can leave the installed panel pointing to an old launcher.
- Check both photomaster/__init__.py and PhotoMasterBridge/manifest.json when comparing installed versions. The protocol number has a separate compatibility role.
- The [build guide](../docs/BUILD.md) covers distribution. MD/ stays in Git. docs/ ships with the application.

## Selection editing

Both renderers receive source-sized masks. core/selection.py combines masks, uses fixed-range connected RGB selection and refines edges. ui/mask_editor.py owns pointer mapping, paths, tile deltas and shared controls. ui/region_editor.py tracks protected and editable masks separately, interleaving tile swaps and layer snapshots in one undo sequence. Body picking uses cached analysis, including shoulder displacement when active. Only a confirmed layer affects output. The 1024 px effect preview, 1200 px contour and 1280 px quick sweep are display or sampling aids. No preview replaces the full-resolution source. No Bridge protocol change.

## Icons

photomaster/icon_catalog.py resolves relative SVG paths from Icon/icons.json without importing Qt. ui/icons.py caches themed pixmaps and supplies checked states and hover help. Keep existing flat SVG paths compatible. Qt dialogs use the parent theme when opened. The installer starts without Qt and uses Tk SVG support or bundled PNG data in Icon/setup.json. Frozen builds seed missing files recursively, preserving edits. The source updater permits only the two named JSON files in Icon.
