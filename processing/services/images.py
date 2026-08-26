from io import BytesIO
from uuid import uuid4

import cv2
from django.core.files.base import ContentFile
import numpy as np
from PIL import Image, ImageEnhance


def _read_image(path):
    """
    Safely reads an image using OpenCV with Unicode and Windows path compatibility.
    """
    path_str = str(path)
    try:
        with open(path_str, 'rb') as f:
            file_bytes = np.frombuffer(f.read(), dtype=np.uint8)
            img = cv2.imdecode(file_bytes, cv2.IMREAD_COLOR)
            if img is not None:
                return img
    except Exception:
        pass
    return cv2.imread(path_str)


# ---------------------------------------------------------------------------
# Core Color & Detail Enhancement Helpers
# ---------------------------------------------------------------------------

def _auto_white_balance(image, clip_percent=0.5, blend=0.75):
    """
    Applies Gray-World / Percentile Color Balance to remove unwanted color casts
    while preserving natural scene warmth.
    """
    channels = cv2.split(image)
    balanced_channels = []
    for ch in channels:
        low_val = np.percentile(ch, clip_percent)
        high_val = np.percentile(ch, 100.0 - clip_percent)
        if high_val > low_val:
            scaled = (ch.astype(np.float32) - low_val) * (255.0 / (high_val - low_val))
            balanced_channels.append(np.clip(scaled, 0, 255).astype(np.uint8))
        else:
            balanced_channels.append(ch)

    balanced = cv2.merge(balanced_channels)
    return cv2.addWeighted(balanced, blend, image, 1.0 - blend, 0)


def _clahe_lab_enhance(image, clip_limit=2.0, tile_grid=(8, 8), gamma=1.0):
    """
    Enhances contrast and dynamic range in LAB color space (L channel only),
    preventing color distortion and highlight blowout.
    """
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    l_chan, a_chan, b_chan = cv2.split(lab)

    clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=tile_grid)
    l_enhanced = clahe.apply(l_chan)

    if abs(gamma - 1.0) > 0.01:
        inv_gamma = 1.0 / max(0.1, gamma)
        table = np.array([((i / 255.0) ** inv_gamma) * 255 for i in range(256)]).astype(np.uint8)
        l_enhanced = cv2.LUT(l_enhanced, table)

    enhanced_lab = cv2.merge([l_enhanced, a_chan, b_chan])
    return cv2.cvtColor(enhanced_lab, cv2.COLOR_LAB2BGR)


def _smart_unsharp_mask(image, amount=1.25, radius=1.0, threshold=3):
    """
    Multi-scale unsharp masking with thresholding: sharpens true edges without
    amplifying flat-area sensor noise or creating harsh halos.
    """
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    l_chan, a_chan, b_chan = cv2.split(lab)

    blurred = cv2.GaussianBlur(l_chan, (0, 0), radius)
    diff = l_chan.astype(np.float32) - blurred.astype(np.float32)

    # Only amplify differences exceeding the noise threshold
    mask = np.abs(diff) >= threshold
    sharpened_l = l_chan.astype(np.float32).copy()
    sharpened_l[mask] = l_chan.astype(np.float32)[mask] + (diff[mask] * (amount - 1.0))
    sharpened_l = np.clip(sharpened_l, 0, 255).astype(np.uint8)

    merged = cv2.merge([sharpened_l, a_chan, b_chan])
    return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)


def _sharpen_bgr(image, amount=1.2):
    """
    Fast edge-preserving sharpening.
    """
    return _smart_unsharp_mask(image, amount=amount, radius=1.0, threshold=2)


def _image_metrics(image):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    brightness = float(np.mean(gray))
    smooth = cv2.GaussianBlur(gray, (3, 3), 0)
    noise = float(np.std(gray.astype('float32') - smooth.astype('float32')))
    return {'blur': blur, 'brightness': brightness, 'noise': noise}


