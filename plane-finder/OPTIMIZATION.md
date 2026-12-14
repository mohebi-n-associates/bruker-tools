# Plane Finder 0.5.0 implementation plan

Keep all analysis on demand under Slab Geometry. Reuse its signed depth calibration,
tile mask and fitted plane. Preserve the existing matching and PrairieLink paths.

1. Plan one to eight acquired planes. Exhaustively score pairs, then add planes by
   marginal coverage. Compare horizontal and fitted virtual slices at equal thresholds.
2. Measure residual roughness, compare planar and quadratic predictions on held-out
   regions, and inspect both reconstructed and acquired images.
3. Profile candidate cell visibility, density, detail and apparent signal decay.
   Display detections and vessel-like landmarks for visual review.
4. Screen for clipping, noise, striping, truncated profiles and apparent XY motion
   through Z. Compare repeat stacks after translation and global depth alignment.
5. Export settings, calibrated measurements, maps and figures. Check synthetic
   ground truth, reversed scans, invalid inputs and the November 25 stack. Capture
   the GUI and update the operator guide before merging.

These are descriptive imaging measurements. Validate biological interpretations
independently. No hardware commands or automatic acquisition changes.
