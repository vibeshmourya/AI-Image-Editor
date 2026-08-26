from .models import ProcessedImage


WIZARD_SESSION_KEY = 'imagestudio_wizard'

CATEGORIES = [
    {
        'key': 'enhance',
        'icon': 'stars',
        'title': 'Enhance & Restore',
        'description': 'Improve image quality and restore damaged photos.',
        'mode': 'automatic',
    },
    {
        'key': 'face_fix',
        'icon': 'person-bounding-box',
        'title': 'Face Fix',
        'description': 'Automatically detect faces and improve face clarity.',
        'mode': 'automatic',
    },
    {
        'key': 'background',
        'icon': 'image',
        'title': 'Background Editing',
        'description': 'Modify, blur, remove, or replace backgrounds.',
        'mode': 'manual',
    },
    {
        'key': 'artistic',
        'icon': 'palette',
        'title': 'Artistic Effects',
        'description': 'Convert photos into sketches and artistic styles.',
        'mode': 'manual',
    },
    {
        'key': 'cleanup',
        'icon': 'eraser',
        'title': 'Cleanup Tools',
        'description': 'Remove unwanted text or objects.',
        'mode': 'manual',
    },
]

TOOLS = {
    'background': [
        {'key': 'background_removal', 'name': 'Remove Background', 'description': 'Create a transparent PNG cutout.', 'eta': '30 sec'},
        {'key': 'background_blur', 'name': 'Blur Background', 'description': 'Keep the subject sharp and blur the scene.', 'eta': '30 sec'},
        {'key': 'replace_background', 'name': 'Replace Background', 'description': 'Prepare a clean cutout for replacement.', 'eta': '45 sec'},
    ],
    'artistic': [
        {'key': 'pencil_sketch', 'name': 'Pencil Sketch', 'description': 'Turn the image into a graphite style sketch.', 'eta': '5 sec'},
        {'key': 'color_sketch', 'name': 'Color Sketch', 'description': 'Blend sketch lines with original color.', 'eta': '5 sec'},
        {'key': 'cartoon', 'name': 'Cartoon Effect', 'description': 'Create bold outlines and smooth colors.', 'eta': '5 sec'},
        {'key': 'anime_style', 'name': 'Anime Style Transformation', 'description': 'Apply a stylized cartoon-like effect.', 'eta': '10 sec'},
    ],
    'cleanup': [
        {'key': 'text_removal', 'name': 'Remove Text', 'description': 'Detect text and inpaint the area.', 'eta': '45 sec'},
        {'key': 'object_removal', 'name': 'Remove Objects', 'description': 'Select an area and remove the object.', 'eta': '60 sec'},
    ],
}

AUTOMATIC_WORKFLOWS = {
    'enhance': {
        'key': 'auto_enhance',
        'category': 'enhance',
        'name': 'AI Auto Enhance',
        'description': 'Analyze blur, noise, brightness, resolution, and faces, then apply the best available improvements.',
        'eta': '10 sec',
        'possible_operations': [
            'Sharpening',
            'Noise Reduction',
            'Brightness Improvement',
            'Face Enhancement',
            'Quality Restoration',
        ],
    },
    'face_fix': {
        'key': 'face_fix',
        'category': 'face_fix',
        'name': 'Face Fix',
        'description': 'Detect faces and automatically improve clarity, contrast, and local detail.',
        'eta': '15 sec',
        'possible_operations': [
            'Face Detection',
            'Face Enhancement',
            'Local Sharpening',
            'Brightness Improvement',
        ],
    },
}

TOOL_LOOKUP = {
    tool['key']: {**tool, 'category': category}
    for category, tools in TOOLS.items()
    for tool in tools
}
TOOL_LOOKUP.update({workflow['key']: workflow for workflow in AUTOMATIC_WORKFLOWS.values()})

AUTOMATIC_CATEGORIES = set(AUTOMATIC_WORKFLOWS)
MANUAL_CATEGORIES = set(TOOLS)

WIZARD_STEPS = [
    ('upload', 'Upload Image'),
    ('category', 'Select Category'),
    ('tool', 'Select Tool'),
    ('processing', 'Processing'),
    ('result', 'Result'),
]

QUEUED_TOOLS = {
    'background_removal': ProcessedImage.TOOL_BACKGROUND_REMOVAL,
    'replace_background': ProcessedImage.TOOL_BACKGROUND_REMOVAL,
    'background_blur': ProcessedImage.TOOL_BACKGROUND_BLUR,
    'face_swap': ProcessedImage.TOOL_FACE_SWAP,
    'text_removal': ProcessedImage.TOOL_TEXT_REMOVAL,
    'object_removal': ProcessedImage.TOOL_OBJECT_REMOVAL,
}


def get_wizard_state(request):
    return request.session.setdefault(WIZARD_SESSION_KEY, {})


def save_wizard_state(request, state):
    request.session[WIZARD_SESSION_KEY] = state
    request.session.modified = True


def clear_wizard_state(request):
    request.session.pop(WIZARD_SESSION_KEY, None)
    request.session.modified = True
