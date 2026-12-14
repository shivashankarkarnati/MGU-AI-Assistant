import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import AdminDashboard from "./AdminDashboard.jsx";
import "./styles.css";

const API = import.meta.env.VITE_API_URL || "/api";
const suggestions = [
  ["University regulations", "Find information from official university documents.", "Explain the university regulations"],
  ["Summarize circulars", "Get clear summaries of university notices.", "Summarize the latest university circular"],
  ["Explore a topic", "Ask questions and learn something new.", "Explain an academic topic using university documents"],
  ["Plan a task", "Describe something you want help with.", "Help me plan a university task"],
];

function Icon({ name }) {
  const paths = {
    chat: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
    search: <><circle cx="10.8" cy="10.8" r="6.8"/><path d="m16 16 5 5"/></>,
    plus: <><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L8 18l-4 1 1-4Z"/></>,
    share: <><path d="M12 16V4"/><path d="m7 9 5-5 5 5"/><path d="M5 13v6h14v-6"/></>,
    menu: <><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/></>,
    chevron: <path d="m7 10 5 5 5-5"/>,
    pin: <><path d="m16 3 5 5-4 1-4 4-1 5-2-2-5 5-2-2 5-5-2-2 5-1 4-4z"/></>,
    star: <path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2-5.6-3-5.6 3 1.1-6.2L3 9.6l6.2-.9z"/>,
    attach: <path d="m21.4 11.1-9.2 9.2a6 6 0 0 1-8.5-8.5l9.2-9.2a4 4 0 0 1 5.7 5.7l-9.2 9.2a2 2 0 0 1-2.8-2.8l8.5-8.5"/>,
    book: <><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v17H6.5A2.5 2.5 0 0 1 4 17.5z"/><path d="M4 17.5A2.5 2.5 0 0 1 6.5 15H20M8 7h8"/></>,
    file: <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h8"/></>,
    compass: <><circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2.1 4.9-4.9 2.1 2.1-4.9z"/></>,
    clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
    calendar: <><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 11h18M8 15h2M14 15h2"/></>,
    check: <><path d="m5 12 4 4L19 6"/></>,
    close: <><path d="m18 6-12 12M6 6l12 12"/></>,
    sliders: <><path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M2 14h4M10 8h4M18 16h4"/></>,
    send: <><path d="M12 19V5"/><path d="m5 12 7-7 7 7"/></>,
    settings: <><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-1.8 1.8-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5V20h-3v-.1a1.7 1.7 0 0 0-1-1.5 1.7 1.7 0 0 0-1.9.3l-.1.1-1.8-1.8.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H4v-3h.1a1.7 1.7 0 0 0 1.5-1 1.7 1.7 0 0 0-.3-1.9l-.1-.1L7 6.2l.1.1a1.7 1.7 0 0 0 1.9.3 1.7 1.7 0 0 0 1-1.5V5h3v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1L17.8 8l-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.5 1h.1v3h-.1a1.7 1.7 0 0 0-1.5 1z"/></>,
    dots: <><circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/></>,
    edit: <><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L8 18l-4 1 1-4Z"/></>,
    lock: <><rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/></>,
    unlock: <><rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 7.5-1.5"/></>,
    folder: <><path d="M3 6h7l2 2h9v11H3z"/></>,
    trash: <><path d="M4 7h16M9 3h6l1 4H8zM6 7l1 14h10l1-14M10 11v6M14 11v6"/></>,
    copy: <><rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/></>,
    history: <><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5M12 7v5l3 2"/></>,
    reopen: <><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5M12 7v5l3 2"/></>,
  };
  return <svg viewBox="0 0 24 24" aria-hidden="true">{paths[name]}</svg>;
}

