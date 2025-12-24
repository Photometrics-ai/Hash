<!--
================================================================================
SYNCED FILE - DO NOT EDIT DIRECTLY

Master location: C:\Users\aisaa\Projects\SYSTEM_ARCHITECTURE.md
Sync command:    python C:\Users\aisaa\Projects\sync_architecture_doc.py --apply

To update this file:
  1. Edit the master document (location above)
  2. Run the sync command
  3. Commit changes in this repo

Last synced: 2025-12-22 21:09:47
================================================================================
-->

# Photometrics AI System Architecture

> **Purpose**: This document describes the complete Photometrics AI system architecture. It is synced to all repositories so Claude Code has full context regardless of which repo it's working in.

## Table of Contents
- [System Overview](#system-overview)
- [Repository Inventory](#repository-inventory)
- [Subsystems](#subsystems)
- [Data Flow](#data-flow)
- [Infrastructure](#infrastructure)
  - [Three-Machine Architecture](#three-machine-architecture)
  - [Development and Deployment Workflow](#development-and-deployment-workflow)
- [Critical Contracts](#critical-contracts)
- [Technology Stack](#technology-stack)
- [Windows-Only Environment](#windows-only-environment)
- [Windows Services Reference](#windows-services-reference)

---

## System Overview

```
                            PHOTOMETRICS AI SYSTEM
    ============================================================================

    USER INTERFACE (Base44 Web App)
            |
            v
    +------------------+     +----------------------+     +------------------+
    |   S3 Raw Files   |---->|   LambdaTrigger      |---->| data-standard-   |
    |   (uploads)      |     |   (Lambda)           |     | ization-api      |
    +------------------+     +----------------------+     +------------------+
                                                                  |
                                                                  v
    +------------------+     +----------------------+     +------------------+
    |  S3 Processed    |<----|   step-functions     |<----|  Standardized    |
    |  Files (GPKG)    |     |   (routing)          |     |  Data            |
    +------------------+     +----------------------+     +------------------+
            |
            +---------------------------+---------------------------+
            |                           |                           |
            v                           v                           v
    +------------------+     +----------------------+     +------------------+
    | IES TRAINING     |     | INFERENCE PIPELINE   |     | EVALUATION       |
    | PIPELINE         |     |                      |     | TOOLS            |
    +------------------+     +----------------------+     +------------------+
    | ies-pipeline-    |     | inference-           |     | tool-evaluate-   |
    |   orchestrator   |     |   orchestrator       |     |   ies            |
    | smartlux-os      |     | chipper              |     | tool-evarilux-   |
    | Hash             |     | inference-join-group |     |   for-evarigis   |
    +------------------+     | ai-inference         |     +------------------+
            |                | light-grouping       |
            v                +----------------------+
    +------------------+              |
    | S3: training/    |              v
    | pth/{hash}.pth   |     +------------------+
    +------------------+     | S3: inference-   |
                             | results/         |
                             +------------------+

    SHARED LIBRARIES:
    +------------------+     +----------------------+     +------------------+
    |   evarilux-os    |     |   get-elevation      |     |   light-grouping |
    | (photometrics)   |     |   (DEM download)     |     |   (spatial)      |
    +------------------+     +----------------------+     +------------------+
```

---

## Repository Inventory

| Repository | Type | Purpose | Deployment |
|------------|------|---------|------------|
| **data-standardization-api** | API Service | GIS data standardization (SL, TLL, IES) | EC2: 3.147.8.199:8000 |
| **LambdaTrigger** | Lambda | S3 event handler, routes to APIs | AWS Lambda |
| **step-functions** | Orchestration | AWS Step Functions, Lambda definitions | AWS |
| **ies-pipeline-orchestrator** | Queue Worker | Training queue management, DynamoDB state | EC2 Service + Lambda |
| **smartlux-os** | Training Service | 5-phase PyTorch model training | Training Box: 100.126.15.108:8000 |
| **Hash** | Library | IES file SHA-256 hashing utility | Python module |
| **inference-orchestrator** | Main Orchestrator | Inference pipeline execution | EC2 Service |
| **chipper** | Image Generator | QGIS-based 384x384 PNG chip generation | Fargate / Local |
| **inference-join-group** | Inference Script | PyTorch inference + result joining | Subprocess |
| **ai-inference** | Training Code | PyTorch ResNet18 model training | Docker / Manual |
| **light-grouping** | Library | Spatial grouping algorithm for street lights | Python module |
| **evarilux-os** | Library | Photometric calculation engine | Python module |
| **get-elevation** | Utility | Copernicus DEM download tool | CLI |
| **tool-evaluate-ies** | Tool | IES evaluation and ranking | CLI |
| **tool-evarilux-for-evarigis** | Tool | ArcGIS integration for EvariLux | ArcGIS Pro + CLI |

---

## Subsystems

### 1. Data Ingestion & Standardization

**Components:** data-standardization-api, LambdaTrigger, step-functions

**Flow:**
```
User uploads file -> S3 raw/ -> LambdaTrigger -> data-standardization-api -> S3 processed/
```

**data-standardization-api** (EC2: 3.147.8.199:8000)
- Transforms GIS data: points, polygons, rasters, IES photometric files
- Standardizes coordinate systems to WGS84/UTM + EGM2008
- Outputs: GPKG + FlatGeobuf (.fgb) for web
- Tech: FastAPI, GeoPandas, Rasterio
- **Windows Service**: `DataStandardizationAPI` (via NSSM)
  - Display name: `EvariLUX GIS Processing API`
  - Description: FastAPI-based GIS data processing service for EvariLUX lighting analysis
  - NSSM path: `C:\nssm\nssm.exe`
  - Startup type: Automatic
  - Commands: `net start/stop DataStandardizationAPI`

**LambdaTrigger** (AWS Lambda)
- Triggered by S3 ObjectCreated events
- Routes to data-standardization-api based on folder path
- Polls for completion, updates status

**step-functions** (AWS)
- routerLambda: Main S3 event router
- Step Function state machines for complex workflows

---

### 2. IES Training Pipeline

**Components:** ies-pipeline-orchestrator, smartlux-os, Hash

**Flow:**
```
IES upload -> Lambda computes hash -> Check S3 cache ->
  Cache HIT:  Skip training, return existing PTH
  Cache MISS: DynamoDB job -> EC2 Worker -> smartlux-os -> S3 PTH upload
```

**ies-pipeline-orchestrator** (EC2 + Lambda)
- **Lambda (add_ies_to_training.py)**: Creates training jobs, hash-based deduplication
- **EC2 Worker (src/worker.py)**: Polls DynamoDB, calls smartlux-os via Tailscale VPN
- **Windows Service**: `IESPipelineWorker` (via NSSM)
  - Display name: `EvariLUX IES Training Pipeline Worker`
  - Description: Polls DynamoDB for IES training jobs, downloads IES files from S3, runs photometric model training, and uploads PTH models back to S3
  - NSSM path: `C:\nssm\nssm.exe`
  - Startup type: Automatic
  - Commands: `net start/stop IESPipelineWorker`
- Priority queue: 7 = user-uploaded (high), 2 = pre-populated (low)

**smartlux-os** (Training Box: 100.126.15.108:8000)
- **Training Service**: FastAPI endpoint, SYNCHRONOUS (blocks for hours)
- **Windows Service**: `SmartLuxTraining` (via NSSM)
  - Display name: `SmartLux Training Server`
  - NSSM path: `C:\nssm-2.24\win64\nssm.exe`
  - Log On As: `.\aisaa`
  - Commands: `net start/stop SmartLuxTraining`
- 5-phase pipeline:
  1. Data preparation (EvariLUX DIM optimization)
  2. Image chipping (QGIS subprocess)
  3. Dataset balancing (augmentation)
  4. PyTorch training (ResNet18)
  5. S3 upload + cleanup
- Output: `s3://photometrics-ai-app-files/training/pth/{hash}.pth`

**Hash** (Library)
- Simple SHA-256 of entire IES file content
- 64-character lowercase hex string
- Duplicated across repos for reliability (see Critical Contracts)

---

### 3. Inference Pipeline

**Components:** inference-orchestrator, chipper, inference-join-group, ai-inference, light-grouping

**Flow:**
```
Schedule created -> DynamoDB pending -> inference-orchestrator polls ->
  Download GPKG -> chipper generates PNGs -> inference-join-group runs model ->
  Join results -> Upload to S3 -> DynamoDB completed
```

**inference-orchestrator** (EC2: 3.147.8.199, Windows Service)
- Main orchestration service, polls DynamoDB every 5 seconds
- **Windows Service**: `InferenceOrchestrator` (via NSSM)
  - Display name: `EvariLUX Inference Orchestrator`
  - Description: Polls DynamoDB for inference jobs, runs AI inference pipeline, and uploads results to S3
  - NSSM path: `C:\nssm\nssm.exe`
  - Startup type: Automatic
  - Commands: `net start/stop InferenceOrchestrator`
- Components:
  - orchestrator.py: Main polling loop
  - runners/chipper_runner.py: QGIS chipper execution
  - runners/inference_runner.py: Model inference
  - clients/: DynamoDB, S3, GeoPackage operations

**chipper** (QGIS-based)
- Generates 384x384 PNG circular chips from geopackage
- Chip naming: `feature_{ChipID}.png` (ChipID = 1-based QGIS feature ID)
- Runs via QGIS 3.40.8 Python wrapper

**inference-join-group** (Python Script)
- Downloads IES -> computes hash -> queries DynamoDB for PTH
- Downloads PTH from S3 -> runs PyTorch inference
- Joins predictions back to geopackage by ChipID
- Applies light-grouping for spatial grouping

**ai-inference** (PyTorch)
- ResNet18-based model for dimming prediction
- Output: 0-100 (dimming percentage)

**light-grouping** (Library)
- Spatial grouping algorithm using GeoPandas
- Creates GroupNumber field for visual grouping

---

### 4. Geospatial Analysis

**Components:** evarilux-os, get-elevation

**evarilux-os** (Shared Library)
- Standalone photometric calculation engine
- Core: `evari_lux_v3_without_volumes_os()` - computes illuminance on terrain
- Memory-mapped DEM cache for multiprocessing efficiency
- Used by: smartlux-os, tool-evaluate-ies, tool-evarilux-for-evarigis

**get-elevation** (Utility)
- Downloads Copernicus DEM (30m or 90m resolution)
- Handles reprojection and tiling
- Local caching mechanism

---

### 5. Evaluation Tools

**Components:** tool-evaluate-ies, tool-evarilux-for-evarigis

**tool-evaluate-ies**
- Ranks and evaluates IES photometric files
- Determines top 3 best IES files for each street light
- Uses evarilux-os for illuminance calculations

**tool-evarilux-for-evarigis**
- ArcGIS Pro toolbox for EvariLux calculations
- Standalone CLI mode (no ArcGIS required)
- Optional 3D volume/SLPK generation

---

## Data Flow

### Complete End-to-End Flow (12 Steps)

```
 1. User uploads files (SL, TLL, IES) via Base44 web app
                    |
                    v
 2. S3 triggers routerLambda
                    |
                    v
 3. routerLambda calls data-standardization-api
                    |
                    v
 4. Standardized files stored in S3 processed/
                    |
      +-------------+-------------+
      |                           |
      v                           v
 5. IES Training                 8. User creates schedule
    (hash-based dedup)              in Base44
      |                           |
      v                           v
 6. EC2 Worker calls            9. inference-orchestrator
    smartlux-os                    polls DynamoDB
      |                           |
      v                           v
 7. PTH uploaded to S3:        10. Chipper generates PNGs
    training/pth/{hash}.pth       Inference runs predictions
                                  |
                                  v
                               11. Results joined to GPKG
                                   Uploaded to S3
                                  |
                                  v
                               12. User views results in Base44
```

---

## Infrastructure

### Three-Machine Architecture

**CRITICAL: All three machines run WINDOWS. There is no Linux anywhere.**

| Machine | Type | Location | Purpose | Repos Deployed |
|---------|------|----------|---------|----------------|
| **Laptop** | Development | Local | Write code, test locally, git push | All repos (development only) |
| **Inference Box** | AWS EC2 t3.medium | us-east-2 | Run most services (NOT just inference) | data-standardization-api, ies-pipeline-orchestrator, inference-orchestrator, chipper |
| **Training Box** | Physical machine | User's house | GPU training only | smartlux-os |

```
+---------------------------+
|   LAPTOP (Development)    |
|   Location: Local         |
|   OS: Windows             |
|   User: aisaa             |
|   Purpose: Write code,    |
|     test locally, GitHub  |
|   Has: All repos cloned   |
+---------------------------+
            |
            | git push to GitHub
            | (then git pull on target machine)
            v
+---------------------------+     Tailscale VPN      +---------------------------+
|   INFERENCE BOX           |<---------------------->|   TRAINING BOX            |
|   (AWS EC2 t3.medium)     |                        |   (Physical Machine)      |
|   Location: us-east-2     |                        |   Location: User's house  |
|   OS: Windows             |                        |   OS: Windows             |
|   IP: 3.147.8.199         |                        |   Hostname: harry-hi-top  |
|   Tailscale: 100.78.12.113|                        |   Tailscale: 100.126.15.108|
|   User: Administrator     |                        |   User: aisaa             |
|   NSSM: C:\nssm\nssm.exe  |   POST /train          |   NSSM: C:\nssm-2.24\     |
|                           |----------------------->|         win64\nssm.exe    |
|   Repos:                  |                        |   GPU: RTX 3050 Ti (4GB)  |
|   - data-standardization- |                        |   RAM: 16GB               |
|     api                   |                        |                           |
|   - ies-pipeline-         |                        |   Repo:                   |
|     orchestrator          |                        |   - smartlux-os           |
|   - inference-orchestrator|                        |                           |
|   - chipper               |                        |   Windows Service:        |
|                           |                        |   - SmartLuxTraining      |
|   Windows Services:       |                        |     (port 8000)           |
|   - DataStandardizationAPI|                        |                           |
|     (port 8000)           |                        |                           |
|   - IESPipelineWorker     |                        |                           |
|   - InferenceOrchestrator |                        |                           |
+---------------------------+                        +---------------------------+
            |                                                    |
            |                                                    |
            +--------------------+-------------------------------+
                                 |
                                 v
                    +---------------------------+
                    |   AWS Services            |
                    |   Region: us-east-2       |
                    |                           |
                    |   - S3: photometrics-ai-  |
                    |         app-files         |
                    |   - DynamoDB              |
                    |   - Lambda                |
                    |   - Step Functions        |
                    |   - ECR, Fargate          |
                    +---------------------------+
```

### Development and Deployment Workflow

**IMPORTANT: Claude Code runs on the LAPTOP. It cannot directly access the Inference Box or Training Box.**

#### Where Code Lives

| Repository | Laptop | Inference Box | Training Box |
|------------|--------|---------------|--------------|
| data-standardization-api | Dev/Test | **DEPLOYED** | - |
| ies-pipeline-orchestrator | Dev/Test | **DEPLOYED** | - |
| inference-orchestrator | Dev/Test | **DEPLOYED** | - |
| chipper | Dev/Test | **DEPLOYED** | - |
| smartlux-os | Dev/Test | - | **DEPLOYED** |
| All other repos | Dev/Test | - | - |

#### Deployment Process

```
1. LAPTOP: Write and test code locally
   - Edit files in C:\Users\aisaa\Projects\{repo}\
   - Run local tests if applicable
   - git add, commit, push to GitHub

2. TARGET MACHINE: Pull and restart service
   - SSH/RDP to Inference Box (3.147.8.199) or Training Box (100.126.15.108)
   - cd to repo directory
   - git pull
   - Restart the Windows service:
     net stop <ServiceName> && net start <ServiceName>
```

#### Testing Considerations

| What to Test | Where to Test | Notes |
|--------------|---------------|-------|
| Python syntax, unit tests | Laptop | Can run pytest locally |
| API endpoints (manual) | Laptop | Can run FastAPI locally for quick tests |
| DynamoDB/S3 integration | Laptop or Inference Box | Laptop has AWS credentials |
| Full training pipeline | Training Box only | Requires GPU (RTX 3050 Ti) |
| Full inference pipeline | Inference Box only | Has all required services running |
| Service restart/management | Target machine only | Services don't exist on laptop |

#### Common Mistakes to Avoid

1. **DON'T** try to run `net start/stop` commands on the laptop - services only exist on Inference/Training boxes
2. **DON'T** try to run NSSM commands on the laptop - NSSM is only installed on Inference/Training boxes
3. **DON'T** assume code changes are deployed - must git push then git pull on target machine
4. **DO** test what you can locally before deploying
5. **DO** remember the laptop is for development only

### S3 Folder Structure

```
s3://photometrics-ai-app-files/
|-- users/{user_id}/
|   |-- SL/
|   |   |-- raw/              <- User uploads
|   |   |-- processed/        <- Standardized GPKG + FGB
|   |   +-- errors/
|   |-- TLL/
|   |   |-- raw/
|   |   |-- processed/
|   |   +-- errors/
|   |-- IES/
|   |   |-- raw/
|   |   |-- processed/        <- Decimated IES
|   |   +-- errors/
|   +-- SCH/{schedule_id}/
|       +-- results/          <- Inference results
|-- training/
|   |-- high-priority-ies/{user_id}/   <- User-provided IES (priority 7)
|   |-- low-priority-ies/               <- Pre-populated IES (priority 2)
|   +-- pth/                            <- {hash}.pth models (permanent)
+-- inference-results/{schedule_id}/
```

### DynamoDB Tables

| Table | Purpose | Key Fields |
|-------|---------|------------|
| **ies-training-jobs** | Training queue | content_hash, status, priority, pth_path |
| **all-schedules** | Inference queue | schedule_id, status, user_id, ies_s3_uri |

---

## Critical Contracts

### Hash Algorithm Contract

**CRITICAL: Must be identical across all repos that compute IES hashes.**

```python
# Implementation: 44 lines, duplicated for reliability
import hashlib

def compute_ies_content_hash(ies_path: str) -> str:
    """SHA-256 hash of entire IES file content."""
    with open(ies_path, 'rb') as f:
        file_bytes = f.read()
    return hashlib.sha256(file_bytes).hexdigest()
```

**Locations:**
- `smartlux-os/src/training/ies_hash.py`
- `ies-pipeline-orchestrator/src/ies_cache.py`
- `inference-join-group/ies_cache.py`

**Rules:**
- MUST use SHA-256
- MUST hash entire file content (as-is, no parsing)
- MUST return 64-character lowercase hex
- DO NOT modify without coordinating all repos

### API Contract: Training Service

**Endpoint:** `POST http://100.126.15.108:8000/train`

**Request:**
```json
{
  "ies_s3_uri": "s3://photometrics-ai-app-files/training/high-priority-ies/user123/fixture.ies",
  "use_mini": false
}
```

**Response (Success):**
```json
{
  "status": "success",
  "ies_hash": "a1b2c3d4e5f6...",
  "model_s3_path": "s3://.../training/pth/a1b2c3d4e5f6....pth",
  "num_samples": 9763,
  "elapsed_time_seconds": 14523.5
}
```

**IMPORTANT:** This is a SYNCHRONOUS service. Requests block for hours until training completes. Use 10-hour timeout (36000s).

### S3 Naming Contract

**PTH Models:**
- Path: `training/pth/{hash}.pth`
- Metrics: `training/pth/{hash}_training_metrics.json`
- Hash: 64-character SHA-256 hex

**ChipID Contract:**
- ChipID = QGIS feature.id() (1-based integer)
- Chip naming: `feature_{ChipID}.png`
- Join key: ChipID matches geopackage row index + 1

---

## Technology Stack

**Languages:** Python 3.8+

**ML/AI:** PyTorch, torchvision, ResNet18

**Geospatial:** GeoPandas, Rasterio, GDAL, QGIS 3.40.8, Shapely

**Web:** FastAPI, boto3, requests

**AWS:** S3, DynamoDB, Lambda, Step Functions, Fargate, EC2, ECR

**Data Formats:**
- Vector: GeoPackage (.gpkg), FlatGeobuf (.fgb)
- Raster: GeoTIFF (.tif)
- Photometric: IES (.ies)
- Images: PNG (384x384 chips)
- Models: PyTorch (.pth)

**Environment:** Windows-only (EC2, Training Box, Development)

**VPN:** Tailscale (EC2 <-> Training Box)

---

## Windows-Only Environment

**CRITICAL: Everything is Windows. Nothing else.**

- Development laptop: Windows
- Training box: Windows
- AWS EC2 instances: Windows
- Inference orchestrator: Windows

**Always use:**
- Windows paths: `C:\Users\name\path\`
- Batch files (.bat), not shell scripts (.sh)
- ASCII characters only (no Unicode in console output)

---

## Windows Services Reference

All services are managed via NSSM (Non-Sucking Service Manager).

### EC2 Instance (3.147.8.199) Services

| Service Name | Display Name | Port | Description |
|--------------|--------------|------|-------------|
| `DataStandardizationAPI` | EvariLUX GIS Processing API | 8000 | FastAPI-based GIS data processing service for EvariLUX lighting analysis |
| `IESPipelineWorker` | EvariLUX IES Training Pipeline Worker | - | Polls DynamoDB for IES training jobs, downloads IES files from S3, runs photometric model training, and uploads PTH models back to S3 |
| `InferenceOrchestrator` | EvariLUX Inference Orchestrator | - | Polls DynamoDB for inference jobs, runs AI inference pipeline, and uploads results to S3 |

**EC2 NSSM Path:** `C:\nssm\nssm.exe`

**EC2 Service Commands:**
```batch
REM Start/Stop/Query services
net start DataStandardizationAPI
net stop DataStandardizationAPI
sc query DataStandardizationAPI

net start IESPipelineWorker
net stop IESPipelineWorker
sc query IESPipelineWorker

net start InferenceOrchestrator
net stop InferenceOrchestrator
sc query InferenceOrchestrator

REM View/Edit service config via NSSM
C:\nssm\nssm.exe edit DataStandardizationAPI
C:\nssm\nssm.exe edit IESPipelineWorker
C:\nssm\nssm.exe edit InferenceOrchestrator
```

### Training Box (100.126.15.108) Services

| Service Name | Display Name | Port | Description |
|--------------|--------------|------|-------------|
| `SmartLuxTraining` | SmartLux Training Server | 8000 | 5-phase PyTorch model training, SYNCHRONOUS (blocks for hours) |

**Training Box NSSM Path:** `C:\nssm-2.24\win64\nssm.exe`

**Training Box Service Commands:**
```batch
REM Start/Stop/Query service
net start SmartLuxTraining
net stop SmartLuxTraining
sc query SmartLuxTraining

REM View/Edit service config via NSSM
C:\nssm-2.24\win64\nssm.exe edit SmartLuxTraining
```

### Service Startup Types

All services are configured with **Automatic** startup type, meaning they start when Windows boots.

---

**Last Updated:** 2025-12-22
**Sync Command:** `python C:\Users\aisaa\Projects\sync_architecture_doc.py --apply`