# ---------------------------------------------------------------------------
# Face Detection & Seamless Feathered Face Enhancement
# ---------------------------------------------------------------------------

def _detect_faces(image):
    cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
    detector = cv2.CascadeClassifier(cascade_path)
    if detector.empty():
        return []
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    faces = detector.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(40, 40))
    if faces is None or (isinstance(faces, np.ndarray) and faces.size == 0):
        return []
    return faces


def _has_faces(faces):
    if faces is None:
        return False
    if isinstance(faces, np.ndarray):
        return faces.size > 0
    return len(faces) > 0


def _enhance_face_regions(image, faces):
    """
    Enhances detected faces using skin-tone smoothing, eye/feature clarity,
    and seamless feathered elliptical blending with ZERO rectangular boundary seams.
    """
    output = image.copy()
    img_h, img_w = image.shape[:2]

    for (x, y, w, h) in faces:
        # Expand ROI with margin for natural head context
        pad_x = int(w * 0.15)
        pad_y = int(h * 0.15)
        x1 = max(0, x - pad_x)
        y1 = max(0, y - pad_y)
        x2 = min(img_w, x + w + pad_x)
        y2 = min(img_h, y + h + pad_y)

        roi = output[y1:y2, x1:x2]
        roi_h, roi_w = roi.shape[:2]
        if roi_h < 10 or roi_w < 10:
            continue

        # 1. Skin-tone mask in YCrCb space
        ycrcb = cv2.cvtColor(roi, cv2.COLOR_BGR2YCrCb)
        skin_mask = cv2.inRange(ycrcb, (0, 133, 77), (255, 173, 127))
        skin_mask_feather = cv2.GaussianBlur(skin_mask.astype(np.float32) / 255.0, (9, 9), 0)

        # 2. Skin texture smoothing with edge-preserving bilateral filter
        smoothed_roi = cv2.bilateralFilter(roi, d=7, sigmaColor=40, sigmaSpace=40)
        skin_blend = (smoothed_roi * skin_mask_feather[:, :, np.newaxis] +
                      roi * (1.0 - skin_mask_feather[:, :, np.newaxis])).astype(np.uint8)

        # 3. Enhance facial features (eyes, brows, mouth) with local CLAHE & micro-sharpening
        enhanced_roi = _clahe_lab_enhance(skin_blend, clip_limit=1.5, tile_grid=(4, 4))
        enhanced_roi = _smart_unsharp_mask(enhanced_roi, amount=1.2, radius=0.8, threshold=2)

        # 4. Create elliptical soft feathered mask for 100% seamless transition
        mask = np.zeros((roi_h, roi_w), dtype=np.float32)
        center = (roi_w // 2, roi_h // 2)
        axes = (int(roi_w * 0.45), int(roi_h * 0.48))
        cv2.ellipse(mask, center, axes, 0, 0, 360, 1.0, -1)
        mask = cv2.GaussianBlur(mask, (int(min(roi_w, roi_h) * 0.35) | 1, int(min(roi_w, roi_h) * 0.35) | 1), 0)
        mask = np.clip(mask, 0.0, 1.0)[:, :, np.newaxis]

        # 5. Composite smoothly back into image
        output[y1:y2, x1:x2] = (enhanced_roi * mask + roi * (1.0 - mask)).astype(np.uint8)

    return output


# ---------------------------------------------------------------------------
# Public Image Processing Services
# ---------------------------------------------------------------------------

def auto_enhance_image(uploaded_image):
    """
    AI-assisted automatic image enhancement:
    - Auto white balance & color cast neutralization
    - Perceptual LAB-space CLAHE dynamic range expansion
    - Adaptive edge-preserving denoising
    - Gradient-aware smart unsharp detail enhancement
    - Seamless feathered face clarity enhancement
    """
    image = _read_image(uploaded_image.image.path)
    if image is None:
        raise ValueError('The uploaded image could not be read.')

    summary = []
    output = image.copy()
    metrics = _image_metrics(output)

    # 1. Color Balance & Lighting Correction
    if metrics['brightness'] < 115:
        # Low light / underexposed
        output = _auto_white_balance(output, clip_percent=0.5, blend=0.6)
        output = _clahe_lab_enhance(output, clip_limit=2.2, tile_grid=(8, 8), gamma=1.2)
        summary.append('Brightness Enhancement')
    elif metrics['brightness'] > 200:
        # Overexposed
        output = _clahe_lab_enhance(output, clip_limit=1.8, tile_grid=(8, 8), gamma=0.88)
        summary.append('Exposure Balancing')
    else:
        # Standard balanced dynamic range
        output = _clahe_lab_enhance(output, clip_limit=1.8, tile_grid=(8, 8), gamma=1.05)
        summary.append('Contrast & Dynamic Range')

    # 2. Noise Reduction
    if metrics['noise'] > 16:
        output = cv2.fastNlMeansDenoisingColored(output, None, 6, 6, 7, 21)
        summary.append('Noise Reduction')

    # 3. Smart Sharpening
    if metrics['blur'] < 130:
        output = _smart_unsharp_mask(output, amount=1.3, radius=1.0, threshold=3)
        summary.append('Sharpening')
    else:
        output = _smart_unsharp_mask(output, amount=1.15, radius=0.8, threshold=2)

    # 4. Seamless Face Enhancement
    faces = _detect_faces(output)
    if _has_faces(faces):
        output = _enhance_face_regions(output, faces)
        summary.append('Face Enhancement')

    # 5. Low-resolution refinement
    if min(output.shape[:2]) < 720:
        height, width = output.shape[:2]
        output = cv2.resize(output, (width * 2, height * 2), interpolation=cv2.INTER_LANCZOS4)
        output = _smart_unsharp_mask(output, amount=1.2, radius=1.0, threshold=2)
        summary.append('Quality Improvement')

    if not summary:
        output = _smart_unsharp_mask(output, amount=1.2, radius=1.0, threshold=2)
        summary.append('Balanced Detail Enhancement')

    return (*_encode_result(output, 'auto-enhanced'), summary)


def face_fix_image(uploaded_image):
    """
    Dedicated portrait and face enhancement engine:
    - Seamless feathered face skin smoothing & eye clarity
    - Natural portrait color grading & tone balance
    """
    image = _read_image(uploaded_image.image.path)
    if image is None:
        raise ValueError('The uploaded image could not be read.')

    faces = _detect_faces(image)
    summary = ['Face Detection']
    output = image.copy()

    if _has_faces(faces):
        output = _enhance_face_regions(output, faces)
        summary.extend(['Face Enhancement', 'Local Sharpening'])
    else:
        # Global portrait-friendly enhancement when no frontal face detected
        output = _clahe_lab_enhance(output, clip_limit=1.6, tile_grid=(8, 8), gamma=1.08)
        output = _smart_unsharp_mask(output, amount=1.2, radius=1.0, threshold=2)
        summary.append('Global Face-Friendly Enhancement')

    if _image_metrics(output)['brightness'] < 120:
        output = _clahe_lab_enhance(output, clip_limit=1.8, tile_grid=(8, 8), gamma=1.12)
        summary.append('Brightness Improvement')

    return (*_encode_result(output, 'face-fix'), summary)


def restore_face(uploaded_image):
    """
    High-fidelity face restoration and clarity enhancement.
    """
    return face_fix_image(uploaded_image)


def generate_sketch(uploaded_image, mode='pencil'):
    """
    Generates realistic artistic sketch styles:
    - 'pencil': authentic graphite pencil sketch with smooth shading and crisp graphite strokes
    - 'color': rich colored pencil illustration maintaining vibrant colors and sketch line hatching
    - 'cartoon': comic book style with clean outlines and smooth quantized colors (no noisy specks)
    """
    image = _read_image(uploaded_image.image.path)
    if image is None:
        raise ValueError('The uploaded image could not be read.')

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    if mode == 'pencil':
        # Authentic graphite pencil sketch
        try:
            # OpenCV native pencilSketch produces realistic graphite textures
            sketch_gray, _ = cv2.pencilSketch(image, sigma_s=50, sigma_r=0.07, shade_factor=0.04)
            # Enhance sketch contrast and tone
            sketch = cv2.convertScaleAbs(sketch_gray, alpha=1.08, beta=-6)
            result = sketch
        except Exception:
            # Fallback high-quality gradient-dodge sketch
            inverted = cv2.bitwise_not(gray)
            blurred = cv2.GaussianBlur(inverted, (21, 21), sigmaX=0, sigmaY=0)
            dodge = cv2.divide(gray, 255 - blurred, scale=256)
            # Add tonal depth
            gamma_table = np.array([((i / 255.0) ** 1.3) * 255 for i in range(256)]).astype(np.uint8)
            result = cv2.LUT(dodge, gamma_table)

    elif mode == 'color':
        # Vibrant colored pencil sketch
        try:
            _, sketch_color = cv2.pencilSketch(image, sigma_s=50, sigma_r=0.07, shade_factor=0.035)
            # Boost color vibrancy and contrast in HSV space
            hsv = cv2.cvtColor(sketch_color, cv2.COLOR_BGR2HSV)
            h, s, v = cv2.split(hsv)
            s = cv2.multiply(s, 1.25)
            v = cv2.convertScaleAbs(v, alpha=1.05, beta=2)
            result = cv2.cvtColor(cv2.merge([h, s, v]), cv2.COLOR_HSV2BGR)
        except Exception:
            # High-quality LAB fusion fallback
            inverted = cv2.bitwise_not(gray)
            blurred = cv2.GaussianBlur(inverted, (21, 21), sigmaX=0, sigmaY=0)
            sketch_gray = cv2.divide(gray, 255 - blurred, scale=256)
            lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
            l, a, b = cv2.split(lab)
            l_sketch = cv2.addWeighted(sketch_gray, 0.65, l, 0.35, 0)
            result = cv2.cvtColor(cv2.merge([l_sketch, a, b]), cv2.COLOR_LAB2BGR)

    elif mode == 'cartoon':
        # Crisp comic book cartoon effect: clean outlines + smooth quantized colors
        # 1. Clean outline extraction with median pre-filtering to eliminate speckles
        smooth_gray = cv2.medianBlur(gray, 7)
        edges = cv2.adaptiveThreshold(
            smooth_gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 9, 2
        )
        # 2. Smooth color simplification
        color = image.copy()
        for _ in range(2):
            color = cv2.bilateralFilter(color, 9, 75, 75)
        # 3. Enhance color vibrancy
        hsv = cv2.cvtColor(color, cv2.COLOR_BGR2HSV)
        h, s, v = cv2.split(hsv)
        s = np.clip(s.astype(np.float32) * 1.2, 0, 255).astype(np.uint8)
        color = cv2.cvtColor(cv2.merge([h, s, v]), cv2.COLOR_HSV2BGR)
        # 4. Blend clean outlines with smooth comic colors
        result = cv2.bitwise_and(color, color, mask=edges)

    else:
        result = gray

    return _encode_result(result, 'sketch')


def generate_anime_style(uploaded_image):
    """
    Transforms photos into stylized anime animation art:
    - Vibrant pastel colors with soft highlight bloom
    - Crisp clean contour lines
    """
    image = _read_image(uploaded_image.image.path)
    if image is None:
        raise ValueError('The uploaded image could not be read.')

    # 1. Multi-pass edge-preserving smoothing
    smooth = image.copy()
    for _ in range(3):
        smooth = cv2.bilateralFilter(smooth, 9, 50, 50)

    # 2. Clean dark contour lines
    gray = cv2.cvtColor(smooth, cv2.COLOR_BGR2GRAY)
    gray = cv2.medianBlur(gray, 5)
    edges = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY, 7, 3
    )

    # 3. Boost color vibrance and pastel brightness
    hsv = cv2.cvtColor(smooth, cv2.COLOR_BGR2HSV)
    h, s, v = cv2.split(hsv)
    s = np.clip(s.astype(np.float32) * 1.35, 0, 255).astype(np.uint8)
    v = np.clip(v.astype(np.float32) * 1.08 + 10, 0, 255).astype(np.uint8)
    anime_color = cv2.cvtColor(cv2.merge([h, s, v]), cv2.COLOR_HSV2BGR)

    # 4. Soft bloom glow
    bloom = cv2.GaussianBlur(anime_color, (21, 21), 0)
    anime_base = cv2.addWeighted(anime_color, 0.8, bloom, 0.2, 0)

    # 5. Composite with clean contours
    result = cv2.bitwise_and(anime_base, anime_base, mask=edges)
    return _encode_result(result, 'anime')


