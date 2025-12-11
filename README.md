# Trait Extraction Workflows API

FastAPI service for extracting plant traits from COCO JSON annotation files. Deployed on Google Cloud Run.

## Service URL

```
https://trait-extraction-workflows-888018102762.us-central1.run.app
```

## Endpoints

### Health Check

```bash
curl https://trait-extraction-workflows-888018102762.us-central1.run.app/health
```

**Response:**
```json
{"status":"healthy"}
```

### Extract Flowering Traits

Extract flowering traits from COCO JSON files. Generates plant-level, image-level, plot-date-level, and plot-level DF50 trait value CSVs.

**Endpoint:** `POST /extract/flowering`

**Request Body:**
- `coco_json_paths` (required): List of COCO JSON file paths (GCS `gs://` or local paths)
- `output_prefix` (optional): Base output path prefix. If not provided, derived from input paths
- `planting_date` (optional): Planting date for DF50 calculation (format: "YYYY-MM-DD" or "YYYY_MM_DD")

**Example 1: Basic request with GCS paths**
```bash
curl -X POST https://trait-extraction-workflows-888018102762.us-central1.run.app/extract/flowering \
  -H "Content-Type: application/json" \
  -d '{
    "coco_json_paths": [
      "gs://bucket/path/to/annotations1.json",
      "gs://bucket/path/to/annotations2.json"
    ]
  }'
```

**Example 2: With custom output prefix**
```bash
curl -X POST https://trait-extraction-workflows-888018102762.us-central1.run.app/extract/flowering \
  -H "Content-Type: application/json" \
  -d '{
    "coco_json_paths": [
      "gs://bucket/path/to/annotations.json"
    ],
    "output_prefix": "gs://bucket/output/prefix"
  }'
```

**Example 3: With planting date for DF50 calculation**
```bash
curl -X POST https://trait-extraction-workflows-888018102762.us-central1.run.app/extract/flowering \
  -H "Content-Type: application/json" \
  -d '{
    "coco_json_paths": [
      "gs://bucket/path/to/annotations.json"
    ],
    "planting_date": "2025-01-15"
  }'
```

**Example 4: Full request with all parameters**
```bash
curl -X POST https://trait-extraction-workflows-888018102762.us-central1.run.app/extract/flowering \
  -H "Content-Type: application/json" \
  -d '{
    "coco_json_paths": [
      "gs://bucket/path/to/annotations1.json",
      "gs://bucket/path/to/annotations2.json"
    ],
    "output_prefix": "gs://bucket/output/prefix",
    "planting_date": "2025-01-15"
  }'
```

**Response:**
```json
{
  "status": "success",
  "outputs": [
    {
      "trial": "trial_name",
      "protocol": "protocol_name",
      "plant_level": "gs://bucket/.../plant-level_flowering_traitvalues.csv",
      "image_level": "gs://bucket/.../image-level_flowering_traitvalues.csv",
      "plot_date_level": "gs://bucket/.../plot-date-level_flowering_traitvalues.csv",
      "plot_df50_level": "gs://bucket/.../plot-level_df50_flowering_traitvalues.csv"
    }
  ]
}
```

### Extract Pod Count Traits

Extract pod count traits from COCO JSON files. Generates image-level and plot-level pod count trait value CSVs.

**Endpoint:** `POST /extract/pods`

**Request Body:**
- `coco_json_paths` (required): List of COCO JSON file paths (GCS `gs://` or local paths)
- `output_prefix` (optional): Base output path prefix. If not provided, derived from input paths

**Example 1: Basic request with GCS paths**
```bash
curl -X POST https://trait-extraction-workflows-888018102762.us-central1.run.app/extract/pods \
  -H "Content-Type: application/json" \
  -d '{
    "coco_json_paths": [
      "gs://bucket/path/to/annotations1.json",
      "gs://bucket/path/to/annotations2.json"
    ]
  }'
```

**Example 2: With custom output prefix**
```bash
curl -X POST https://trait-extraction-workflows-888018102762.us-central1.run.app/extract/pods \
  -H "Content-Type: application/json" \
  -d '{
    "coco_json_paths": [
      "gs://bucket/path/to/annotations.json"
    ],
    "output_prefix": "gs://bucket/output/prefix"
  }'
```

**Example 3: Multiple files**
```bash
curl -X POST https://trait-extraction-workflows-888018102762.us-central1.run.app/extract/pods \
  -H "Content-Type: application/json" \
  -d '{
    "coco_json_paths": [
      "gs://bucket/path/to/annotations1.json",
      "gs://bucket/path/to/annotations2.json",
      "gs://bucket/path/to/annotations3.json"
    ],
    "output_prefix": "gs://bucket/output/pods"
  }'
```

**Response:**
```json
{
  "status": "success",
  "outputs": [
    {
      "trial": "trial_name",
      "protocol": "protocol_name",
      "image_level": "gs://bucket/.../img-level_pod-count_traitvalues.csv",
      "plot_level": "gs://bucket/.../plot-level_pod-count_traitvalues.csv"
    }
  ]
}
```

## Output Files

### Flowering Workflow Outputs

For each (trial, protocol) combination:
- `plant-level_flowering_traitvalues.csv` - One row per detected plant
- `image-level_flowering_traitvalues.csv` - One row per image
- `plot-date-level_flowering_traitvalues.csv` - One row per (trial, season, protocol, plot, date)
- `plot-level_df50_flowering_traitvalues.csv` - One row per plot with DF50 metrics

### Pod Workflow Outputs

For each (trial, protocol) combination:
- `img-level_pod-count_traitvalues.csv` - One row per image with pod counts
- `plot-level_pod-count_traitvalues.csv` - One row per plot with aggregated pod counts

## Error Handling

If an error occurs, the API returns a 500 status code with error details:

```json
{
  "detail": "Error message here"
}
```

If no plants are detected in the flowering workflow:

```json
{
  "status": "success",
  "message": "No plants detected",
  "outputs": []
}
```

## Deployment

To redeploy the service:

```bash
./deploy-to-cloud-run.sh
```