function api(path, options = {}) {
  const token = localStorage.getItem("mgu-token");
  return fetch(API + path, {
    ...options,
    headers: {
      ...(options.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  }).then(async (response) => {
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = new Error(data.detail || "Request failed");
      error.status = response.status;
      throw error;
    }
    return data;
  });
}

function Login({ onLogin }) {
  const [registering, setRegistering] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const submit = async () => {
    setError("");
    try {
      if (registering && password.length < 12) throw new Error("Use a password with at least 12 characters.");
      const payload = { email, password, ...(registering ? { name } : {}) };
      const data = await api(registering ? "/auth/register" : "/auth/login", { method: "POST", body: JSON.stringify(payload) });
      localStorage.setItem("mgu-token", data.access_token);
      localStorage.removeItem("mgu-guest");
      onLogin(data.user);
    } catch (e) { setError(e.message); }
  };
  return <div className="login-screen"><div className="login-card">
    <div className="brand-lockup"><img className="mgu-logo" src="/mgu-seal.png" alt="Mahatma Gandhi University seal"/><div><b>Mahatma Gandhi University</b><small>Knowledge Assistant</small></div></div>
    <h2>{registering ? "Create your account" : "Sign in"}</h2><p>Ask verified questions about MGU documents.</p>
    {error && <div className="error-state">{error}</div>}
    {registering && <label>Name<input value={name} onChange={e => setName(e.target.value)} placeholder="Your name" /></label>}
    <label>Email<input type="email" value={email} onChange={e => setEmail(e.target.value)} placeholder="you@mgu.ac.in" /></label>
    <label>Password<input type="password" value={password} onChange={e => setPassword(e.target.value)} placeholder={registering ? "At least 12 characters" : "Password"} /></label>
    <button className="primary" onClick={submit}>{registering ? "Create account" : "Sign in"}</button>
    <button className="text-button" onClick={() => { setRegistering(value => !value); setError(""); }}>
      {registering ? "Already registered? Sign in" : "Create a user account"}
    </button>
  </div></div>;
}

function ConversationMenu({ conversation, position, projects, onAction, onClose }) {
  const [projectPicker, setProjectPicker] = useState(false);
  const [projectName, setProjectName] = useState("");
  const menuRef = useRef(null);

  useEffect(() => {
    const close = event => {
      if (!menuRef.current?.contains(event.target)) onClose();
    };
    const keydown = event => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", keydown);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", keydown);
    };
  }, [onClose]);

  const item = (name, icon, action, danger = false) => <button role="menuitem" className={`conversation-menu-item ${danger ? "danger" : ""}`} onClick={action}><Icon name={icon}/><span>{name}</span></button>;
  return <div ref={menuRef} className="conversation-menu" role="menu" style={{ left: position.x, top: position.y }}>
    {item(conversation.is_pinned ? "Unpin" : "Pin", "pin", () => onAction("pin", conversation))}
    {item("Rename", "edit", () => onAction("rename", conversation))}
    {item(conversation.is_shared ? "Manage share" : "Share", "share", () => onAction("share", conversation))}
    {item(conversation.is_locked ? "Unlock" : "Lock", conversation.is_locked ? "unlock" : "lock", () => onAction(conversation.is_locked ? "unlock" : "lock", conversation))}
    <button role="menuitem" className="conversation-menu-item" onClick={() => setProjectPicker(value => !value)}><Icon name="folder"/><span>Move to project</span><span className="menu-chevron">›</span></button>
    {projectPicker && <div className="project-picker">
      {projects.map(project => <button key={project.id} onClick={() => onAction("move", conversation, project.id)}>{project.name}{conversation.project_id === project.id ? " ✓" : ""}</button>)}
      <button onClick={() => onAction("move", conversation, null)}>No project</button>
      <form onSubmit={event => { event.preventDefault(); if (projectName.trim()) onAction("create-project", conversation, projectName.trim()); }}>
        <input value={projectName} onChange={event => setProjectName(event.target.value)} maxLength={80} placeholder="New project" aria-label="New project name"/>
      </form>
    </div>}
    {item(conversation.is_closed ? "Reopen" : "Close", conversation.is_closed ? "reopen" : "close", () => onAction(conversation.is_closed ? "reopen" : "close", conversation))}
    {item("Delete", "trash", () => onAction("delete", conversation), true)}
  </div>;
}

function ConversationRow({ conversation, openConversation, openMenu, setOpenMenu, onAction }) {
  const menuButton = useRef(null);
  const open = event => {
    event.preventDefault();
    const rect = menuButton.current.getBoundingClientRect();
    const width = 224;
    const height = 330;
    setOpenMenu({
      id: conversation.id,
      x: Math.max(8, Math.min(rect.right - width, window.innerWidth - width - 8)),
      y: Math.max(8, Math.min(rect.bottom + 4, window.innerHeight - height - 8)),
    });
  };
  return <div className="recent-row" onContextMenu={open}>
    <button className="recent" onClick={() => openConversation(conversation.id)} title={conversation.title}>{conversation.title}</button>
    {conversation.is_locked && <span className="conversation-lock" title="Locked"><Icon name="lock"/></span>}
    <button ref={menuButton} className="conversation-menu-button" title="Conversation options" aria-haspopup="menu" aria-expanded={openMenu?.id === conversation.id} onClick={open} onKeyDown={event => { if (event.key === "ArrowDown") open(event); }}>
      <Icon name="dots"/>
    </button>
  </div>;
}

