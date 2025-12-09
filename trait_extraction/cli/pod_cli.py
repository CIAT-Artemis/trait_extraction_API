import argparse
from pathlib import Path
from typing import List, Optional

from trait_extraction.core.coco_io import load_coco, to_dataframes, load_coco_many
from trait_extraction.core.gcs_io import write_csv
from trait_extraction.core.path_parsing import derive_output_prefix
from trait_extraction.traits.pods import workflow as pod_workflow


def run_single(coco_json_path: str, output_prefix: Optional[str] = None):
    """
    Run the pod workflow on a single COCO JSON file.
    """
    coco = load_coco(coco_json_path)
    df_images, df_ann, df_cat, info = to_dataframes(coco)

    df_images = pod_workflow.add_path_columns(df_images)
    pod_cat_id = pod_workflow.get_pod_category_id(df_cat)
    df_pod = pod_workflow.filter_pod_annotations(
        df_ann, pod_cat_id, info["confidence_threshold"]
    )

    df_img = pod_workflow.build_image_level(df_images, df_pod, info)
    df_plot = pod_workflow.build_plot_level(df_img, info)

    # Decide output prefix
    if output_prefix is None:
        first_full_path = df_images["full_path"].iloc[0]
        prefix = derive_output_prefix(first_full_path, info)
    else:
        prefix = output_prefix
        if not prefix.endswith("/"):
            prefix += "/"

    img_path = prefix + "img-level_pod-count_traitvalues.csv"
    plot_path = prefix + "plot-level_pod-count_traitvalues.csv"

    write_csv(df_img, img_path)
    write_csv(df_plot, plot_path)

    print("Wrote:", img_path)
    print("Wrote:", plot_path)


def run_many(coco_paths: List[str], output_prefix: Optional[str] = None):
    """
    Run the pod workflow on many COCO JSON files at once.

    Concatenates all images/annotations, then builds ONE combined image-level
    and plot-level table, and finally writes ONE pair of CSVs PER (trial, protocol)
    combination.
    """
    if not coco_paths:
        raise ValueError("No COCO JSON files provided to run_many.")

    df_images, df_ann, df_cat, info = load_coco_many(coco_paths)

    # Add path-derived columns
    df_images = pod_workflow.add_path_columns(df_images)
    pod_cat_id = pod_workflow.get_pod_category_id(df_cat)
    df_pod = pod_workflow.filter_pod_annotations(
        df_ann, pod_cat_id, info["confidence_threshold"]
    )

    # Build full image-level and plot-level tables
    df_img_full = pod_workflow.build_image_level(df_images, df_pod, info)
    df_plot_full = pod_workflow.build_plot_level(df_img_full, info)

    # Now split by (trial, protocol) for output files
    group_keys = ["trial", "protocol"]

    unique_groups = df_img_full[group_keys].drop_duplicates()
    print(f"Found {len(unique_groups)} (trial, protocol) groups to write outputs for.")

    for _, grp in unique_groups.iterrows():
        trial = grp["trial"]
        protocol = grp["protocol"]

        mask_img = (
            (df_img_full["trial"] == trial) &
            (df_img_full["protocol"] == protocol)
        )
        df_img_group = df_img_full[mask_img].copy()

        mask_plot = (
            (df_plot_full["trial"] == trial) &
            (df_plot_full["protocol"] == protocol)
        )
        df_plot_group = df_plot_full[mask_plot].copy()

        if df_img_group.empty:
            continue

        # Decide prefix for this trial-protocol
        if output_prefix is None:
            # Use GCS-style derived prefix from one image in this group
            first_full_path = df_img_group["full_path"].iloc[0]
            prefix = derive_output_prefix(first_full_path, info)
        else:
            # Local or GCS base; nest by trial/protocol
            base = output_prefix
            if not base.endswith("/"):
                base += "/"
            prefix = f"{base}{trial}/{protocol}/"

        img_path = prefix + "img-level_pod-count_traitvalues.csv"
        plot_path = prefix + "plot-level_pod-count_traitvalues.csv"

        write_csv(df_img_group, img_path)
        write_csv(df_plot_group, plot_path)

        print(f"[trial={trial}, protocol={protocol}]")
        print("  Wrote:", img_path)
        print("  Wrote:", plot_path)


def collect_coco_paths(input_dir: str, recursive: bool) -> List[str]:
    """
    Collect .json files under input_dir (optionally recursive).
    """
    p = Path(input_dir)
    if recursive:
        paths = sorted(str(x) for x in p.rglob("*.json"))
    else:
        paths = sorted(str(x) for x in p.glob("*.json"))
    return paths


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--coco-json",
        help="Path to a single COCO JSON (local or gs://).",
    )
    parser.add_argument(
        "--input-dir",
        help="Directory containing COCO JSON files (local).",
    )
    parser.add_argument(
        "--recursive",
        action="store_true",
        help="If set, search for JSON files recursively under input-dir.",
    )
    parser.add_argument(
        "--output-prefix",
        required=False,
        help="Optional base output prefix (local folder or gs:// prefix). "
             "In multi-file mode, files will be nested by trial/protocol.",
    )
    args = parser.parse_args()

    # Exactly one of coco-json or input-dir must be set
    if bool(args.coco_json) == bool(args.input_dir):
        raise SystemExit("Exactly one of --coco-json or --input-dir must be provided.")

    if args.coco_json:
        run_single(args.coco_json, args.output_prefix)
    else:
        coco_paths = collect_coco_paths(args.input_dir, args.recursive)
        if not coco_paths:
            raise SystemExit(f"No .json files found under {args.input_dir}")
        print(f"Found {len(coco_paths)} COCO JSON files under {args.input_dir}")
        run_many(coco_paths, args.output_prefix)


if __name__ == "__main__":
    main()