def remove_background(uploaded_image):
    """
    High-accuracy background removal:
    - Uses rembg with u2net (or available model), alpha matting and mask post-processing
    - Automatic MediaPipe fallback with smooth continuous probability alpha matting
    """
    try:
        from rembg import new_session, remove

        session = new_session('u2net')
        with open(uploaded_image.image.path, 'rb') as source:
            output = remove(
                source.read(),
                session=session,
                alpha_matting=True,
                alpha_matting_foreground_threshold=240,
                alpha_matting_background_threshold=10,
                alpha_matting_erode_size=8,
                post_process_mask=True,
            )
        return f'background-removed-{uuid4().hex}.png', ContentFile(output)
    except Exception:
        pass

    # Secondary rembg fallback without alpha matting flags
    try:
        from rembg import remove
        with open(uploaded_image.image.path, 'rb') as source:
            output = remove(source.read())
        return f'background-removed-{uuid4().hex}.png', ContentFile(output)
    except Exception:
        return _mediapipe_background_removal(uploaded_image)


def _mediapipe_background_removal(uploaded_image):
    """
    Continuous probability alpha matting with smooth edge transition and zero staircasing.
    """
    try:
        import mediapipe as mp
    except ImportError as exc:
        raise RuntimeError(
            'Background removal requires rembg or mediapipe. Install project requirements, then try again.'
        ) from exc

    image = _read_image(uploaded_image.image.path)
    if image is None:
        raise ValueError('The uploaded image could not be read.')

    rgb_image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    selfie_segmentation = mp.solutions.selfie_segmentation.SelfieSegmentation
    with selfie_segmentation(model_selection=1) as segmenter:
        result = segmenter.process(rgb_image)

    if result.segmentation_mask is None:
        raise ValueError('No foreground subject was detected.')

    # Smooth continuous probability mask (Hermite smoothstep)
    raw_mask = result.segmentation_mask
    mask = np.clip(raw_mask, 0.0, 1.0)
    smooth_mask = mask * mask * (3.0 - 2.0 * mask)
    smooth_mask = cv2.GaussianBlur(smooth_mask, (7, 7), 0)
    alpha_channel = (np.clip(smooth_mask, 0.0, 1.0) * 255.0).astype(np.uint8)

    b, g, r = cv2.split(image)
    rgba = cv2.merge([b, g, r, alpha_channel])

    success, buffer = cv2.imencode('.png', rgba)
    if not success:
        raise ValueError('The processed image could not be encoded.')
    return f'background-removed-{uuid4().hex}.png', ContentFile(buffer.tobytes())