function Sidebar({ collapsed, setCollapsed, closeMobile, conversations, projects, openConversation, newChat, openProfile, user, onAction }) {
  const [search, setSearch] = useState(false);
  const [query, setQuery] = useState("");
  const [view, setView] = useState("recent");
  const [openMenu, setOpenMenu] = useState(null);
  const filtered = conversations.filter(c => c.title.toLowerCase().includes(query.toLowerCase()));
  const pinned = filtered.filter(c => c.is_pinned && !c.is_closed);
  const recent = filtered.filter(c => !c.is_pinned && !c.is_closed);
  const history = filtered;
  const projectConversations = projects.map(project => ({
    ...project,
    conversations: filtered.filter(conversation => conversation.project_id === project.id),
  })).filter(project => project.conversations.length);
  const visible = view === "pinned" ? pinned : view === "history" ? history : view === "projects" ? [] : recent;
  const sectionTitle = view === "pinned" ? "Pinned conversations" : view === "history" ? "Chat history" : view === "projects" ? "Projects" : "Recent conversations";
  const row = conversation => <ConversationRow key={conversation.id} conversation={conversation} openConversation={openConversation} openMenu={openMenu} setOpenMenu={setOpenMenu} onAction={onAction}/>;

  useEffect(() => {
    const close = () => setOpenMenu(null);
    window.addEventListener("resize", close);
    return () => window.removeEventListener("resize", close);
  }, []);

  return <aside className="sidebar">
    <div className="side-head"><div className="brand"><img className="mgu-logo" src="/mgu-seal.png" alt=""/><div><div className="brand-name">Mahatma Gandhi<br/>University</div><div className="brand-sub">KNOWLEDGE ASSISTANT</div></div></div>
      <div className="head-icons"><button className="iconbtn" title="Search chats" onClick={() => setSearch(v => !v)}><Icon name="search"/></button><button className="iconbtn" title="Collapse sidebar" onClick={() => { if (window.matchMedia("(max-width: 560px)").matches) closeMobile(); else setCollapsed(!collapsed); }}><Icon name="menu"/></button></div>
    </div>
    {search && <div className="sidebar-search"><input autoFocus value={query} onChange={e => setQuery(e.target.value)} placeholder="Search conversations" /></div>}
    <button className="newchat" onClick={newChat}><Icon name="plus"/> New chat</button>
    <div className="navlabel">Workspace</div>
    <button className={`navitem ${view === "recent" ? "active" : ""}`} onClick={() => setView("recent")}><Icon name="chat"/> Recent</button>
    <button className={`navitem ${view === "history" ? "active" : ""}`} onClick={() => setView("history")}><Icon name="history"/> Chat history</button>
    <button className={`navitem ${view === "pinned" ? "active" : ""}`} onClick={() => setView("pinned")}><Icon name="star"/> Pinned</button>
    <button className={`navitem ${view === "projects" ? "active" : ""}`} onClick={() => setView("projects")}><Icon name="folder"/> Projects</button>
    <div className="navlabel">{sectionTitle}</div>
    <div className="recent-list pinned-list">
      {view === "projects"
        ? projectConversations.map(project => <div className="project-group" key={project.id}><div className="project-group-title"><Icon name="folder"/>{project.name}</div>{project.conversations.map(row)}</div>)
        : visible.map(row)}
      {view !== "projects" && !visible.length && <div className="sidebar-empty">{view === "pinned" ? "No pinned conversations yet." : view === "history" ? "No conversations yet." : "No recent conversations."}</div>}
      {view === "projects" && !projectConversations.length && <div className="sidebar-empty">No project conversations yet.</div>}
    </div>
    <div className="side-spacer"/>
    <button className="profile" onClick={openProfile}><div className="avatar">{user?.name || "U"}</div><div><b>{user?.name || "Guest"}</b><small>Profile &amp; settings</small></div></button>
    {openMenu && <ConversationMenu
      conversation={conversations.find(c => c.id === openMenu.id)}
      position={openMenu}
      projects={projects}
      onAction={(...args) => {
        setOpenMenu(null);
        Promise.resolve(onAction(...args)).catch(error => window.alert(error.message));
      }}
      onClose={() => setOpenMenu(null)}
    />}
  </aside>;
}

