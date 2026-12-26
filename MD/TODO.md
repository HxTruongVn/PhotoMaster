# Verification backlog

[Guide](README.md) · [Architecture](ARCHITECTURE.md) · [History](CHANGELOG.md)

```yaml
baseline: "4.3.5"
source_commit: d43fa96c99020447f4ee82992c94b2122eeab2ac
tasks:
  - {id: PM001, priority: P0, status: verify, area: reconnect}
  - {id: PM002, priority: P0, status: verify, area: photoshop_proof}
  - {id: PM003, priority: P1, status: verify, area: caf_quality}
  - {id: PM004, priority: P0, status: verify, area: cancel_close}
  - {id: PM005, priority: P1, status: verify, area: setup}
  - {id: PM006, priority: P1, status: verify, area: batch}
```

**verify** means a live check is pending. These are regression scenarios drawn from earlier reports and workflow requirements. Their presence here does not establish that the current build fails. P0 covers blocked workflows or unsafe recovery. P1 covers quality and repeatability.

## P0 · Photoshop session

### PM001 · Reopen Photo Master

Node simulation in tests/test_tabs.cjs covers both buttons after close and stale OPEN, including duplicate clicks and no F2 on reconnect. R2 adds checks for a direct launch before socket events, failed openPath and a delayed app response. Still verify on Windows with Photoshop. Test Shift+F2 after a normal close, Shift released before F2, minimization and Shift+close. Check for unintended exports, existing Photoshop Action shortcuts and listener shutdown. Use matching app and Bridge versions. Leave Photoshop and one document open. Close Photo Master, reopen it, then repeat three times. Include a cycle with the panel idle and one with a different active document.

**Pass** — The panel reconnects without restarting Photoshop. Lấy từ PS returns the active document each time. Record time to reconnect and whether manual intervention was needed.

### PM002 · Dựng thử trong Photoshop

Open a disposable layered PSD, then a JPEG. Try proof with CAF on and off. Repeat during Crop Preview, then finish or cancel the crop and retry. Check the source tab, layer stack and preview identity.

**Pass** — A busy host gives a recoverable response. After leaving Crop, proof completes or reports a clear failure. The UI stays usable and the source remains intact. Record the phase of any timeout.

### PM004 · Stop, disconnect and close

Start a proof, cancel it, then repeat while closing Photoshop during the request. Check whether the window accepts input and closes. Reopen and start a fresh request. Test F2 cancellation separately in an empty output directory.

**Pass** — No indefinite “Đang dừng”, stale preview or duplicate export. Closing does not require restarting Windows. Record any remaining worker and files written before cancellation.

### R3 live checks for PM001, PM002 and PM004

Verify on Windows that painting in PS does not fetch frames, returning to the expanded app refreshes once, and manual mode waits for Lấy từ PS. Test a large transparent PSD and verify native output dimensions. Paint a soft edge in PM Mask, check the sample and the accepted mask, then undo. Try another tab, an edited source, a deleted layer, cancel and disconnect. Confirm that the source remains intact. Test the panel stop button during CAF and an immediate retry.

## P1 · Output and installation

### PM003 · CAF near shoulders

Use a test portrait with sloping shoulders and a plain background. Compare a crop inside the image, one beyond a side and one beyond a rotated corner. Toggle background removal and compare two overlap values. Save the same settings for quick preview, standalone export and PS proof.

**Pass** — No fill on fully covered input. Outside the intended blend, compare with a CAF-off control before JPEG encoding. Check orange coverage, then verify Ctrl+P and F2 with an unchanged document and after a history change. Inspect seams, straight shelf-like edges and shirt texture at 100%. Record the engine and distinguish preview artifacts from final output defects.

### PM005 · Setup and Bridge update

On Windows, test a clean install and an upgrade from an older Bridge. Select a different destination, decline elevation once, then retry with permission. Check that the installed manifest matches the intended build and the launcher points to the active folder.

**Pass** — Setup stays responsive, reports the outcome, and supports retry without manual copying. Existing user settings survive the update.

### PM006 · Batch isolation

Use two portraits of different sizes, one image without a face and one unreadable file. Export into a folder containing an existing output. Repeat with both modes and include a same-second naming collision.

**Pass** — Each portrait uses its own regions. Failed inputs are identified. Existing files remain intact. Check the shared destination and the standalone T suffix. Compare the reported success count with actual new files.

## Evidence for closure

Record app commit, installed Bridge version, Windows and PS versions, steps, result and a sanitized evidence link. Mark a reproduced failure open. Move to done only when its acceptance checks pass. Retain IDs when priorities change. Link confirmed fixes in [CHANGELOG](CHANGELOG.md).

## Selection editor · live verification

On Windows, compare a blue shirt against a blue background at low and high tolerance. Verify hair, soft masks, shoulder warp and imported PS selections. Try Space drag, modifier keys, polygon closure, undo across protection and layer edits, and 125% display scaling. Compare effect preview with committed layers in standalone and Photoshop. The Qt checks use synthetic colors and cached part masks.

## Icons · Windows verification

Check 100%, 125% and 150% scaling with the compact tool rail, both editor themes, 240 × 36 Mini and the first-run Tk wizard. Verify a missing SVG retains its label and an existing custom mapping survives a frozen app restart. Check updates from a source installer predating JSON support in Icon.
