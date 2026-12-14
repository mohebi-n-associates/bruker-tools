import argparse
from pathlib import Path
from .inputs import read_input
from .match import match
from .prairie import Snapshot


def analyze(reference, stack, ref_xy=None, stack_xy=None, step=None, tilt=True):
    if isinstance(reference, Snapshot):
        if reference.image is None:
            raise ValueError("Import a Prairie View image first.")
        a, p = reference.image, reference.pixel
        reference = reference.metadata()
    else:
        a, p, _ = read_input(reference, xy=ref_xy)
    b, q, d = read_input(stack, True, stack_xy, step)
    r = match(a, p, b, q, d, tilt)
    r.summary.update(
        reference=reference if isinstance(reference, dict) else str(reference),
        stack=str(stack),
        z_origin="stage" if Path(stack).suffix.lower() == ".xml" else "first plane",
    )
    return r


def connected():
    main(default_connected=True)


def main(default_connected=False):
    parser = argparse.ArgumentParser(description="Plane Finder")
    parser.add_argument(
        "--connected",
        action="store_true",
        default=default_connected,
        help="Show local PrairieLink read controls in the GUI",
    )
    parser.add_argument(
        "--geometry",
        action="store_true",
        help="Analyze only the stack with --stack and --output",
    )
    parser.add_argument(
        "--min-contrast",
        type=float,
        default=100,
        help="Minimum tile contrast for --geometry",
    )
    parser.add_argument("--calibration", help="Uniform grayscale TIFF for --geometry")
    parser.add_argument("--reference")
    parser.add_argument("--stack")
    parser.add_argument("--ref-xy", type=float)
    parser.add_argument("--stack-xy", type=float)
    parser.add_argument("--step", type=float)
    parser.add_argument("--no-tilt", action="store_true")
    parser.add_argument(
        "--output",
        type=Path,
        help="Run without a window and write a new output directory",
    )
    args = parser.parse_args()
    if args.calibration and not args.geometry:
        parser.error("--calibration requires --geometry")
    if args.geometry:
        if not args.output or not args.stack or args.connected or args.reference:
            parser.error(
                "Geometry requires --stack and --output without --connected or --reference"
            )
        from .geometry import analyze_stack, export_geometry

        r = analyze_stack(args.stack, args.stack_xy, args.step, args.min_contrast)
        if args.calibration:
            from .uniformity import add_calibration

            add_calibration(r, args.calibration)
        export_geometry(r, args.output)
        print(
            f"Tilt {r.summary['tilt_deg']:.2f}° · sampled ΔZ {r.summary['sampled_span_um']:.1f} µm",
            *r.summary["warnings"],
            sep="\n",
        )
        return
    if args.output:
        if args.connected:
            parser.error(
                "Connected mode is interactive. Use plane-finder without --connected for file reports."
            )
        from .view import export, headline, details

        if not args.reference or not args.stack:
            parser.error("Provide --reference and --stack")
        r = analyze(
            args.reference,
            args.stack,
            args.ref_xy,
            args.stack_xy,
            args.step,
            not args.no_tilt,
        )
        export(r, args.output)
        print(headline(r), details(r), *r.summary["warnings"], sep="\n")
    else:
        from .gui import launch

        launch(args, analyze)


if __name__ == "__main__":
    main()
