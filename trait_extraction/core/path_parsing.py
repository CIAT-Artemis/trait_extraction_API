
def parse_full_path(full_path: str):
    """
    Parse a full_path like:
    gs://bucket/project/site/trial/season/field/loc/trait_collection/imgs/protocol/date/plot/filename

    Returns: trial, season, protocol, date, plot, filename
    """
    assert full_path.startswith("gs://")
    no_scheme = full_path[len("gs://"):]
    parts = no_scheme.split("/")

    # parts[0]=bucket, [1]=project, [2]=site, [3]=trial, [4]=season,
    # [5]=field, [6]=loc, [7]=type ('trait_collection'), [8]='imgs',
    # [9]=protocol, [10]=date, [11]=plot, [12]=filename
    trial = parts[3]
    season = parts[4]
    protocol = parts[9]
    date = parts[10]
    plot = parts[11]
    filename = parts[-1]
    return trial, season, protocol, date, plot, filename


def sanitize_for_path(s) -> str:
    """
    Make a string safe to use in a GCS path segment.
    """
    return (
        str(s)
        .replace(" ", "_")
        .replace(":", "-")
        .replace("/", "-")
        .replace("\\", "-")
    )


def derive_output_prefix(full_path: str, info: dict) -> str:
    """
    Use one image full_path + info block to derive a base gs:// output prefix.

    Result:
    gs://bucket/.../trait_collection/trait-extraction/trait_output/
        protocol/model_name/threshold/date_created_sanitized/
    """
    assert full_path.startswith("gs://")
    no_scheme = full_path[len("gs://"):]
    parts = no_scheme.split("/")
    bucket = parts[0]
    # everything up to trait_collection
    base_prefix = "/".join(parts[1:8])

    _, _, protocol, _, _, _ = parse_full_path(full_path)

    model_name_sane = sanitize_for_path(info["model_name"])
    threshold_sane = sanitize_for_path(info["confidence_threshold"])
    date_created_sane = sanitize_for_path(info["date_created"])

    return (
        f"gs://{bucket}/{base_prefix}/"
        f"trait-extraction/trait_output/"
        f"{protocol}/{model_name_sane}/{threshold_sane}/{date_created_sane}/"
    )
