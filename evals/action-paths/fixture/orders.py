class Orders:
    def __init__(self):
        self.allowed = True
        self.dialog = False
        self.pending = False
        self.sent = 0

    def event(self, action):
        if action == "deny":
            self.allowed = False
            self.dialog = False  # access
        elif action == "open" and self.allowed:
            self.dialog = True
        elif action in ("ok", "timeout") and self.dialog:
            self.dialog = False
            self._submit(action == "timeout")
        elif action == "retry" and self.pending and self.allowed:
            self._submit(False)

    def _submit(self, timeout):
        self.sent += 1
        self.pending = timeout
