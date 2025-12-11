from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List, Optional

from trait_extraction.core.coco_io import load_coco_many
from trait_extraction.core.gcs_io import write_csv
from trait_extraction.core.path_parsing import derive_output_prefix
from trait_extraction.traits.flowering import workflow as flw
from trait_extraction.traits.pods import workflow as pod_workflow

app = FastAPI()


class FloweringRequest(BaseModel):
    coco_json_paths: List[str]
    output_prefix: Optional[str] = None
    planting_date: Optional[str] = None


class PodRequest(BaseModel):
    coco_json_paths: List[str]
    output_prefix: Optional[str] = None


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.post("/extract/flowering")
async def extract_flowering(request: FloweringRequest):
    """Extract flowering traits from COCO JSON files."""
    try:
        if not request.coco_json_paths:
            raise HTTPException(status_code=400, detail="No COCO JSON paths provided")

        df_images, df_ann, df_cat, info = load_coco_many(request.coco_json_paths)

        df_plants, df_flowers, df_assoc = flw.associate_flowers_to_plants(df_ann, df_cat)
        df_plant_level = flw.build_plant_level(df_images, df_plants, df_assoc, info)
        df_image_level = flw.build_image_level(df_images, df_plant_level, df_flowers, df_assoc, info)
        df_plot_date = flw.build_plot_date_level(df_plant_level, info)
        df_plot_df50 = flw.build_plot_level_df50(df_plot_date, planting_date=request.planting_date)

        if df_plant_level.empty:
            return {
                "status": "success",
                "message": "No plants detected",
                "outputs": []
            }

        group_cols = ["trial", "protocol"]
        groups = df_plant_level[group_cols].drop_duplicates()
        outputs = []

        for _, row in groups.iterrows():
            trial = row["trial"]
            protocol = row["protocol"]

            mask_tp = (df_plant_level["trial"] == trial) & (df_plant_level["protocol"] == protocol)
            df_plants_tp = df_plant_level[mask_tp].copy()

            mask_img = (df_image_level["trial"] == trial) & (df_image_level["protocol"] == protocol)
            df_image_tp = df_image_level[mask_img].copy()

            mask_plot_date = (df_plot_date["trial"] == trial) & (df_plot_date["protocol"] == protocol)
            df_plot_date_tp = df_plot_date[mask_plot_date].copy()

            mask_df50 = (df_plot_df50["trial"] == trial) & (df_plot_df50["protocol"] == protocol)
            df_plot_df50_tp = df_plot_df50[mask_df50].copy()

            if request.output_prefix:
                base = f"{request.output_prefix}/{trial}/{protocol}/"
            else:
                first_full_path = df_plants_tp["full_path"].iloc[0]
                base = derive_output_prefix(first_full_path, info)

            outputs.append({
                "trial": trial,
                "protocol": protocol,
                "plant_level": base + "plant-level_flowering_traitvalues.csv",
                "image_level": base + "image-level_flowering_traitvalues.csv",
                "plot_date_level": base + "plot-date-level_flowering_traitvalues.csv",
                "plot_df50_level": base + "plot-level_df50_flowering_traitvalues.csv"
            })

            write_csv(df_plants_tp, base + "plant-level_flowering_traitvalues.csv")
            write_csv(df_image_tp, base + "image-level_flowering_traitvalues.csv")
            write_csv(df_plot_date_tp, base + "plot-date-level_flowering_traitvalues.csv")
            write_csv(df_plot_df50_tp, base + "plot-level_df50_flowering_traitvalues.csv")

        return {
            "status": "success",
            "outputs": outputs
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/extract/pods")
async def extract_pods(request: PodRequest):
    """Extract pod count traits from COCO JSON files."""
    try:
        if not request.coco_json_paths:
            raise HTTPException(status_code=400, detail="No COCO JSON paths provided")

        df_images, df_ann, df_cat, info = load_coco_many(request.coco_json_paths)

        df_images = pod_workflow.add_path_columns(df_images)
        pod_cat_id = pod_workflow.get_pod_category_id(df_cat)
        df_pod = pod_workflow.filter_pod_annotations(
            df_ann, pod_cat_id, info["confidence_threshold"]
        )

        df_img_full = pod_workflow.build_image_level(df_images, df_pod, info)
        df_plot_full = pod_workflow.build_plot_level(df_img_full, info)

        group_keys = ["trial", "protocol"]
        unique_groups = df_img_full[group_keys].drop_duplicates()
        outputs = []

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

            if request.output_prefix:
                base = request.output_prefix
                if not base.endswith("/"):
                    base += "/"
                prefix = f"{base}{trial}/{protocol}/"
            else:
                first_full_path = df_img_group["full_path"].iloc[0]
                prefix = derive_output_prefix(first_full_path, info)

            img_path = prefix + "img-level_pod-count_traitvalues.csv"
            plot_path = prefix + "plot-level_pod-count_traitvalues.csv"

            outputs.append({
                "trial": trial,
                "protocol": protocol,
                "image_level": img_path,
                "plot_level": plot_path
            })

            write_csv(df_img_group, img_path)
            write_csv(df_plot_group, plot_path)

        return {
            "status": "success",
            "outputs": outputs
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
