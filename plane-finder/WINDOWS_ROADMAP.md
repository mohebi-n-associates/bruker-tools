# Plane Finder on Windows

[Operator tutorial with screenshots](TUTORIAL.md)

**Roadmap · 13 December 2026 · Starting version 0.2.1**

The first useful milestone is a reliable recommendation after a routine Prairie View Z-scan. Keep acquisition and movement under the operator's control while validating the match. Develop automation as independently testable additions.

## The operator's day

| When | Operator action | What Plane Finder should do |
|---|---|---|
| First visit to a field | Save a representative registered mean from a good recording. If unavailable, import and inspect a current frame. | Keep the original reference, a thumbnail, animal, field, date, channel and pixel size. Mark single frames separately from means. |
| Return visit | In Prairie View, acquire a short Z-series spanning the expected plane. | Open the completed scan automatically. Suggest the last **accepted** reference for this animal, field and channel. Show both dates and thumbnails. Ask the user to choose when identity is ambiguous. |
| Review | Confirm the reference, then click **Find plane**. | Lead with the best acquired frame, today's stage Z when known, and any warning. Show the correlation curve, the two images and the magenta/green overlay. Keep tilt details one click away. |
| Decide | Inspect matching cells and vessels at the center and edges. Scrub adjacent slices. | Offer **Accept**, **Choose another frame** or **Rescan**. Explain weak or competing peaks, poor overlap and edge peaks. Suggest which end to extend using the actual scan order. |
| Verify | Use Prairie View to set focus manually and check a fresh image against the reference. | Keep the original reference visible. Record the chosen frame separately from the algorithm's recommendation. |
| Finish | Save the report. After recording, explicitly approve a new mean if the field is good. | Store the decision and verification image with the session. Preserve the original anchor so small day-to-day errors do not accumulate. |

**What the operator should see first** — for example, the November 27 test against the November 25 stack gave **frame 76 of 193**, **stage Z 2007.725 µm**, **r 0.909** and **estimated ΔZ 16.5 µm** across the overlap. The tilt changed with the region analyzed. Keep that warning visible. These are historical results, never a destination for a new session.

A single focus position cannot compensate for a tilted field. If the center matches but edges diverge, inspect the depth contours and prioritize the intended region. An oblique reconstruction is a visualization. Avoid presenting it as an acquired slice or a mechanical adjustment.

## What works in 0.2.1

- **Offline** supports saved references, completed Z-stacks, matching, interactive slice review, optional tilt and exports.
- **Connected** adds one-shot local settings reads and single-frame import through PrairieLink64. The adapter has passed simulated tests only. The stack still comes from disk.
- **Best frame** returns to the intensity peak. **Save results** exports that peak even when another frame is displayed. Until selection logging is built, record manual choices separately.
- Automatic reference history, scan completion monitoring, verification scoring, a virtual microscope and hardware commands remain future work. No source changes to Prairie View are planned.

## First Windows session

### 1. Get a verified offline baseline

- [ ] Extract the supplied ZIP locally and open PowerShell in the extracted `plane-finder` directory. A Git checkout also works once it includes `plane-finder/pyproject.toml`. Keep the environment at a stable path for Prairie View actions.
- [ ] Use 64-bit Python 3.10 or later. The commands use the Windows Python launcher and a private virtual environment. No PowerShell activation is necessary.

```powershell
py -3 -c "import sys, struct; print(sys.version); assert sys.version_info >= (3,10) and struct.calcsize('P') == 8"
py -3 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install ".[connected]"
& $python -m pip check
& $python -m unittest discover -s tests -v
& $python -m pip freeze | Set-Content "$env:TEMP\plane-finder-packages.txt"
.\.venv\Scripts\plane-finder.exe
```

- [ ] Expect 12 tests for this snapshot. Record failures before continuing. Installation needs a Python package source. The ZIP excludes dependencies, Bruker software and recording data.
- [ ] Select the November 25 IM-1146 ZSeries ending in 015. Choose its scan XML, keeping the original TIFF beside it. Run the two saved means below with tilt enabled. The dates identify the data folders. Match the full acquisition names to avoid confusing copies.

| Reference under IM-1146 | Expected frame | Approximate intensity r |
|---|---:|---:|
| 2026-11-25 / IM-1146-TSeries-03282026-1559-004 / suite2p / plane0 / stable_images.npz | 66 | 0.919 |
| 2026-11-27 / Imaging / IM-1146-TSeries-11272026-1005-010 / suite2p / plane0 / stable_images.npz | 76 | 0.909 |

Keep `registration_notes.json` next to each mean. The duplicate November 27 folder outside `Imaging` lacked the processed mean when tested. Compare the overlay, scale and curves before investigating small numerical differences. The November 27 reference should rescale by about 1.364×. Check that a click on the tilt map opens a local slice and **Best frame** returns to the global peak. Check the saved correlations CSV has 193 data rows and the reports reopen. For the exact input conventions see the [user guide](README.md).

