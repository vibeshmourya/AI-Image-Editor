const toggle = document.getElementById('themeToggle');
const savedTheme = localStorage.getItem('imagestudio-theme') || 'light';
document.documentElement.setAttribute('data-bs-theme', savedTheme);

if (toggle) {
  const setToggleLabel = (theme) => {
    toggle.innerHTML = theme === 'dark'
      ? '<i class="bi bi-sun"></i><span>Light</span>'
      : '<i class="bi bi-moon-stars"></i><span>Dark</span>';
  };
  setToggleLabel(savedTheme);
  toggle.addEventListener('click', () => {
    const current = document.documentElement.getAttribute('data-bs-theme');
    const next = current === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-bs-theme', next);
    localStorage.setItem('imagestudio-theme', next);
    setToggleLabel(next);
  });
}

const taskPanel = document.querySelector('[data-task-status-url]');
if (taskPanel && taskPanel.dataset.taskStatusUrl) {
  const statusUrl = taskPanel.dataset.taskStatusUrl;
  const resultUrl = taskPanel.dataset.resultUrl;
  const statusEl = document.getElementById('taskStatus');
  const labelEl = document.getElementById('taskProgressLabel');
  const barEl = document.getElementById('taskProgressBar');
  const messageEl = document.getElementById('taskMessage');

  const refreshTask = async () => {
    try {
      const response = await fetch(statusUrl);
      if (!response.ok) return;
      const data = await response.json();
      if (statusEl) statusEl.textContent = data.status;
      if (labelEl) labelEl.textContent = `${data.progress}%`;
      if (barEl) {
        barEl.style.width = `${data.progress}%`;
        barEl.textContent = `${data.progress}%`;
      }
      if (messageEl) messageEl.textContent = data.message || '';

      if (data.status === 'success') {
        window.clearInterval(timer);
        window.location.href = resultUrl || window.location.href;
      } else if (data.status === 'failed') {
        window.clearInterval(timer);
        if (barEl) {
          barEl.classList.remove('bg-primary');
          barEl.classList.add('bg-danger');
        }
        if (messageEl) {
          messageEl.className = 'text-danger fw-semibold mt-2';
        }
        const cancelBtn = taskPanel.querySelector('button[type="submit"]');
        if (cancelBtn) {
          cancelBtn.textContent = 'Back to Studio';
          cancelBtn.className = 'btn btn-primary';
          const form = cancelBtn.closest('form');
          if (form) {
            form.action = resultUrl ? resultUrl.replace('/result/', '/category/') : '/processing/studio/category/';
            form.method = 'get';
          }
        }
      }
    } catch (err) {
      console.error('Task refresh error:', err);
    }
  };

  const timer = window.setInterval(refreshTask, 1500);
  refreshTask();
}

const selector = document.getElementById('objectSelector');
if (selector) {
  const box = document.getElementById('selectionBox');
  const inputs = {
    x: document.getElementById('id_x'),
    y: document.getElementById('id_y'),
    width: document.getElementById('id_width'),
    height: document.getElementById('id_height'),
  };
  let start = null;

  const updateSelection = (event) => {
    const rect = selector.getBoundingClientRect();
    const x = Math.max(0, Math.min(event.clientX - rect.left, rect.width));
    const y = Math.max(0, Math.min(event.clientY - rect.top, rect.height));
    const left = Math.min(start.x, x);
    const top = Math.min(start.y, y);
    const width = Math.abs(x - start.x);
    const height = Math.abs(y - start.y);
    box.style.display = 'block';
    box.style.left = `${left}px`;
    box.style.top = `${top}px`;
    box.style.width = `${width}px`;
    box.style.height = `${height}px`;
    const img = selector.querySelector('img');
    const scaleX = img.naturalWidth / rect.width;
    const scaleY = img.naturalHeight / rect.height;
    inputs.x.value = Math.round(left * scaleX);
    inputs.y.value = Math.round(top * scaleY);
    inputs.width.value = Math.max(1, Math.round(width * scaleX));
    inputs.height.value = Math.max(1, Math.round(height * scaleY));
  };

  selector.addEventListener('pointerdown', (event) => {
    const rect = selector.getBoundingClientRect();
    start = {
      x: Math.max(0, Math.min(event.clientX - rect.left, rect.width)),
      y: Math.max(0, Math.min(event.clientY - rect.top, rect.height)),
    };
    selector.setPointerCapture(event.pointerId);
    updateSelection(event);
  });

  selector.addEventListener('pointermove', (event) => {
    if (start) updateSelection(event);
  });

  selector.addEventListener('pointerup', () => {
    start = null;
  });
}

const dropzone = document.getElementById('uploadDropzone');
if (dropzone) {
  const fileInput = dropzone.querySelector('input[type="file"]');
  const preview = document.getElementById('uploadPreview');
  const previewShell = document.getElementById('uploadPreviewShell');

  const showPreview = (file) => {
    if (!file || !file.type.startsWith('image/')) return;
    const url = URL.createObjectURL(file);
    if (preview) {
      preview.src = url;
    } else if (previewShell) {
      previewShell.innerHTML = `<img class="preview-image" src="${url}" alt="Selected image preview">`;
    }
    dropzone.classList.add('has-file');
  };

  dropzone.addEventListener('dragover', (event) => {
    event.preventDefault();
    dropzone.classList.add('drag-over');
  });

  dropzone.addEventListener('dragleave', () => {
    dropzone.classList.remove('drag-over');
  });

  dropzone.addEventListener('drop', (event) => {
    event.preventDefault();
    dropzone.classList.remove('drag-over');
    if (!fileInput || !event.dataTransfer.files.length) return;
    fileInput.files = event.dataTransfer.files;
    showPreview(event.dataTransfer.files[0]);
  });

  if (fileInput) {
    fileInput.addEventListener('change', () => showPreview(fileInput.files[0]));
  }
}

const comparisonRange = document.getElementById('comparisonRange');
const comparisonAfter = document.getElementById('comparisonAfter');
if (comparisonRange && comparisonAfter) {
  comparisonRange.addEventListener('input', () => {
    comparisonAfter.style.width = `${comparisonRange.value}%`;
  });
}

let zoomLevel = 1;
document.querySelectorAll('[data-zoom]').forEach((button) => {
  button.addEventListener('click', () => {
    zoomLevel += button.dataset.zoom === 'in' ? 0.1 : -0.1;
    zoomLevel = Math.max(0.8, Math.min(1.8, zoomLevel));
    document.querySelectorAll('.comparison-slider img').forEach((image) => {
      image.style.transform = `scale(${zoomLevel})`;
    });
  });
});

document.querySelectorAll('.toast').forEach((toastEl) => {
  const toast = bootstrap.Toast.getOrCreateInstance(toastEl, { delay: 4200 });
  toast.show();
});