function Citation({ citation }) {
  const [open, setOpen] = useState(false);
  const isExternal = citation.source_type === "official_website" || citation.source_type === "external_reference";
  const sourceLabel = citation.source_label || (isExternal ? "External Reference" : "MGU Official Document");
  const sourceName = citation.source_name || citation.document_name || "Source";
  return <div className="citation">
    <button className="citation-head" onClick={() => setOpen(v => !v)}>
      <span><b>{sourceLabel}</b> · {sourceName}{citation.version ? ` · v${citation.version}` : ""}{citation.page_number ? ` · Page ${citation.page_number}` : !isExternal ? " · Page not recorded" : ""}{citation.section || citation.heading ? ` · ${citation.section || citation.heading}` : ""}</span><span>{open ? "Hide" : "Evidence"}</span>
    </button>
    {open && <div className="evidence">
      <b>Supporting evidence</b><p>{citation.text}</p>
      {isExternal
        ? <small>{citation.retrieved_at ? `Retrieved ${new Date(citation.retrieved_at).toLocaleString()} · ` : ""}<a className="citation-source-link" href={citation.url} target="_blank" rel="noreferrer">Open source</a></small>
        : <small>Document ID: {citation.document_id} · Evidence ID: {citation.evidence_id}{citation.version ? ` · Version ${citation.version}` : ""}</small>}
    </div>}
  </div>;
}

function Chat({ messages, loading, status, conversationKey, responseLanguage, setResponseLanguage, onSend }) {
  const [question, setQuestion] = useState("");
  const [file, setFile] = useState(null);
  const [showScrollButton, setShowScrollButton] = useState(false);
  const fileInput = useRef(null);
  const chatHistory = useRef(null);
  const followLatest = useRef(true);
  const previousConversationKey = useRef(conversationKey);

  const isNearBottom = () => {
    const element = chatHistory.current;
    if (!element) return true;
    return element.scrollHeight - element.scrollTop - element.clientHeight < 96;
  };

  const scrollToLatest = () => {
    const element = chatHistory.current;
    if (!element) return;
    element.scrollTop = element.scrollHeight;
    followLatest.current = true;
    setShowScrollButton(false);
  };

  useLayoutEffect(() => {
    const conversationChanged = previousConversationKey.current !== conversationKey;
    previousConversationKey.current = conversationKey;
    if (conversationChanged || followLatest.current) {
      scrollToLatest();
    }
  }, [messages, loading, conversationKey]);

  const handleScroll = () => {
    const nearBottom = isNearBottom();
    followLatest.current = nearBottom;
    setShowScrollButton(!nearBottom);
  };

  const send = (text) => {
    const value = (text ?? question).trim();
    if ((!value && !file) || loading) return;
    setQuestion("");
    onSend(value, file, responseLanguage);
    setFile(null);
  };

  return <div className="chat-panel">
    <div ref={chatHistory} className={`chat ${messages.length ? "show" : ""}`} onScroll={handleScroll}>
      {messages.map((message, index) => <div className={`msg ${message.role}`} key={index}>
        {message.content}
        {message.workflow && message.role === "assistant" && <div className="workflow-label">{message.workflow.replaceAll("_", " ")}{message.response_language_label ? ` · ${message.response_language_label}` : ""}</div>}
        {message.citations?.length > 0 && <div className="citations">{message.citations.map((c, citationIndex) => <Citation citation={c} key={c.evidence_id || c.url || citationIndex}/>)}</div>}
        {message.warnings?.length > 0 && <div className="context-warning">{message.warnings.join(" ")}</div>}
      </div>)}
      {loading && <div className="msg assistant loading"><span></span><span></span><span></span>{status ? ` ${status}` : ""}</div>}
      {showScrollButton && <button className="scroll-to-bottom" onClick={() => scrollToLatest()}>Scroll to bottom ↓</button>}
    </div>
    <div className="composer-area"><div className="composer">
    {file && <div className="attachment-chip"><Icon name="file"/><span>{file.name}</span><button onClick={() => setFile(null)} aria-label="Remove attachment"><Icon name="close"/></button></div>}
    <textarea value={question} onChange={e => setQuestion(e.target.value)} onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }} placeholder="Message MGU Knowledge Assistant..."/>
    <input ref={fileInput} className="file-input" type="file" accept=".pdf,.docx,.txt,.md" onChange={e => setFile(e.target.files?.[0] || null)} />
    <div className="composer-bottom"><button className="toolbtn" onClick={() => fileInput.current?.click()}><Icon name="attach"/> Attach files</button><label className="language-select"><span>Response language</span><select aria-label="Response language" value={responseLanguage} onChange={e => setResponseLanguage(e.target.value)}><option value="auto">Auto Detect</option><option value="english">English</option><option value="telugu">Telugu</option><option value="hindi">Hindi</option></select></label><button className="send" onClick={() => send()} aria-label="Send" disabled={loading}><Icon name="send"/></button></div>
    </div></div>
  </div>;
}