**Pass when** both matches reproduce within one slice, the visual landmarks agree and exports reopen. This is a proposed regression check for these recordings only.

### 2. Commission read-only access

- [ ] Record the installed Prairie View build, objective, rig identifier and channel. Consult the installed help topics *PrairieLink*, *Actions*, *Scripts* and *Script Command Reference*. Confirm PrairieLink64 is installed on the same PC.
- [ ] Open Prairie View. Launch `.\.venv\Scripts\plane-finder-connected.exe`. Click **Read settings**. Compare XYZ, optical zoom and µm/pixel against the displayed settings and an acquisition XML. Identify which Z device is reported. The default motor may differ from the focus device used for a stack.
- [ ] On a calibration target, compare **Import frame** and **Save TIFF** to the same displayed channel saved by Prairie View. Check asymmetric landmarks, shape, orientation and scale for both rectangular and square images. Try **Transpose square** only if needed. Save before switching to Offline, which clears the in-memory frame.
- [ ] Uncheck the imported reference to restore yesterday's file. Importing today's image selects it as the reference and would change the question being answered.
- [ ] Test a failed read, reconnection and return to Offline. A settings read is a timestamped snapshot. It does not establish the stage position at the time an earlier image was acquired.

**Pass when** readouts and images agree and failure leaves manual operation intact. If COM registration, calibration or orientation is unclear, use Offline and log the discrepancy.

### 3. Give the operator a Prairie View entry point

- [ ] In **Application Menu Extensions**, add **Find imaging plane** targeting the full path returned by `(Resolve-Path .\.venv\Scripts\plane-finder.exe).Path`. Start with Offline. The menu entry alone does not supply a scan.
- [ ] Define an **After Scan Complete/Playback** action with the same executable and arguments `--stack "<metadata>"`. Test manually from playback with a completed single-channel Z-series, including a path with spaces. Verify the correct XML appears, then select the prior reference and click **Find plane**.
- [ ] Before enabling automatic launches, add and test a Z-series-only filter or wrapper. Ignore T-series and unrelated XML, wait for complete files with a timeout, and prevent duplicate windows. Confirm behavior on the installed build. Then assign the tested action on the Misc tab for scan completion.
- [ ] To roll back, remove the scan-completion assignment and use the standalone launcher. No action is needed for ordinary offline work.

**First release target** — an operator can repeat the workflow from playback without a terminal, make a manual focus decision and save a report. A developer can reproduce it from the saved inputs.

## Development sequence after the baseline

| Priority | Deliverable | Evidence needed before advancing |
|---|---|---|
| 1 | Add reference history, explicit accept/override/rescan decisions and a report showing both recommended and chosen frame. Add a comparison against the original anchor. | Switching animal, field or channel never silently reuses the wrong reference. Reopening a report reproduces the decision. |
| 2 | Build a virtual microscope backed by saved stacks. Separate read, scan and move capabilities. Simulate offsets, reversed Z, weak peaks, stale images, incomplete files and disconnects. | Automated tests recover known planes and block ambiguous requests. Simulation never opens COM. |
| 3 | Add operator-triggered Z-series acquisition using a reviewed Prairie View preset. Verify supported commands and completion events against the installed manual. Preview range, step, device, channel and destination. | On a calibration target, verify actual positions against the emitted XML. Test cancellation, timeout, duplicate requests and recovery. A failed scan must not trigger a move. |
| 4 | Add a Z-only proposal with a dry run and a separate confirmation. Validate units, sign, device, limits and current position for each rig and objective. Use today's measured frame coordinate. | On the calibration target, compare proposed and measured endpoints within the rig's documented tolerance. Reject stale scans, relative-only TIFF coordinates, out-of-range requests and uncertain device identity. Stop on unexpected readback. |
| 5 | Acquire a fresh verification frame, compare it to the saved reference and log before/after results. Keep XY motion separately disabled pending stage-to-image calibration. | A failed verification returns control to the operator without automatic retries. Verify manual recovery and the installed rig's stop procedure before any routine use. |

Keep Offline available throughout. Treat the stage-to-image transform, scan direction and device selection as rig-specific. Never derive motor commands directly from pixel offsets or inferred tilt.

## Commissioning record

Copy this table into the rig log for each validation session. Keep data and local configuration outside the source repository.

| Item | Record |
|---|---|
| Date, operator, rig and objective | |
| Plane Finder version, Git revision or ZIP hash, Python, Prairie View build | |
| Environment freeze and report locations | |
| Test animal/target, channel, field and reference identity | |
| Expected and observed frame, scale, orientation and coordinate units | |
| Z device, direction, tested bounds and readback tolerance if commissioned | |
| Action launch, failed-read recovery and rollback results | |
| Highest validated capability, unresolved issues and next step | |
