/**
 * PDF Craft Microservice Frontend Logic
 */

// Global state per tool
const state = {
    merge: { files: [] },
    split: { file: null },
    compress: { file: null },
    convert: { files: [] },
    watermark: { file: null },
    editText: { file: null, pages: [] },
    extractText: { file: null }
};

document.addEventListener('DOMContentLoaded', () => {
    initTheme();
    initTabs();
    initDropzones();
    initFormControls();
    checkHealth();
});

// --- Theme Management ---
function initTheme() {
    const toggleBtn = document.getElementById('theme-toggle');
    const htmlEl = document.documentElement;

    const savedTheme = localStorage.getItem('pdf_craft_theme');
    if (savedTheme) {
        htmlEl.classList.toggle('dark', savedTheme === 'dark');
    } else {
        htmlEl.classList.add('dark');
    }

    toggleBtn?.addEventListener('click', () => {
        const isDark = htmlEl.classList.toggle('dark');
        localStorage.setItem('pdf_craft_theme', isDark ? 'dark' : 'light');
    });
}

// --- Health Check ---
async function checkHealth() {
    try {
        const res = await fetch('/api/health');
        const data = await res.json();
        if (data.status === 'ok') {
            const badge = document.getElementById('health-badge');
            if (badge) badge.classList.remove('hidden');
        }
    } catch (e) {
        console.warn('Health check failed:', e);
    }
}

// --- Tab Switching ---
function initTabs() {
    const tabBtns = document.querySelectorAll('.tab-btn');
    const toolContents = document.querySelectorAll('.tool-content');

    tabBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            const targetTab = btn.getAttribute('data-tab');

            tabBtns.forEach(b => b.classList.remove('active'));
            toolContents.forEach(c => c.classList.add('hidden'));

            btn.classList.add('active');
            const targetContent = document.getElementById(`tool-${targetTab}`);
            if (targetContent) {
                targetContent.classList.remove('hidden');
            }
            hideAlert();
        });
    });
}

// --- Drag & Drop Handling ---
function initDropzones() {
    const dropzones = document.querySelectorAll('.dropzone');

    dropzones.forEach(dz => {
        const tool = dz.getAttribute('data-dropzone');
        const fileInput = document.getElementById(`${tool}-file-input`);

        dz.addEventListener('click', (e) => {
            if (e.target !== fileInput) {
                fileInput.click();
            }
        });

        fileInput.addEventListener('change', (e) => {
            handleFilesSelected(tool, Array.from(e.target.files));
        });

        ['dragenter', 'dragover'].forEach(eventName => {
            dz.addEventListener(eventName, (e) => {
                e.preventDefault();
                e.stopPropagation();
                dz.classList.add('dragover');
            }, false);
        });

        ['dragleave', 'drop'].forEach(eventName => {
            dz.addEventListener(eventName, (e) => {
                e.preventDefault();
                e.stopPropagation();
                dz.classList.remove('dragover');
            }, false);
        });

        dz.addEventListener('drop', (e) => {
            const dt = e.dataTransfer;
            const files = Array.from(dt.files);
            handleFilesSelected(tool, files);
        });
    });
}

function handleFilesSelected(tool, files) {
    if (!files || files.length === 0) return;

    if (tool === 'merge') {
        state.merge.files = [...state.merge.files, ...files];
        renderFileList('merge');
    } else if (tool === 'convert') {
        state.convert.files = [...state.convert.files, ...files];
        renderFileList('convert');
    } else {
        const file = files[0];
        state[tool].file = file;
        renderSingleFileInfo(tool, file);
        if (tool === 'editText') {
            extractTextBlocks(file);
        }
    }
    updateSubmitButtonState(tool);
}

function renderFileList(tool) {
    const listEl = document.getElementById(`${tool}-file-list`);
    if (!listEl) return;

    listEl.innerHTML = '';
    const files = state[tool].files;

    files.forEach((f, idx) => {
        const li = document.createElement('li');
        li.className = 'flex items-center justify-between p-3 bg-gray-100 dark:bg-gray-700/50 rounded-xl text-xs font-medium';
        li.innerHTML = `
            <div class="flex items-center space-x-2 truncate max-w-md">
                <i data-lucide="file-text" class="w-4 h-4 text-brand-500"></i>
                <span class="truncate">${f.name}</span>
                <span class="text-gray-400">(${formatBytes(f.size)})</span>
            </div>
            <button onclick="removeFileFromList('${tool}', ${idx})" class="text-red-500 hover:text-red-700 p-1">
                <i data-lucide="trash-2" class="w-4 h-4"></i>
            </button>
        `;
        listEl.appendChild(li);
    });
    if (window.lucide) lucide.createIcons();
}