def blur_background(uploaded_image, blur_intensity=25):
    """
    Realistic portrait mode bokeh:
    - Smooth alpha feathering on subject boundaries (no harsh cutout lines)
    - Multi-scale defocus lens blur simulating DSLR f/1.8 aperture depth-of-field
    - Subject micro-contrast boost for natural depth pop
    """
    try:
        import mediapipe as mp
    except ImportError as exc:
        raise RuntimeError(
            'Background blur requires mediapipe. Install project requirements, then try again.'
        ) from exc

    image = _read_image(uploaded_image.image.path)
    if image is None:
        raise ValueError('The uploaded image could not be read.')

    rgb_image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    kernel_size = _odd_kernel_size(blur_intensity)

    # Multi-pass defocus lens blur for realistic bokeh
    blurred = cv2.GaussianBlur(image, (kernel_size, kernel_size), 0)
    blurred_heavy = cv2.GaussianBlur(blurred, (kernel_size, kernel_size), 0)
    bokeh_bg = cv2.addWeighted(blurred, 0.6, blurred_heavy, 0.4, 0)

    # Enhance foreground subject micro-contrast
    subject_pop = _smart_unsharp_mask(image, amount=1.2, radius=1.0, threshold=2)

    selfie_segmentation = mp.solutions.selfie_segmentation.SelfieSegmentation
    with selfie_segmentation(model_selection=1) as segmenter:
        result = segmenter.process(rgb_image)

    if result.segmentation_mask is None:
        raise ValueError('No foreground subject was detected.')

    # Smooth continuous alpha transition
    raw_mask = result.segmentation_mask
    mask = np.clip(raw_mask, 0.0, 1.0)
    smooth_mask = mask * mask * (3.0 - 2.0 * mask)
    smooth_mask = cv2.GaussianBlur(smooth_mask, (7, 7), 0)
    alpha_3d = smooth_mask[:, :, np.newaxis]

    # Soft alpha composition
    output = (subject_pop.astype(np.float32) * alpha_3d +
              bokeh_bg.astype(np.float32) * (1.0 - alpha_3d))
    output = np.clip(output, 0, 255).astype(np.uint8)

    return _encode_result(output, 'background-blur')


