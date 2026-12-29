# Field images in the circular tree

The [extractor](../../scripts/build_field_maps.py) assigns papers from the paths table to bins on the archived projection. A systematic paper ordering error could preserve every field total while putting the colors in the wrong places. To test that failure mode, the [independent check](../../scripts/check_field_maps.py) reads browser tiles, propagates cluster IDs from the upper merge pairs and compares every cell in the [committed grids](../../results/2026-11-30-all/field-maps.npz). The counts agreed across the entire catalog.

The [graphics tests](../../tests/test_multiscale_graphics.py) check all named arcs and maps, label bounds, image overlap, the PDF and the website copies. I compared the Topics and Disciplines presets at sharing-card size. The latter leaves more space between terminal branches. This choice affects the illustration only.

The [larger comparison](../../docs/images/field-maps.png) preserves common coordinates. A marker emphasizes the tiny Jacob's ladders field. Intensity is normalized within each field, so the colored areas and brightness should not be read as relative membership counts. The [table](../../README.md#broad-clusters-on-the-circular-tree) provides counts and likes.