function removeFileFromList(tool, idx) {
    state[tool].files.splice(idx, 1);
    renderFileList(tool);
    updateSubmitButtonState(tool);
}

function renderSingleFileInfo(tool, file) {
    const infoEl = document.getElementById(`${tool}-file-info`);
    const nameEl = document.getElementById(`${tool}-filename`);

    if (infoEl && nameEl) {
        nameEl.textContent = `${file.name} (${formatBytes(file.size)})`;
        infoEl.classList.remove('hidden');
    }
}

function clearFileInput(tool) {
    state[tool].file = null;
    const infoEl = document.getElementById(`${tool}-file-info`);
    const fileInput = document.getElementById(`${tool}-file-input`);
    if (infoEl) infoEl.classList.add('hidden');
    if (fileInput) fileInput.value = '';
    
    if (tool === 'editText') {
        const container = document.getElementById('edit-text-editor-container');
        if (container) container.classList.add('hidden');
    }
    updateSubmitButtonState(tool);
}

function updateSubmitButtonState(tool) {
    const btn = document.getElementById(`btn-submit-${tool}`);
    if (!btn) return;

    if (tool === 'merge') {
        btn.disabled = state.merge.files.length < 2;
    } else if (tool === 'convert') {
        btn.disabled = state.convert.files.length === 0;
    } else if (tool === 'editText') {
        btn.disabled = !state.editText.file;
    } else {
        btn.disabled = !state[tool].file;
    }
}

// --- Options Form Listeners ---
function initFormControls() {
    // Split Mode Toggle
    document.querySelectorAll('input[name="split-mode"]').forEach(radio => {
        radio.addEventListener('change', (e) => {
            const val = e.target.value;
            const rangeDiv = document.getElementById('split-opt-range');
            const everyDiv = document.getElementById('split-opt-every');

            if (rangeDiv) rangeDiv.classList.toggle('hidden', val !== 'range');
            if (everyDiv) everyDiv.classList.toggle('hidden', val !== 'every-n');
        });
    });

    // Watermark Type Toggle
    document.querySelectorAll('input[name="wm-type"]').forEach(radio => {
        radio.addEventListener('change', (e) => {
            const val = e.target.value;
            const textOpts = document.getElementById('wm-text-options');
            const imgOpts = document.getElementById('wm-image-options');

            if (textOpts) textOpts.classList.toggle('hidden', val !== 'text');
            if (imgOpts) imgOpts.classList.toggle('hidden', val !== 'image');
        });
    });

    // Opacity slider display update
    const opacityInput = document.getElementById('wm-opacity-input');
    const opacityVal = document.getElementById('wm-opacity-val');
    if (opacityInput && opacityVal) {
        opacityInput.addEventListener('input', (e) => {
            opacityVal.textContent = e.target.value;
        });
    }

    // Submit button event listeners
    document.getElementById('btn-submit-merge')?.addEventListener('click', submitMerge);
    document.getElementById('btn-submit-split')?.addEventListener('click', submitSplit);
    document.getElementById('btn-submit-compress')?.addEventListener('click', submitCompress);
    document.getElementById('btn-submit-convert')?.addEventListener('click', submitConvert);
    document.getElementById('btn-submit-watermark')?.addEventListener('click', submitWatermark);
    document.getElementById('btn-submit-apply-edits')?.addEventListener('click', submitApplyEdits);
    document.getElementById('btn-submit-extract')?.addEventListener('click', submitExtractText);
}

// --- Tool Submission Handlers ---

// 1. Merge
async function submitMerge() {
    if (state.merge.files.length < 2) return;
    const formData = new FormData();
    state.merge.files.forEach(f => formData.append('files', f));

    showSpinner('Merging PDF documents...');
    try {
        const res = await fetch('/api/merge', { method: 'POST', body: formData });
        const data = await res.json();
        hideSpinner();

        if (!res.ok) {
            showAlert(data.error || 'Failed to merge files.', 'error');
        } else {
            showDownloadModal(
                'PDFs Merged Successfully!',
                data.message,
                data.download_url,
                {
                    'Merged Filename': data.filename,
                    'Total Pages': data.total_pages,
                    'File Size': formatBytes(data.size_bytes)
                }
            );
        }
    } catch (err) {
        hideSpinner();
        showAlert(err.message, 'error');
    }
}

