import React, { useEffect, useRef, useState } from 'react';
import { Send, ThumbsUp, ThumbsDown, FileText, RotateCcw, AlertTriangle, CheckCircle2, Sparkles, ArrowRight } from 'lucide-react';
import { apiUrl } from '../api.js';

const SAMPLE_PROMPTS = [
  { tag: 'Amendment', label: 'RFI Notice (DBM & BC)', text: 'What is the RFI advance notice period for DBM and BC layers?' },
  { tag: 'Variant A', label: 'Exact Clause 13.3', text: 'What does clause 13.3 say?' },
  { tag: 'Variant B', label: 'Quality Table (WMM)', text: 'What is the test frequency and acceptance criteria for WMM in Table 1.1?' },
  { tag: 'Follow-up', label: 'Follow-up: DBM', text: 'and for DBM?' },
  { tag: 'OCR Scan', label: 'Scanned Lab Cert (NDG)', text: 'What is the calibration validity and error tolerance of Nuclear Density Gauge NDG-4491?' },
  { tag: 'ACL Check', label: 'PKG-2 Restricted MoM', text: 'What is the ROB girder launch illumination requirement at Ch 27+800?' },
  { tag: 'Variant D', label: 'Hot-Mix Haul Conflict', text: 'What is the maximum haul distance for hot-mix DBM from the plant?' },
  { tag: 'Hindi', label: 'Hindi Subgrade Query', text: 'सबग्रेड के लिए न्यूनतम सीबीआर और कॉम्पैक्शन नियम क्या है?' },
  { tag: 'No-Guess', label: 'Unanswerable Check', text: 'What is the toll fee in rupees for multi-axle commercial trucks?' }
];

