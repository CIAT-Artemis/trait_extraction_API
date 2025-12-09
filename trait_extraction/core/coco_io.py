
import json
import pandas as pd
import fsspec


def load_coco(coco_json_path: str) -> dict:
    """
    Load a COCO-style JSON from a local or gs:// path.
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