// 2. Split
async function submitSplit() {
    if (!state.split.file) return;
    const formData = new FormData();
    formData.append('file', state.split.file);

    const mode = document.querySelector('input[name="split-mode"]:checked')?.value || 'all';
    formData.append('mode', mode);

    if (mode === 'range') {
        formData.append('range', document.getElementById('split-range-input').value);
    } else if (mode === 'every-n') {
        formData.append('n', document.getElementById('split-n-input').value);
    }

    showSpinner('Splitting PDF pages...');
    try {
        const res = await fetch('/api/split', { method: 'POST', body: formData });
        const data = await res.json();
        hideSpinner();

        if (!res.ok) {
            showAlert(data.error || 'Failed to split file.', 'error');
        } else {
            showDownloadModal(
                'PDF Split Completed!',
                data.message,
                data.download_url,
                {
                    'Result Archive': data.filename,
                    'Result Type': data.result_type?.toUpperCase(),
                    'File Size': formatBytes(data.size_bytes)
                }
            );
        }
    } catch (err) {
        hideSpinner();
        showAlert(err.message, 'error');
    }
}

// 3. Compress
async function submitCompress() {
    if (!state.compress.file) return;
    const formData = new FormData();
    formData.append('file', state.compress.file);

    const quality = document.querySelector('input[name="compress-quality"]:checked')?.value || 'medium';
    formData.append('quality', quality);

    showSpinner('Compressing PDF streams and downsampling images...');
    try {
        const res = await fetch('/api/compress', { method: 'POST', body: formData });
        const data = await res.json();
        hideSpinner();

        if (!res.ok) {
            showAlert(data.error || 'Failed to compress file.', 'error');
        } else {
            showDownloadModal(
                'PDF Compression Completed!',
                `Reduced file size by ${data.savings_percent}%!`,
                data.download_url,
                {
                    'Original Size': formatBytes(data.original_size_bytes),
                    'Compressed Size': formatBytes(data.compressed_size_bytes),
                    'Savings Percentage': `${data.savings_percent}%`,
                    'Compression Ratio': `${data.compression_ratio}x`
                }
            );
        }
    } catch (err) {
        hideSpinner();
        showAlert(err.message, 'error');
    }
}

// 4. Convert
async function submitConvert() {
    if (state.convert.files.length === 0) return;
    const formData = new FormData();
    state.convert.files.forEach(f => formData.append('files', f));

    const targetFmt = document.getElementById('convert-target-format').value;
    formData.append('target_format', targetFmt);

    showSpinner(`Converting document to ${targetFmt.toUpperCase()}...`);
    try {
        const res = await fetch('/api/convert', { method: 'POST', body: formData });
        const data = await res.json();
        hideSpinner();

        if (!res.ok) {
            showAlert(data.error || 'Conversion failed.', 'error');
        } else {
            showDownloadModal(
                'Document Conversion Complete!',
                data.message,
                data.download_url,
                {
                    'Output Filename': data.filename,
                    'Target Format': targetFmt.toUpperCase(),
                    'File Size': formatBytes(data.size_bytes)
                }
            );
        }
    } catch (err) {
        hideSpinner();
        showAlert(err.message, 'error');
    }
}

// 5. Watermark
async function submitWatermark() {
    if (!state.watermark.file) return;
    const formData = new FormData();
    formData.append('file', state.watermark.file);

    const type = document.querySelector('input[name="wm-type"]:checked')?.value || 'text';
    formData.append('type', type);
    formData.append('position', document.getElementById('wm-position-input').value);
    formData.append('opacity', document.getElementById('wm-opacity-input').value);
    formData.append('pages', document.getElementById('wm-pages-input').value);

    if (type === 'text') {
        formData.append('text', document.getElementById('wm-text-input').value);
        formData.append('font_size', document.getElementById('wm-fontsize-input').value);
        formData.append('color', document.getElementById('wm-color-input').value);
        formData.append('rotation', document.getElementById('wm-rotation-input').value);
    } else {
        const wmImgFile = document.getElementById('wm-img-input').files[0];
        if (!wmImgFile) {
            showAlert('Please select a watermark image file.', 'error');
            return;
        }
        formData.append('watermark_image', wmImgFile);
    }

    showSpinner('Applying watermark overlay...');
    try {
        const res = await fetch('/api/watermark', { method: 'POST', body: formData });
        const data = await res.json();
        hideSpinner();

        if (!res.ok) {
            showAlert(data.error || 'Failed to apply watermark.', 'error');
        } else {
            showDownloadModal(
                'Watermark Applied!',
                data.message,
                data.download_url,
                {
                    'Watermarked Pages': data.watermarked_pages,
                    'Output Filename': data.filename,
                    'File Size': formatBytes(data.size_bytes)
                }
            );
        }
    } catch (err) {
        hideSpinner();
        showAlert(err.message, 'error');
    }
}

