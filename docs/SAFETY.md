# Safety rules

These hold for every version and every stage.

1. The source is read-only. Nothing on a card is changed, moved, renamed or deleted. Double Down never erases or formats cards.
2. Nothing is overwritten. An existing destination file that matches counts as verified; one that differs is reported and left alone.
3. Files appear under their real name only after they are fully written and flushed; partial `.ddpart` files are removed on cancel or error.
4. PASS means every file on every destination was re-read from disk and matched the source checksum.
5. Later stages work only from a verified copy, and only after a PASS.
6. Every run leaves a report on each destination and a session log in the window that can be copied.
