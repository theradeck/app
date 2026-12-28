// Where notes live when TheraDeck runs from app.py: in data/notes.json,
// through the server. store-browser.js offers the same functions.
const store = (() => {
  async function api(path, data) {
    let res;
    try {
      res = await fetch(path, data && {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data),
      });
    } catch { throw new Error("Can't reach TheraDeck. Is the server running?"); }
    if (res.status === 401 && !data) location.reload();
    const body = await res.json();
    if (!res.ok) throw new Error(body.error);
    return body;
  }
  return {
    list: () => api('/api/notes'),      // oldest first
    add: (text, thread) => api('/api/notes', { text, thread }),
    setThread: (id, thread) => api(`/api/notes/${id}/thread`, { thread }),
    setText: (id, text) => api(`/api/notes/${id}/text`, { text }),
    remove: id => api(`/api/notes/${id}/delete`, {}),
  };
})();
