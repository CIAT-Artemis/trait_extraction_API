
import pandas as pd
from shapely.geometry import Polygon
from trait_extraction.core.path_parsing import parse_full_path


def get_category_id_or_none(df_cat: pd.DataFrame, name: str):
    """
    Try to find category_id by name; return None if not found.
    """
    if df_cat.empty or "name" not in df_cat.columns:
        return None
    row = df_cat.loc[df_cat["name"] == name]
    if row.empty:
        return None
    return int(row["id"].iloc[0])


def add_path_columns(df_images: pd.DataFrame) -> pd.DataFrame:
    """
    Add trial, season, protocol, date, plot, filename columns by parsing full_path.
    Also normalizes protocol names for flowering workflow.
    """
    parsed = df_images["full_path"].apply(parse_full_path)
    df_images[["trial", "season", "protocol", "date", "plot", "filename"]] = (
        pd.DataFrame(parsed.tolist(), index=df_images.index)
    )

    # 🌼 normalize protocols here (flowering-specific)
    df_images["protocol"] = df_images["protocol"].replace(
        {
            "bruno_close_up_single_plant": "bruno_above_canopy_single_plant",
            "bruno_above_canopy_single_plant": "bruno_above_canopy_single_plant",
        }
    )

    return df_images


def _segmentation_to_polygon(segmentation):
    if not segmentation:
        return None
    coords = segmentation[0]
    if not isinstance(coords, (list, tuple)) or len(coords) < 6:
        return None
    it = iter(coords)
    points = [(x, y) for x, y in zip(it, it)]
    try:
        poly = Polygon(points)
        if not poly.is_valid or poly.is_empty:
            return None
        return poly
    except Exception:
        return None


def associate_flowers_to_plants(df_ann: pd.DataFrame, df_cat: pd.DataFrame):
    """
    Split annotations into plants + flowers, then associate Flower_open to Plant_bean
    using centroid-in-polygon logic. Robust to missing categories.
    """
    plant_cat_id = get_category_id_or_none(df_cat, "Plant_bean")
    flower_open_cat_id = get_category_id_or_none(df_cat, "Flower_open")

    # Plants
    if plant_cat_id is None:
        df_plants = df_ann.iloc[0:0].copy()
    else:
        df_plants = df_ann[df_ann["category_id"] == plant_cat_id].copy()

    # Flowers
    if flower_open_cat_id is None:
        df_flowers = df_ann.iloc[0:0].copy()
    else:
        df_flowers = df_ann[df_ann["category_id"] == flower_open_cat_id].copy()

    # If no plants or no flowers, associations are empty but we still return valid tables
    if df_plants.empty or df_flowers.empty:
        df_assoc = pd.DataFrame(
            columns=["flower_ann_id", "image_id", "plant_ann_id", "is_associated"]
        )
        return df_plants, df_flowers, df_assoc

    # Build polygons per plant (keyed by plant annotation id)
    plant_polys = {}
    for _, row in df_plants.iterrows():
        poly = _segmentation_to_polygon(row["segmentation"])
        if poly is not None:
            plant_polys[row["id"]] = (row["image_id"], poly)

    # For each flower, find containing plant (same image)
    records = []
    for _, row in df_flowers.iterrows():
        poly = _segmentation_to_polygon(row["segmentation"])
        if poly is None:
            continue
        centroid = poly.centroid
        image_id = row["image_id"]
        flower_id = row["id"]

        associated_plant_id = None
        for plant_id, (plant_image_id, plant_poly) in plant_polys.items():
            if plant_image_id != image_id:
                continue
            if plant_poly.contains(centroid):
                associated_plant_id = plant_id
                break

        records.append(
            {
                "flower_ann_id": flower_id,
                "image_id": image_id,
                "plant_ann_id": associated_plant_id,
                "is_associated": associated_plant_id is not None,
            }
        )

    df_assoc = pd.DataFrame(records)
    return df_plants, df_flowers, df_assoc