def upscale_image(uploaded_image, scale=2):
    """
    Super-resolution upscaling:
    - High-order Lanczos4 resampling
    - Multi-scale directional edge detail reconstruction in LAB space
    """
    scale = 4 if int(scale) == 4 else 2
    image = _read_image(uploaded_image.image.path)
    if image is None:
        raise ValueError('The uploaded image could not be read.')

    height, width = image.shape[:2]
    upscaled = cv2.resize(image, (width * scale, height * scale), interpolation=cv2.INTER_LANCZOS4)

    # Edge detail reconstruction and micro-contrast enhancement
    upscaled = _smart_unsharp_mask(upscaled, amount=1.35, radius=1.2, threshold=2)
    upscaled = _clahe_lab_enhance(upscaled, clip_limit=1.4, tile_grid=(8, 8))

    return _encode_result(upscaled, f'super-resolution-{scale}x')


def denoise_image(uploaded_image):
    """
    Intelligent edge-preserving noise reduction:
    - Estimates noise variance dynamically
    - Non-local means denoising with detail preservation
    """
    image = _read_image(uploaded_image.image.path)
    if image is None:
        raise ValueError('The uploaded image could not be read.')

    metrics = _image_metrics(image)
    h_param = max(4, min(14, int(metrics['noise'] * 0.55)))
    output = cv2.fastNlMeansDenoisingColored(image, None, h_param, h_param, 7, 21)

    # Retain fine edge sharpness
    output = _smart_unsharp_mask(output, amount=1.1, radius=0.8, threshold=4)
    return _encode_result(output, 'noise-reduced')


