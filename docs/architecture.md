# Architecture & Workflow

## Overview
ImageStudio AI is built on a modular Django 5 architecture with asynchronous processing via Celery and Redis, paired with OpenCV, MediaPipe, Rembg, and ONNX Runtime for high-performance computer vision and deep learning workloads.

## System Architecture

```text
[ Client / Browser ]
         │
         ▼
[ Nginx (Reverse Proxy & Static/Media Cache) ]
         │
         ▼
[ Gunicorn / Django Web Application ] ────────── [ PostgreSQL / SQLite ]
         │
         ▼ (Async Task Queue)
[ Redis Message Broker ]
         │
         ▼
[ Celery Background Workers ]
   ├── OpenCV / NumPy / Pillow Engines
   ├── MediaPipe / Rembg Matting Engines
   └── ONNX / SAM / InsightFace / LaMa Pipelines
```

## Application Structure

- **`accounts`**: User authentication, registration, profiles, password management, and role-based permissions.
- **`dashboard`**: User landing page, upload overview, activity history, and quick action widgets.
- **`processing`**: Core image transformation pipelines, asynchronous Celery task handlers, multi-step interactive processing wizard, and computer vision services (`processing/services/images.py`).
- **`subscriptions`**: Subscription tier management, quota tracking, and feature gating.
- **`imagestudio`**: Django project configuration, Celery app initialization, WSGI/ASGI endpoints, and security middleware.
- **`static/`**: Responsive styling (`site.css`) and dynamic frontend UI interactions (`site.js`).
- **`templates/`**: Semantic HTML5 templates styled with modern design patterns.

## Processing Pipeline Workflow

1. **Upload & Validation**: Image files (JPG, PNG, WEBP) are validated for format, header integrity, and size constraints.
2. **Interactive Wizard**: Users select an operation (Enhance & Restore, Face Fix, Background Editing, Artistic Styles, or Object Cleanup).
3. **Execution Routing**:
   - *Instant Operations* (Sketches, Tone Mapping, Low-Light Recovery, Deblur, Super-Resolution): Executed synchronously via optimized C++/OpenCV vector pipelines.
   - *Heavy AI Operations* (Background Matting, Face Swap, SAM Object Removal, OCR Text Removal): Queued asynchronously via Celery workers with real-time progress polling.
4. **Output Generation & Storage**: Processed outputs are saved to structured media storage with transparent alpha channel support and metadata tracking.
