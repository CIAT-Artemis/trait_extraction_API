import argparse
from pathlib import Path

from trait_extraction.core.coco_io import load_coco_many
from trait_extraction.core.gcs_io import write_csv
from trait_extraction.core.path_parsing import derive_output_prefix
from trait_extraction.traits.flowering import workflow as flw


def run_many(input_dir: str, output_prefix: str | None = None, planting_date: str | None = None):
    """
    Flowering extraction workflow.
    """
    input_path = Path(input_dir)
    coco_paths = sorted(str(p) for p in input_path.rglob("*.json"))

    if not coco_paths:
        print(f"No JSON files found under {input_dir}")
        return

    print(f"Found {len(coco_paths)} JSON files under {input_dir}")

    df_images, df_ann, df_cat, info = load_coco_many(coco_paths)

    df_plants, df_flowers, df_assoc = flw.associate_flowers_to_plants(df_ann, df_cat)
    df_plant_level = flw.build_plant_level(df_images, df_plants, df_assoc, info)
    df_image_level = flw.build_image_level(df_images, df_plant_level, df_flowers, df_assoc, info)
    df_plot_date = flw.build_plot_date_level(df_plant_level, info)
    df_plot_df50 = flw.build_plot_level_df50(df_plot_date, planting_date=planting_date)

    if df_plant_level.empty:
        print("⚠️ No plants detected; nothing to write.")
        return

    group_cols = ["trial", "protocol"]
    groups = df_plant_level[group_cols].drop_duplicates()

    print(f"Found {len(groups)} (trial, protocol) groups.")

    for _, row in groups.iterrows():
        trial = row["trial"]
        protocol = row["protocol"]
        print(f"[trial={trial}, protocol={protocol}]")

        mask_tp = (df_plant_level["trial"] == trial) & (df_plant_level["protocol"] == protocol)
        df_plants_tp = df_plant_level[mask_tp].copy()

        mask_img = (df_image_level["trial"] == trial) & (df_image_level["protocol"] == protocol)
        df_image_tp = df_image_level[mask_img].copy()

        mask_plot_date = (df_plot_date["trial"] == trial) & (df_plot_date["protocol"] == protocol)
        df_plot_date_tp = df_plot_date[mask_plot_date].copy()

        mask_df50 = (df_plot_df50["trial"] == trial) & (df_plot_df50["protocol"] == protocol)
        df_plot_df50_tp = df_plot_df50[mask_df50].copy()

        if output_prefix:
            base = Path(output_prefix) / trial / protocol
            base_str = str(base) + "/"
        else:
            first_full_path = df_plants_tp["full_path"].iloc[0]
            base_str = derive_output_prefix(first_full_path, info)

        write_csv(df_plants_tp, base_str + "plant-level_flowering_traitvalues.csv")
        write_csv(df_image_tp, base_str + "image-level_flowering_traitvalues.csv")
        write_csv(df_plot_date_tp, base_str + "plot-date-level_flowering_traitvalues.csv")
        write_csv(df_plot_df50_tp, base_str + "plot-level_df50_flowering_traitvalues.csv")

        print("  ✔ wrote all CSVs.")


def main():
    parser = argparse.ArgumentParser(description="Flowering trait extraction workflow")
    parser.add_argument("--input-dir", required=True)
    parser.add_argument("--output-prefix", default=None)
    parser.add_argument("--planting-date", default=None)
    args = parser.parse_args()

    run_many(args.input_dir, args.output_prefix, args.planting_date)


if __name__ == "__main__":
    main()