function Welcome({ send }) {
  const icons = ["book", "file", "clock", "calendar"];
  return <><div className="welcome"><div className="welcome-logo"><img className="welcome-seal" src="/mgu-seal.png" alt="Mahatma Gandhi University seal"/></div><div className="eyebrow">MAHATMA GANDHI UNIVERSITY · NALGONDA</div><h1>Ask university assistant, understood.</h1><p className="intro">Ask about university information, explore general knowledge, or tell me what you need to get<br className="desktop-break"/> done. Your assistant will automatically choose the right way to help.</p></div>
  <div className="suggestions"><div className="suggest-title">What would you like to know?</div><div className="cards">{suggestions.map(([title, description, prompt], index) => <button className="card" key={title} onClick={() => send(prompt)}><div className="cardicon"><Icon name={icons[index]}/></div><div><b>{title}</b><small>{description}</small></div></button>)}</div></div></>;
}

async function apiBlob(path) {
  const token = localStorage.getItem("mgu-token");
  const response = await fetch(API + path, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.detail || "Request failed");
  }
  return response.blob();
}

function Profile({ user, onLogout, onClose }) {
  return <div className="profile-screen"><div className="screen-head"><div><div className="eyebrow">Account</div><h2>Profile and settings</h2></div><button className="secondary" onClick={onClose}>Back to chat</button></div><section className="panel profile-card"><div className="avatar large-avatar">{(user?.name || "U").slice(0,2).toUpperCase()}</div><h3>{localStorage.getItem("mgu-guest") === "true" ? "Guest user" : user?.name}</h3><p>{localStorage.getItem("mgu-guest") === "true" ? "Guest session" : user?.email}</p><p><b>Role:</b> {user?.role}</p><button className="danger" onClick={onLogout}>Sign out</button></section></div>;
}

function ConversationDialog({ dialog, onClose, onSubmit, error, busy }) {
  const [value, setValue] = useState(dialog.mode === "rename" ? dialog.conversation.title : "");
  const [copied, setCopied] = useState(false);
  const shareUrl = dialog.shareToken ? `${window.location.origin}/shared/${dialog.shareToken}` : "";
  const titles = {
    rename: "Rename conversation",
    lock: "Lock conversation",
    unlock: "Unlock conversation",
    access: "Unlock to view",
    delete: "Delete conversation?",
    share: "Share conversation",
  };
  const submit = event => {
    event.preventDefault();
    onSubmit(value);
  };
  const copy = async () => {
    await navigator.clipboard.writeText(shareUrl);
    setCopied(true);
  };
  return <div className="dialog-backdrop" role="presentation" onMouseDown={event => { if (event.target === event.currentTarget) onClose(); }}>
    <div className="conversation-dialog" role="dialog" aria-modal="true" aria-labelledby="conversation-dialog-title">
      <div className="dialog-head"><h3 id="conversation-dialog-title">{titles[dialog.mode]}</h3><button aria-label="Close" onClick={onClose}><Icon name="close"/></button></div>
      {dialog.mode === "delete" ? <>
        <p>This permanently deletes the conversation and all of its messages. This action cannot be undone.</p>
        <div className="dialog-actions"><button className="secondary" onClick={onClose}>Cancel</button><button className="danger" disabled={busy} onClick={() => onSubmit()}>Delete conversation</button></div>
      </> : dialog.mode === "share" ? <>
        <p>Anyone with this link can read this conversation. It remains read-only and contains no account details.</p>
        {shareUrl && <div className="share-link"><input readOnly value={shareUrl} onFocus={event => event.target.select()}/><button onClick={copy}><Icon name="copy"/>{copied ? "Copied" : "Copy"}</button></div>}
        {error && <div className="error-state">{error}</div>}
        <div className="dialog-actions"><button className="secondary" onClick={onClose}>Close</button>{dialog.conversation.is_shared && <button className="danger" disabled={busy} onClick={() => onSubmit("revoke")}>Revoke sharing</button>}</div>
      </> : <form onSubmit={submit}>
        {dialog.mode === "rename" && <label>Conversation title<input autoFocus value={value} maxLength={120} onChange={event => setValue(event.target.value)}/></label>}
        {(dialog.mode === "lock" || dialog.mode === "unlock" || dialog.mode === "access") && <label>{dialog.mode === "lock" ? "Create a lock password" : "Conversation password"}<input autoFocus type="password" value={value} minLength={8} maxLength={128} onChange={event => setValue(event.target.value)} placeholder="At least 8 characters"/></label>}
        {error && <div className="error-state">{error}</div>}
        <div className="dialog-actions"><button type="button" className="secondary" onClick={onClose}>Cancel</button><button className="primary" disabled={busy || (dialog.mode !== "rename" && value.length < 8) || (dialog.mode === "rename" && !value.trim())}>{dialog.mode === "rename" ? "Save" : dialog.mode === "lock" ? "Lock conversation" : "Unlock"}</button></div>
      </form>}
    </div>
  </div>;
}