def build_plant_level(df_images, df_plants, df_assoc, info):
    """
    One row per detected plant, with:
      - n_flowers_open_associated
      - has_open_flower (bool)
      - metadata (trial/season/protocol/date/plot, etc.)
    """
    # counts per plant
    if df_assoc.empty:
        flower_counts = pd.Series(dtype="int64", name="n_flowers_open_associated")
    else:
        flower_counts = (
            df_assoc[df_assoc["is_associated"]]
            .groupby("plant_ann_id")
            .size()
            .rename("n_flowers_open_associated")
        )

    df_plants = df_plants.copy()
    if not flower_counts.empty:
        df_plants = df_plants.merge(
            flower_counts, how="left", left_on="id", right_index=True
        )
    else:
        df_plants["n_flowers_open_associated"] = 0

    if not df_plants.empty:
        df_plants["n_flowers_open_associated"] = (
            df_plants["n_flowers_open_associated"].fillna(0).astype(int)
        )
        df_plants["has_open_flower"] = df_plants["n_flowers_open_associated"] > 0
    else:
        df_plants["n_flowers_open_associated"] = pd.Series(dtype="int64")
        df_plants["has_open_flower"] = pd.Series(dtype="bool")

    df_images = add_path_columns(df_images.copy())
    df_plants = df_plants.merge(
        df_images[
            [
                "id",
                "file_name",
                "width",
                "height",
                "full_path",
                "trial",
                "season",
                "protocol",
                "date",
                "plot",
                "filename",
            ]
        ],
        how="left",
        left_on="image_id",
        right_on="id",
        suffixes=("", "_img"),
    )

    df_plants = df_plants.rename(
        columns={
            "file_name": "filename_from_images",
            "width": "img_width",
            "height": "img_height",
        }
    )

    df_plants["model_name"] = info.get("model_name")
    df_plants["confidence_threshold"] = info.get("confidence_threshold")
    df_plants["date_created"] = info.get("date_created")

    cols = [
        "image_id",
        "id",
        "filename",
        "img_width",
        "img_height",
        "full_path",
        "trial",
        "season",
        "protocol",
        "date",
        "plot",
        "n_flowers_open_associated",
        "has_open_flower",
        "model_name",
        "confidence_threshold",
        "date_created",
    ]
    if df_plants.empty:
        return pd.DataFrame(columns=[c if c != "id" else "plant_ann_id" for c in cols])

    df_plants = df_plants[cols].rename(columns={"id": "plant_ann_id"})
    return df_plants


def build_image_level(df_images, df_plant_level, df_flowers, df_assoc, info):
    """
    One row per image, with:
      - n_plants
      - n_plants_with_open_flower
      - pct_plants_with_open_flower
      - n_open_flowers_total
      - n_open_flowers_unassociated
    plus metadata.
    """
    df_images = add_path_columns(df_images.copy())
    df_images = df_images.rename(
        columns={
            "file_name": "filename",
            "width": "img_width",
            "height": "img_height",
        }
    )

    df_images["model_name"] = info.get("model_name")
    df_images["confidence_threshold"] = info.get("confidence_threshold")
    df_images["date_created"] = info.get("date_created")

    # plant counts per image
    if df_plant_level.empty:
        plant_counts = pd.DataFrame(
            columns=["image_id", "n_plants", "n_plants_with_open_flower"]
        )
    else:
        plant_counts = (
            df_plant_level.groupby("image_id")
            .agg(
                n_plants=("plant_ann_id", "count"),
                n_plants_with_open_flower=("has_open_flower", "sum"),
            )
            .reset_index()
        )

    df_img = df_images.merge(
        plant_counts, how="left", left_on="id", right_on="image_id"
    )
    df_img["n_plants"] = df_img["n_plants"].fillna(0).astype(int)
    df_img["n_plants_with_open_flower"] = (
        df_img["n_plants_with_open_flower"].fillna(0).astype(int)
    )

    df_img["pct_plants_with_open_flower"] = df_img.apply(
        lambda row: 0.0
        if row["n_plants"] == 0
        else row["n_plants_with_open_flower"] / row["n_plants"],
        axis=1,
    )

    # flower counts per image
    if df_flowers.empty:
        flower_counts = pd.Series(dtype="int64", name="n_open_flowers_total")
    else:
        flower_counts = (
            df_flowers.groupby("image_id").size().rename("n_open_flowers_total")
        )

    # unassociated flower counts per image
    if df_assoc.empty:
        unassoc_counts = pd.Series(dtype="int64", name="n_open_flowers_unassociated")
    else:
        unassoc_counts = (
            df_assoc[~df_assoc["is_associated"]]
            .groupby("image_id")
            .size()
            .rename("n_open_flowers_unassociated")
        )

    df_img = df_img.merge(
        flower_counts, how="left", left_on="id", right_index=True
    ).merge(
        unassoc_counts, how="left", left_on="id", right_index=True
    )

    df_img["n_open_flowers_total"] = df_img["n_open_flowers_total"].fillna(0).astype(
        int
    )
    df_img["n_open_flowers_unassociated"] = (
        df_img["n_open_flowers_unassociated"].fillna(0).astype(int)
    )

    df_img["image_id"] = df_img["id"]
    df_img = df_img.drop(columns=["id"])

    return df_img


