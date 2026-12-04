import React, { useEffect, useState } from 'react';
import { MessageSquare, FolderKanban, ShieldCheck, Calendar, HelpCircle } from 'lucide-react';
import { apiUrl } from './api.js';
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
    const res = await fetch(apiUrl('/api/auth/login'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username })
    });
    if (res.ok) {
      const data = await res.json();
      setToken(data.token);
      setCurrentUser(data.user);
      setActiveCitation(null);
    }
  };

  useEffect(() => {
    fetch(apiUrl('/api/auth/users'))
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
      <div className="loading-screen">
        <div className="loading-card">
          <div className="brand-badge" style={{ display: 'inline-block', marginBottom: 10 }}>RODIC RAG</div>
          <div>Connecting to Spring Boot & LangGraph RAG...</div>
        </div>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <div className="brand-logo">NH-44</div>
          <div>
            <div className="brand-title">Project Document Assistant</div>
            <div className="brand-sub">LangGraph RAG · Spring Boot · Page-Cited PDF Viewer</div>
          </div>
        </div>

        <div className="topbar-controls">
          <div
            className="control-group"
            title="Variant C (Optional): Leave blank for latest rules, or pick a past date to see only rules & circulars in force on that date."
          >
            <Calendar size={14} color="#93c5fd" />
            <label htmlFor="as-on-date">Rule Date (Optional):</label>
            <input
              id="as-on-date"
              type="date"
              value={asOnDate}
              onChange={(e) => setAsOnDate(e.target.value)}
            />
            {asOnDate ? (
              <button className="clear-date-btn" onClick={() => setAsOnDate('')}>
                Reset
              </button>
            ) : (
              <HelpCircle size={13} color="#64748b" />
            )}
          </div>

          <div className="control-group" title="Switch user role & package access">
            <ShieldCheck size={14} color="#34d399" />
            <label htmlFor="user-switcher">Role:</label>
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
            <span className={`pkg-pill ${currentUser.role === 'admin' ? 'pkg-admin' : ''}`}>
              {currentUser.role === 'admin' ? 'ADMIN · ALL' : currentUser.packages.join(', ')}
            </span>
          </div>

          <div className="nav-tabs">
            <button
              className={`nav-tab ${activeTab === 'chat' ? 'active' : ''}`}
              onClick={() => setActiveTab('chat')}
            >
              <MessageSquare size={14} /> AI Assistant
            </button>
            <button
              className={`nav-tab ${activeTab === 'admin' ? 'active' : ''}`}
              onClick={() => setActiveTab('admin')}
            >
              <FolderKanban size={14} /> Documents & Admin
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
            onSwitchToAdmin={() => loginAs('admin')}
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
