# AI / ML Models & Setup Guide

ImageStudio AI leverages state-of-the-art computer vision algorithms and deep learning models. The application is designed to be lightweight by default, using embedded OpenCV algorithms and downloading neural network weights on-demand or as needed.

---

## Model Inventory & Providers

### 1. Rembg & U2-Net (Background Removal)
- **Model**: `u2net.onnx` / `u2netp.onnx`
- **Source**: [U2-Net GitHub](https://github.com/xuebinqin/U-2-Net) / Rembg
- **Automatic Download**: Rembg automatically downloads model weights to `~/.u2net/u2net.onnx` on first execution.
- **Fallback**: Seamlessly falls back to MediaPipe Selfie Segmentation if ONNX runtime or network is offline.

### 2. MediaPipe Selfie Segmentation (Portrait Matting & Bokeh)
- **Model**: MediaPipe Selfie Segmentation (TFLite embedded)
- **Source**: [Google MediaPipe](https://github.com/google/mediapipe)
- **Setup**: Included directly in `mediapipe` package; no manual checkpoint download required.

### 3. Segment Anything (SAM) (Object Removal)
- **Model**: `sam_vit_b_01ec64.pth` (or `vit_l`, `vit_h`)
- **Source**: [Meta AI Segment Anything](https://github.com/facebookresearch/segment-anything)
- **Setup**:
  1. Download the checkpoint:
     ```bash
     curl -O https://dl.fbaipublicfiles.com/segment_anything/sam_vit_b_01ec64.pth
     ```
  2. Set environment variables in `.env`:
     ```env
     SAM_CHECKPOINT=/path/to/sam_vit_b_01ec64.pth
     SAM_MODEL_TYPE=vit_b
     ```

### 4. InsightFace & Inswapper (Face Swap)
- **Model**: `inswapper_128.onnx` and `buffalo_l`
- **Source**: [InsightFace](https://github.com/deepinsight/insightface)
- **Setup**: InsightFace automatically fetches `buffalo_l` detectors into `~/.insightface/models/`. The swapper model `inswapper_128.onnx` should be placed in the InsightFace model directory.

### 5. EasyOCR & Simple-LaMa (Text Removal & Inpainting)
- **Models**: EasyOCR detection & recognition models; LaMa resolution-robust inpainting checkpoint.
- **Source**: [EasyOCR](https://github.com/JaidedAI/EasyOCR), [Simple-LaMa](https://github.com/enesmsdn/simple-lama-inpainting)
- **Setup**: EasyOCR and Simple-LaMa download weights automatically on first call into `~/.EasyOCR/` and torch cache.
- **Fallback**: OpenCV Navier-Stokes (`INPAINT_NS`) and Telea (`INPAINT_TELEA`) inpainting algorithms are built-in as zero-dependency fallbacks.

---

## Third-Party Attributions & Licenses

- **OpenCV**: Apache 2.0 License
- **MediaPipe**: Apache 2.0 License
- **Rembg / U2-Net**: Apache 2.0 / MIT License
- **Segment Anything**: Apache 2.0 License
- **EasyOCR**: Apache 2.0 License
- **InsightFace**: Non-commercial / Educational research license (InsightFace Model Zoo)
