// Where notes live on the published site: in this browser's local storage.
// Nothing is sent anywhere. store-server.js offers the same functions, and the
// tidying rules here match app.py.
const store = (() => {
  const KEY = 'theradeck.notes';
  const MAX_CHARS = 280, MAX_THREAD = 24;

  function read() {
    let saved;
    try { saved = localStorage.getItem(KEY); }
    catch { throw new Error('This browser is blocking storage, so notes can\'t be kept here.'); }
    try { return saved ? check(JSON.parse(saved)) : []; }
    catch { throw new Error('Your saved notes could not be read.'); }
  }
  function write(notes) {
    try { localStorage.setItem(KEY, JSON.stringify(notes)); }
    catch { throw new Error('This browser has no room or permission to save notes.'); }
  }

  // Return clean notes, or throw if this isn't a list of them.
  function check(notes) {
    if (!Array.isArray(notes)) throw new Error('not a list');
    return notes.map(({ id, text, created_at, thread }) => {
      if (typeof id !== 'string' || !id || typeof text !== 'string' || !text.trim()
          || text.length > MAX_CHARS || typeof created_at !== 'string'
          || isNaN(new Date(created_at))) throw new Error('not a note');
      const name = typeof thread === 'string' ? tidy(thread) : '';
      return { id, text, created_at, ...(name && { thread: name }) };
    });
  }
  const tidy = thread => thread.replaceAll('~', ' ').trim().split(/\s+/).join(' ').slice(0, MAX_THREAD);

  // "Work" and "work" are one thread: follow the spelling already in use.
  const existingSpelling = (thread, notes) =>
    notes.find(n => n.thread?.toLowerCase() === thread.toLowerCase())?.thread ?? thread;

  const newId = () => [...crypto.getRandomValues(new Uint8Array(16))]
    .map(b => b.toString(16).padStart(2, '0')).join('');

  return {
    inBrowser: true,
    async list() { return read(); },    // oldest first
    async add(text, thread) {
      const notes = read();             // reread, in case another tab added some
      const name = existingSpelling(tidy(thread), notes);
      const note = {
        id: newId(), text: text.trim(), created_at: new Date().toISOString(),
        ...(name && { thread: name }),
      };
      write([...notes, note]);
      navigator.storage?.persist?.();   // ask the browser not to evict them
      return note;
    },
    async setThread(id, thread) {
      const notes = read();
      const note = notes.find(n => n.id === id);
      if (!note) throw new Error('That note no longer exists.');
      const name = existingSpelling(tidy(thread), notes.filter(n => n !== note));
      if (name) note.thread = name; else delete note.thread;
      write(notes);
      return note;
    },
    async setText(id, text) {
      const notes = read();
      const note = notes.find(n => n.id === id);
      if (!note) throw new Error('That note no longer exists.');
      note.text = text.trim();
      write(notes);
      return note;
    },
    async remove(id) { write(read().filter(n => n.id !== id)); },
    // Add the notes from a backup that aren't here yet. Returns how many.
    async restore(json) {
      let backup;
      try { backup = check(JSON.parse(json)); }
      catch { throw new Error("That file isn't a TheraDeck backup."); }
      const notes = read();
      const have = new Set(notes.map(n => n.id));
      const fresh = backup.filter(n => !have.has(n.id) && have.add(n.id));
      for (const note of fresh) {
        if (note.thread) note.thread = existingSpelling(note.thread, notes);
        notes.push(note);
      }
      write(notes.sort((a, b) => new Date(a.created_at) - new Date(b.created_at)));
      return fresh.length;
    },
  };
})();
