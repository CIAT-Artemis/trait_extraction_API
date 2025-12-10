import json
from typing import Iterable, Tuple

import pandas as pd
import fsspec


def load_coco(coco_json_path: str) -> dict:
    """
    Load a COCO-style JSON from a local path or gs:// path.
    """
    with fsspec.open(coco_json_path, "r") as f:
        return json.load(f)


def to_dataframes(coco: dict):
    """
    Convert a COCO dict to DataFrames + info block.
    """
    df_images = pd.DataFrame(coco["images"])
    df_ann = pd.DataFrame(coco["annotations"])
    df_cat = pd.DataFrame(coco["categories"])
    info = coco["info"]
    return df_images, df_ann, df_cat, info


def load_coco_many(
    coco_paths: Iterable[str],
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict]:
    """
    Load many COCO JSON files and concatenate images/annotations.

    Skips any JSON files that are not COCO-style dicts with
    'images', 'annotations', 'categories', and 'info' keys.
    """
    coco_paths = list(coco_paths)
    if not coco_paths:
        raise ValueError("No COCO JSON files provided to load_coco_many.")

    images_list = []
    ann_list = []
    info_list = []
    df_cat_first = None

    required_keys = {"images", "annotations", "categories", "info"}

    for p in coco_paths:
        coco = load_coco(p)

        # Skip non-dict or non-COCO JSONs
        if not isinstance(coco, dict) or not required_keys.issubset(coco.keys()):
            print(f"⚠️ Skipping non-COCO JSON (missing required keys): {p}")
            continue

        df_images, df_ann, df_cat, info = to_dataframes(coco)

        df_images = df_images.copy()
        df_ann = df_ann.copy()
        df_images["source_coco"] = p
        df_ann["source_coco"] = p

        images_list.append(df_images)
        ann_list.append(df_ann)
        info_list.append(info)

        if df_cat_first is None:
            df_cat_first = df_cat

    if not images_list:
        raise ValueError("No valid COCO JSON files found in provided paths.")

    df_images_all = pd.concat(images_list, ignore_index=True)
    df_ann_all = pd.concat(ann_list, ignore_index=True)

    info0 = info_list[0]
    return df_images_all, df_ann_all, df_cat_first, info0