def build_plot_date_level(df_plant_level, info):
    """
    One row per (trial, season, protocol, plot, date) with:
      - n_plants
      - n_plants_with_open_flower
      - pct_plants_with_open_flower
    plus metadata.
    """
    if df_plant_level.empty:
        cols = [
            "trial",
            "season",
            "protocol",
            "plot",
            "date",
            "n_plants",
            "n_plants_with_open_flower",
            "pct_plants_with_open_flower",
            "model_name",
            "confidence_threshold",
            "date_created",
        ]
        return pd.DataFrame(columns=cols)

    group_cols = ["trial", "season", "protocol", "plot", "date"]
    grouped = df_plant_level.groupby(group_cols)

    df_plot_date = grouped.agg(
        n_plants=("plant_ann_id", "count"),
        n_plants_with_open_flower=("has_open_flower", "sum"),
    ).reset_index()

    df_plot_date["pct_plants_with_open_flower"] = (
        df_plot_date["n_plants_with_open_flower"] / df_plot_date["n_plants"]
    ).fillna(0.0)

    df_plot_date["model_name"] = info.get("model_name")
    df_plot_date["confidence_threshold"] = info.get("confidence_threshold")
    df_plot_date["date_created"] = info.get("date_created")

    return df_plot_date


def build_plot_level_df50(df_plot_date, planting_date=None):
    """
    From plot-date table, compute per-plot DF50:
    - df50_date: earliest date with pct_plants_with_open_flower >= 0.5
    - df50_days: (df50_date - planting_date) in days, if planting_date provided.

    Handles dates like '2025_05_29' by normalizing '_' -> '-' first.
    """
    if df_plot_date.empty:
        return pd.DataFrame(
            columns=[
                "trial",
                "season",
                "protocol",
                "plot",
                "df50_date",
                "has_df50",
                "max_pct_plants_with_open_flower",
                "planting_date",
                "df50_days",
            ]
        )

    df = df_plot_date.copy()

    # normalize date strings: '2025_05_29' -> '2025-05-29'
    if df["date"].dtype == "object":
        df["date_str"] = df["date"].astype(str).str.replace("_", "-", regex=False)
        df["date"] = pd.to_datetime(df["date_str"], errors="coerce", format="%Y-%m-%d")
    else:
        df["date"] = pd.to_datetime(df["date"], errors="coerce")

    planting = None
    if planting_date is not None:
        planting = pd.to_datetime(str(planting_date)).date()

    records = []
    group_cols = ["trial", "season", "protocol", "plot"]
    for keys, sub in df.groupby(group_cols):
        sub = sub.sort_values("date")
        reached = sub[sub["pct_plants_with_open_flower"] >= 0.5]

        if reached.empty:
            df50_date = pd.NaT
            has_df50 = False
        else:
            df50_date = reached["date"].iloc[0]
            has_df50 = True

        record = dict(zip(group_cols, keys))
        record["df50_date"] = df50_date
        record["has_df50"] = has_df50
        record["max_pct_plants_with_open_flower"] = sub[
            "pct_plants_with_open_flower"
        ].max()

        if planting is not None and pd.notna(df50_date):
            record["planting_date"] = planting
            record["df50_days"] = (df50_date.date() - planting).days
        else:
            record["planting_date"] = planting
            record["df50_days"] = None

        records.append(record)

    df_plot = pd.DataFrame(records)
    return df_plot


# %%writefile trait_extraction/traits/flowering/workflow.py
# import pandas as pd
# from shapely.geometry import Polygon
# from trait_extraction.core.path_parsing import parse_full_path


# def get_category_id_or_none(df_cat: pd.DataFrame, name: str):
#     """
#     Try to find category_id by name; return None if not found.
#     """
#     if df_cat.empty or "name" not in df_cat.columns:
#         return None
#     row = df_cat.loc[df_cat["name"] == name]
#     if row.empty:
#         return None
#     return int(row["id"].iloc[0])