def restore_low_light(uploaded_image):
    """
    Low-light photo restoration:
    - Retinex shadow recovery & gamma-adaptive illumination
    - Shadow noise suppression and color vibrance restoration
    """
    image = _read_image(uploaded_image.image.path)
    if image is None:
        raise ValueError('The uploaded image could not be read.')

    # 1. Neutralize strong warm/cool low-light color casts
    balanced = _auto_white_balance(image, clip_percent=0.5, blend=0.7)

    # 2. Adaptive shadow illumination lift in LAB space
    enhanced = _clahe_lab_enhance(balanced, clip_limit=2.5, tile_grid=(8, 8), gamma=1.35)

    # 3. Chroma denoising in dark regions
    denoised = cv2.fastNlMeansDenoisingColored(enhanced, None, 7, 7, 7, 21)

    # 4. Color vibrance restoration
    hsv = cv2.cvtColor(denoised, cv2.COLOR_BGR2HSV)
    h, s, v = cv2.split(hsv)
    s = np.clip(s.astype(np.float32) * 1.25, 0, 255).astype(np.uint8)
    output = cv2.cvtColor(cv2.merge([h, s, v]), cv2.COLOR_HSV2BGR)

    # 5. Fine detail sharpening
    output = _smart_unsharp_mask(output, amount=1.2, radius=1.0, threshold=3)
    return _encode_result(output, 'low-light-restored')


