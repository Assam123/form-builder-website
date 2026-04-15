// FormCraft — Shared Utilities & API Client
const API = 'http://localhost:8087/api';

// --- API Client ---
const api = {
  async request(method, path, body = null) {
    const opts = {
      method,
      headers: { 'Content-Type': 'application/json' },
    };
    if (body) opts.body = JSON.stringify(body);
    const res = await fetch(API + path, opts);
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Request failed' }));
      throw new Error(err.detail || 'Request failed');
    }
    return res.json();
  },
  get: (path) => api.request('GET', path),
  post: (path, body) => api.request('POST', path, body),
  put: (path, body) => api.request('PUT', path, body),
  delete: (path) => api.request('DELETE', path),
  // Forms
  createForm: (data) => api.post('/forms', data),
  getForms: (status) => api.get(`/forms${status ? '?status=' + status : ''}`),
  getForm: (id) => api.get(`/forms/${id}`),
  updateForm: (id, data) => api.put(`/forms/${id}`, data),
  publishForm: (id, opts) => api.post(`/forms/${id}/publish`, opts || {}),
  unpublishForm: (id) => api.post(`/forms/${id}/unpublish`, {}),
  closeForm: (id) => api.post(`/forms/${id}/close`, {}),
  deleteForm: (id) => api.delete(`/forms/${id}`),
  duplicateForm: (id) => api.post(`/forms/${id}/duplicate`, {}),
  getFormStats: (id) => api.get(`/forms/${id}/stats`),
  getResponses: (id) => api.get(`/forms/${id}/responses`),
  deleteResponse: (formId, responseId) => api.delete(`/forms/${formId}/responses/${responseId}`),
  getSummary: () => api.get('/admin/summary'),
  // Public
  getPublicForm: (id, password) => api.get(`/public/forms/${id}${password ? '?password=' + encodeURIComponent(password) : ''}`),
  submitForm: (id, data) => api.post(`/public/forms/${id}/submit`, data),
};

// --- Toast Notifications ---
function showToast(msg, type = '') {
  let container = document.querySelector('.toast-container');
  if (!container) {
    container = document.createElement('div');
    container.className = 'toast-container';
    document.body.appendChild(container);
  }
  const toast = document.createElement('div');
  toast.className = `toast ${type}`;
  toast.textContent = msg;
  container.appendChild(toast);
  requestAnimationFrame(() => toast.classList.add('show'));
  setTimeout(() => {
    toast.classList.remove('show');
    setTimeout(() => toast.remove(), 300);
  }, 3000);
}

// --- Format date ---
function formatDate(iso) {
  if (!iso) return '—';
  const d = new Date(iso);
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric', hour: '2-digit', minute: '2-digit' });
}

function formatDateShort(iso) {
  if (!iso) return '—';
  return new Date(iso).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
}

// --- Field type info ---
const FIELD_TYPES = [
  { type: 'text', label: 'Short Text', icon: '✍️' },
  { type: 'textarea', label: 'Long Text', icon: '📝' },
  { type: 'email', label: 'Email', icon: '✉️' },
  { type: 'phone', label: 'Phone', icon: '📞' },
  { type: 'number', label: 'Number', icon: '🔢' },
  { type: 'url', label: 'Website URL', icon: '🔗' },
  { type: 'date', label: 'Date', icon: '📅' },
  { type: 'time', label: 'Time', icon: '⏰' },
  { type: 'select', label: 'Dropdown', icon: '▼' },
  { type: 'radio', label: 'Multiple Choice', icon: '⚬' },
  { type: 'checkbox', label: 'Checkboxes', icon: '☑' },
  { type: 'rating', label: 'Star Rating', icon: '⭐' },
  { type: 'file', label: 'File Upload', icon: '📎' },
  { type: 'divider', label: 'Divider', icon: '—' },
  { type: 'heading', label: 'Heading', icon: 'H' },
];

function getFieldTypeInfo(type) {
  return FIELD_TYPES.find(f => f.type === type) || { type, label: type, icon: '?' };
}

// --- Generate unique ID ---
function genId() {
  return 'f_' + Math.random().toString(36).substr(2, 8);
}

// --- Modal helpers ---
function openModal(id) {
  document.getElementById(id)?.classList.add('open');
}

function closeModal(id) {
  document.getElementById(id)?.classList.remove('open');
}

// Copy to clipboard
async function copyToClipboard(text) {
  try {
    await navigator.clipboard.writeText(text);
    showToast('Copied to clipboard', 'success');
  } catch {
    showToast('Failed to copy', 'error');
  }
}

// Status badge HTML
function statusBadge(status) {
  const labels = { published: 'Live', draft: 'Draft', closed: 'Closed', expired: 'Expired' };
  return `<span class="badge badge-${status}">${labels[status] || status}</span>`;
}

// Confirm dialog
function confirmAction(msg, fn) {
  if (confirm(msg)) fn();
}

// Time ago
function timeAgo(iso) {
  const diff = (Date.now() - new Date(iso).getTime()) / 1000;
  if (diff < 60) return 'just now';
  if (diff < 3600) return Math.floor(diff / 60) + 'm ago';
  if (diff < 86400) return Math.floor(diff / 3600) + 'h ago';
  return Math.floor(diff / 86400) + 'd ago';
}

// Export responses to CSV
function exportCSV(fields, responses) {
  const headers = fields.filter(f => f.type !== 'divider' && f.type !== 'heading').map(f => f.label);
  headers.unshift('Submitted At');
  const rows = responses.map(r => {
    const row = [r.submitted_at];
    fields.filter(f => f.type !== 'divider' && f.type !== 'heading').forEach(f => {
      let val = r.data[f.id] || '';
      if (Array.isArray(val)) val = val.join('; ');
      row.push('"' + String(val).replace(/"/g, '""') + '"');
    });
    return row;
  });
  const csv = [headers.join(','), ...rows.map(r => r.join(','))].join('\n');
  const blob = new Blob([csv], { type: 'text/csv' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'responses.csv';
  a.click();
}