# def add_path_columns(df_images: pd.DataFrame) -> pd.DataFrame:
#     """
#     Add trial, season, protocol, date, plot, filename columns by parsing full_path.
#     Also normalizes protocol names for flowering workflow.
#     """
#     parsed = df_images["full_path"].apply(parse_full_path)
#     df_images[["trial", "season", "protocol", "date", "plot", "filename"]] = (
#         pd.DataFrame(parsed.tolist(), index=df_images.index)
#     )

#     # 🔁 normalize protocols here (flowering-specific)
#     df_images["protocol"] = df_images["protocol"].replace(
#         {
#             "bruno_close_up_single_plant": "bruno_above_canopy_single_plant",
#             "bruno_above_canopy_single_plant": "bruno_above_canopy_single_plant",
#         }
#     )

#     return df_images


# def _segmentation_to_polygon(segmentation):
#     """
#     segmentation: list of [x1, y1, x2, y2, ...] wrapped in a list for COCO.
#     Returns a shapely Polygon or None if invalid.
#     """
#     if not segmentation:
#         return None
#     coords = segmentation[0]
#     if not isinstance(coords, (list, tuple)) or len(coords) < 6:
#         return None
#     it = iter(coords)
#     points = [(x, y) for x, y in zip(it, it)]
#     try:
#         poly = Polygon(points)
#         if not poly.is_valid or poly.is_empty:
#             return None
#         return poly
#     except Exception:
#         return None


# def associate_flowers_to_plants(df_ann: pd.DataFrame, df_cat: pd.DataFrame):
#     """
#     Split annotations into plants and flowers, and associate each Flower_open
#     instance to a Plant_bean polygon whose area contains its centroid.

#     Robustness:
#       - If Plant_bean category is missing: no plants.
#       - If Flower_open category is missing: no flowers.
#       - In either case, returns empty dataframes where appropriate,
#         and an empty association table.
#     """
#     plant_cat_id = get_category_id_or_none(df_cat, "Plant_bean")
#     flower_open_cat_id = get_category_id_or_none(df_cat, "Flower_open")

#     # Plants
#     if plant_cat_id is None:
#         df_plants = df_ann.iloc[0:0].copy()
#     else:
#         df_plants = df_ann[df_ann["category_id"] == plant_cat_id].copy()

#     # Flowers
#     if flower_open_cat_id is None:
#         df_flowers = df_ann.iloc[0:0].copy()
#     else:
#         df_flowers = df_ann[df_ann["category_id"] == flower_open_cat_id].copy()

#     # If no plants or no flowers, associations are empty
#     if df_plants.empty or df_flowers.empty:
#         df_assoc = pd.DataFrame(
#             columns=["flower_ann_id", "image_id", "plant_ann_id", "is_associated"]
#         )
#         return df_plants, df_flowers, df_assoc

#     # Build polygons per plant (keyed by plant annotation id)
#     plant_polys = {}
#     for _, row in df_plants.iterrows():
#         poly = _segmentation_to_polygon(row["segmentation"])
#         if poly is not None:
#             plant_polys[row["id"]] = (row["image_id"], poly)

#     # For each flower, find containing plant (same image)
#     records = []
#     for _, row in df_flowers.iterrows():
#         poly = _segmentation_to_polygon(row["segmentation"])
#         if poly is None:
#             continue
#         centroid = poly.centroid
#         image_id = row["image_id"]
#         flower_id = row["id"]

#         associated_plant_id = None
#         for plant_id, (plant_image_id, plant_poly) in plant_polys.items():
#             if plant_image_id != image_id:
#                 continue
#             if plant_poly.contains(centroid):
#                 associated_plant_id = plant_id
#                 break

#         records.append(
#             {
#                 "flower_ann_id": flower_id,
#                 "image_id": image_id,
#                 "plant_ann_id": associated_plant_id,
#                 "is_associated": associated_plant_id is not None,
#             }
#         )

#     df_assoc = pd.DataFrame(records)
#     return df_plants, df_flowers, df_assoc