// 6. Text Edit (Extract Blocks & Apply)
async function extractTextBlocks(file) {
    const formData = new FormData();
    formData.append('file', file);

    showSpinner('Extracting text blocks from PDF...');
    try {
        const res = await fetch('/api/edit-text/extract', { method: 'POST', body: formData });
        const data = await res.json();
        hideSpinner();

        if (!res.ok) {
            showAlert(data.error || 'Failed to extract text blocks.', 'error');
        } else {
            state.editText.pages = data.pages || [];
            renderTextBlocksEditor(data.pages);
        }
    } catch (err) {
        hideSpinner();
        showAlert(err.message, 'error');
    }
}

function renderTextBlocksEditor(pages) {
    const container = document.getElementById('edit-text-editor-container');
    const listEl = document.getElementById('text-blocks-list');
    const badge = document.getElementById('block-count-badge');

    if (!container || !listEl) return;

    listEl.innerHTML = '';
    let totalBlocks = 0;

    pages.forEach(p => {
        p.blocks.forEach(b => {
            totalBlocks++;
            const blockDiv = document.createElement('div');
            blockDiv.className = 'p-3 bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700 text-xs space-y-2';
            
            blockDiv.innerHTML = `
                <div class="flex items-center justify-between text-gray-400">
                    <span>Page ${p.page} &bull; Block #${b.block_id} &bull; Font: ${b.font_name} (${b.font_size}pt)</span>
                </div>
                <input type="text" data-page="${p.page}" data-block="${b.block_id}" data-x0="${b.x0}" data-top="${b.top}" data-x1="${b.x1}" data-bottom="${b.bottom}" data-font="${b.font_name}" data-size="${b.font_size}" value="${escapeHtml(b.text)}" class="edit-block-input w-full px-3 py-2 rounded-lg border border-gray-300 dark:border-gray-600 bg-gray-50 dark:bg-gray-900 text-sm focus:ring-2 focus:ring-brand-500">
            `;
            listEl.appendChild(blockDiv);
        });
    });

    if (badge) badge.textContent = `${totalBlocks} Text Blocks Found`;
    container.classList.remove('hidden');
}

async function submitApplyEdits() {
    if (!state.editText.file) return;
    const inputs = document.querySelectorAll('.edit-block-input');
    const edits = [];

    inputs.forEach(input => {
        edits.push({
            page: parseInt(input.getAttribute('data-page')),
            block_id: parseInt(input.getAttribute('data-block')),
            x0: parseFloat(input.getAttribute('data-x0')),
            top: parseFloat(input.getAttribute('data-top')),
            x1: parseFloat(input.getAttribute('data-x1')),
            bottom: parseFloat(input.getAttribute('data-bottom')),
            font_name: input.getAttribute('data-font'),
            font_size: parseFloat(input.getAttribute('data-size')),
            text: input.value
        });
    });

    const formData = new FormData();
    formData.append('file', state.editText.file);
    formData.append('edits', JSON.stringify(edits));

    showSpinner('Reconstructing PDF with edited text...');
    try {
        const res = await fetch('/api/edit-text/apply', { method: 'POST', body: formData });
        const data = await res.json();
        hideSpinner();

        if (!res.ok) {
            showAlert(data.error || 'Failed to apply text edits.', 'error');
        } else {
            const fontNotes = (data.font_substitutions && data.font_substitutions.length > 0)
                ? data.font_substitutions.join('\n')
                : 'No font substitutions required.';

            showDownloadModal(
                'Text Edits Applied Successfully!',
                data.message,
                data.download_url,
                {
                    'Output Filename': data.filename,
                    'Font Substitution Notes': fontNotes,
                    'File Size': formatBytes(data.size_bytes)
                }
            );
        }
    } catch (err) {
        hideSpinner();
        showAlert(err.message, 'error');
    }
}

