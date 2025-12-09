
import fsspec


def write_csv(df, path: str):
    """
    Write a DataFrame to a CSV at a local or gs:// path.
    """
    with fsspec.open(path, "w") as f:
        df.to_csv(f, index=False)