# def build_plant_level(df_images, df_plants, df_assoc, info):
#     """
#     One row per plant annotation (Plant_bean), with flower association counts
#     and metadata (including trial/season/protocol/date/plot).
#     """
#     # count flowers per plant (only associated ones)
#     if df_assoc.empty:
#         flower_counts = pd.Series(dtype="int64", name="n_flowers_open_associated")
#     else:
#         flower_counts = (
#             df_assoc[df_assoc["is_associated"]]
#             .groupby("plant_ann_id")
#             .size()
#             .rename("n_flowers_open_associated")
#         )

#     df_plants = df_plants.copy()
#     if not flower_counts.empty:
#         df_plants = df_plants.merge(
#             flower_counts, how="left", left_on="id", right_index=True
#         )
#     else:
#         df_plants["n_flowers_open_associated"] = 0

#     if not df_plants.empty:
#         df_plants["n_flowers_open_associated"] = (
#             df_plants["n_flowers_open_associated"].fillna(0).astype(int)
#         )
#         df_plants["has_open_flower"] = df_plants["n_flowers_open_associated"] > 0
#     else:
#         df_plants["n_flowers_open_associated"] = pd.Series(dtype="int64")
#         df_plants["has_open_flower"] = pd.Series(dtype="bool")

#     # attach image metadata + parsed path metadata
#     df_images = add_path_columns(df_images.copy())
#     df_plants = df_plants.merge(
#         df_images[
#             [
#                 "id",
#                 "file_name",
#                 "width",
#                 "height",
#                 "full_path",
#                 "trial",
#                 "season",
#                 "protocol",
#                 "date",
#                 "plot",
#                 "filename",
#             ]
#         ],
#         how="left",
#         left_on="image_id",
#         right_on="id",
#         suffixes=("", "_img"),
#     )

#     df_plants = df_plants.rename(
#         columns={
#             "file_name": "filename_from_images",
#             "width": "img_width",
#             "height": "img_height",
#         }
#     )

#     # model metadata
#     df_plants["model_name"] = info.get("model_name")
#     df_plants["confidence_threshold"] = info.get("confidence_threshold")
#     df_plants["date_created"] = info.get("date_created")

#     cols = [
#         "image_id",
#         "id",  # plant_ann_id
#         "filename",
#         "img_width",
#         "img_height",
#         "full_path",
#         "trial",
#         "season",
#         "protocol",
#         "date",
#         "plot",
#         "n_flowers_open_associated",
#         "has_open_flower",
#         "model_name",
#         "confidence_threshold",
#         "date_created",
#     ]
#     if df_plants.empty:
#         return pd.DataFrame(columns=[c if c != "id" else "plant_ann_id" for c in cols])

#     df_plants = df_plants[cols].rename(columns={"id": "plant_ann_id"})
#     return df_plants


# def build_image_level(df_images, df_plant_level, df_flowers, df_assoc, info):
#     """
#     Image-level summary with one row per image, even if there are no plants or flowers.
#     """
#     df_images = add_path_columns(df_images.copy())
#     df_images = df_images.rename(
#         columns={
#             "file_name": "filename",
#             "width": "img_width",
#             "height": "img_height",
#         }
#     )

#     df_images["model_name"] = info.get("model_name")
#     df_images["confidence_threshold"] = info.get("confidence_threshold")
#     df_images["date_created"] = info.get("date_created")

#     # Plant counts per image
#     if df_plant_level.empty:
#         plant_counts = pd.DataFrame(
#             columns=["image_id", "n_plants", "n_plants_with_open_flower"]
#         )
#     else:
#         plant_counts = (
#             df_plant_level.groupby("image_id")
#             .agg(
#                 n_plants=("plant_ann_id", "count"),
#                 n_plants_with_open_flower=("has_open_flower", "sum"),
#             )
#             .reset_index()
#         )

#     df_img = df_images.merge(
#         plant_counts, how="left", left_on="id", right_on="image_id"
#     )
#     df_img["n_plants"] = df_img["n_plants"].fillna(0).astype(int)
#     df_img["n_plants_with_open_flower"] = (
#         df_img["n_plants_with_open_flower"].fillna(0).astype(int)
#     )

#     df_img["pct_plants_with_open_flower"] = df_img.apply(
#         lambda row: 0.0
#         if row["n_plants"] == 0
#         else row["n_plants_with_open_flower"] / row["n_plants"],
#         axis=1,
#     )

#     # Flower totals per image
#     if df_flowers.empty:
#         flower_counts = pd.Series(dtype="int64", name="n_open_flowers_total")
#     else:
#         flower_counts = (
#             df_flowers.groupby("image_id").size().rename("n_open_flowers_total")
#         )

