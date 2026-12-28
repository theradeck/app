# TheraDeck

**Capture the insights from therapy that really land.** Not a transcript, not study notes: one or two sentences per card, to look back on between sessions.

Live at [theradeck.cc](https://theradeck.cc).

## How it works

- **Timeline:** every note is a blade of grass, with today at the left and the past to the right. Beneath it, the notes themselves scroll by as quotes.
- **Cards:** each note fills the screen. Swipe to move between them, and use the pencil to edit or delete one.
- **Threads:** put a note on a `~ thread ~`, then follow just that thread.

## Where notes are kept

On the published site, notes stay in your browser's local storage. There is no server, account or tracking, and the page's security policy blocks it from sending data anywhere. That also means:

- Notes don't sync between devices or browsers.
- Clearing browser data erases them, and Safari may do so after a week without a visit. Use **Backup** to save a copy.
- They aren't encrypted, so anyone who can use your browser can read them.

## Run it yourself

Requires Python 3 only. There are no dependencies.

```bash
python3 app.py                # run at http://localhost:8420, notes in data/notes.json
python3 app.py --build site   # write the static site
```

Both versions share the screens in `static/`. Only the storage differs: `store-server.js` or `store-browser.js`. A GitHub Action builds and publishes the site on every push to `main`.

## Credits

Idea and design by Ben. Code written with Claude (Anthropic).
