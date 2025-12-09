
import argparse
from trait_extraction.core.coco_io import load_coco, to_dataframes
from trait_extraction.core.gcs_io import write_csv
from trait_extraction.core.path_parsing import derive_output_prefix
from trait_extraction.traits.pods import workflow as pod_workflow


def run(coco_json_path: str):
    """
    Main pod extraction workflow:
    - load COCO
    - compute image-level and plot-level pod counts
    - write CSVs to GCS/local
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

    first_full_path = df_images["full_path"].iloc[0]
    prefix = derive_output_prefix(first_full_path, info)

    img_path = prefix + "img-level_pod-count_traitvalues.csv"
    plot_path = prefix + "plot-level_pod-count_traitvalues.csv"

    write_csv(df_img, img_path)
    write_csv(df_plot, plot_path)

    print("Wrote:", img_path)
    print("Wrote:", plot_path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--coco-json", required=True,
                        help="Path to COCO JSON (local or gs://)")
    args = parser.parse_args()
    run(args.coco_json)


if __name__ == "__main__":
    main()