function renderFormattedContent(text, citations, onOpenCitation) {
  const lines = String(text || '').split('\n');
  const elements = [];
  let i = 0;

  const renderInline = (str, keyPrefix) => {
    const parts = [];
    const citeRegex = /\[([^,\]]+),\s*p\.\s*(\d+)\]/gi;
    let lastIdx = 0;
    let m;
    while ((m = citeRegex.exec(str)) !== null) {
      if (m.index > lastIdx) {
        parts.push({ type: 'text', value: str.slice(lastIdx, m.index) });
      }
      parts.push({ type: 'cite', raw: m[0], doc: m[1].trim(), page: Number(m[2]) });
      lastIdx = m.index + m[0].length;
    }
    if (lastIdx < str.length) {
      parts.push({ type: 'text', value: str.slice(lastIdx) });
    }

    return parts.map((part, idx) => {
      if (part.type === 'cite') {
        const matched = (citations || []).find(
          (c) =>
            c.pageNumber === part.page &&
            (c.documentTitle.toLowerCase() === part.doc.toLowerCase() ||
              c.documentTitle.toLowerCase().includes(part.doc.toLowerCase()) ||
              part.doc.toLowerCase().includes(c.documentTitle.toLowerCase()))
        );
        if (matched) {
          return (
            <button
              key={`${keyPrefix}-c-${idx}`}
              className="inline-cite-btn"
              onClick={() => onOpenCitation(matched)}
              title={`Open ${matched.documentTitle} at page ${matched.pageNumber}`}
            >
              <FileText size={11} />
              {matched.documentTitle}, p. {matched.pageNumber}
            </button>
          );
        }
        return <span key={`${keyPrefix}-t-${idx}`} style={{ fontWeight: 600 }}>{part.raw}</span>;
      }

      const boldSegments = part.value.split(/(\*\*[^*]+\*\*)/g);
      return boldSegments.map((seg, bIdx) => {
        if (seg.startsWith('**') && seg.endsWith('**')) {
          return <strong key={`${keyPrefix}-b-${idx}-${bIdx}`}>{seg.slice(2, -2)}</strong>;
        }
        return <span key={`${keyPrefix}-s-${idx}-${bIdx}`}>{seg}</span>;
      });
    });
  };

  while (i < lines.length) {
    const line = lines[i];

    if (line.trim().startsWith('|') && i + 1 < lines.length && lines[i + 1].includes('---')) {
      const tableLines = [];
      while (i < lines.length && lines[i].trim().startsWith('|')) {
        tableLines.push(lines[i]);
        i += 1;
      }
      const parseRow = (rowStr) =>
        rowStr.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim());

      const headers = parseRow(tableLines[0]);
      const dataRows = tableLines.slice(2).map(parseRow);
      elements.push(
        <table key={`tbl-${i}`}>
          <thead>
            <tr>{headers.map((h, hIdx) => <th key={hIdx}>{h}</th>)}</tr>
          </thead>
          <tbody>
            {dataRows.map((row, rIdx) => (
              <tr key={rIdx}>
                {row.map((cell, cIdx) => (
                  <td key={cIdx}>{renderInline(cell, `cell-${i}-${rIdx}-${cIdx}`)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      );
      continue;
    }

    if (line.trim().startsWith('>')) {
      const quoteLines = [];
      while (i < lines.length && lines[i].trim().startsWith('>')) {
        quoteLines.push(lines[i].replace(/^\s*>\s?/, ''));
        i += 1;
      }
      elements.push(
        <blockquote key={`bq-${i}`}>
          {quoteLines.map((ql, qIdx) => <div key={qIdx}>{renderInline(ql, `q-${i}-${qIdx}`)}</div>)}
        </blockquote>
      );
      continue;
    }

    if (line.trim().startsWith('- ')) {
      elements.push(
        <div key={`li-${i}`} style={{ paddingLeft: 14, marginBottom: 4 }}>
          • {renderInline(line.trim().slice(2), `li-${i}`)}
        </div>
      );
      i += 1;
      continue;
    }

    if (!line.trim()) {
      i += 1;
      continue;
    }

    elements.push(<p key={`p-${i}`}>{renderInline(line, `p-${i}`)}</p>);
    i += 1;
  }

  return elements;
}

export default function ChatPanel({ user, token, asOnDate, onOpenCitation }) {
  const [sessionId, setSessionId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [streaming, setStreaming] = useState(false);
  const [feedbackDraft, setFeedbackDraft] = useState({});
  const scrollRef = useRef(null);

  useEffect(() => {
    setSessionId(null);
    setMessages([]);
    setFeedbackDraft({});
  }, [user?.username]);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages]);

  const sendQuestion = async (questionText) => {
    const q = (questionText ?? input).trim();
    if (!q || streaming) return;
    if (!questionText) setInput('');

    const tempAssistantId = `temp-${Date.now()}`;
    setMessages((prev) => [
      ...prev,
      { id: `u-${Date.now()}`, role: 'user', content: q, asOnDate },
      { id: tempAssistantId, role: 'assistant', content: '', citations: [], streaming: true }
    ]);
    setStreaming(true);

    try {
      const res = await fetch(apiUrl('/api/chat/stream'), {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          sessionId,
          query: q,
          asOnDate: asOnDate || null
        })
      });

      if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let currentEvent = 'message';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';

        for (const rawLine of lines) {
          const line = rawLine.replace(/\r$/, '');
          if (line.startsWith('event:')) {
            currentEvent = line.slice(6).trim();
          } else if (line.startsWith('data:')) {
            const payload = JSON.parse(line.slice(5).trim());
            if (currentEvent === 'delta') {
              setMessages((prev) =>
                prev.map((m) => (m.id === tempAssistantId ? { ...m, content: m.content + payload.text } : m))
              );
            } else if (currentEvent === 'done') {
              setSessionId(payload.sessionId);
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === tempAssistantId
                    ? {
                        ...m,
                        id: payload.messageId,
                        streaming: false,
                        notFound: payload.notFound,
                        citations: payload.citations || [],
                        amendments: payload.amendments || [],
                        conflicts: payload.conflicts || [],
                        latencyMs: payload.latencyMs,
                        tokensIn: payload.tokensIn,
                        tokensOut: payload.tokensOut,
                        estimatedCostUsd: payload.estimatedCostUsd,
                        modelUsed: payload.modelUsed
                      }
                    : m
                )
              );
            } else if (currentEvent === 'error') {
              setMessages((prev) =>
                prev.map((m) =>
                  m.id === tempAssistantId ? { ...m, streaming: false, content: `Error: ${payload.error}` } : m
                )
              );
            }
          }
        }
      }
    } catch (err) {
      setMessages((prev) =>
        prev.map((m) =>
          m.id === tempAssistantId ? { ...m, streaming: false, content: `Request failed: ${err.message}` } : m
        )
      );
    } finally {
      setStreaming(false);
    }
  };

  const submitFeedback = async (msgId, rating, comment = '') => {
    try {
      const res = await fetch(apiUrl('/api/chat/feedback'), {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({ messageId: msgId, rating, comment })
      });
      if (res.ok) {
        setFeedbackDraft((prev) => ({
          ...prev,
          [msgId]: { rating, comment, saved: true, openComment: false }
        }));
      }
    } catch {}
  };

  return (
    <div className="chat-container">
      {messages.length > 0 && (
        <div className="chat-prompts-bar">
          <span className="prompts-label">
            <Sparkles size={13} /> Quick Prompts:
          </span>
          {SAMPLE_PROMPTS.map((sp, idx) => (
            <button key={idx} className="prompt-chip" onClick={() => sendQuestion(sp.text)} disabled={streaming}>
              {sp.label}
            </button>
          ))}
          <button
            className="prompt-chip"
            style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 4, fontWeight: 600 }}
            onClick={() => {
              setSessionId(null);
              setMessages([]);
            }}
          >
            <RotateCcw size={12} /> New Chat
          </button>
        </div>
      )}

      <div className="messages-scroll" ref={scrollRef}>
        {messages.length === 0 && (
          <div className="welcome-wrap">
            <div className="welcome-hero">
              <div className="welcome-eyebrow">NH-44 Bypass 4-Laning Project · LangGraph Cited RAG</div>
              <h1>Ask anything about your road project documents</h1>
              <p>
                Signed in as <strong>{user.displayName}</strong> · Permitted scope:{' '}
                <span className="inline-badge">{user.packages.join(', ')}</span>
                {asOnDate && (
                  <>
                    {' '}· Historical rule date: <span className="inline-badge">{asOnDate}</span>
                  </>
                )}
              </p>
            </div>

            <div className="scenario-grid">
              {SAMPLE_PROMPTS.map((sp, idx) => (
                <button
                  key={idx}
                  className="scenario-card"
                  onClick={() => sendQuestion(sp.text)}
                  disabled={streaming}
                >
                  <div className="scenario-top">
                    <span className="scenario-tag">{sp.tag}</span>
                    <ArrowRight size={14} color="#64748b" />
                  </div>
                  <div className="scenario-title">{sp.label}</div>
                  <div className="scenario-text">{sp.text}</div>
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((msg) => (
          <div key={msg.id} className={`msg-row ${msg.role}`}>
            <div className="msg-bubble">
              <div className="msg-body">
                {msg.role === 'user' ? (
                  <div>{msg.content}</div>
                ) : (
                  renderFormattedContent(msg.content || (msg.streaming ? 'Retrieving permitted project passages...' : ''), msg.citations, onOpenCitation)
                )}
              </div>

              {msg.role === 'assistant' && !msg.streaming && msg.amendments?.length > 0 && (
                <div className="banner-alert banner-info">
                  <CheckCircle2 size={14} style={{ verticalAlign: 'middle', marginRight: 6 }} />
                  <strong>Latest Circular Applied:</strong> {msg.amendments[0].documentTitle} (Effective{' '}
                  {msg.amendments[0].effectiveDate}) supersedes Clause {msg.amendments[0].amendsClause}.
                </div>
              )}

              {msg.role === 'assistant' && !msg.streaming && msg.conflicts?.length > 0 && (
                <div className="banner-alert banner-warn">
                  <AlertTriangle size={14} style={{ verticalAlign: 'middle', marginRight: 6 }} />
                  <strong>Equal-Rank Disagreement Detected:</strong> Both documents share rank and neither amends the other, so both are shown with their dates.
                </div>
              )}

              {msg.role === 'assistant' && !msg.streaming && msg.citations?.length > 0 && (
                <div className="citations-strip">
                  <span style={{ fontSize: 11.5, fontWeight: 600, color: '#475569' }}>
                    {msg.notFound ? 'Closest passages:' : 'Click to inspect PDF:'}
                  </span>
                  {msg.citations.map((c, idx) => (
                    <button key={`${c.chunkId}-${idx}`} className="cite-card-btn" onClick={() => onOpenCitation(c)}>
                      <FileText size={13} color="#1e3a8a" />
                      <span>
                        {c.documentTitle} · <strong>p. {c.pageNumber}</strong>
                      </span>
                      {c.isOcr && <span className="cite-badge-ocr">OCR</span>}
                      {c.isAmendment && <span className="cite-badge-amend">AMENDED</span>}
                    </button>
                  ))}
                </div>
              )}

              {msg.role === 'assistant' && !msg.streaming && typeof msg.id === 'number' && (
                <div className="msg-footer">
                  <div>
                    Model: <code>{msg.modelUsed}</code> · {msg.latencyMs} ms · {msg.tokensIn + msg.tokensOut} tok · $
                    {(msg.estimatedCostUsd || 0).toFixed(5)}
                  </div>
                  <div className="feedback-actions">
                    <button
                      className={`icon-btn ${feedbackDraft[msg.id]?.rating === 'up' ? 'active-up' : ''}`}
                      onClick={() => {
                        setFeedbackDraft((p) => ({
                          ...p,
                          [msg.id]: { ...p[msg.id], rating: 'up', openComment: true }
                        }));
                        submitFeedback(msg.id, 'up', feedbackDraft[msg.id]?.comment || '');
                      }}
                    >
                      <ThumbsUp size={12} /> Helpful
                    </button>
                    <button
                      className={`icon-btn ${feedbackDraft[msg.id]?.rating === 'down' ? 'active-down' : ''}`}
                      onClick={() =>
                        setFeedbackDraft((p) => ({
                          ...p,
                          [msg.id]: { ...p[msg.id], rating: 'down', openComment: true, saved: false }
                        }))
                      }
                    >
                      <ThumbsDown size={12} /> Needs work
                    </button>
                  </div>
                </div>
              )}

              {feedbackDraft[msg.id]?.openComment && (
                <div style={{ marginTop: 8, display: 'flex', gap: 6 }}>
                  <input
                    type="text"
                    placeholder="Optional comment for admin review..."
                    value={feedbackDraft[msg.id]?.comment || ''}
                    onChange={(e) =>
                      setFeedbackDraft((p) => ({
                        ...p,
                        [msg.id]: { ...p[msg.id], comment: e.target.value }
                      }))
                    }
                    style={{ flex: 1, padding: '6px 10px', borderRadius: 6, border: '1px solid #cbd5e1', fontSize: 12 }}
                  />
                  <button
                    className="btn-primary"
                    style={{ padding: '6px 12px', fontSize: 12 }}
                    onClick={() =>
                      submitFeedback(msg.id, feedbackDraft[msg.id].rating, feedbackDraft[msg.id].comment || '')
                    }
                  >
                    Save
                  </button>
                </div>
              )}
              {feedbackDraft[msg.id]?.saved && !feedbackDraft[msg.id]?.openComment && (
                <div style={{ marginTop: 4, fontSize: 11, color: '#15803d' }}>Feedback recorded for admin review.</div>
              )}
            </div>
          </div>
        ))}
      </div>

      <form
        className="chat-input-bar"
        onSubmit={(e) => {
          e.preventDefault();
          sendQuestion();
        }}
      >
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask about clauses (e.g. 'What does clause 13.3 say?'), tables, circulars, or follow-ups ('and for DBM?') — English or Hindi..."
          disabled={streaming}
        />
        <button type="submit" className="btn-primary" disabled={streaming || !input.trim()}>
          <Send size={15} /> {streaming ? 'Streaming...' : 'Ask'}
        </button>
      </form>
    </div>
  );
}