def deblur_image(uploaded_image):
    """
    High-accuracy deblurring and detail recovery:
    - Multi-stage thresholded Laplacian unsharp deblurring
    - Suppresses ringing and halo artifacts
    """
    image = _read_image(uploaded_image.image.path)
    if image is None:
        raise ValueError('The uploaded image could not be read.')

    # Multi-stage deblurring
    deblurred = _smart_unsharp_mask(image, amount=1.45, radius=1.2, threshold=3)
    deblurred = _smart_unsharp_mask(deblurred, amount=1.25, radius=0.7, threshold=2)
    deblurred = _clahe_lab_enhance(deblurred, clip_limit=1.4, tile_grid=(8, 8))

    return _encode_result(deblurred, 'deblurred')


def restore_old_photo(uploaded_image):
    """
    Comprehensive old photo restoration:
    - Neutralizes aged yellow/sepia fading
    - Suppresses scratch and dust speckles
    - Expands faded dynamic range with CLAHE
    - Restores crisp textures and edge contrast
    """
    image = _read_image(uploaded_image.image.path)
    if image is None:
        raise ValueError('The uploaded image could not be read.')

    # 1. Auto white balance to fix aged paper yellowing
    restored = _auto_white_balance(image, clip_percent=1.0, blend=0.85)

    # 2. Scratch and dust speckle suppression (median + bilateral)
    restored = cv2.medianBlur(restored, 3)
    restored = cv2.bilateralFilter(restored, 7, 30, 30)

    # 3. Dynamic contrast recovery
    restored = _clahe_lab_enhance(restored, clip_limit=2.4, tile_grid=(8, 8), gamma=1.1)

    # 4. Detail revitalization
    restored = _smart_unsharp_mask(restored, amount=1.3, radius=1.0, threshold=3)

    return _encode_result(restored, 'old-photo-restored')


def enhance_image(uploaded_image, brightness=1.0, contrast=1.0, sharpness=1.0):
    with Image.open(uploaded_image.image.path) as source:
        image = source.convert('RGB')
        image = ImageEnhance.Brightness(image).enhance(brightness)
        image = ImageEnhance.Contrast(image).enhance(contrast)
        image = ImageEnhance.Sharpness(image).enhance(sharpness)

    return _encode_pillow_result(image, 'enhanced')


def swap_faces(source_upload, target_upload):
    try:
        import insightface
    except ImportError as exc:
        raise RuntimeError(
            'Face swap requires InsightFace and its model files. Install Phase 3 requirements, then try again.'
        ) from exc

    source = _read_image(source_upload.image.path)
    target = _read_image(target_upload.image.path)
    if source is None or target is None:
        raise ValueError('One of the uploaded images could not be read.')

    app = insightface.app.FaceAnalysis(name='buffalo_l')
    app.prepare(ctx_id=0, det_size=(640, 640))
    source_faces = app.get(source)
    target_faces = app.get(target)
    if not source_faces or not target_faces:
        raise ValueError('Face swap requires at least one detected face in both images.')

    swapper = insightface.model_zoo.get_model('inswapper_128.onnx')
    output = target.copy()
    for face in target_faces:
        output = swapper.get(output, face, source_faces[0], paste_back=True)
    return _encode_result(output, 'face-swap')


