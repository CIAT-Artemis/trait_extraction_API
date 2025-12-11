Summary of Changes
Created FastAPI application (main.py):
/health - Health check endpoint
/extract/flowering - Flowering trait extraction endpoint
/extract/pods - Pod count trait extraction endpoint
Updated requirements.txt:
Added fastapi, uvicorn[standard], and shapely
Updated Dockerfile:
Configured for Cloud Run with PORT environment variable
Uses uvicorn to serve the FastAPI app
Removed unnecessary files:
Deleted README.md
Deleted quick_import_check.py
Deleted CLI files (flowering_cli.py, pod_cli.py)
Removed commented-out code from workflow files
The service is ready for Cloud Run deployment. Both endpoints accept:
coco_json_paths: List of COCO JSON file paths (GCS or local)
output_prefix: Optional output path prefix
planting_date: Optional (flowering endpoint only)
The endpoints return the paths to the generated CSV files grouped by trial and protocol.