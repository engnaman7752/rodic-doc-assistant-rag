import React, { useEffect, useState } from 'react';
import {
  Upload, RefreshCw, Replace, Trash2, FileText, BarChart3,
  MessageSquareWarning, Search, ShieldAlert, Play, Plus
} from 'lucide-react';
import { apiUrl } from '../api.js';

export default function AdminPanel({ user, token, onSwitchToAdmin, onOpenPdf }) {
  const [docs, setDocs] = useState([]);
  const [analytics, setAnalytics] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [runningEval, setRunningEval] = useState(false);
  const [uploadMsg, setUploadMsg] = useState('');
  const [replacingDocId, setReplacingDocId] = useState(null);
  const [showUploadForm, setShowUploadForm] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [filterType, setFilterType] = useState('all');

  const [form, setForm] = useState({
    title: '',
    doc_type: 'circular',
    issue_date: '2025-10-01',
    effective_date: '2025-10-05',
    package_scope: 'all',
    amends_doc_title: '',
    amends_clause: '',
    amendment_summary: ''
  });
  const [file, setFile] = useState(null);

  const fetchDocs = async () => {
    const res = await fetch(apiUrl('/api/documents'), {
      headers: { Authorization: `Bearer ${token}` }
    });
    if (res.ok) {
      const data = await res.json();
      setDocs(data.documents || []);
    }
  };

  const fetchAnalytics = async () => {
    if (!['admin', 'head_office'].includes(user.role)) {
      setAnalytics(null);
      return;
    }
    const res = await fetch(apiUrl('/api/admin/analytics'), {
      headers: { Authorization: `Bearer ${token}` }
    });
    if (res.ok) {
      const data = await res.json();
      setAnalytics(data);
    }
  };

  useEffect(() => {
    fetchDocs();
    fetchAnalytics();
  }, [token, user.role]);

  useEffect(() => {
    const hasPending = docs.some((d) => d.status === 'queued' || d.status === 'processing');
    if (!hasPending) return;
    const id = setInterval(fetchDocs, 1500);
    return () => clearInterval(id);
  }, [docs]);

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!file || !form.title) return;
    setSubmitting(true);
    setUploadMsg('');
    try {
      const fd = new FormData();
      fd.append('file', file);
      Object.entries(form).forEach(([k, v]) => fd.append(k, v));

      const res = await fetch(apiUrl('/api/documents'), {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
        body: fd
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'Upload failed');

      setUploadMsg(`Queued "${form.title}" (ID ${data.documentId}) for background indexing.`);
      setForm((f) => ({ ...f, title: '', amends_clause: '', amendment_summary: '' }));
      setFile(null);
      await fetchDocs();
    } catch (err) {
      setUploadMsg(`Error: ${err.message}`);
    } finally {
      setSubmitting(false);
    }
  };

  const handleReplace = async (docId, replacementFile) => {
    if (!replacementFile) return;
    setReplacingDocId(docId);
    try {
      const fd = new FormData();
      fd.append('file', replacementFile);
      const res = await fetch(apiUrl(`/api/documents/${docId}/replace`), {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
        body: fd
      });
      if (res.ok) await fetchDocs();
    } finally {
      setReplacingDocId(null);
    }
  };

  const handleDelete = async (docId) => {
    const res = await fetch(apiUrl(`/api/documents/${docId}`), {
      method: 'DELETE',
      headers: { Authorization: `Bearer ${token}` }
    });
    if (res.ok) fetchDocs();
  };

  const handleRunEval = async () => {
    setRunningEval(true);
    try {
      const res = await fetch(apiUrl('/api/admin/eval'), {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` }
      });
      if (res.ok) await fetchAnalytics();
    } finally {
      setRunningEval(false);
    }
  };

  const isAdmin = user.role === 'admin';
  const filteredDocs = docs.filter((d) => {
    const matchesSearch =
      !searchQuery.trim() ||
      d.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
      (d.filename || '').toLowerCase().includes(searchQuery.toLowerCase());
    if (!matchesSearch) return false;
    if (filterType === 'all') return true;
    if (filterType === 'ocr') return (d.ocrPages || []).length > 0;
    if (filterType === 'ready' || filterType === 'failed') return d.status === filterType;
    return d.docType === filterType;
  });

  const readyCount = docs.filter((d) => d.status === 'ready').length;
  const failedCount = docs.filter((d) => d.status === 'failed').length;

  return (
    <div className="admin-page">
      {!isAdmin && (
        <div className="role-callout">
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <ShieldAlert size={20} color="#1e3a8a" />
            <div>
              <strong>Engineer View ({user.packages.join(', ')}):</strong> You can browse and inspect PDFs permitted for your package.
              Upload, Replace, and Cost Analytics are restricted to <strong>Admin</strong>.
            </div>
          </div>
          <button className="btn-primary" onClick={onSwitchToAdmin}>
            Switch to Admin to Upload / Replace PDFs
          </button>
        </div>
      )}

      {analytics && (
        <div className="card">
          <div className="card-header-row">
            <h2 style={{ display: 'flex', alignItems: 'center', gap: 8, margin: 0 }}>
              <BarChart3 size={18} color="#1e3a8a" /> Metrics, Cost & Evaluation Overview
            </h2>
            <div style={{ display: 'flex', gap: 8 }}>
              {isAdmin && (
                <button className="btn-primary" onClick={handleRunEval} disabled={runningEval}>
                  <Play size={13} /> {runningEval ? 'Running 28Q Eval...' : 'Run 28-Question Eval'}
                </button>
              )}
              <button className="btn-secondary" onClick={fetchAnalytics}>
                <RefreshCw size={13} /> Refresh
              </button>
            </div>
          </div>
          <div className="stats-grid">
            <div className="stat-box">
              <div className="stat-label">Active LLM / Embeddings</div>
              <div className="stat-value" style={{ fontSize: 15 }}>
                {analytics.activeProviders.llm} / {analytics.activeProviders.embeddings}
              </div>
            </div>
            <div className="stat-box">
              <div className="stat-label">Total Answers Served</div>
              <div className="stat-value">{analytics.summary?.total_answers || 0}</div>
            </div>
            <div className="stat-box">
              <div className="stat-label">Avg Latency</div>
              <div className="stat-value">{analytics.summary?.avg_latency_ms || 0} ms</div>
            </div>
            <div className="stat-box">
              <div className="stat-label">Total Cost (USD)</div>
              <div className="stat-value">${Number(analytics.summary?.total_cost_usd || 0).toFixed(5)}</div>
            </div>
            {analytics.latestEval && analytics.latestEval.top5_recall != null && (
              <>
                <div className="stat-box">
                  <div className="stat-label">Eval Top-5 Recall</div>
                  <div className="stat-value" style={{ color: '#15803d' }}>
                    {(analytics.latestEval.top5_recall * 100).toFixed(1)}%
                  </div>
                </div>
                <div className="stat-box">
                  <div className="stat-label">Eval Citation Accuracy</div>
                  <div className="stat-value" style={{ color: '#15803d' }}>
                    {(analytics.latestEval.citation_accuracy * 100).toFixed(1)}%
                  </div>
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {isAdmin && (
        <div className="card">
          <div className="card-header-row">
            <h2 style={{ display: 'flex', alignItems: 'center', gap: 8, margin: 0 }}>
              <Upload size={18} color="#1e3a8a" /> Upload New PDF Document
            </h2>
            <button className="btn-secondary" onClick={() => setShowUploadForm((s) => !s)}>
              <Plus size={14} /> {showUploadForm ? 'Hide Form' : 'Show Upload Form'}
            </button>
          </div>
          {showUploadForm && (
            <form onSubmit={handleUpload}>
              <div className="form-grid">
                <div className="field">
                  <label>Document Title *</label>
                  <input
                    required
                    value={form.title}
                    onChange={(e) => setForm({ ...form, title: e.target.value })}
                    placeholder="e.g. Circular-07: Revised Bitumen Tack Coat"
                  />
                </div>
                <div className="field">
                  <label>Document Type</label>
                  <select value={form.doc_type} onChange={(e) => setForm({ ...form, doc_type: e.target.value })}>
                    <option value="contract_conditions">Contract Conditions</option>
                    <option value="technical_specification">Technical Specification</option>
                    <option value="quality_manual">Quality Manual</option>
                    <option value="circular">Circular (Amendment)</option>
                    <option value="mom">Minutes of Meeting (MoM)</option>
                    <option value="other">Other</option>
                  </select>
                </div>
                <div className="field">
                  <label>Issue Date *</label>
                  <input
                    type="date"
                    required
                    value={form.issue_date}
                    onChange={(e) => setForm({ ...form, issue_date: e.target.value })}
                  />
                </div>
                <div className="field">
                  <label>Effective Date *</label>
                  <input
                    type="date"
                    required
                    value={form.effective_date}
                    onChange={(e) => setForm({ ...form, effective_date: e.target.value })}
                  />
                </div>
                <div className="field">
                  <label>Package Scope</label>
                  <input
                    value={form.package_scope}
                    onChange={(e) => setForm({ ...form, package_scope: e.target.value })}
                    placeholder="all OR PKG-1 OR PKG-1,PKG-2"
                  />
                </div>
                <div className="field">
                  <label>PDF File *</label>
                  <input type="file" accept=".pdf,application/pdf" required onChange={(e) => setFile(e.target.files?.[0] || null)} />
                </div>
                {form.doc_type === 'circular' && (
                  <>
                    <div className="field">
                      <label>Amends Document</label>
                      <input
                        list="existing-doc-titles"
                        value={form.amends_doc_title}
                        onChange={(e) => setForm({ ...form, amends_doc_title: e.target.value })}
                        placeholder="Select or type target document"
                      />
                      <datalist id="existing-doc-titles">
                        {docs.filter((d) => d.docType !== 'circular').map((d) => (
                          <option key={d.id} value={d.title} />
                        ))}
                      </datalist>
                    </div>
                    <div className="field">
                      <label>Amends Clause</label>
                      <input
                        value={form.amends_clause}
                        onChange={(e) => setForm({ ...form, amends_clause: e.target.value })}
                        placeholder="e.g. 702.3"
                      />
                    </div>
                    <div className="field">
                      <label>Amendment Summary</label>
                      <input
                        value={form.amendment_summary}
                        onChange={(e) => setForm({ ...form, amendment_summary: e.target.value })}
                        placeholder="Summary of what changed"
                      />
                    </div>
                  </>
                )}
              </div>
              <div style={{ marginTop: 14, display: 'flex', alignItems: 'center', gap: 12 }}>
                <button type="submit" className="btn-primary" disabled={submitting}>
                  <Upload size={15} /> {submitting ? 'Uploading...' : 'Upload & Queue Indexing'}
                </button>
                {uploadMsg && <span style={{ fontSize: 13, color: '#1e3a8a', fontWeight: 500 }}>{uploadMsg}</span>}
              </div>
            </form>
          )}
        </div>
      )}

      <div className="card">
        <div className="card-header-row" style={{ flexWrap: 'wrap', gap: 10 }}>
          <div>
            <h2 style={{ margin: 0 }}>
              Project Document Library ({docs.length})
            </h2>
            <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>
              <span style={{ color: '#15803d', fontWeight: 600 }}>{readyCount} ready</span>
              {failedCount > 0 && (
                <> · <span style={{ color: '#b91c1c', fontWeight: 600 }}>{failedCount} failed</span></>
              )}
            </div>
          </div>

          <div className="filter-toolbar">
            <div className="search-box">
              <Search size={14} color="#64748b" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search title or filename..."
              />
            </div>
            <select className="filter-select" value={filterType} onChange={(e) => setFilterType(e.target.value)}>
              <option value="all">All ({docs.length})</option>
              <option value="ready">Ready ({readyCount})</option>
              {failedCount > 0 && <option value="failed">Failed ({failedCount})</option>}
              <option value="circular">Circulars</option>
              <option value="mom">Minutes (MoMs)</option>
              <option value="ocr">OCR Scanned</option>
            </select>
            <button className="btn-secondary" onClick={fetchDocs}>
              <RefreshCw size={13} /> Refresh
            </button>
          </div>
        </div>

        <div style={{ overflowX: 'auto' }}>
          <table className="data-table">
            <thead>
              <tr>
                <th>Document</th>
                <th>Type</th>
                <th>Package</th>
                <th>Effective</th>
                <th>Amends</th>
                <th>Index</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filteredDocs.map((d) => (
                <tr key={d.id}>
                  <td>
                    <div style={{ fontWeight: 600, color: '#0f172a' }}>{d.title}</div>
                    <div style={{ fontSize: 11.5, color: '#64748b' }}>
                      v{d.versionNumber} · {d.filename}
                      {d.ocrPages?.length > 0 && (
                        <span className="cite-badge-ocr" style={{ marginLeft: 6 }}>
                          OCR p.{d.ocrPages.join(',')}
                        </span>
                      )}
                    </div>
                  </td>
                  <td><span className="type-chip">{d.docType.replace('_', ' ')}</span></td>
                  <td>
                    <span className="pkg-pill" style={{ background: d.packageScope === 'all' ? '#334155' : '#0f766e' }}>
                      {d.packageScope}
                    </span>
                  </td>
                  <td style={{ whiteSpace: 'nowrap' }}>{d.effectiveDate}</td>
                  <td style={{ fontSize: 12, maxWidth: 210 }}>
                    {d.amendsClause ? `${d.amendsDocTitle || ''} Cl. ${d.amendsClause}` : '—'}
                  </td>
                  <td style={{ whiteSpace: 'nowrap' }}>{d.pageCount}p / {d.chunkCount} ch</td>
                  <td>
                    <span className={`status-badge status-${d.status}`}>{d.status}</span>
                    {d.errorReason && (
                      <div className="error-reason" title={d.errorReason}>
                        {d.errorReason.slice(0, 80)}{d.errorReason.length > 80 ? '…' : ''}
                      </div>
                    )}
                  </td>
                  <td>
                    <div style={{ display: 'flex', gap: 6, flexWrap: 'nowrap' }}>
                      <button
                        className="btn-secondary"
                        onClick={() => onOpenPdf({ documentId: d.id, documentTitle: d.title, pageNumber: 1, bboxes: [] })}
                      >
                        <FileText size={13} /> View
                      </button>
                      {isAdmin && (
                        <>
                          <label className="btn-secondary" style={{ cursor: 'pointer' }}>
                            <Replace size={13} /> {replacingDocId === d.id ? '...' : 'Replace'}
                            <input
                              type="file"
                              accept=".pdf,application/pdf"
                              style={{ display: 'none' }}
                              onChange={(e) => {
                                const f = e.target.files?.[0];
                                if (f) handleReplace(d.id, f);
                                e.target.value = '';
                              }}
                            />
                          </label>
                          <button className="btn-secondary" style={{ color: '#b91c1c' }} onClick={() => handleDelete(d.id)}>
                            <Trash2 size={13} />
                          </button>
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {analytics && (
        <div className="card">
          <h2 style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <MessageSquareWarning size={18} color="#1e3a8a" /> Engineer Feedback Log
          </h2>
          <table className="data-table">
            <thead>
              <tr>
                <th>User</th>
                <th>Rating</th>
                <th>Question</th>
                <th>Comment</th>
                <th>Model / Latency</th>
              </tr>
            </thead>
            <tbody>
              {analytics.feedback.length === 0 && (
                <tr>
                  <td colSpan={5} style={{ color: '#64748b' }}>
                    No feedback submitted yet. Use Helpful / Needs work on any chat answer.
                  </td>
                </tr>
              )}
              {analytics.feedback.map((fb) => (
                <tr key={fb.id}>
                  <td>{fb.display_name}</td>
                  <td>
                    <span className={`status-badge ${fb.rating === 'up' ? 'status-ready' : 'status-failed'}`}>
                      {fb.rating}
                    </span>
                  </td>
                  <td>{fb.user_question}</td>
                  <td>{fb.comment || '—'}</td>
                  <td>{fb.model_used} ({fb.latency_ms} ms)</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
