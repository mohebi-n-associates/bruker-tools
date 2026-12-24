# Plane Finder · Operator guide

**Version 0.7.0** · Prairie View and offline analysis

**Returning to the same cells?** Save a reference from the first good Suite2p run. On later days load that reference and a new Z-stack. Use the table to choose a workflow.

| Your question | What to load | Where to go |
|---|---|---|
| How do I keep a reusable first-day image and masks? | One Suite2p plane folder | [Save the first-day reference](#save-the-first-day-reference) |
| Which plane covers the most previous ROIs? | Saved reference.npz and a Z-stack | [Recover ROIs](#recover-rois-on-another-day) |
| Which acquired slice matches my earlier recording? | Reference mean and completed Z-stack | [Match a plane](#match-a-plane) |
| Do cells at opposite edges match different slices? | Same two inputs | [Explore relative tilt](#explore-relative-tilt) |
| How thick and tilted is the fluorescent layer? | Z-stack alone | [Measure the slab](#measure-the-slab) |
| How much does brightness change across the image? | Z-stack alone | [Check field uniformity](#check-field-uniformity) |
| What is a calibration TIFF and what does it measure? | Z-stack plus a uniform fluorescent reference | [Calibrate the field](#calibrate-the-field) |
| Which planes give the best coverage and detail? | Completed Z-stack | [Imaging Optimization](#optimize-an-imaging-session) |
| Does a curved surface improve the fit? | Completed Z-stack | [Compare the three previews](#simulate-leveling-and-inspect-roughness) |
| What does the red triangle mean? | Completed Z-stack | [Review flagged frames](#inspect-scan-quality-and-motion) |
| Which edge is high and did leveling help? | Stack and optional repeat | [Mechanical leveling](#level-the-preparation) |
| Has the layer changed between sessions? | Two comparable Z-stacks | [Repeat stack](#compare-a-repeat-stack) |
| Can I use the image displayed in Prairie View? | A live local PrairieLink connection on Windows | [Import a snapshot](#import-a-snapshot) |

## Start here

Use the top tabs to switch between **Plane Match**, **ROI Recovery** and **Tilt Map**. Switching preserves your results, frame and ROI selection. Tilt Map becomes available after a successful tilt fit. Click its image to inspect a frame in Plane Match, then switch back to the map at any time.

**Slab Geometry** and **Imaging Optimization** also have permanent tabs. Open Slab Geometry to analyze your first stack. Imaging Optimization becomes available after a successful fit. To add another stack, choose it in Plane Match and click **Analyze slab**, then **Optimize this stack** if needed. Each analysis keeps its own filename tab. Switching main tabs returns you to your last selection. Use the × next to a filename to close that analysis after saving. The window close button exits the entire session. Save reports and reusable references before quitting.

**Windows rig.** Choose **Applications → Plane Finder** in Prairie View. The window opens on demand. A completed scan stays on disk until you select it. Start in **Offline** mode for all saved-file workflows, including calibration.

**Lab Mac.** Double-click `Plane Finder.command`. The same analysis works without Prairie View.

![Choose Find plane for whole-image registration, Slab Geometry for one stack or ROI Recovery for previous masks.](docs/images/welcome.png)

**Follow the two input rows above.** With a stack alone, leave **Reference** empty, click **Browse…** on the second row and choose the Z-series XML. Click **Analyze slab** at the right of that row. The **Imaging Optimization** tab becomes available once the slab fit succeeds. For a return visit with a reference, fill both rows and choose **Find plane** instead.

**If the menu item is missing**, install the package following the Windows roadmap. In Prairie View, open **Tools → Actions… → Application Menu Extensions**. Add an action named **Plane Finder**, select the installed `.venv\Scripts\plane-finder.exe`, leave **Arguments** blank and save. Leave Plane Finder unassigned to scan triggers. Menu integration and physical hardware reads still need confirmation on the rig.

### Choose the right input

| File | Choose this | What Plane Finder reads |
|---|---|---|
| **ROI reference** | Saved `reference.npz` | Contains the registered image, pixel scale and masks. Also works in Find plane as an image. |
| **Reference** | A registered grayscale mean TIFF of the cells you want to revisit, or `stable_images.npz` | A single image. Multiple TIFF pages are averaged equally without motion correction. The NPZ uses `mean` and reads the pixel size from the neighboring `registration_notes.json`. |
| **Z-stack** | The completed ZSeries XML alongside its TIFFs, or one grayscale multipage TIFF | The XML provides page order and measured stage coordinates. A TIFF alone gives depth relative to its first page. Use one channel, square pixels and evenly spaced planes. |
| **Calibration TIFF** | One background-subtracted grayscale image of a homogeneous fluorescent standard | A separate measurement of the instrument's spatial response. Load it inside Slab Geometry. A tissue mean belongs in **Reference**. |

**Coordinates.** Frames start at 1. X increases to the right and Y toward the bottom. A positive Z difference means a larger Z coordinate. Check what that means on your rig. For example, frame 76 is 75 steps from the first plane. At a step of −1 µm its relative Z would be −75 µm.

**Example data.** The main worked example and screenshots use IM-1146, channel 2. The stack is the November 25 ZSeries ending in 015, with 193 planes at +1 µm spacing. The reference is the November 27 TSeries ending in 010. This deliberately pairs a later mean with an earlier stack to reproduce a known result. For a return visit, use your previous mean with today's stack. Historical stage coordinates belong only to the original acquisition.

## Save the first-day reference

Run Suite2p once on a good recording. Finish curation before saving a baseline. A region of interest (ROI) is a set of image pixels assigned to one candidate cell. Use the registered mean and masks from **the same processing run**.

1. Open **ROI Recovery → Import Suite2p…**. Select the folder containing `stat.npy` and `iscell.npy`, usually `suite2p/plane0`. A stack is optional at this stage. Only import your own trusted Suite2p output. Loading Python object arrays can execute code.
2. Check the µm/pixel and source shown beside **Save reference…**. Plane Finder checks `registration_notes.json`, then explicit pixel sizes in `ops.npy`, then Prairie View acquisition XML. If it cannot determine a unique scale, enter the **registered reference image’s** µm/pixel after any resizing. The new stack has its own calibration.
3. Check the folder name, accepted cell count, scale and overlay. The app prefers the `mean` image in `stable_images.npz`. Otherwise it reads `meanImg` from `ops.npy`. If the outlines miss the bright structures, check for a different crop, channel or Suite2p run.
4. Click **Save reference…** and choose a parent folder. Keep the timestamped folder with the animal and field records. Give each field a separate baseline.

![November 27 reference. The image and outlines share a pixel grid. The header reports 494 accepted cells and 2.2905 µm per pixel.](docs/images/roi-reference.png)

| Saved file | When to use it |
|---|---|
| **`reference.npz`** | Open this on future days. It contains the full mean, µm/pixel, accepted masks, IDs, classifier probabilities and activity summaries. It loads without pickle and does not need the source folder or time traces. |
| **`reference.ome.tif`** | Calibrated float image for **Find plane** or a separate image viewer. It contains the unmarked first-day mean. The outlines are separate in the NPZ. |
| **`cells.csv`** | Look up Suite2p row numbers, curated IDs, probabilities and the activity measure. Missing curated IDs are blank. |

**Which ID?** Suite2p rows start at zero. A curated cell ID can be reassigned during processing. For example, in the November 27 run, Suite2p row 0 corresponds to curated cell 222. The app joins `accepted_cells.npz` using `suite2p_index` and checks that its index set agrees with accepted rows. If these disagree, use matching files from one run. Avoid carrying an ID from a different session into this baseline.

## Recover ROIs on another day

**No new Suite2p run or long functional recording is required to make this prediction.** Use the same channel and an overlapping field. Capture a stack spanning the expected depth with clear anatomy on both sides.

1. Open **ROI Recovery → Open reference…** and choose the saved `reference.npz`. The main window's Reference field is independent. ROI Recovery copies the Plane Match stack and calibration when the stack field is empty. If you change stacks in Plane Match, click **Use Plane Match stack** in ROI Recovery to replace its stack and clear the old prediction. Your imported reference stays loaded.
2. Browse to the new Z-series XML or grayscale stack TIFF. Use metadata where available. For a plain TIFF enter the stack µm/pixel and signed µm/step. Check scan direction and avoid mixing physical and relative Z.
3. Choose **All cells** for a first pass, leave **Minimum r** at 0.45 and click **Predict recovery**. Read warnings under the chart.
4. Click the curve to compare neighboring frames. Click a mask in the right image to open **Inspect ROI**. Inspect several landmarks across the field. Check that neighboring bright structures have not been mistaken for the desired cells.
5. Compare your chosen ROI group with the whole-image result. Check the field on a fresh image before recording. The program sends no motor commands.

![Retrospective check of November 27 masks against the November 25 stack. Both objectives select frame 76. Turquoise outlines pass both visibility checks at the displayed depth.](docs/images/roi-results.png)

### Choose the population

| Group | Eligibility |
|---|---|
| All cells | All rows whose first `iscell.npy` column equals 1 |
| High confidence | Accepted rows with second-column classifier probability ≥0.90. This describes the original classification. |
| High activity | Positive values at or above the accepted population's 75th percentile. The app uses curated `n_events` when available, otherwise the row mean of `spks.npy`. Check the activity source above the preview. |
| Task IDs | Paste a comma-separated list from a prior behavioral analysis. You supply the task labels. |
| Manual IDs | Paste any subset of accepted IDs. Select **Suite2p row** or **Curated cell ID** before predicting. |

Both ID modes use the same scoring rule. Duplicate entries count once. Unknown IDs stop the analysis. The reference always saves all accepted cells so you can change groups later. Changing the selection or threshold clears the old result.

### Interpret a recovery curve

The line counts selected ROIs that pass both local tests at each acquired frame. **Assessed / selected** tells you how many masks had usable image support. Orange means a mask failed one or both tests at this depth. Excluded masks never enter the count. The shading marks the contiguous interval around the winner with at least 98% of its count. It is a descriptive range, not a confidence interval.

| IM-1146 reference | Assessed / selected | Global intensity winner | ROI winner |
|---|---:|---:|---:|
| November 25, run 004 | 487 / 555 | Frame 66, 292 candidates | Frame 73, 297 candidates |
| November 27, run 010 | 400 / 494 | Frame 76, 275 candidates | Frame 76, 275 candidates |

Both comparisons use the November 25 stack. The second runs backward in time to check different pixel scales. The first shows why it is useful to inspect the curve. Five more masks pass at frame 73 than at frame 66, but that small advantage alone does not establish better functional recording quality. A quiet cell can be dim, and an unrelated bright feature can pass.

### Inspect an individual ROI

Use the selector on **Inspect ROI** to switch cells. The reference crop stays fixed on the left. The right crop starts at the strongest passing local match. Click the chart to check a particular frame. The green shading shows passing samples, while the dashed line marks the correlation threshold. A high correlation can still fail the contrast test.

![Suite2p row 133 is curated cell 81. Its local peak is frame 77 and the continuous passing interval around it runs from 56 to 79.](docs/images/roi-inspect.png)

**How the calculation works**

1. Register the reference mean to the stack with the [whole-image matching algorithm](#how-the-match-is-calculated). One transform and one common crop apply across Z. Resample binary masks by nearest neighbor. Exclude masks with fewer than four resampled pixels, insufficient six-pixel margins or a featureless reference patch.
2. Add four pixels around each mask's bounding box. Use the difference of Gaussian blurs at 1 and 7 pixels to emphasize local structure. Search ±2 stack pixels in X and Y against the mean of the structural winner and its immediate neighbors. Keep a shift only when it meets Minimum r and improves correlation by at least 0.03. Hold that shift fixed at every depth. The displayed displacement is relative to global alignment in crop axes.
3. At each depth compute Pearson correlation of the filtered patches. Compute contrast on raw aligned intensities as the mean inside the mask minus the mean outside its one-pixel expansion, divided by the patch standard deviation. The surrounding region can include neighboring cells. Require correlation ≥ Minimum r and contrast ≥0.20. These are screening thresholds.
4. Choose each ROI's highest correlation among passing frames and report the continuous passing interval around that peak. **Distinct** requires r ≥0.65, at least 0.10 separation from the strongest alternative at least 5 µm away, a passing interval clear of both stack ends, and no global registration warning. **Review** indicates a less specific peak. **No pass** shows the strongest local correlation for inspection without declaring a depth.
5. Choose the acquired frame with the most passing masks. Break ties by mean local correlation across assessed masks, then by acquisition order. A one-cell selection can produce many tied depths. Use the local chart to check the recommendation.

### Compare a virtual ROI plane

![The virtual plane predicts 279 candidates versus 275 on the acquired frame. The change along X reached the search limit, so the angle is uncertain.](docs/images/roi-tilt.png)

The app searches integer center frames and up to nine evenly spaced, rounded Z changes per axis. Each axis spans ±12 frame steps or half the available depth, whichever is smaller. It rejects planes extending outside the stack. It scores each ROI at its nearest predicted frame and uses the population tie rule above. Fewer than six assessed centers or collinear centers restrict the search to flat slices.

The preview interpolates the stack at each pixel's predicted depth. The histogram shows the frame assigned at each ROI center. Counts come from the acquired profiles. A search-limit warning means the optimum could lie beyond the tested range. The virtual angle optimizes selected ROI visibility and can differ from whole-image tilt or slab orientation. It is not a mechanical setting.

### Save and audit ROI results

**Save report…** writes the population winner even if another frame is displayed. Keep the first-day NPZ separately.

| File | Contents |
|---|---|
| `Recovery.png` and `Virtual plane.png` | Overview, count curve and virtual comparison |
| `best.ome.tif` and `virtual.ome.tif` | Aligned measured and simulated crops at stack pixel size |
| `summary.json` | Input paths, scales, group, thresholds, excluded Suite2p rows, registration, recommendations and warnings |
| `frames.csv` | One-based frames, Z, candidate count and whole-image correlations |
| `rois.csv` | Both IDs, local shifts, original stack coordinates, peak, visibility interval, evidence, visibility at the chosen frame and predicted virtual frame. A missing curated ID is −1. |
| `profiles.npz` | Frame-by-ROI arrays `correlation`, `contrast` and `visible`, with column order in `suite2p_ids` |

If no masks pass, check the field and reference scale with **Find plane** before lowering the threshold. If only a small part of the population overlaps, review the excluded IDs in the JSON. For longitudinal cell identification, verify against independent images or the later recording after processing.

## Match a plane

### Load and align the images

1. Click **Browse…** beside **Reference**. Check the animal, field and channel. For the example, select the November 27 copy under `Imaging` and then `suite2p/plane0/stable_images.npz`.
2. Beside **Z-stack**, select `ZSeries-11252026-1319-015.xml`. Keep the original TIFF files beside it. Avoid the voltage recording XML.
3. Leave the calibration fields on **Auto** when the files provide physical units. Otherwise enter each image's own µm/px. For a plain stack TIFF also supply the signed µm/step. The scan XML always supplies its own Z positions.
4. Check **Estimate tilt** and click **Find plane**.

![The two input rows accept different pixel sizes. The stack step belongs to the Z-series.](docs/images/inputs.png)

### Read the result

**Start with the overlay on the right.** Trace the curved dark vessel, then check several bright cells in the center and around the edges. The reference contributes magenta and the stack contributes green. Similar intensities at the same location look gray or white. Paired colored outlines suggest a shift. Differences in brightness can also produce color.

![Both curves peak at frame 76. The middle image shows that acquired slice after alignment.](docs/images/match.png)

| Acquired frame | Stage Z (µm) | Intensity r | Structure r |
|---|---:|---:|---:|
| 75 | 2006.725 | 0.90906 | 0.85648 |
| **76** | **2007.725** | **0.90917** | **0.86003** |
| 77 | 2008.725 | 0.90689 | 0.85711 |

Frame 76 wins by only 0.00010 in intensity correlation over 75. Inspect both slices before deciding. A score of 0.909 is a correlation coefficient, not a 90.9% probability of finding the correct cell.

Click a point on the curve or drag the slider. Try frame 108. The vessel remains recognizable while the cell pattern changes. **Best frame** returns to 76.

![The dotted line and center image follow the slider. The headline retains the recommendation.](docs/images/compare.png)

### How the match is calculated

1. **Scale.** Divide reference µm/px by stack µm/px. Here, 2.29048 ÷ 1.67969 = **1.364×**. Cubic interpolation resizes the reference to the stack's grid. It changes the sampling density without creating new optical detail.
2. **Structure.** Blur each image twice with Gaussian filters at σ = 1 and 7 stack pixels. Subtract the broader blur from the narrower one. This difference of Gaussians reduces both pixel noise and broad brightness gradients.
3. **XY translation.** Test up to five filtered reference patches at the center and four offset locations. Each spans 52% of the smaller image dimensions. Skip low-texture patches. OpenCV slides each patch over every filtered slice using zero-mean normalized cross-correlation. The strongest patch match initializes the shift and depth.
4. **Common crop.** Take the overlapping rectangle and trim a safety margin of at least five pixels. The example retains 466 × 436 pixels, about 783 × 732 µm. Every frame is scored on the same crop.
5. **Rotation.** Average up to five slices around the initial peak. OpenCV's enhanced correlation coefficient algorithm (ECC) refines the shift and in-plane rotation against that filtered average. This rigid fit allows no shear. If a rotated corner crosses the interpolation margin, Plane Finder trims the affected edges and updates the ROI coordinates. It keeps the initial translation and shows a warning if the fit fails, exceeds the small-rotation limit, or leaves less than 80% of the initial overlap or fewer than 32 pixels on either axis. In this example the rotation is **−0.41°**. The exported matrix maps cropped reference coordinates into stack pixels.
6. **Score every slice.** Flatten corresponding pixels into two lists, A and B. Subtract each list's own mean to get a and b. Pearson **r = Σ(a × b) / √[Σ(a²) × Σ(b²)]**. The teal curve uses aligned intensities. The orange curve uses bandpass-filtered images. Constant images have undefined correlation. The largest finite intensity score sets **Best frame**. The structure peak initializes the tilt fit.
7. **Display.** Each panel maps its own 1st and 99.7th intensity percentiles to black and white and clips the extremes. This contrast stretch affects appearance only. Use the numerical scores to compare depths.

## Explore relative tilt

Check **Show tilted plane**. Read the cyan labels as predicted **frame numbers**. The middle image combines several depths into an oblique reconstruction. Uncheck the box to inspect an acquired slice again.

![The fitted plane crosses lower frame numbers in the upper right and higher ones in the lower left.](docs/images/tilt.png)

Click **Tilt map…** to enlarge the contour map. The fit spans approximately frames **66.8–83.3**. The stack has one micrometer per step, so this represents **16.5 µm** of Z variation across the overlap.

![The orange point marks the fitted tilt. The curve holds center depth and XY alignment fixed.](docs/images/tilt-map.png)

**Try it.** Click a cell near the 81 contour in the lower left. Plane Finder rounds the model's local frame number to the nearest acquired frame and opens it. Check the cell on nearby slices too. The map is a single plane fitted to the field, not a separate search for each cell.

![After a click near contour 81, the middle panel shows frame 81. The global recommendation stays at 76.](docs/images/local-frame.png)

### Should I adjust the holder?

Read the recommendation under the match statistics or on **Tilt map…**. The flat and tilted scores each use their own optimized center depth. The graph holds the tilted center fixed, so its value at zero can differ from the optimized flat score.

Plane Finder checks each quadrant by fitting the other three and testing the omitted region. Leave the holder unchanged if any region fails to improve, the fit reaches its slope limit, the overall score fails to improve, or a warning remains. Even four improvements can be small. Repeat the scan and check whether the target cells benefit before considering a change. The fitted angle describes relative image geometry. For physical directions, check the baseline and verified platform orientation in [Leveling](#level-the-preparation).

### How the tilt fit works

- **Search volume.** The fit requires at least seven planes, a structural peak of at least 0.30 and at least two frames on either side of that peak. It uses up to 32 neighboring planes in each direction with XY alignment fixed. It smooths the structural stack along Z with a Gaussian of σ = 1.5 frames.
- **Model.** Normalize horizontal and vertical positions to run from −0.5 to +0.5. At each pixel, the predicted frame is **center + horizontal change × x + vertical change × y**. The center can fall between frames. Linear interpolation samples the stack at fractional depth.
- **Optimization.** A bounded numerical optimizer, L-BFGS-B, first fits a flat slice and then frees both slopes. It searches a regular subset of pixels to maximize structural correlation. Each axis change is limited to 28 frames or the available span, whichever is smaller. A penalty discourages leaving the volume. A fit crossing the boundary is suppressed. Scores are reevaluated on all pixels. The displayed reconstruction samples aligned intensities without the fitting blur.
- **Physical angle.** Multiply each fitted frame change by the signed Z step. Divide the two changes by the distances between the first and last pixel centers on each axis to obtain slopes p and q. The angle is **atan(√(p² + q²))** in degrees. The range is **|ΔX| + |ΔY|**, where both terms are changes in Z.

| Result | How to read the IM-1146 example |
|---|---|
| Fitted center 75.0 | Depth predicted at the center of the tilted plane. The best single acquired slice across the entire overlap is 76. |
| Horizontal −8.94 µm, vertical +7.57 µm | Z decreases to the right and increases toward the bottom. The unrounded values give **16.50 µm** corner-to-corner and **0.88°** tilt. |
| Flat r 0.8635, tilted r 0.8719 | Improvement of about 0.0085 on smoothed structural data. Compare these two scores with each other. The main graph uses different preprocessing. |
| Orange point and curve | The sweep varies the slope along the fitted direction at a fixed center. Negative angles reverse the direction. The score at zero can differ from the independently optimized flat score. |

**Why the warning matters.** The program holds out each quadrant in turn, refits the depth model on the remaining three, and compares flat versus tilted scores in the omitted region. It warns if any gain is zero or negative, or if the slope vector changes by more than half its full-fit magnitude. For this recording the gains were +0.0050, +0.0158, −0.0010 and −0.0152 in upper-left, lower-left, upper-right and lower-right order. The two right-hand regions did not improve. Treat 0.88° as approximate. Verify the cells of interest before choosing focus.

## Measure the slab

Use this workflow with a **Z-stack alone**, including on the first visit. It asks how the fluorescent layer sits within the volume. Relative tilt asks which oblique slice matches another image. These two angles can differ.

1. Leave **Reference** empty. Select the Z-series XML or a calibrated grayscale stack.
2. Click **Analyze slab** beside the Z-stack row. The analysis runs immediately. The main window's **Estimate tilt** checkbox only affects reference matching.
3. Start with **Minimum contrast** at 100 for this example. To change it, enter a value in the file's intensity units and click **Analyze geometry**. Save first if you have loaded a calibration.

![Only the Z-stack row is filled. Slab Geometry opens without a reference.](docs/images/geometry-inputs.png)

Inspect the lower panels first. The bright band should lie within the scanned depth. The cyan lines trace the fitted midpoint. The Z axis is expanded for readability. Use the calculated angle rather than the apparent angle on screen.

![The November 25 stack gives 2.70° of apparent layer tilt, 43.8 µm of sampled depth range and 66.1 µm mean band width.](docs/images/geometry.png)

### Follow one tile from intensity to thickness

Plane Finder divides the field into **16 × 16 tiles**. In this 512 × 512 image each tile contains 32 × 32 pixels. For each Z plane it averages those pixels. It then smooths the sequence with a Gaussian along Z, using σ = min(4, (number of planes − 1) / 10) frames. Here σ is four frames.

![A real tile from IM-1146. The orange points are the first and last samples above half height. The shaded interval is the measured width.](docs/images/tile-profile.png)

| Calculation for row 9, column 9 | Worked result |
|---|---|
| Smoothed contrast | Maximum − minimum = 2552.94 − 124.59 ≈ **2428.35** intensity units. |
| Half-height threshold | Minimum + half the contrast = **1338.76** using unrounded values. This is local to the tile. |
| Boundaries | First and last sampled planes at or above that threshold occur at **32 and 82 µm** relative to the first plane. |
| Midpoint and thickness | (32 + 82) / 2 = **57 µm**. Absolute separation = **50 µm**. Count the distance between samples, not the number of included pages. |
| Residual | Observed midpoint − fitted midpoint = 57 − 64.90 = **−7.90 µm**. This tile appears blue in the residual map. |

**Minimum contrast** decides whether a tile is usable. **Half height** locates the edges of a usable tile. A tile must exceed the contrast cutoff, span at least two qualifying samples and have both ends inside the scan. Gray tiles failed these checks. The fit needs at least 16 usable tiles distributed in two dimensions. Separated peaks can be counted as one wide envelope. Check the sections when a multiple-band warning appears.

### Read the maps and sections

| Display | Algorithm and interpretation |
|---|---|
| Midpoint Z and white contours | Fit **Z = aX + bY + c** by ordinary least squares to all accepted tile centers in µm. Each tile has equal weight. Color shows the measured midpoint and white lines show the plane. The origin is the field center in XY and the first plane in Z. |
| Horizontal and vertical slopes | The two angles are atan(a) and atan(b). Multiply a by the full field width and b by its height for the signed Z changes. Here they are −20.34 µm and +35.08 µm over 860 µm per axis. |
| Fluorescence tilt | atan(√(a² + b²)) gives **2.70°**. Separate fits to the first and last half-height surfaces give 2.74° and 2.66°. Similar values support a shared gradient. |
| Sampled ΔZ vs corner ΔZ | Maximum minus minimum fitted Z at accepted tile centers gives **43.8 µm**. Adding the absolute full-field changes gives **55.4 µm** at the extreme corners. That larger number extrapolates through excluded areas. |
| Residual map and RMS | Red means higher Z than the fit predicts, blue lower. RMS = √mean(residual²) = **4.8 µm**. Look for broad patterns before interpreting individual tiles. |
| Plane R² | 1 − variance of residuals / variance of observed midpoints = **0.83**. The plane explains about 83% of midpoint variation. A constant midpoint has no variance, so the app reports n/a. |
| Band thickness | Absolute axial distance between half-height samples in each accepted tile. Labeling, attenuation, blur and multiple bands can affect it. This scan alone cannot establish the physical cut thickness. |
| XZ and YZ | Average valid normalized profiles across the middle two tile rows or columns. Each profile is scaled from its own minimum to its maximum. |
| Steepest slope | Project valid tile centers along increasing fitted Z. At 32 positions average nearby normalized profiles with Gaussian weights of σ = projected span / 30. The panel is omitted when there is no resolved slope. |

## Check field uniformity

In **Slab Geometry**, select **Field Uniformity**. Start with the map on the left. The solid box defines the center and the region outside the dashed box defines the border. The cyan cross marks the brightness centroid.

![Tissue brightness across the November 25 field. All 256 tiles contribute to brightness and 220 contribute to the width histogram.](docs/images/uniformity.png)

**What this scan shows.** The border has 12.8% of the central signal. The top is dimmer than the bottom. The fluorescent width varies less than the brightness. Since tissue composition and optics both affect signal, a dim edge alone cannot identify an illumination fault.

### How the brightness and width numbers are calculated

| Readout | Calculation |
|---|---|
| Tissue signal | In each tile use the peak minus the minimum of its smoothed Z profile. Each tile can peak at a different depth. All 256 tiles contribute, even if too dim for the thickness fit. |
| Relative map | Divide each tile's signal by the median of the central 4 × 4 tiles and multiply by 100. The reference here is 1277.61 intensity units. A zero center makes percentages undefined. |
| Border / center | Median of the 112 tiles in the outer two rings, counting each corner once. About 163.02 / 1277.61 × 100 = **12.8%**. |
| Four sides | Median percentage for the outermost two rows or columns on each side. Corners contribute to both adjacent side summaries. Top 6.2%, bottom 10.4%, left 13.8%, right 22.1%. |
| Horizontal and vertical | Median across each column or each row, respectively. Each profile point includes tiles outside the central box, so its peak can be below 100%. |
| Radial | Compute distance from the field center to each tile center. Divide the range from zero to the farthest center into ten equal bins. Plot median percentage against mean distance in each occupied bin. |
| Centroid and offset | Weight each tile center by signal × tile area. Divide weighted position sums by total weight. Here X = +4.2 µm and Y = +57.4 µm. Offset = √(X² + Y²) = **57.6 µm** using unrounded values. |
| Field CV | 100 × population standard deviation / mean of all tile signals = **80.6%**. CV describes variation, independent of the overall units. |
| Width histogram | Each accepted tile contributes one width. The orange line is the median, **67 µm**. The mean is **66.1 µm** and population SD is **7.1 µm**. The 10th and 90th percentiles are 57 and 74 µm. Width CV = 100 × SD / mean = **10.8%**. |

## Calibrate the field

**The calibration TIFF is one image of a uniform fluorescent standard.** A spatially uniform sample gives the microscope the same fluorescent material to image across the field. Variation in the recorded image can then reveal the combined response of excitation, optics and detection. Plane Finder cannot isolate laser intensity from detection efficiency.

### Prepare the TIFF

1. Use a homogeneous fluorescent reference compatible with your imaging configuration. Select an area without visible features, dust, bubbles or scratches.
2. Match the tissue scan's objective, excitation wavelength, zoom, field position, orientation, pixel dimensions, scan settings, detector channel and gain. Confirm the image is linear and unsaturated at the detector's actual bit depth.
3. If you have repeated frames of the same plane, average them before importing. Subtract a matched dark background in your imaging software. Plane Finder expects that preprocessing to be complete.
4. Save **one grayscale TIFF page** with numerical intensities intact. Avoid screen captures, color overlays and display contrast adjustments. For the example stack the expected dimensions are **512 × 512** at **1.6796875 µm/px**. Your own scan determines your required values.

### Load and check the calibration

Open **Slab Geometry** with the tissue Z-stack. After the analysis finishes, click **Load calibration TIFF…** and choose the prepared file. The **Calibration** tab becomes available. If it remains disabled, check the error message and the file requirements below.

![Synthetic calibration example. The upper metrics and brightness profiles describe the calibration image. The width histogram continues to describe the tissue.](docs/images/calibration.png)

**This calibration is simulated.** Its 82.9% border signal and 8.6% field CV demonstrate the display. They are not measurements of the lab microscope. Compare percentages across tabs because the heatmap color scales may differ.

### From one pixel field to a correction grid

![Synthetic calibration TIFF, normalized tile responses and inverse gains. The cyan square marks the same upper-left tile in both maps.](docs/images/flat-example.png)

1. Compute the **mean pixel intensity** for each of the same 256 tiles. A single calibration frame has no Z profile.
2. Take the median of the central 16 tile means. For the synthetic input it is **1984.94**. The upper-left tile mean is **1363.77**.
3. Compute each tile's **response (%) = 100 × tile mean / center median**. The upper-left response is **68.7%**. The 82.9% headline summarizes the full border, so it differs from this corner.
4. Compute **inverse gain = center median / tile mean = 100 / response (%)**. Here 1984.94 / 1363.77 = **1.455×**. A separate correction procedure multiplying this tile's background-subtracted signal by 1.455 would bring its calibration mean near the center value.
5. The profiles, side percentages, centroid and field CV use the same formulas as the tissue tab, with calibration tile means as the signal. **Save geometry…** exports the grid. Plane Finder leaves the images and matching scores unchanged.

**Before using the gain values**, check for near-zero signals, clipping and abrupt local spikes. A large multiplier also amplifies noise. A smooth calibration profile and a strongly uneven tissue profile indicate that tissue or depth effects deserve investigation. If both profiles show the same asymmetry, repeat the uniform reference measurement and check the imaging setup. Do not use tissue brightness itself as a flat-field correction.

### Why a file can be rejected

- The file must contain one grayscale page of the same pixel dimensions as the stack. If OME X or Y pixel sizes are present, the app checks them within approximately 0.1%. Verify missing metadata yourself.
- All values must be finite and every tile mean must be positive. The program rejects unsigned integers at the data type maximum. A lower-bit-depth detector can clip below that maximum, for example at 4095 inside a 16-bit TIFF.
- The app cannot verify the sample's homogeneity, optical settings, orientation or dark subtraction. Verify these independently. Save before changing **Minimum contrast**. Reanalysis clears the loaded calibration.

## Optimize an imaging session

**Start with the question you want to answer.** To revisit the same structures, use **Find plane** with a reference. To choose a new imaging depth, load only a completed stack and open **Slab Geometry → Imaging Optimization**. Wait for the maps to appear. Check the usable tile count, geometry warnings and **Scan quality** before interpreting coverage.

The worked example uses the November 25 IM-1146 Z-series 015, channel 2, with 193 planes at 1 µm spacing in an 860 × 860 µm field. At minimum contrast 100, 220 of 256 tiles pass the geometry checks. If geometry fails, check the calibration, signal range and whether the scan crosses both edges of the fluorescent band. The optimization tab requires a successful fit.

### Plan one or several planes

1. Set **Local signal** to **90%**. This asks how much of the field stays near its own peak brightness. Each usable tile counts equally, including dimmer areas.
2. Set **Planes** to **2** and click **Update**. The best single plane remains visible for comparison. Read the frame numbers and gap in the lower right. XML gives stage Z and TIFF gives signed distance from the first frame.
3. Read the map. Each color identifies the strongest selected frame at that location. Gray means no selected frame reaches threshold. White marks excluded tiles.
4. Try **80%** and update again. Check how sensitive the recommendation is to this choice. A changed setting clears the previous result until you update.

![Plane planner. The two dashed lines select frames 50 and 71. Orange tiles favor the higher Z frame.](docs/images/planner.png)

**Read the planner from left to right.** In the upper-left plot, the teal curve shows individual acquired frames. Follow the two dashed lines to frames 50 and 71. The orange and purple curves show simulations. In the upper-right map, teal tiles favor frame 50 and orange tiles favor frame 71. The orange band along the lower edge explains why a second depth adds coverage. The red marker near frame 95 is a [quality warning](#inspect-scan-quality-and-motion) outside this pair.

| Choice at 90% | Coverage | Interpretation |
|---|---:|---|
| Frame 54 | 141/220 (64.1%) | Best acquired single plane |
| Frames 50 and 71 | 214/220 (97.3%) | Stage Z 1981.725 and 2002.725 µm, separated by 21 µm |
| Tilted preview centered at 59 | 208/220 (94.5%) | Predicted coverage at the fitted slope |
| Curved preview centered at 55 | 211/220 (95.9%) | Predicted coverage with the quadratic fit |

**How coverage works.** The app uses the smoothed, baseline-subtracted tile profiles from [Measure the slab](#measure-the-slab). Each tile's peak equals one. At each frame it counts tiles at or above the chosen fraction and divides by the usable count. Combined coverage counts a tile once if any planned frame qualifies. Adding individual percentages would double-count overlap.

The app evaluates every single frame and every distinct pair. For three through eight planes it starts with the winning pair and adds the frame giving the greatest combined coverage at each step. This greedy extension can miss a better global combination. Ties favor the higher mean of each tile's strongest selected signal, then acquisition order. Even when coverage has stopped improving, the table includes the requested number of distinct frames. Compare smaller plans before spending acquisition time on extra planes. Timing, minimum spacing and focus travel limits depend on the rig.

### Simulate leveling and inspect roughness

Open **Virtual tilt**. Set **Fitted slope** to **0%** and update for a flat control. Try **50%**, then **100%** to follow the fitted layer. Negative values reverse the gradient. The control scales both slopes together, so the displayed angle equals the arctangent of the scaled gradient magnitude with the selected sign. It does not move the stage.

![Virtual tilt. The matched display range lets you compare the acquired and resliced images. Residuals and prediction errors appear below.](docs/images/virtual.png)

**Read the top row first.** Each column uses the same display limits and counts spots over the same image area. A center frame gives the depth at the middle of a simulated surface. The edges can sample other frames.

| Preview | Center frame | Tiles reaching 90% | Candidate spots |
|---|---:|---:|---:|
| Flat, acquired | 54 | 64.1% | 94 |
| Tilted, 2.70° | 59 | 94.5% | 118 |
| Curved, quadratic | 55 | 95.9% | 113 |

**Check the lower row before choosing a model.** On both maps, red means the measured midpoint is deeper in the positive Z direction than the fit, blue means the opposite and pale colors mean a small error. The maps share a color scale. The lower-right bars test prediction in areas left out of the fit. Lower is better.

Here the curved surface covers three more tiles but finds five fewer spots than the tilted surface. Its held-out error rises from **5.23 to 5.37 µm**. Use the simpler tilted model to describe this stack. For an actual single-plane acquisition, start with frame 54 and verify your landmarks. For tracking previous cells, check **ROI Recovery** against the original masks. Coverage alone cannot establish cell identity.

**Try the control.** Change **Fitted slope** to **0%**. The middle image should agree with the flat image. The curved preview uses the full quadratic fit and stays fixed. Restore **100%** for the comparison above. Both previews combine samples across depths. A holder rotation cannot reproduce a curved surface.

**How the previews work.** For each surface, the app searches integer center frames and adds the fitted offset at each tile using the signed Z step. It interpolates tile profiles to score coverage and raw pixels to render the image. Out-of-stack tiles fail coverage. Missing pixels appear white. All previews use the flat frame’s 1st and 99.8th percentiles. Differences in center depth and interpolation can affect spot counts.

**How the errors are checked.** The app divides the 16 × 16 grid into sixteen blocks of 4 × 4 tiles. It leaves each block out in turn and fits a plane and a quadratic surface to the remaining usable tiles. The quadratic adds X², XY and Y² terms. The bars show the root mean square of the held-out errors. If a fit lacks enough independent data, the curved comparison is unavailable.

### Check candidate cells and sharpness

Choose **Cell visibility**. Enter an approximate **Spot diameter** in µm and update. Check whether the circles follow the bright structures you care about. Try nearby diameters. If the circles follow vessel borders or debris, avoid using this count to choose a plane.

![Cell visibility. At 12 µm diameter, frame 60 has the most candidates and the highest detail score. The shaded region marks the fitted signal decline.](docs/images/visibility.png)

**Follow the red band through the plots.** Near frames 94–95, the upper-right density trace and lower-left detail trace both dip. The lower-right mean signal follows a smoother decline. The orange shading on that last plot marks the interval used to estimate decay. The red band marks the frames to inspect.

- **Candidate spots.** Subtract two Gaussian-blurred images, with standard deviations σ and 2σ. Here σ is diameter divided by four times µm/pixel, with a 0.7 pixel minimum. Use a common cutoff equal to the larger of zero and the 99.7th percentile of sampled filter responses. Sampling takes every fourth row and column and every max(1, floor(frame count / 40)) frames starting with the first. Keep local maxima strictly above cutoff in a square of radius 1.5σ rounded to at least one pixel. Omit that border and merge adjoining maxima. The virtual comparison excludes areas within eight σ of missing pixels from all counts.
- **Density.** Divide detections per slice by the full field area in mm². Frame 60 has 99 candidates across 0.7396 mm², or 133.9/mm². The same cell can appear on multiple slices. Avoid summing these counts as a population estimate.
- **Sharpness.** Smooth each frame with a one-pixel Gaussian and measure the standard deviation of its Laplacian. Larger values indicate stronger fine detail. Brightness and noise can influence this score.
- **Apparent attenuation.** Take the whole-frame mean at each depth and subtract the minimum of that curve. Starting at the peak, fit the natural log of the remaining signal against distance traveled until just before the first value below half height. The fit requires at least four samples and a crossing. Here frames 58–104 give about −0.0152 per µm. The acquisition direction, tissue boundaries and labeling influence this slope. It cannot isolate optical attenuation.

### Inspect scan quality and motion

A red triangle and shaded band mark acquired frames worth checking. The app keeps them in the analysis. The text below the plots gives the frame numbers and reasons. Hover over the bottom caption in Imaging Optimization for the full list.

1. In **Cell visibility**, compare the marked frames with their neighbors on the density and detail plots.
2. Switch to **Scan quality**. Follow the same red band down to the XY trace and clipping plot. For this example, compare frames 94–95 with 93 and 96 in the source stack. Check whether familiar landmarks shift, blur or fade.
3. Return to **Plane planner**. If a planned row says **Review**, inspect the source slices before using that depth. In **Plane Match** and **ROI Recovery**, the same markers appear on the frame plots. **Slab Geometry** lists flags in its caption.

Open **Scan quality**. If you know the maximum recorded detector value, enter it under **Pixel ceiling** and update. **Auto** uses the integer file type's maximum. For example, a 16-bit TIFF can store 65535 even if the instrument clips earlier. Floating-point images require an explicit limit. A zero percentage at the file limit alone cannot establish that the detector stayed linear.

![Scan quality. Check the noise and stripe curves against intensity, then inspect jumps and the clipping percentage.](docs/images/quality.png)

**In this screenshot**, all 192 consecutive XY estimates passed registration. The red band still appears because detail and spot count dipped together. The bottom-right trace shows 0% at the storage ceiling of 65535. Enter the detector ceiling and click **Update** to check clipping at a lower limit.

**What if a selected frame is flagged?** The following report uses a copy of the example stack with simulated blur added to frames 49–51. The original acquisition is unchanged.

![Simulated blur example. A red band overlaps the dashed line at 50 and the planner marks the first table row for review.](docs/images/review-example.png)

Look at the pink **50 · Review** row at lower right. Frame 50 still contributes to the pair’s 97.3% coverage. Inspect the marked range against frames 48 and 52. A high coverage score can coexist with poor detail.

| Review reason | Trigger |
|---|---|
| Detail and spot count dip | Detail below 90% of baseline and count at or below 85% of baseline, with a baseline of at least 10 spots |
| Severe detail dip | Detail below 65% of baseline even when the combined check does not trigger |
| Unusual XY step | Accepted displacement of at least 1.5 pixels and more than four times the median of at least three nearby accepted steps |

The dip checks use up to six frames on either side. For each metric, take the second-highest value on each side and use the lower of those two values. These checks need at least two neighbors on each side. Plane Match, ROI Recovery and Slab Geometry use a 12 µm spot diameter. Imaging Optimization uses the selected diameter, so flags can change. Dim signal and anatomy can also trigger review.

| Readout | Calculation and interpretation |
|---|---|
| At ceiling | Percentage of pixels at or above the selected value per frame. Review the worst frames. |
| Boundary tiles | Tiles passing contrast whose normalized signal is at least half height at either endpoint. Their bands may extend beyond the scan. |
| Noise | Subtract the one-pixel Gaussian blur. Multiply the median absolute deviation of this residual by 1.4826. Fine structures also contribute. |
| Stripe score | Compute the standard deviation of residual row means and of column means. Plot the larger value. Compare peaks with neighboring raw images. |
| Apparent motion | Subtract a four-pixel Gaussian blur, apply a Hann window and use phase correlation between consecutive images. Convert XY displacement to µm. Reject nonfinite estimates, response below 0.1 or shifts above one quarter of either image dimension. Positive X goes right and positive Y goes down. |

### Find vessel-like landmarks

Open **Landmarks**. Look for a distinctive branch or bend that is also clear in the mean projection. Confirm it in individual frames. The motion plot sums accepted XY steps along Z, starting a new track after each gap. A slow trend can arise from oblique anatomy, changing focus or accumulated registration error. There is no independent measurement of stage drift.

![Landmarks. The dark curved structure near the lower left also appears in the colored ridge overlay.](docs/images/landmarks.png)

**Trace the bend from the upper-left image to the lower-left overlay.** The bright curve in the upper-right response map follows the same dark branch. Use that bend as a landmark when comparing nearby frames. The red vertical band on the lower-right plot marks the same review range seen in **Cell visibility**.

The app averages the stack and searches for dark linear valleys at Gaussian scales of 4 and 10 µm, each at least one pixel. Sobel second derivatives form a Hessian. At each scale the score is the larger eigenvalue minus twice the absolute smaller eigenvalue, multiplied by the squared scale in pixels and clipped at zero. The map retains the larger response across scales and highlights values above the 98th percentile. Shadows, cracks and gaps in labeling can also give a response.

### Compare a repeat stack

1. Choose **Compare stack…** and select a second completed Z-series XML or grayscale stack TIFF. Use the same field, orientation, channel, image dimensions and XY pixel size. A time series lacks the required depth information.
2. For TIFF, enter the pixel size and signed Z step, or leave a value at zero to use metadata. Check the scan direction. Both stacks must pass geometry at the same contrast cutoff.
3. Inspect **Repeat stack**. Check the filename, XY shift, common tile count and maps. Check the landmarks independently before interpreting a local change.

![Simulated repeat, created by shifting the November stack five frames and adding a local bump of up to eight frames. This is a software check, not a second acquisition.](docs/images/repeat.png)

The app uses the same phase correlation checks on mean projections to estimate translation. Components below 0.05 pixel are treated as zero to avoid losing edge tiles to numerical jitter. It interpolates repeat midpoint and width at shifted original tile centers and requires at least 16 shared usable tiles. Each stack's first plane defines its own zero. The median repeat-minus-original midpoint difference is the reported ΔZ. Subtracting it reveals local changes. Width differences retain their median.

The simulation recovered a median shift of 5.5 µm and the localized bump. The median includes the bump's contribution. Rotation, distortion, altered fluorescence or a change in mounting angle can mimic deformation. This analysis supports translation only.

### Level the preparation

Choose **Slab Geometry → Imaging Optimization → Leveling**. You only need a completed Z-stack. The level shows the measured fluorescent layer. A naturally sloping layer or field curvature can give a tilt even on a level platform. For repeat imaging, compare with the baseline orientation before deciding whether to aim for zero.

![The November 25 stack before orientation calibration. The marker points toward increasing numerical Z in the image. Physical directions are withheld.](docs/images/level.png)

The center represents zero slope. The outer ring rounds the larger measured tilt up to a whole degree, with a 1° minimum. Read the numbers when comparing different displays. The example has a 2.70° tilt and 43.8 µm fitted span across usable tile centers. At the 90% signal threshold, frame 54 covers 64.1% of usable tiles. Full leveling predicts 94.5% from the virtual reslice at 100% slope, independent of the **Fitted slope** preview control. This is a simulation of fluorescence coverage.

**Calibrate orientation using a known target.** Work from above the platform with the front facing you. Use recognizable marks at known positions on an asymmetric target and a known height difference. Check the saved image itself, including any rotation or reflection.

1. Set **Image right** to the platform direction represented by moving right through the image. Do the same for **Image down**. Use perpendicular directions. The direction that structures move when translating a stage can be reversed.
2. If the axes are rotated, enter their common additional rotation in **Clockwise**. For instance, if image right points 15° clockwise from platform right and image down points 15° clockwise from front, select Right, Front and 15°. Leave zero only for aligned axes.
3. Focus on known high and low features. Set **Higher Z** to **Higher plane** if the physically higher feature has a larger numerical Z, otherwise **Lower plane**. Use the signed depth convention of the loaded file. Frame order alone cannot establish this.
4. Check **Verified** only after confirming all three directions. The marker now points to the estimated high side on the platform. Unknown or parallel axes, insufficient coverage, a weak or undefined plane fit, and geometry warnings suppress edge guidance. Changing the mapping or loading a repeat clears verification.

**How the directions work.** The top row always uses image coordinates. The app expresses the fitted Z slopes along image right and down in the selected platform basis, rotates them by the entered angle, then applies the calibrated Z sign. It takes the negative arctangent of each resulting slope to estimate the relative adjustment for right versus left and front versus back. Positive corrections raise the named edge. These are independent small-angle estimates. They do not specify screw turns or command the microscope.

**Check the result.** After a manual adjustment, acquire a fresh stack using the same field, orientation, channel, XY sampling and physical Z convention. Choose **Compare stack…** from Leveling. Confirm the filename, review the registered field and recheck orientation. Orange indicates the baseline and teal the repeat. Look for lower total tilt and higher measured coverage. Recheck the landmarks if the field changed.

![Simulated repeat with half the fitted gradient removed. The platform mapping shown is an example and has not been verified on the microscope.](docs/images/level-repeat.png)

The app refits both midpoint planes on shared usable tile centers after XY registration. It interpolates the repeat profiles onto those centers and finds the best single frame separately for each stack. This can change the baseline numbers when overlap changes. RMS measures scatter around each plane. In the simulation, tilt fell from 2.70° to 1.38° and coverage rose from 64.1% to 85.9%. Neither value is a physical follow-up measurement.

**Save report…** includes the level in `Leveling.png` and the measurements, verified mapping, warnings and signed corrections in the `leveling` section of `analysis.json`. The mapping is specific to this window and is never automatically reused in a new session.

### Save an optimization report

Click **Save report…** and select a parent directory. Open the new timestamped folder. It contains a PNG per available tab, the float TIFFs `virtual.tif`, `projection.tif` and `ridges.tif`, plus four measurement files. When the quadratic fit is available, the report also includes `quadratic.tif`.

| File | What to use |
|---|---|
| `analysis.json` | Source paths, calibration, geometry, settings, plan, spot and repeat summaries, flagged frames and reasons in `analysis.quality_flags` |
| `frames.csv` | One-based frames, calibrated Z, acquired, tilted and curved coverage fractions, `review` (1 flagged, 0 otherwise), appearance scores, clipping, XY steps, tracks and phase response |
| `tiles.csv` | Centered XY coordinates, strongest qualifying frame (0 below threshold, NaN excluded), `residual_um` and, when available, `quadratic_residual_um`, plus optional repeat changes |
| `candidates.csv` | One-based acquired frame and zero-based pixel row and column for each spot |

Keep the JSON alongside the TIFFs for scale and orientation. A field calibration TIFF does not alter these measurements. Export each setting separately if you want to compare plans.

## Import a snapshot

**Windows only · simulated screenshots.** The following screens use a simulated PrairieLink connection. Both the position and the timestamp are examples. Offline analysis needs no connection.

1. On the acquisition computer, open Prairie View and Plane Finder. Select **Connected** in the top-right mode menu. Click **Read settings** to check XYZ, zoom and pixel size. Each request connects locally and disconnects after reading. A disconnected status after a successful read is expected.

![Connected mode exposes settings and channel controls. Selecting the mode alone makes no hardware request.](docs/images/connected.png)

2. Select the displayed channel and click **Import frame**. The app copies a single frame. For a rectangular image it checks the row and column counts against the scan settings. For a square image, compare an asymmetric landmark with a saved frame. If the axes are swapped, check **Transpose square** and import again.

![The timestamped Ch2 checkbox is selected. The original file path is disabled while this snapshot is active.](docs/images/import.png)

3. To keep the snapshot, click **Save TIFF…** and choose a new filename before leaving Connected mode. The TIFF records the frame and XY calibration. Read-back motor coordinates can differ from the position of an older displayed image.
4. To compare yesterday's reference with today's stack, **uncheck the timestamped box**. Verify that the previous file is active. Browse to the completed stack on disk and click **Find plane**. Returning to Offline clears the unsaved in-memory snapshot.

## Save and verify

**Which result are you saving?** The main window exports the intensity winner even while the slider displays another slice. Record any manual override separately. The Slab Geometry tab exports the active analysis and any loaded calibration.

| Button | Output | What to inspect |
|---|---|---|
| **Save results…** | `match.png`, `correlations.csv`, `summary.json` | Both peaks, per-frame scores, XY transform, flags and tilt fit. |
| **Save results…** | `reference.ome.tif`, `best.ome.tif` | Aligned crops with calibrated pixel sizes. |
| With a tilt fit | `tilt.png`, `oblique.ome.tif`, `tilt-map.png`, `tilt-curve.csv` | Reconstruction and contours. The curve requires a resolved direction. |
| **Save geometry…** | `geometry.png`, `geometry.json`, `tiles.csv` | Fit, settings, 256 tile rows and the validity mask. Excluded widths are NaN. |
| With a usable central signal | `field.png`, `field.csv`, `field-profiles.csv` | Tissue brightness by location and profile. |
| With calibration loaded | `calibration.png`, `calibration.csv`, `calibration-profiles.csv` | Separate reference response. The `inverse_gain` column contains the correction factors. |

Choose a parent folder and open the newly timestamped results directory. Keep the original reference and the acquisition XML with the session records. JSON summaries include source paths. Check them before sharing.

### When to pause

| What you see | What to do |
|---|---|
| Weak, inconsistent or edge peak | The structural maximum is below 0.30, the two peaks differ by more than five frames, or either peak is at an endpoint. Verify field, channel and scale. Check scan direction before extending the range. |
| Translation only | The rotation fit failed or would leave the valid region. Inspect opposite edges for mismatched features. |
| Missing tilt or boundary warning | The stack lacks support for a fit, or part of the predicted plane leaves the search volume. Use acquired slices and review the Z range. |
| Too few usable tiles | Check that the scan includes both sides of the band. Change the cutoff only if intensity units warrant it. Filling the map with weak tiles can bias the fit. |
| Limited coverage or weak planar trend | The app flags fewer than 128 accepted tiles, less than 60% coverage along either axis, or a defined R² below 0.5. Inspect residuals and avoid relying on extrapolated corners. |
| Multiple bands | More than 10% of accepted tiles contain separated above-threshold samples. The reported width includes the gap. Inspect the side views. |

**Final check.** Confirm several landmarks on a fresh image in Prairie View. Plane Finder provides recommendations and read-only imports. The operator remains responsible for selecting focus and starting acquisition.
