# ImageStudio AI

[![Django CI](https://github.com/your-username/imagestudio-ai/actions/workflows/tests.yml/badge.svg)](https://github.com/your-username/imagestudio-ai/actions)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![Django 5.2](https://img.shields.io/badge/django-5.2-green.svg)](https://www.djangoproject.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> A modern, full-featured AI-powered image editing, enhancement, and computer vision platform built with Django 5, Celery, OpenCV, and deep learning models.

---

## Table of Contents
- [Overview](#overview)
- [Features](#features)
- [Technology Stack](#technology-stack)
- [Project Structure](#project-structure)
- [Requirements](#requirements)
- [Installation](#installation)
- [Environment Configuration](#environment-configuration)
- [Running the Project](#running-the-project)
- [Usage & Workflow](#usage--workflow)
- [Troubleshooting](#troubleshooting)
- [Future Improvements](#future-improvements)
- [License](#license)

---

## Overview

**ImageStudio AI** provides an interactive web-based studio for photo enhancement, restoration, artistic transformation, and background manipulation. It combines fast, zero-dependency C++/OpenCV computer vision algorithms with asynchronous deep learning task queues to process high-resolution imagery efficiently.

---

## Features

### 🌟 1. AI Auto Enhance & Dynamic Lighting
- **Auto White Balance**: Gray-World chromatic adaptation eliminates unwanted color casts while preserving natural scene warmth.
- **Perceptual LAB CLAHE**: Contrast-Limited Adaptive Histogram Equalization on Luminance expands dynamic range without hue shifting or highlight blowout.
- **Smart Edge Unsharp Masking**: Adaptive gradient thresholding sharpens authentic edges without amplifying flat background noise.
- **Seamless Feathered Face Enhancement**: Soft elliptical Gaussian alpha blending enhances facial clarity with zero box boundary seams.

### 👤 2. Portrait & Face Fix
- **Skin-Tone Guided Bilateral Smoothing**: Smooths skin blemishes in YCrCb color space while keeping facial contours, eyebrows, and eyes crisp.
- **Iris & Lip Micro-Contrast**: Enhances eye catchlights and lip definition.
- **Natural Skin Glow**: Exposure and tone balancing tailored for portraiture.

### ✂️ 3. Background Editing & Portrait Bokeh
- **Background Removal**: Transparent PNG cutout with alpha matting and smooth continuous probability feathering.
- **DSLR Portrait Bokeh**: Multi-pass defocus lens blur simulating an $f/1.8$ optical aperture with depth falloff and subject pop.

### 🎨 4. Artistic Styles
- **Graphite Pencil Sketch**: Realistic graphite line hatching, bilateral tonal shading, and paper texture mapping.
- **Vibrant Color Sketch**: Fuses pencil strokes into the Luminance channel in LAB space while preserving color vibrancy.
- **Comic Cartoon**: Clean Laplacian ink outlines with smooth bilateral color quantization.
- **Anime Style**: Soft pastel color vibrance, highlight bloom, and clean contour inking.

### 🛠️ 5. Photo Restoration & Cleanup
- **Super Resolution (2x / 4x)**: High-order Lanczos4 interpolation with directional edge detail reconstruction.
- **Low-Light Restoration**: Retinex-inspired shadow illumination lift and dark-region chroma denoising.
- **Deblurring**: Multi-stage thresholded Laplacian unsharp deblurring.
- **Old Photo Restoration**: Neutralizes aged sepia/yellow fading, suppresses dust and scratches, and restores dynamic contrast.
- **Object & Text Removal**: Interactive region selection with SAM segmentation and LaMa/Navier-Stokes inpainting.

### 🔒 6. Security & Infrastructure
- Complete authentication (Register, Login, Password Reset, Profile Management).
- Private dashboard with per-user processing history and downloadable assets.
- Asynchronous Celery + Redis task queue with fallback background threading.
- Production-ready Docker Compose stack (Nginx, Gunicorn, PostgreSQL, Redis).

---

## Technology Stack

| Category | Technology |
|---|---|
| **Language** | Python 3.11+ |
| **Web Framework** | Django 5.2, Django REST Framework |
| **Computer Vision** | OpenCV 4.9+, NumPy, Pillow (PIL) |
| **Deep Learning / AI** | MediaPipe, Rembg (U2-Net), ONNX Runtime, Segment Anything (SAM), EasyOCR, Simple-LaMa, InsightFace |
| **Task Queue & Broker** | Celery 5.4+, Redis 7+ |
| **Database** | SQLite (Dev) / PostgreSQL 16+ (Production) |
| **Web Server / Proxy** | Gunicorn, Nginx |
| **Frontend** | Semantic HTML5, Vanilla CSS3 (Custom Theme), Vanilla JavaScript ES6 |
| **Containerization** | Docker, Docker Compose |

---

## Project Structure

```text
ImageStudio-AI/
├── accounts/                  # User auth, registration, profile views & signals
├── dashboard/                 # User dashboard, recent edits, and quick action views
├── docker/                    # Docker Nginx configuration and entrypoint scripts
├── docs/                      # Architectural, model, and deployment documentation
│   ├── architecture.md
│   ├── deployment.md
│   └── models.md
├── imagestudio/               # Core project configuration, settings, urls, celery app
├── media/                     # User uploads and processed outputs (.gitignore applied)
│   ├── processed/
│   ├── profiles/
│   └── uploads/
├── processing/                # Processing engine, models, wizard, views & CV services
│   ├── services/
│   │   └── images.py          # Core OpenCV & AI image processing pipelines
│   ├── tasks.py               # Celery asynchronous tasks & status trackers
│   ├── wizard.py              # Multi-step processing wizard definitions
│   └── tests.py               # Unit & integration test suite
├── static/                    # Custom CSS styles and frontend JavaScript
│   ├── css/site.css
│   └── js/site.js
├── subscriptions/             # Subscription tier models and quota management
├── templates/                 # Global base layout and authentication templates
├── .dockerignore              # Docker build exclusions
├── .env.example               # Sanitized environment variable template
├── .gitignore                 # Comprehensive Git ignore rules
├── docker-compose.yml         # Multi-container production deployment stack
├── Dockerfile                 # Production web & worker container definition
├── LICENSE                    # MIT License
├── manage.py                  # Django management CLI
├── README.md                  # Project documentation
├── requirements.txt           # Production Python dependencies
└── requirements-ci.txt        # Lightweight CI test dependencies
```

---

## Requirements

### Software Requirements
- **Python**: `3.11` or higher
- **Redis**: `6.0+` (optional for local sync dev mode, recommended for async tasks)
- **PostgreSQL**: `15+` (optional, SQLite is used by default for local development)
- **System Libraries** (Linux / macOS): `libgl1`, `libglib2.0-0` (for OpenCV rendering)

### Hardware Recommendations
- **RAM**: Minimum 4 GB (8 GB+ recommended when running SAM / InsightFace deep learning models)
- **CPU / GPU**: Multi-core CPU; CUDA-capable GPU optional for accelerated neural inference

---

## Installation

### 1. Clone the Repository
```bash
git clone https://github.com/your-username/imagestudio-ai.git
cd imagestudio-ai
```

### 2. Create and Activate Virtual Environment
**On Linux / macOS:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

**On Windows (PowerShell):**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 3. Install Dependencies
```bash
pip install --upgrade pip
pip install -r requirements.txt
```

---

## Environment Configuration

1. Create a `.env` file from the provided template:
   ```bash
   cp .env.example .env
   ```

2. Configure basic development settings in `.env`:
   ```env
   DJANGO_SECRET_KEY=your-secure-random-secret-key
   DJANGO_DEBUG=True
   DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
   DJANGO_CSRF_TRUSTED_ORIGINS=http://localhost:8000,http://127.0.0.1:8000

   # For local SQLite, leave POSTGRES_DB empty:
   POSTGRES_DB=

   # For local synchronous Celery execution (no Redis required):
   CELERY_TASK_ALWAYS_EAGER=True
   ```

---

## Running the Project

### Option A: Local Development (Quick Start)

1. **Apply Database Migrations:**
   ```bash
   python manage.py migrate
   ```

2. **Create Superuser (Admin):**
   ```bash
   python manage.py createsuperuser
   ```

3. **Start the Development Server:**
   ```bash
   python manage.py runserver
   ```
   Open **[http://127.0.0.1:8000](http://127.0.0.1:8000)** in your browser.

4. **(Optional) Run Asynchronous Worker:**
   If you have Redis running and set `CELERY_TASK_ALWAYS_EAGER=False`:
   ```bash
   celery -A imagestudio worker --loglevel=info
   ```

---

### Option B: Docker Compose (Production Ready)

To launch the complete containerized stack (Django, Gunicorn, Celery Worker, PostgreSQL, Redis, and Nginx):

```bash
docker compose up --build -d
```

Check running services:
```bash
docker compose ps
```

---

## Usage & Workflow

1. **Register & Log In**: Create a new account or log into your dashboard.
2. **Launch Wizard**: Click **Upload Image** or **New Edit**.
3. **Select Editing Category**:
   - **Enhance & Restore**: AI Auto Enhance, Low-Light Fix, Deblur, Super-Resolution, Noise Reduction, Old Photo Recovery.
   - **Face Fix**: Automatic facial detection, skin smoothing, eye clarity, and seamless portrait blending.
   - **Background Editing**: Remove background (transparent cutout) or apply DSLR portrait bokeh blur.
   - **Artistic Styles**: Graphite Pencil Sketch, Color Sketch, Comic Cartoon, Anime Style.
   - **Cleanup**: Text removal and interactive bounding-box object removal.
4. **Process & Preview**: View real-time progress for queued jobs or instant side-by-side results.
5. **Download**: Download high-resolution PNG outputs with full transparency support.

---

## Running Tests

Execute the automated test suite:

```bash
python manage.py test
```

All 43 unit and integration tests verify image transformations, authentication, wizard state transitions, and Celery task execution.

---

## Troubleshooting

| Issue | Cause | Solution |
|---|---|---|
| `ImportError: libGL.so.1` (Linux) | Missing system OpenGL library for OpenCV | Run `sudo apt-get install -y libgl1 libglib2.0-0` |
| Celery tasks stuck in `pending` | Celery worker not running or Redis unavailable | Set `CELERY_TASK_ALWAYS_EAGER=True` in `.env` or start Celery worker with `celery -A imagestudio worker` |
| `RuntimeError: DJANGO_SECRET_KEY must be set` | `DEBUG=False` with default secret key | Generate a random 50-character key in `.env` |
| Upload fails with `Image files must be 8MB or smaller` | Upload exceeded size limit | Adjust `IMAGESTUDIO_MAX_UPLOAD_SIZE` in `.env` |
| Face Swap fails with missing model | Inswapper model checkpoint missing | See [docs/models.md](docs/models.md) to download `inswapper_128.onnx` |

---

## Future Improvements

- [ ] Batch processing pipeline for multi-image uploads
- [ ] Direct GPU acceleration support for ONNX Runtime (CUDA / TensorRT)
- [ ] Interactive brush canvas for localized inpainting masks
- [ ] Export to additional formats (AVIF, PDF, WebP with lossless compression)
- [ ] Webhook notifications for completed batch tasks

---

## License

Distributed under the **MIT License**. See [LICENSE](LICENSE) for more information.
