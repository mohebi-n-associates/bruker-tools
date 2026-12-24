# Plane Finder

[Operator guide with screenshots and worked calculations](TUTORIAL.md)

[Windows roadmap and commissioning checklist](WINDOWS_ROADMAP.md)

Match a reference image to a two-photon Z-stack on the same tissue. Choose
**Offline** for saved files or **Connected** for read-only local PrairieLink
imports. Neither mode moves hardware, starts acquisitions or changes settings.

## ROI Recovery in 0.7.0

Choose **ROI Recovery → Import Suite2p…** on a trusted plane folder and
**Save reference…** once. The [first-day guide](TUTORIAL.md#save-the-first-day-reference)
covers calibration, file choices and cell IDs. On later days open the saved
`reference.npz` and a completed stack. Predict visibility across all accepted
cells or a selected group, inspect masks and compare acquired and virtual
planes. No new functional recording is required for the estimate. Confirm
cell identity independently. See the [worked example](TUTORIAL.md#recover-rois-on-another-day).

## Imaging Optimization

Select a completed Z-stack in **Plane Match**, open **Slab Geometry** and
choose **Optimize this stack**. You can switch between the five main tabs
without losing your results. Use **ROI Recovery** for previous masks and
**Imaging Optimization** for stack-only measurements.

- **Plane planner** selects one to eight acquired frames for fluorescence
  coverage. Check any row marked **Review** before relying on that depth.
- **[Virtual tilt](TUTORIAL.md#simulate-leveling-and-inspect-roughness)**
  compares the best acquired frame with tilted and curved reconstructions.
  Compare tile coverage, candidate spots in the common area and held-out
  errors. The curved preview combines depths. A holder rotation cannot
  reproduce it.
- **[Scan quality](TUTORIAL.md#inspect-scan-quality-and-motion)** and **Cell
  visibility** help investigate red markers for abrupt detail loss, fewer
  spots or unusual XY steps. Flagged frames remain in the analysis.
- **[Leveling](TUTORIAL.md#level-the-preparation)** compares measurements on
  shared tiles before and after an adjustment. Verify image axes and Z sign
  on the rig before using relative edge adjustments. The fitted layer can
  differ from the physical mounting surface.

**[Save report…](TUTORIAL.md#save-an-optimization-report)** exports plots,
TIFFs and tables, including the curved reconstruction when available,
a per-frame review indicator and reasons for each flag. See the
[worked example](TUTORIAL.md#optimize-an-imaging-session).

## Run

On this lab Mac, double-click **Plane Finder.command**. It looks for a local
`.venv`, the existing Anaconda `suite2p` environment, then system Python.

For a fresh environment with Python 3.10 or newer, run these commands in
`plane-finder/` and activate the environment before installing.

```sh
python -m venv .venv
# macOS or Linux
source .venv/bin/activate
# Windows PowerShell users run .\.venv\Scripts\Activate.ps1 instead
python -m pip install -e .
plane-finder
```

1. Choose yesterday's grayscale mean TIFF. A multipage reference is averaged
   without motion correction. Prefer a registered mean. The lab pipeline's
   `suite2p/plane0/stable_images.npz` is also supported with pixel size from
   adjacent `registration_notes.json`. This uses the stable segment mean.
2. Choose today's **ZSeries XML** with its original sibling TIFFs. This preserves
   signed stage positions and XML page order. Alternatively choose a single
   grayscale multipage TIFF with one plane per page. TIFF Z is relative to page 1.
3. For files lacking OME calibration, enter µm/pixel and the signed stack step
   in µm. Manual XY fields override metadata. The XML always supplies stage Z.
   Use one channel, square pixels, a uniform Z step and comparable orientation.
4. Click **Find plane**. Click the graph or move the slider to review individual
   planes. **Best frame** returns to the intensity peak. **Show tilted plane**
   displays a reconstructed slice with fitted frame numbers on the reference.
   The reference is magenta and the stack green. Each image is contrast stretched
   for display only.
   Click **Tilt map…** to see the larger numbered contours alongside the
   angle sweep at fixed center depth. Click the map to inspect the nearest
   recorded plane at that location. **Best frame** restores the global peak.
5. **Save results** creates a timestamped folder with a graph and comparison
   PNG, per-frame CSV, JSON fit details, and calibrated float OME-TIFFs of the
   common reference crop and aligned best frame. Tilt adds a reconstruction PNG, oblique TIFF, `tilt-map.png` and, when the direction is resolved, `tilt-curve.csv`.
   JSON includes input paths. Review before sharing.

## Slab Geometry · Z-stack only

Open the **Slab Geometry** tab with a completed Z-stack selected, or choose one
when prompted. No reference or PrairieLink connection is needed. Use **Analyze
geometry** again after changing the contrast threshold. To add a stack, choose
it in Plane Match and click **Analyze slab**. **Optimize this stack** opens its
analysis under **Imaging Optimization**. Switching tabs preserves your work.

```sh
plane-finder --geometry --stack ZSeries.xml --output geometry-report
plane-finder --geometry --stack stack.tif --stack-xy 1.68 --step -1 --min-contrast 100 --output geometry-reverse
```

The algorithm divides the image into 16 × 16 tiles. Each mean intensity profile
is Gaussian smoothed along Z with σ = min(4, (number of planes − 1)/10) frames.
Contrast is the smoothed maximum minus minimum. Tiles must exceed the selected
contrast (default 100 native intensity units). The first and last planes at or
above half the local range define the fluorescent band. Exclude single-plane bands
and bands touching either stack end. At least 16 valid tiles spanning two axes
are required. Separated bands in a tile count as one envelope. Check the
multiple-band diagnostic before interpreting thickness.

Fit an unweighted least-squares plane to the band midpoints in µm, with X to
the right, Y down and signed Z relative to the first plane. The slope magnitude
gives the tangent of the tilt. The band thickness is the absolute axial distance
between half-maximum planes. Sampled ΔZ spans the fitted values at valid tile
centers. Corner ΔZ extrapolates across the full calibrated field. R² is undefined
when all midpoints are identical. Residuals are measured minus fitted midpoint.
The two central tile strips produce the XZ/YZ profiles. The third section pools
normalized profiles along the plane gradient using Gaussian weights. The
direction is omitted when the fitted slope is zero.

**Save geometry…** writes a new folder with `geometry.png`, `geometry.json`
and `tiles.csv`. Tile coordinates are centered on the field. Excluded
measurements are NaN. Fluorophore distribution, optical attenuation, gain
changes and field curvature can affect this estimate. It is independent of
the reference-to-stack tilt fit and cannot determine a mechanical correction.

## Field Uniformity and calibration

Select **Field Uniformity** in the Slab Geometry dialog. The same geometry
export includes `field.png`, `field.csv`, `field-profiles.csv`, and field and
thickness metrics in `geometry.json`. If median central contrast is zero,
relative brightness is undefined and the field files are omitted.

- Tissue signal is smoothed maximum minus minimum over Z for all 256 tiles.
  Percentages use the median of the central 4 × 4 tiles as 100%. Border median
  uses the outer two rings once each. Side medians include their corners.
- Horizontal and vertical profiles are column and row medians. The radial
  profile uses ten equal-width bins from zero to the furthest tile center,
  reporting mean radius and median signal for each occupied bin. Centroid
  weights are signal times tile area. Positive X points right and Y down.
- CV is population SD divided by the mean, expressed as a percentage.
  Width statistics use only the tiles accepted by Slab Geometry.

**Load calibration TIFF…** adds a separate response map for a single
background-subtracted homogeneous sample image. Use the same settings and
orientation. Image dimensions must match, as must OME pixel sizes when present.
Each tile must have a positive mean. Check for clipping at the detector's true
bit depth. This view characterizes combined optical response. It leaves tissue
and matched-plane measurements unchanged.

```sh
plane-finder --geometry --stack ZSeries.xml --calibration flat.ome.tif --output field-report
```

The optional `calibration.png`, `calibration-profiles.csv` and `calibration.csv`
use tile means in place of tissue contrast. The latter lists a coarse
inverse gain (central median divided by tile mean). Inspect for near-zero
signals and artifacts before any independent correction.

## Connected mode on Windows

On the acquisition PC with 64-bit PrairieLink registered and Prairie View running,
install the optional Windows dependency in the active environment.

```powershell
python -m pip install -e ".[connected]"
plane-finder-connected
```

The regular launcher opens Offline. Use the mode selector or
`plane-finder --connected` to show the same read controls. Selecting a mode
alone makes no COM calls. For each button click the worker connects locally
with `PrairieLink64.Application`, reads the requested data and disconnects.
The display shows the last read time, default motor XYZ values in Prairie View
coordinates, optical zoom and pixel calibration. It is not a live position feed.

- **Read settings** leaves the reference unchanged.
- **Import frame** reads one displayed channel using GetImage and selects it as
  the reference. Choose the active channel before importing (default Ch2).
  Verify the display matches current acquisition settings. Motor positions
  are read separately and may differ from the location of a previously
  acquired frame. Verify orientation against an asymmetric saved frame before
  relying on a match. Rectangular arrays are oriented from the reported scan
  dimensions. Use **Transpose square** before import if square images have
  swapped axes on this installation.
- **Save TIFF** writes a new calibrated grayscale OME-TIFF. Use it as a
  reference on a later day. Save before switching to Offline, which clears the
  in-memory snapshot. Uncheck the imported reference to reuse the file input.
- Supply a completed Z-stack from disk in either mode. The current frame
  cannot substitute for the full stack. For the prior day's reference plus
  today's stack, keep the saved reference and pass the Z-series XML.

The COM adapter has been tested with a simulated interface only. Confirm the
readouts, image orientation and pixel scale on the rig before routine use.

## Add Plane Finder to the Prairie View Applications menu

On the Windows acquisition PC, install Plane Finder first. In PowerShell, from the installed project directory, copy the full executable path printed by this command.

```powershell
(Resolve-Path .\.venv\Scripts\plane-finder.exe).Path
```

1. In Prairie View, open **Tools → Actions…** and select **Application Menu Extensions**.
2. Add an **Action** with the following fields.

| Field | Value |
|---|---|
| Name | Plane Finder |
| Filename | Paste the full path to `plane-finder.exe` |
| Arguments | Leave blank |

3. Save the action. Leave the **Misc** scan triggers unchanged. If an earlier setup assigned Plane Finder to **After Scan Complete/Playback**, clear only that Plane Finder assignment. Preserve unrelated actions.
4. Choose **Applications → Plane Finder**. Confirm one separate window opens in Offline mode. Select the reference and completed Z-series XML manually. Switch to **Connected** inside the app only when you want PrairieLink reads.
5. Close Plane Finder. Confirm it stays closed when the next routine scan finishes. To remove the menu entry, delete only the Plane Finder menu action.

The menu passes no scan path and makes no microscope calls. If the project moves, update **Filename** to the new executable path. This setup follows the local Prairie View manual sections *Tools Menu*, *Actions* and *Applications Menu*. It still needs verification on the rig.

## Optional command-line usage

Pass one or both input paths to prefill the GUI. Add `--output` for headless
analysis into a **new** directory. Use `--no-tilt` for flat matching only.

```sh
plane-finder --reference mean.tif --ref-xy 2.29048 --stack ZSeries.xml --output results
plane-finder --reference mean.tif --ref-xy 1.68 --stack scan.tif --stack-xy 1.68 --step 1
```

## Interpreting results

- Frames are one-based. The graph compares the same cropped overlap at each
  depth. The intensity curve uses Pearson correlation. The structure curve
  subtracts Gaussian blurs with σ of 1 and 7 stack pixels before correlation.
- Reference pixel size divided by stack pixel size sets the resampling factor.
  Template matching estimates translation. ECC refines a small rigid rotation
  from neighboring planes. The JSON matrix maps scaled reference crop pixels
  to stack pixels, X right and Y down. Positive rotation is clockwise in this
  mapping. Large rotations, reflections and small overlaps can defeat the fit.
- Tilt uses the same XY transform, Gaussian smoothing along Z (σ 1.5 frames)
  and linear interpolation. It maximizes structural correlation over a planar
  depth field locally around the structural peak (up to 32 frames either side).
  Compare flat_r and tilted_r with each other, separately from the raw curves.
- Signed ΔX and ΔY in the JSON are **changes in Z** across the crop from left
  to right and top to bottom. Their absolute values sum to the maximum corner
  difference ΔZ. Tilt is atan of the magnitude of the two physical slopes.
  These estimates depend on the common crop and stage calibration.
- With tilt enabled, each quadrant is held out in turn during the depth fit
  with XY alignment fixed. A nonpositive gain or a slope vector change above
  50% triggers a sensitivity warning. The order is upper left, lower left,
  upper right, lower right. These are diagnostics, not confidence intervals.
  Inspect the overlay before interpreting a peak. Relative tissue tilt cannot
  establish the mechanical angle of the microscope.
- Plane Finder loads the stack into memory. Use uncompressed grayscale files
  or install imagecodecs for TIFF compression codecs as needed.

## Development

After installation, run `python -m unittest discover -s tests -v`.
Synthetic tests exercise known plane, scale, rotation, tilt, reversed Z,
metadata validation and export. Do not commit acquisition data.

### Build the offline operator guide

Run this in `plane-finder/` with Pandoc 3 installed. The HTML embeds the
screenshots and opens locally without a server.

```sh
pandoc -f gfm+implicit_figures -t html5 --standalone --embed-resources --toc --toc-depth=2 --template=docs/tutorial.html TUTORIAL.md -o "Plane Finder Tutorial.html"
```
