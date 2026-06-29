"""macOS menu-bar entrypoint.

Wires the menu-bar Start / Stop items to a :class:`~notetaker.session.Session`:
Start begins background capture + transcription (segments print to the console);
Stop summarizes the meeting and saves a markdown notes file.
"""

from __future__ import annotations

import webbrowser

import rumps

from .ask_server import AskServer
from .config import ConfigError, load_config
from .preflight import blockers, preflight
from .server import PanelServer
from .session import Session

IDLE_TITLE = "〰️"
RECORDING_TITLE = "🔴"


class NoteTakerApp(rumps.App):
    def __init__(self) -> None:
        super().__init__("AI Notetaker", title=IDLE_TITLE, quit_button=None)
        self.menu = [
            "Start meeting",
            "Stop meeting",
            "Show panel",
            None,
            "Ask my meetings",
            "Sync to notebook",
            None,
            "Quit",
        ]
        self._session: Session | None = None
        self._panel: PanelServer | None = None
        self._ask_server: AskServer | None = None

    @rumps.clicked("Start meeting")
    def start_meeting(self, _) -> None:
        if self._session is not None:
            rumps.notification("AI Notetaker", "", "A meeting is already running.")
            return
        try:
            config = load_config()
        except ConfigError as exc:
            rumps.notification("AI Notetaker", "Config error", str(exc))
            return

        # Preflight: catch silent-failure setups before recording (U1).
        issues = preflight(config)
        blocking = blockers(issues)
        if blocking:
            rumps.notification("AI Notetaker", "Can't start", blocking[0].message)
            return
        for warning in issues:  # only warns remain
            rumps.notification("AI Notetaker", "Heads up", warning.message)

        panel = PanelServer(config.panel_host, config.panel_port)
        try:
            session = Session(config, panel=panel)
            session.start()
        except Exception as exc:  # ASRModelError, AudioDeviceError, etc.
            rumps.notification("AI Notetaker", "Could not start", str(exc))
            return
        self._session = session
        self._panel = panel
        self.title = RECORDING_TITLE
        rumps.notification(
            "AI Notetaker", "", f"Recording. Live panel: {panel.url()}"
        )

    @rumps.clicked("Stop meeting")
    def stop_meeting(self, _) -> None:
        if self._session is None:
            rumps.notification("AI Notetaker", "", "No meeting is running.")
            return
        session, self._session = self._session, None
        self._panel = None
        self.title = IDLE_TITLE
        try:
            path = session.stop()
        except Exception as exc:
            rumps.notification("AI Notetaker", "Save failed", str(exc))
            return
        if path is None:
            rumps.notification("AI Notetaker", "", "Stopped — no speech captured.")
        else:
            rumps.notification("AI Notetaker", "Notes saved", str(path))

    @rumps.clicked("Show panel")
    def show_panel(self, _) -> None:
        if self._panel is None:
            rumps.notification("AI Notetaker", "", "Start a meeting first to open the live panel.")
            return
        webbrowser.open(self._panel.url())

    @rumps.clicked("Ask my meetings")
    def ask_meetings(self, _) -> None:
        try:
            config = load_config()
        except ConfigError as exc:
            rumps.notification("AI Notetaker", "Config error", str(exc))
            return
        if not config.opennotebook_enabled:
            rumps.notification(
                "AI Notetaker", "", "open-notebook is disabled (enable it in config.toml)."
            )
            return
        if self._ask_server is None:
            self._ask_server = AskServer(config)
        try:
            self._ask_server.start()  # idempotent
        except Exception as exc:
            rumps.notification("AI Notetaker", "Could not open Ask panel", str(exc))
            return
        webbrowser.open(self._ask_server.url())

    @rumps.clicked("Sync to notebook")
    def sync_notebook(self, _) -> None:
        try:
            config = load_config()
        except ConfigError as exc:
            rumps.notification("AI Notetaker", "Config error", str(exc))
            return
        if not config.opennotebook_enabled:
            rumps.notification(
                "AI Notetaker", "", "open-notebook is disabled (enable it in config.toml)."
            )
            return
        from .notebook_sync import sync_unsynced

        try:
            count = sync_unsynced(config)
        except Exception as exc:
            rumps.notification("AI Notetaker", "Sync failed", str(exc))
            return
        rumps.notification("AI Notetaker", "Synced", f"Pushed {count} note(s) to open-notebook.")

    @rumps.clicked("Quit")
    def quit_app(self, _) -> None:
        if self._session is not None:
            self._session.stop()
        if self._ask_server is not None:
            self._ask_server.stop()
        rumps.quit_application()


def main() -> None:
    NoteTakerApp().run()


if __name__ == "__main__":
    main()
