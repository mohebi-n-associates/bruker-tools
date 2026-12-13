# Find the same imaging plane across sessions

**Plane Finder 0.2.1 · Operator tutorial**

Use a previous recording as a reference and find the closest acquired slice in a new Z-stack. You can do the entire comparison in **Offline** mode. Plane Finder reads files and displays a recommendation. The operator controls focus and acquisition in Prairie View.

The screenshots use IM-1146’s **November 27 reference** and **November 25 stack** to reproduce a known match. For routine imaging, use the earlier reference and today's stack. The example stage coordinates belong only to that historical scan.

## 1. Load the two files

Launch **Plane Finder**. On Windows, open `.venv\Scripts\plane-finder.exe` from the installed project. On the lab Mac, open **Plane Finder.command**. Stay in **Offline**.

![Offline controls with the reference and Z-series XML loaded](docs/images/inputs.png)

1. Click **Browse…** beside **Reference**. Choose a registered mean TIFF from the same animal, field and channel. The example uses the November 27 TSeries 010 file `suite2p/plane0/stable_images.npz`. Keep `registration_notes.json` beside it. A multipage reference TIFF is averaged without motion correction.
2. Click **Browse…** beside **Z-stack**. Select the completed **ZSeries XML** alongside the original TIFFs. Avoid the voltage recording XML. A single grayscale multipage TIFF also works, but its depth is relative to the first page.
3. Leave the three fields on **Auto** when metadata is available. For an uncalibrated TIFF, enter its own µm/pixel in the corresponding row. For a stack without depth metadata, supply the signed µm/step. Different zooms are fine. Use each file's actual pixel size.
4. Leave **Estimate tilt** checked and click **Find plane**.

## 2. Check the recommended frame

![Frame 76 is the peak of both curves. The overlay compares the registered reference with the acquired slice.](docs/images/match.png)

**Start with the overlay on the right.** Follow the dark curved vessel on the left of the field, then compare the cluster of bright cells near the center. The reference is magenta and the stack is green. Shared bright structures look white or gray. Paired green and magenta edges can indicate displacement. A brightness change alone can also produce color.

Read the two curves together. Teal compares pixel intensities. Orange emphasizes local structures. In this example both peak at **frame 76 of 193** with correlations of **0.909** and **0.860**. The frame count starts at 1. Stage Z comes from that frame's XML entry.

**Before accepting a match**, check several landmarks across the field. A broad peak means neighboring slices may be almost equivalent. If the strongest match lies at an endpoint, check the scan direction and whether the scan covered the intended depth. If the peaks disagree or the overlay looks unrelated, recheck the animal, field, channel and calibration.

## 3. Compare other slices

Click the curve or drag the bottom slider. First inspect frames 75 and 77. Then try frame 108 to see a larger mismatch.

![The vertical marker and middle panel show frame 108 while the recommendation stays at frame 76](docs/images/compare.png)

The **headline** keeps the recommendation. The **vertical marker and middle image title** show the slice under review. In frame 108 the vessel is still visible, but the cellular pattern has changed. Click **Best frame** to return to 76.

## 4. Read the tilt and depth range

Check **Show tilted plane** at the bottom. The cyan contours label the predicted **frame numbers** across the reference. The middle panel now combines information from multiple depths. Uncheck the box or click **Best frame** to return to an acquired slice.

![Tilted reconstruction and cyan depth contours across the common field](docs/images/tilt.png)

| Readout | What it means in this example |
|---|---|
| Rotation −0.41° | In-plane alignment of the two images. |
| Tilt 0.88° | Estimated inclination of the matching plane through the volume. |
| Left → right −8.9 µm | Fitted Z decreases toward the right. |
| Top → bottom +7.6 µm | Fitted Z increases toward the bottom. |
| ΔZ 16.5 µm | Estimated difference between the upper-right and lower-left extremes across the 783 × 732 µm overlap. |
| Center 75.0 | Fitted frame at the center. The best single acquired slice for the whole field is still 76. |

**“Tilt sensitive to region”** means the estimate changed when parts of the field were left out or the fit did not improve consistently. Treat the angle and depth range as approximate. Inspect the cells you need to follow. A single focus adjustment cannot remove a depth gradient.

### Explore the best plane for a particular cell

Click **Tilt map…** next to **Show tilted plane**. The larger view shows which Z frame the fitted plane predicts at each location. The upper right is near frame 67 and the lower left near frame 83. The best single frame for the whole image remains 76.

![Interactive tilt map with numbered Z contours and structural correlation versus angle](docs/images/tilt-map.png)

**Click a cell on the map.** Plane Finder closes the map and shows the nearest acquired frame in the main window. For example, clicking near the 81 contour in the lower left brings up frame 81. Compare neighboring slices to check that cell, then click **Best frame** to return to the overall recommendation. Press **Esc** to close the map without selecting a slice.

The orange dot shows the fitted angle. The curve changes only the slope along the fitted direction, holding the center depth and XY alignment fixed. Zero means a flat slice at that center depth. Negative angles reverse the slope. These are smoothed structural correlations. The contour values come from one fitted plane across the field, so individual cells can differ.

## 5. Save and verify

Click **Save results…** and choose a destination. Open the new `PlaneFinder-YYYYMMDD-HHMMSS` folder.

- **match.png** shows the recommended slice and curves. **correlations.csv** lists each plane. **summary.json** records the transforms, warnings and input paths.
- **reference.ome.tif** and **best.ome.tif** are aligned crops. A successful tilt fit also produces **tilt.png** and **oblique.ome.tif**. **tilt-map.png** preserves the numbered map. **tilt-curve.csv** contains the angle sweep when the direction is resolved.

**Saving exports the intensity peak even if you are viewing a different frame.** Record any manual choice in the session notes. On the rig, verify the selected plane against a fresh Prairie View image before recording. Keep the original reference for future comparison.

## Optional · Import a Prairie View reference on Windows

**Simulated connection screens.** These are Plane Finder controls rendered on the Mac with a simulated Windows connection state. The sample readout below is synthetic. Hardware communication still needs verification on the acquisition PC.

1. On the PC running Prairie View with the connected extra installed, select **Connected** or launch `plane-finder-connected.exe`. Click **Read settings** and compare the displayed values with Prairie View. Each read disconnects afterward.

![Simulated Connected mode before a read, showing channel and import controls](docs/images/connected.png)

2. To save a reference for a future visit, select the active channel and click **Import frame**. Check the orientation against a known saved image. For a square frame with swapped axes, check **Transpose square** and import again.

![Simulated Ch2 import with the timestamped reference selected and the previous file disabled](docs/images/import.png)

3. **Use Ch2 at 10:20:00** in this example means the imported frame has replaced the file as the active reference. Click **Save TIFF…** before returning to Offline, which clears the in-memory frame.
4. To match **yesterday's reference against today's stack**, uncheck the timestamped box and confirm the original file is active. Select the completed Z-series XML from disk. Continue with **Find plane**.

If PrairieLink is unavailable, use the saved-file workflow in step 1. The current version does not acquire stacks or move the stage.
