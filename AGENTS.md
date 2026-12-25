# bruker-tools: agent guide

Tools for a Bruker two-photon microscope running Prairie View. The only tool so far is `plane-finder/`, a PyQt6 desktop app that matches a reference image to a Z-stack, estimates tilt, recovers previous-session ROIs and checks stack quality. Run the commands below from `plane-finder/`.

## Layout

Modules are in `plane-finder/src/plane_finder/`.

- `inputs.py`: Prairie View XML and TIFF reading. `match.py`: reference-to-stack matching and tilt.
- `geometry.py`, `leveling.py`, `uniformity.py`, `quality.py`, `optimization.py`: stack-only measurements.
- `reference.py`, `recovery.py`: Suite2p import, saved references, ROI visibility.
- `prairie.py`: one-shot local PrairieLink reads (Windows only).
- `gui.py`, `*_gui.py`, `*_view.py`, `theme.py`, `plot_style.py`: windows, shared plots and exported figures.
- `docs/tutorial.html` and `docs/images/`: the illustrated tutorial.

## Commands

```sh
python -m pip install -e .            # Python 3.10+; use ".[connected]" on the Windows rig
plane-finder                          # the app; --help lists the windowless options
python -m unittest discover -s tests  # set QT_QPA_PLATFORM=offscreen without a display
```

On the lab Mac the `suite2p` conda environment has the dependencies. Without installing, put `src` on the path: `PYTHONPATH=src`.

## Constraints

- The app never moves hardware, starts an acquisition or changes a microscope setting. `prairie.py` only reads state, motor position and one image. Do not add a write or motion command unless the user asks for it.
- PrairieLink COM objects stay on the worker thread, and every read disconnects when it finishes. Scan settings are compared before and after a frame read; keep that check.
- Transforms map reference pixels into the stack, X right and Y down. Z is signed, and XML input keeps the page order and stage positions. Array indices in the measurement code are zero-based.
- Input is one channel with square pixels and a uniform Z step. Reject what does not fit instead of guessing a calibration.
- Exports go to a new folder. Do not overwrite results or modify recordings.
- Suite2p files can execute code when loaded, so they are imported once from a folder the user trusts and saved as a numeric `reference.npz`. Do not load pickles anywhere else.
- Flagged frames stay in the analysis. A tilted or curved reconstruction is a visualization, not an acquired plane or a mechanical correction; keep the interface wording honest about that.
- Recordings, TIFFs and `.npy`/`.npz` files stay out of Git.

## Read before you start

| Work | Read |
| --- | --- |
| Algorithms, input rules, output files | `plane-finder/README.md` |
| Anything the operator sees | `plane-finder/TUTORIAL.md` |
| Windows, PrairieLink, planned automation | `plane-finder/WINDOWS_ROADMAP.md`; its version and test counts date from 0.4.1 |

## Done means

- The tests pass, with a new one for changed behavior. Hardware reads are tested with fakes: say that nothing was checked on the microscope unless it was.
- A visible change is updated in `README.md` and `TUTORIAL.md`, including screenshots that no longer match.
- For a release, bump `version` in `pyproject.toml`.