// 7. Extract Text
async function submitExtractText() {
    if (!state.extractText.file) return;
    const formData = new FormData();
    formData.append('file', state.extractText.file);

    const fmt = document.getElementById('extract-format-input').value;
    formData.append('format', fmt);

    showSpinner('Extracting text content...');
    try {
        const res = await fetch('/api/extract-text', { method: 'POST', body: formData });
        
        if (fmt === 'plain') {
            const plainText = await res.text();
            hideSpinner();
            showExtractOutput(plainText);
            return;
        }

        const data = await res.json();
        hideSpinner();

        if (!res.ok) {
            showAlert(data.error || 'Failed to extract text.', 'error');
        } else if (fmt === 'txt') {
            showDownloadModal(
                'Text Extracted to .txt File!',
                data.message,
                data.download_url,
                {
                    'Output File': data.filename,
                    'Character Count': data.character_count,
                    'File Size': formatBytes(data.size_bytes)
                }
            );
        } else { // json
            showExtractOutput(JSON.stringify(data, null, 2));
        }
    } catch (err) {
        hideSpinner();
        showAlert(err.message, 'error');
    }
}

function showExtractOutput(content) {
    const container = document.getElementById('extract-output-container');
    const pre = document.getElementById('extract-output-pre');
    if (container && pre) {
        pre.textContent = content;
        container.classList.remove('hidden');
    }
}

// --- Modals & Alert UI Helpers ---
function showSpinner(text) {
    const sp = document.getElementById('processing-spinner');
    const txt = document.getElementById('processing-text');
    if (txt) txt.textContent = text || 'Processing PDF request...';
    if (sp) sp.classList.remove('hidden');
}

function hideSpinner() {
    const sp = document.getElementById('processing-spinner');
    if (sp) sp.classList.add('hidden');
}

function showDownloadModal(title, message, downloadUrl, detailsObj) {
    const modal = document.getElementById('download-result-modal');
    const titleEl = document.getElementById('res-title');
    const msgEl = document.getElementById('res-message');
    const detailsEl = document.getElementById('res-details');
    const dlBtn = document.getElementById('res-download-btn');

    if (titleEl) titleEl.textContent = title;
    if (msgEl) msgEl.textContent = message;
    if (dlBtn) {
        dlBtn.href = downloadUrl;
        dlBtn.setAttribute('download', downloadUrl.split('/').pop());
    }

    if (detailsEl) {
        detailsEl.innerHTML = '';
        Object.entries(detailsObj).forEach(([k, v]) => {
            const div = document.createElement('div');
            div.innerHTML = `<span class="text-gray-400 font-sans">${k}:</span> <span class="text-brand-400 font-semibold">${v}</span>`;
            detailsEl.appendChild(div);
        });
    }

    if (modal) modal.classList.remove('hidden');
}

function closeDownloadModal() {
    const modal = document.getElementById('download-result-modal');
    if (modal) modal.classList.add('hidden');
}

function showAlert(message, type = 'error') {
    const alertEl = document.getElementById('global-alert');
    const msgEl = document.getElementById('alert-message');

    if (!alertEl || !msgEl) return;

    msgEl.textContent = message;
    alertEl.className = `mb-6 p-4 rounded-xl border flex items-center justify-between ${
        type === 'error'
            ? 'bg-red-500/10 border-red-500/20 text-red-600 dark:text-red-400'
            : 'bg-emerald-500/10 border-emerald-500/20 text-emerald-600 dark:text-emerald-400'
    }`;
    alertEl.classList.remove('hidden');
}

function hideAlert() {
    const alertEl = document.getElementById('global-alert');
    if (alertEl) alertEl.classList.add('hidden');
}

// Utility bytes format
function formatBytes(bytes, decimals = 2) {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const dm = decimals < 0 ? 0 : decimals;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(dm)) + ' ' + sizes[i];
}

function escapeHtml(text) {
    return text.replace(/[&<>"']/g, function(m) {
        return {
            '&': '&amp;',
            '<': '&lt;',
            '>': '&gt;',
            '"': '&quot;',
            "'": '&#039;'
        }[m];
    });
}
