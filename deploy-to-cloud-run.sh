#!/bin/bash

# Deploy trait-extraction-workflows to Google Cloud Run
# Usage: ./deploy-to-cloud-run.sh

set -e

# Configuration
PROJECT_ID="artemis-418513"
SERVICE_NAME="trait-extraction-workflows"
REGION="us-central1"

echo "🚀 Deploying trait-extraction-workflows to Cloud Run..."
echo "Project: $PROJECT_ID"
echo "Region: $REGION"
echo ""

# Set the project
echo "📦 Setting GCP project..."
gcloud config set project $PROJECT_ID

# Enable required APIs
echo "🔧 Enabling required APIs..."
gcloud services enable run.googleapis.com cloudbuild.googleapis.com

# Deploy to Cloud Run
echo "🚢 Deploying to Cloud Run..."
echo ""

# Build environment variables string
ENV_VARS="GOOGLE_CLOUD_PROJECT=$PROJECT_ID"
ENV_VARS="$ENV_VARS,GCP_PROJECT=$PROJECT_ID"
ENV_VARS="$ENV_VARS,GCLOUD_PROJECT=$PROJECT_ID"

gcloud run deploy $SERVICE_NAME \
  --source . \
  --platform managed \
  --region $REGION \
  --allow-unauthenticated \
  --memory 4Gi \
  --cpu 2 \
  --timeout 600 \
  --max-instances 10 \
  --min-instances 0 \
  --concurrency 4 \
  --set-env-vars "$ENV_VARS"

echo ""
echo "✅ Deployment complete!"
echo ""
echo "🌐 Your service URL:"
gcloud run services describe $SERVICE_NAME --region $REGION --format 'value(status.url)'
echo ""
echo "📊 View logs:"
echo "https://console.cloud.google.com/run/detail/$REGION/$SERVICE_NAME/logs?project=$PROJECT_ID"
echo ""
echo "🧪 Test your API:"
echo "SERVICE_URL=\$(gcloud run services describe $SERVICE_NAME --region $REGION --format 'value(status.url)')"
echo "curl \$SERVICE_URL/health"
echo ""
