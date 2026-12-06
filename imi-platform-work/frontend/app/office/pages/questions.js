'use client';
// Office website tab "Questions" (under More): Louis's design (renderQuestions in IMI website mock-up - DEMO COPY for Department,
// 6 Nov 2026). "These are Louis's open questions for the build": head office, the IMI manager and the CEO only (the design hides it from
// the regional manager, the PEO, the NEO and industry; the server refuses them). The questions are server records loaded from the
// design's own wording; head office (texts.manage) keeps them up to date here (add, reword, mark answered, reopen), each change with
// who, when and a history line. Contract: ../OFFICE-BUILD-CONTRACT.md
import { useCallback, useState } from 'react';
import { api } from '../../../lib/web-api';
import { HistPanel, useLoadWhenShown } from './compliance';

function QuestionTools({ q, save, busy }) {
  const [mode, setMode] = useState('');             // '' | 'answer' | 'edit' | 'hist'
  const [val, setVal] = useState('');
  const open = q.status === 'open';
  const start = (m) => { setMode(mode === m ? '' : m); setVal(m === 'answer' ? q.text : m === 'edit' ? (open ? q.text : q.answer || q.text) : ''); };
  const id = `q-${q.id}`;
  return (
    <div className="form" data-testid="q-tools" style={{ marginTop: 6 }}>
      <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
        {open
          ? <button className="btn ghost small" data-testid="q-answer" disabled={busy} onClick={() => start('answer')}>Mark answered</button>
          : <button className="btn ghost small" data-testid="q-reopen" disabled={busy} onClick={() => save({ action: 'reopen', id: q.id })}>Reopen</button>}
        <button className="btn ghost small" data-testid="q-edit" disabled={busy} onClick={() => start('edit')}>Change the wording</button>
        <button className="btn ghost small" data-testid="q-hist" onClick={() => start('hist')}>{mode === 'hist' ? 'Hide the history' : 'History'}</button>
      </div>
      {mode === 'answer' || mode === 'edit' ? (
        <>
          <label htmlFor={id}>{mode === 'answer' ? 'The answer, as it will read under "Answered"' : open ? 'The question' : 'The answer'}</label>
          <textarea id={id} data-testid="q-text" value={val} onChange={(e) => setVal(e.target.value)} />
          <div style={{ marginTop: 8, display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            <button className="btn small" data-testid="q-save" disabled={busy || !val.trim()} onClick={async () => { if (await save(mode === 'answer' ? { action: 'answer', id: q.id, answer: val } : { action: 'edit', id: q.id, text: val })) setMode(''); }}>Save</button>
            <button className="btn ghost small" disabled={busy} onClick={() => setMode('')}>Cancel</button>
          </div>
        </>
      ) : null}
      {mode === 'hist' ? <HistPanel lines={q.history} /> : null}
    </div>
  );
}

export default function QuestionsPage({ setNote }) {
  const [data, setData] = useState(null);
  const [err, setErr] = useState('');
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [newQ, setNewQ] = useState('');

  const load = useCallback(async () => {
    const r = await api('office/officecontent/questions');
    if (r.status === 200) { setData(r.data); setErr(''); } else setErr(r.data.detail || `The questions could not be read (${r.status}).`);
  }, []);
  const [rootRef] = useLoadWhenShown(load);

  const DONE = { added: 'Question added to "Still open".', edit: 'Wording saved.', answer: 'Moved to "Answered".', reopen: 'Moved back to "Still open".', unchanged: 'Nothing was changed.' };
  async function save(body) {
    setBusy(true);
    const r = await api('office/officecontent/questions/save', { method: 'POST', body });
    setBusy(false);
    if (r.status === 200 || r.status === 201) {
      const { done, id, ...rest } = r.data;            // eslint-disable-line no-unused-vars
      setData(rest);
      setNote(`${DONE[done] || 'Saved.'} Kept with who and when.`);
      return true;
    }
    setNote(r.data.detail || `Not saved (${r.status}).`);
    if (r.status === 404 || r.status === 409) load();
    return false;
  }

  const open = data ? data.open : [];
  const answered = data ? data.answered : [];
  return (
    <div data-testid="page-questions" ref={rootRef}>
      <h2>Questions</h2>
      {err ? <div className="note" role="alert" data-testid="questions-error">{err}</div> : null}
      {!data && !err ? <p className="small">Loading...</p> : null}
      {data ? <div className="grid g2"><div className="card" data-testid="q-open"><h3>Still open ({open.length})</h3><ol>{open.map((q) => (
        <li key={q.id} style={{ marginBottom: 8 }} data-testid="q-item">{q.text}{editing ? <QuestionTools q={q} save={save} busy={busy} /> : null}</li>
      ))}</ol></div>
      <div className="card" data-testid="q-answered"><h3>Answered</h3><ul>{answered.map((q) => (
        <li key={q.id} style={{ marginBottom: 8 }} data-testid="q-item">{q.answer || q.text}{editing ? <QuestionTools q={q} save={save} busy={busy} /> : null}</li>
      ))}</ul></div></div> : null}
      {editing && data ? (
        <div className="card form" data-testid="q-add-form"><h3>Add a question</h3>
          <label htmlFor="qNew">The question</label>
          <textarea id="qNew" data-testid="q-new" placeholder="Type the question" value={newQ} onChange={(e) => setNewQ(e.target.value)} />
          <div style={{ marginTop: 12, display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            <button className="btn" data-testid="q-add" disabled={busy || !newQ.trim()} onClick={async () => { if (await save({ action: 'add', text: newQ })) setNewQ(''); }}>Add question</button>
          </div>
        </div>
      ) : null}
      {data && data.can_manage ? (
        <div className="toolbar" data-testid="questions-manage">
          <button className="btn ghost small" data-testid="questions-edit" onClick={() => setEditing((e) => !e)}>{editing ? 'Stop changing the questions' : 'Keep the questions up to date (head office)'}</button>
          {editing ? <span className="small">Add, reword, mark answered or reopen: each change is kept with who and when.</span> : null}
        </div>
      ) : null}
    </div>
  );
}