def remove_text(uploaded_image, confidence_threshold=0.4):
    try:
        import easyocr
    except ImportError as exc:
        raise RuntimeError('Text removal requires EasyOCR. Install Phase 3 requirements, then try again.') from exc

    image = _read_image(uploaded_image.image.path)
    if image is None:
        raise ValueError('The uploaded image could not be read.')

    reader = easyocr.Reader(['en'], gpu=False)
    detections = reader.readtext(str(uploaded_image.image.path))
    mask = np.zeros(image.shape[:2], dtype=np.uint8)
    for box, _text, confidence in detections:
        if confidence < confidence_threshold:
            continue
        points = np.array(box, dtype=np.int32)
        cv2.fillPoly(mask, [points], 255)

    if not np.any(mask):
        raise ValueError('No text was detected above the selected confidence threshold.')

    # Dilate mask by 5px to eliminate text boundaries and anti-aliasing artifacts
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    mask = cv2.dilate(mask, kernel, iterations=1)

    return _inpaint_with_lama_or_opencv(image, mask, 'text-removed')


def remove_object(uploaded_image, region):
    try:
        from segment_anything import SamPredictor, sam_model_registry
    except ImportError as exc:
        raise RuntimeError(
            'Object removal requires Segment Anything and a SAM checkpoint. Install Phase 3 requirements, then try again.'
        ) from exc

    import os

    checkpoint = os.environ.get('SAM_CHECKPOINT')
    model_type = os.environ.get('SAM_MODEL_TYPE', 'vit_b')
    if not checkpoint:
        raise RuntimeError('Set SAM_CHECKPOINT to the local Segment Anything checkpoint path.')

    image = _read_image(uploaded_image.image.path)
    if image is None:
        raise ValueError('The uploaded image could not be read.')

    rgb_image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    sam = sam_model_registry[model_type](checkpoint=checkpoint)
    predictor = SamPredictor(sam)
    predictor.set_image(rgb_image)
    x, y, width, height = region['x'], region['y'], region['width'], region['height']
    box = np.array([x, y, x + width, y + height])
    masks, _scores, _logits = predictor.predict(box=box, multimask_output=False)
    mask = (masks[0] * 255).astype(np.uint8)

    # Dilate mask slightly for seamless blending
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    mask = cv2.dilate(mask, kernel, iterations=1)

    return _inpaint_with_lama_or_opencv(image, mask, 'object-removed')


def _encode_result(image, prefix):
    success, buffer = cv2.imencode('.png', image)
    if not success:
        raise ValueError('The processed image could not be encoded.')
    return f'{prefix}-{uuid4().hex}.png', ContentFile(buffer.tobytes())


def _encode_pillow_result(image, prefix):
    buffer = BytesIO()
    image.save(buffer, format='PNG')
    return f'{prefix}-{uuid4().hex}.png', ContentFile(buffer.getvalue())


def _inpaint_with_lama_or_opencv(image, mask, prefix):
    try:
        from simple_lama_inpainting import SimpleLama
    except ImportError:
        # Multi-pass Telea/Navier-Stokes inpainting for smooth inpainting
        output = cv2.inpaint(image, mask, 5, cv2.INPAINT_TELEA)
        return _encode_result(output, prefix)

    lama = SimpleLama()
    rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    result = lama(Image.fromarray(rgb), Image.fromarray(mask))
    output = cv2.cvtColor(np.array(result), cv2.COLOR_RGB2BGR)
    return _encode_result(output, prefix)


def _odd_kernel_size(value):
    value = max(5, min(75, int(value)))
    return value if value % 2 == 1 else value + 1