function SharedConversation({ token }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api(`/shared/${token}`).then(setData).catch(e => setError(e.message));
  }, [token]);
  return <div className="shared-screen"><header><div className="brand-lockup"><img className="mgu-logo" src="/mgu-seal.png" alt=""/><div><b>Mahatma Gandhi University</b><small>Knowledge Assistant · Shared conversation</small></div></div></header>
    <main>{error ? <div className="error-state">{error}</div> : !data ? <div className="loading-screen">Loading shared conversation…</div> : <><h1>{data.title}</h1><div className="shared-messages">{data.messages.map((message, index) => <div className={`msg ${message.role}`} key={index}>{message.content}</div>)}</div><p className="shared-note">This shared conversation is read-only.</p></>}</main>
  </div>;
}

function App() {
  const [user, setUser] = useState(null);
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [screen, setScreen] = useState("chat");
  const [messages, setMessages] = useState([]);
  const [conversationId, setConversationId] = useState(null);
  const [conversations, setConversations] = useState([]);
  const [projects, setProjects] = useState([]);
  const [loading, setLoading] = useState(false);
  const [processingStatus, setProcessingStatus] = useState("");
  const [responseLanguage, setResponseLanguage] = useState(() => localStorage.getItem("mgu-response-language") || "auto");
  const [checking, setChecking] = useState(true);
  const [dialog, setDialog] = useState(null);
  const [dialogError, setDialogError] = useState("");
  const [dialogBusy, setDialogBusy] = useState(false);
  const activeRequest = useRef(null);
  const sharedToken = window.location.pathname.match(/^\/shared\/([^/]+)$/)?.[1];

  const reloadConversations = async () => {
    try { setConversations(await api("/conversations")); } catch (e) { console.error("Could not load conversations:", e); }
  };
  const reloadProjects = async () => {
    try { setProjects(await api("/projects")); } catch (e) { console.error("Could not load projects:", e); }
  };
  useEffect(() => {
    if (!localStorage.getItem("mgu-token")) {
      setChecking(false);
      return;
    }
    api("/me").then(u => {
      if (u.role !== "ADMIN" && u.role !== "NORMAL_USER") throw new Error("Account has an unsupported role");
      setUser(u);
      if (u.role === "NORMAL_USER") return Promise.all([reloadConversations(), reloadProjects()]);
    }).catch(() => {
      localStorage.removeItem("mgu-token");
      localStorage.removeItem("mgu-guest");
    }).finally(() => setChecking(false));
  }, []);

  const newChat = () => {
    activeRequest.current?.abort();
    setScreen("chat");
    setMessages([]);
    setConversationId(null);
    setLoading(false);
    setProcessingStatus("");
    setMobileOpen(false);
  };
  const unlockHeader = id => {
    const token = sessionStorage.getItem(`mgu-conversation-unlock-${id}`);
    return token ? { "X-Conversation-Unlock": token } : {};
  };
  const openConversation = async (id) => {
    try {
      const data = await api(`/conversations/${id}`, { headers: unlockHeader(id) });
      setConversationId(id);
      setMessages(data.messages);
      setScreen("chat");
      setMobileOpen(false);
    } catch (e) {
      if (e.status === 423) {
        setDialog({ mode: "access", conversation: conversations.find(c => c.id === id) || { id } });
        setDialogError("");
      } else {
        setMessages([{ role:"assistant", content:e.message, workflow:"error", citations:[] }]);
      }
    }
  };
  const logout = () => {
    activeRequest.current?.abort();
    localStorage.removeItem("mgu-token");
    localStorage.removeItem("mgu-guest");
    setUser(null);
    setMessages([]);
    setConversations([]);
    setProjects([]);
    setScreen("chat");
  };
  useEffect(() => {
    localStorage.setItem("mgu-response-language", responseLanguage);
  }, [responseLanguage]);

  const sendMessage = async (text, file = null, language = responseLanguage) => {
    if (loading || activeRequest.current) return;
    setMessages(previous => [...previous, { role: "user", content: text || (file ? `Please review the attached file: ${file.name}` : "") }]);
    setLoading(true);
    setProcessingStatus("");
    const controller = new AbortController();
    activeRequest.current = controller;
    try {
      let data;
      if (file) {
        const form = new FormData();
        form.append("file", file);
        form.append("question", text || `Summarize this document: ${file.name}`);
        if (conversationId) form.append("conversation_id", conversationId);
        data = await api("/chat/attachment", { method: "POST", body: form });
      } else {
        const token = localStorage.getItem("mgu-token");
        const response = await fetch(`${API}/chat/stream`, {
          method: "POST",
          signal: controller.signal,
          headers: {
            "Content-Type": "application/json",
            ...(token ? { Authorization: `Bearer ${token}` } : {}),
            ...(conversationId ? unlockHeader(conversationId) : {}),
          },
          body: JSON.stringify({
            conversation_id: conversationId,
            question: text,
            response_language: language,
          }),
        });
        if (!response.ok) {
          const error = await response.json().catch(() => ({}));
          throw new Error(error.detail || "Request failed");
        }
        if (!response.body) throw new Error("Streaming is not supported by this browser.");
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const blocks = buffer.split("\n\n");
          buffer = blocks.pop() || "";
          for (const block of blocks) {
            const payloadLine = block.split("\n").find(line => line.startsWith("data: "));
            if (!payloadLine) continue;
            const event = JSON.parse(payloadLine.slice(6));
            if (event.type === "status") setProcessingStatus(event.message);
            if (event.type === "error") throw new Error(event.message);
            if (event.type === "result") data = event;
          }
        }
        if (!data) throw new Error("The assistant response ended before completion.");
      }
      setConversationId(data.conversation_id);
      setMessages(previous => [...previous, {
        role: "assistant",
        content: data.answer,
        workflow: data.workflow,
        citations: data.citations,
        response_language_label: data.response_language_label,
        warnings: [
          data.context_warning,
          data.retrieval_query_warning,
        ].filter(Boolean),
        error: data.error,
      }]);
      await reloadConversations();
    } catch (e) {
      if (e.name !== "AbortError") {
        setMessages(previous => [...previous, { role:"assistant", content:e.message, workflow:"error", citations:[], error:e.message }]);
      }
    } finally {
      activeRequest.current = null;
      setLoading(false);
      setProcessingStatus("");
    }
  };
  const share = async () => {
    try {
      if (navigator.share) await navigator.share({ title: "MGU Knowledge Assistant", url: location.href });
      else {
        await navigator.clipboard.writeText(location.href);
        window.alert("Link copied to clipboard.");
      }
    } catch (e) {
      if (e.name !== "AbortError") window.alert("Could not share this page.");
    }
  };

  const conversationAction = async (action, conversation, value) => {
    setDialogError("");
    if (action === "pin") {
      await api(`/conversations/${conversation.id}/pin`, { method: "PATCH", body: JSON.stringify({ is_pinned: !conversation.is_pinned }) });
      await reloadConversations();
      return;
    }
    if (action === "close" || action === "reopen") {
      await api(`/conversations/${conversation.id}/${action}`, { method: "POST" });
      await reloadConversations();
      return;
    }
    if (action === "move") {
      await api(`/conversations/${conversation.id}/project`, { method: "PATCH", body: JSON.stringify({ project_id: value }) });
      await reloadConversations();
      return;
    }
    if (action === "create-project") {
      const project = await api("/projects", { method: "POST", body: JSON.stringify({ name: value }) });
      await api(`/conversations/${conversation.id}/project`, { method: "PATCH", body: JSON.stringify({ project_id: project.id }) });
      await Promise.all([reloadProjects(), reloadConversations()]);
      return;
    }
    if (action === "share") {
      const data = await api(`/conversations/${conversation.id}/share`, { method: "POST" });
      await reloadConversations();
      setDialog({ mode: "share", conversation: { ...conversation, is_shared: true }, shareToken: data.share_token });
      return;
    }
    setDialog({ mode: action, conversation, shareToken: null });
  };

  const submitDialog = async value => {
    if (!dialog) return;
    setDialogBusy(true);
    setDialogError("");
    try {
      if (dialog.mode === "rename") {
        await api(`/conversations/${dialog.conversation.id}/title`, { method: "PATCH", body: JSON.stringify({ title: value.trim() }) });
        await reloadConversations();
        setDialog(null);
      } else if (dialog.mode === "lock") {
        await api(`/conversations/${dialog.conversation.id}/lock`, { method: "POST", body: JSON.stringify({ password: value }) });
        await reloadConversations();
        setDialog(null);
      } else if (dialog.mode === "unlock") {
        await api(`/conversations/${dialog.conversation.id}/unlock`, { method: "POST", body: JSON.stringify({ password: value }) });
        sessionStorage.removeItem(`mgu-conversation-unlock-${dialog.conversation.id}`);
        await reloadConversations();
        setDialog(null);
      } else if (dialog.mode === "access") {
        const data = await api(`/conversations/${dialog.conversation.id}/access`, { method: "POST", body: JSON.stringify({ password: value }) });
        sessionStorage.setItem(`mgu-conversation-unlock-${dialog.conversation.id}`, data.unlock_token);
        const id = dialog.conversation.id;
        setDialog(null);
        await openConversation(id);
      } else if (dialog.mode === "delete") {
        await api(`/conversations/${dialog.conversation.id}`, { method: "DELETE" });
        if (conversationId === dialog.conversation.id) newChat();
        await reloadConversations();
        setDialog(null);
      } else if (dialog.mode === "share") {
        if (value === "revoke") {
          await api(`/conversations/${dialog.conversation.id}/share`, { method: "DELETE" });
          await reloadConversations();
          setDialog(null);
        } else {
          const data = await api(`/conversations/${dialog.conversation.id}/share`, { method: "POST" });
          await reloadConversations();
          setDialog({ ...dialog, shareToken: data.share_token });
        }
      }
    } catch (e) {
      setDialogError(e.message);
    } finally {
      setDialogBusy(false);
    }
  };

  if (sharedToken) return <SharedConversation token={sharedToken}/>;
  if (checking) return <div className="login-screen"><div className="loading-screen">Loading MGU Knowledge Assistant…</div></div>;
  if (!user) return <Login onLogin={u => {
    setUser(u);
    if (u.role === "NORMAL_USER") Promise.all([reloadConversations(), reloadProjects()]);
  }}/>;
  if (user.role === "ADMIN") return <AdminDashboard user={user} onLogout={logout} api={api} apiBlob={apiBlob}/>;
  if (user.role !== "NORMAL_USER") return <Login onLogin={u => setUser(u)}/>;

  return <div className={`app ${collapsed ? "collapsed" : ""} ${mobileOpen ? "mobile-open" : ""}`}><Sidebar collapsed={collapsed} setCollapsed={setCollapsed} closeMobile={() => setMobileOpen(false)} conversations={conversations} projects={projects} openConversation={openConversation} newChat={newChat} openProfile={() => { setScreen("profile"); setMobileOpen(false); }} user={user} onAction={conversationAction}/>
    <main className="main"><header className="topbar"><div className="header-left"><button className="iconbtn mobile-menu" title="Open navigation" onClick={() => setMobileOpen(value => !value)}><Icon name="menu"/></button>{collapsed && <button className="iconbtn desktop-menu" title="Open sidebar" onClick={() => setCollapsed(false)}><Icon name="menu"/></button>}<button className="project-title" onClick={newChat}>MGU Knowledge Assistant <Icon name="chevron"/></button></div><div className="header-actions"><button className="iconbtn" title="Share" onClick={share}><Icon name="share"/></button><button className="iconbtn" title="Settings and customisation" onClick={() => setScreen("profile")}><Icon name="sliders"/></button></div></header>
      {screen === "chat" && <div className="content">{!messages.length && <Welcome send={text => sendMessage(text)}/>}<Chat messages={messages} loading={loading} status={processingStatus} conversationKey={conversationId} responseLanguage={responseLanguage} setResponseLanguage={setResponseLanguage} onSend={sendMessage}/><footer className="chat-footer"><span>AI can make mistakes. Verify important university information using the cited official source.</span><span>Mahatma Gandhi University · Knowledge Assistant</span></footer></div>}
      {screen === "profile" && <Profile user={user} onLogout={logout} onClose={() => setScreen("chat")}/>}
    </main>
    {dialog && <ConversationDialog dialog={dialog} onClose={() => setDialog(null)} onSubmit={submitDialog} error={dialogError} busy={dialogBusy}/>}
  </div>;
}

createRoot(document.getElementById("root")).render(<App />);
