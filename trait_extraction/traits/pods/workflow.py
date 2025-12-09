
import pandas as pd
from trait_extraction.core.path_parsing import parse_full_path


def get_pod_category_id(df_cat: pd.DataFrame) -> int:
    """
    Find the category_id corresponding to 'pod'.
    """
    row = df_cat.loc[df_cat["name"] == "pod"]
    if row.empty:
        raise ValueError("No 'pod' category found")
    return int(row["id"].iloc[0])


def add_path_columns(df_images: pd.DataFrame) -> pd.DataFrame:
    """
    Add trial, season, protocol, date, plot, filename columns by parsing full_path.
    """
    parsed = df_images["full_path"].apply(parse_full_path)
    df_images[["trial", "season", "protocol", "date", "plot", "filename"]] = (
        pd.DataFrame(parsed.tolist(), index=df_images.index)
    )
    return df_images


def filter_pod_annotations(df_ann, pod_cat_id, threshold):
    """
    Filter annotations to only pod category and above confidence threshold.
    """
    df = df_ann[df_ann["category_id"] == pod_cat_id].copy()
    if "score" in df.columns:
        df = df[df["score"] >= threshold].copy()
    return df


def build_image_level(df_images, df_pod, info):
    """
    Build the image-level table with counts and metadata.
    """
    counts = df_pod.groupby("image_id").size().rename("n_pods")
    df = df_images.merge(counts, how="left", left_on="id", right_index=True)
    df["n_pods"] = df["n_pods"].fillna(0).astype(int)

    df = df.rename(columns={"width": "img_width", "height": "img_height"})

    # attach metadata
    df["model_name"] = info["model_name"]
    df["confidence_threshold"] = info["confidence_threshold"]
    df["date_created"] = info["date_created"]

    cols = [
        "filename", "img_width", "img_height", "full_path",
        "trial", "season", "protocol", "date", "plot",
        "n_pods", "model_name", "confidence_threshold", "date_created",
    ]
    return df[cols].copy()


def build_plot_level(df_img, info):
    """
    Build the plot-level table with total_pods, mean_pods, n_images, plus metadata.
    """
    group_cols = ["trial", "season", "protocol", "date", "plot"]
    grouped = df_img.groupby(group_cols)["n_pods"]

    df_plot = grouped.agg(
        total_pods="sum",
        mean_pods="mean",
        n_images="count",
    ).reset_index()

    df_plot["model_name"] = info["model_name"]
    df_plot["confidence_threshold"] = info["confidence_threshold"]
    df_plot["date_created"] = info["date_created"]
    return df_plot
