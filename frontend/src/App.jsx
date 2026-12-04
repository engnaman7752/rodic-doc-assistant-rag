import React, { useEffect, useState } from 'react';
import { MessageSquare, FolderKanban, ShieldCheck, Calendar } from 'lucide-react';
import ChatPanel from './components/ChatPanel.jsx';
import AdminPanel from './components/AdminPanel.jsx';
import PdfViewerModal from './components/PdfViewerModal.jsx';

export default function App() {
  const [users, setUsers] = useState([]);
  const [currentUser, setCurrentUser] = useState(null);
  const [token, setToken] = useState('');
  const [activeTab, setActiveTab] = useState('chat');
  const [asOnDate, setAsOnDate] = useState('');
  const [activeCitation, setActiveCitation] = useState(null);
  const [loading, setLoading] = useState(true);

  const loginAs = async (username) => {
    const res = await fetch('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username })
    });
    if (res.ok) {
      const data = await res.json();
      setToken(data.token);
      setCurrentUser(data.user);
      setActiveCitation(null);
      if (activeTab === 'admin' && data.user.role === 'engineer') {
        // Engineers can still inspect their permitted documents in Library view
      }
    }
  };

  useEffect(() => {
    fetch('/api/auth/users')
      .then((r) => r.json())
      .then(async (data) => {
        const list = data.users || [];
        setUsers(list);
        const defaultUser = list.find((u) => u.username === 'eng_pkg1') || list[0];
        if (defaultUser) {
          await loginAs(defaultUser.username);
        }
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading || !currentUser) {
    return (
      <div style={{ display: 'grid', placeItems: 'center', height: '100vh', color: '#334155' }}>
        Loading Rodic NH-44 Project Document Assistant...
      </div>
    );
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-badge">RODIC RAG</span>
          <div>
            <div className="brand-title">NH-44 Project Document Assistant</div>
            <div className="brand-sub">Page-Cited · Amendment-Aware · Package-Secured</div>
          </div>
        </div>

        <div className="topbar-controls">
          <div className="control-group" title="Variant C: Filter documents & circulars in force on this date">
            <Calendar size={14} color="#94a3b8" />
            <label htmlFor="as-on-date">As On:</label>
            <input
              id="as-on-date"
              type="date"
              value={asOnDate}
              onChange={(e) => setAsOnDate(e.target.value)}
            />
            {asOnDate && (
              <button
                onClick={() => setAsOnDate('')}
                style={{ background: 'transparent', border: 'none', color: '#93c5fd', cursor: 'pointer', fontSize: 11 }}
              >
                Clear
              </button>
            )}
          </div>

          <div className="control-group" title="Switch active user role & package access">
            <ShieldCheck size={14} color="#34d399" />
            <label htmlFor="user-switcher">User:</label>
            <select
              id="user-switcher"
              value={currentUser.username}
              onChange={(e) => loginAs(e.target.value)}
            >
              {users.map((u) => (
                <option key={u.username} value={u.username}>
                  {u.displayName}
                </option>
              ))}
            </select>
            <span className="pkg-pill">{currentUser.packages.join(', ')}</span>
          </div>

          <div className="nav-tabs">
            <button
              className={`nav-tab ${activeTab === 'chat' ? 'active' : ''}`}
              onClick={() => setActiveTab('chat')}
            >
              <MessageSquare size={14} /> Assistant
            </button>
            <button
              className={`nav-tab ${activeTab === 'admin' ? 'active' : ''}`}
              onClick={() => setActiveTab('admin')}
            >
              <FolderKanban size={14} /> {currentUser.role === 'engineer' ? 'My Documents' : 'Admin & Metrics'}
            </button>
          </div>
        </div>
      </header>

      <div className="main-workspace">
        {activeTab === 'chat' ? (
          <ChatPanel
            user={currentUser}
            token={token}
            asOnDate={asOnDate}
            onOpenCitation={(cit) => setActiveCitation(cit)}
          />
        ) : (
          <AdminPanel
            user={currentUser}
            token={token}
            onOpenPdf={(cit) => setActiveCitation(cit)}
          />
        )}

        {activeCitation && (
          <PdfViewerModal
            citation={activeCitation}
            token={token}
            onClose={() => setActiveCitation(null)}
          />
        )}
      </div>
    </div>
  );
}