#     if df_assoc.empty:
#         unassoc_counts = pd.Series(dtype="int64", name="n_open_flowers_unassociated")
#     else:
#         unassoc_counts = (
#             df_assoc[~df_assoc["is_associated"]]
#             .groupby("image_id")
#             .size()
#             .rename("n_open_flowers_unassociated")
#         )

#     df_img = df_img.merge(
#         flower_counts, how="left", left_on="id", right_index=True
#     ).merge(
#         unassoc_counts, how="left", left_on="id", right_index=True
#     )

#     df_img["n_open_flowers_total"] = df_img["n_open_flowers_total"].fillna(0).astype(int)
#     df_img["n_open_flowers_unassociated"] = (
#         df_img["n_open_flowers_unassociated"].fillna(0).astype(int)
#     )

#     df_img["image_id"] = df_img["id"]
#     df_img = df_img.drop(columns=["id"])

#     return df_img


# def build_plot_date_level(df_plant_level, info):
#     """
#     Plot-date level: per (trial, season, protocol, plot, date):
#     - n_plants
#     - n_plants_with_open_flower
#     - pct_plants_with_open_flower
#     """
#     if df_plant_level.empty:
#         cols = [
#             "trial",
#             "season",
#             "protocol",
#             "plot",
#             "date",
#             "n_plants",
#             "n_plants_with_open_flower",
#             "pct_plants_with_open_flower",
#             "model_name",
#             "confidence_threshold",
#             "date_created",
#         ]
#         return pd.DataFrame(columns=cols)

#     group_cols = ["trial", "season", "protocol", "plot", "date"]
#     grouped = df_plant_level.groupby(group_cols)

#     df_plot_date = grouped.agg(
#         n_plants=("plant_ann_id", "count"),
#         n_plants_with_open_flower=("has_open_flower", "sum"),
#     ).reset_index()

#     df_plot_date["pct_plants_with_open_flower"] = (
#         df_plot_date["n_plants_with_open_flower"] / df_plot_date["n_plants"]
#     ).fillna(0.0)

#     df_plot_date["model_name"] = info.get("model_name")
#     df_plot_date["confidence_threshold"] = info.get("confidence_threshold")
#     df_plot_date["date_created"] = info.get("date_created")

#     return df_plot_date


# # def build_plot_level_df50(df_plot_date, planting_date=None):
# #     """
# #     From plot-date table, compute per-plot DF50:
# #     - df50_date: earliest date with pct_plants_with_open_flower >= 0.5
# #     - df50_days: (df50_date - planting_date) in days, if planting_date provided.
# #     """
# #     if df_plot_date.empty:
# #         return pd.DataFrame(
# #             columns=[
# #                 "trial",
# #                 "season",
# #                 "protocol",
# #                 "plot",
# #                 "df50_date",
# #                 "has_df50",
# #                 "max_pct_plants_with_open_flower",
# #                 "planting_date",
# #                 "df50_days",
# #             ]
# #         )

# #     df = df_plot_date.copy()
# #     df["date"] = pd.to_datetime(df["date"])

# #     planting = None
# #     if planting_date is not None:
# #         planting = pd.to_datetime(planting_date).date()

# #     records = []
# #     group_cols = ["trial", "season", "protocol", "plot"]
# #     for keys, sub in df.groupby(group_cols):
# #         sub = sub.sort_values("date")
# #         reached = sub[sub["pct_plants_with_open_flower"] >= 0.5]

# #         if reached.empty:
# #             df50_date = pd.NaT
# #             has_df50 = False
# #         else:
# #             df50_date = reached["date"].iloc[0]
# #             has_df50 = True

# #         record = dict(zip(group_cols, keys))
# #         record["df50_date"] = df50_date
# #         record["has_df50"] = has_df50
# #         record["max_pct_plants_with_open_flower"] = sub[
# #             "pct_plants_with_open_flower"
# #         ].max()

# #         if planting is not None and pd.notna(df50_date):
# #             record["planting_date"] = planting
# #             record["df50_days"] = (df50_date.date() - planting).days
# #         else:
# #             record["planting_date"] = planting
# #             record["df50_days"] = None

# #         records.append(record)

# #     df_plot = pd.DataFrame(records)
# #     return df_plot
