with open('ping_monitor.pyw', 'r', encoding='utf-8') as f:
    src = f.read()

# 1. Add always_on_top to settings dict
old_settings = '''settings = {
    "target":    TARGET,
    "threshold": TIMEOUT_THRESHOLD,
    "beep_count": BEEP_COUNT,
}'''
new_settings = '''settings = {
    "target":      TARGET,
    "threshold":   TIMEOUT_THRESHOLD,
    "beep_count":  BEEP_COUNT,
    "always_on_top": False,
}'''

# 2. Add toggle function before ContextMenu class
old_context = '''class ContextMenu(tk.Toplevel):'''
new_context = '''def toggle_always_on_top(app):
    settings["always_on_top"] = not settings["always_on_top"]
    app.attributes("-topmost", settings["always_on_top"])


class ContextMenu(tk.Toplevel):'''

# 3. Add menu item in _build, before the separator before Reset stats
old_misc = '''        self.separator(p)

        # ── Misc ─────────────────────────────────────────────────────────────
        self.item(p, "Reset stats", reset_stats)
        self.item(p, "Exit",        self._parent.on_close)'''
new_misc = '''        self.separator(p)

        # ── Misc ─────────────────────────────────────────────────────────────
        self.item(p, "Always on top", lambda: toggle_always_on_top(self._parent),
                  checked=settings["always_on_top"])
        self.item(p, "Reset stats", reset_stats)
        self.item(p, "Exit",        self._parent.on_close)'''

for old, new in [(old_settings, new_settings), (old_context, new_context), (old_misc, new_misc)]:
    if old in src:
        src = src.replace(old, new)
        print("✓ patched:", old.strip()[:60])
    else:
        print("✗ NOT FOUND:", old.strip()[:60])

with open('ping_monitor.pyw', 'w', encoding='utf-8') as f:
    f.write(src)
