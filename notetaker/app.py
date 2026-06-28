"""macOS menu-bar entrypoint.

Wires the menu-bar Start / Stop items to a :class:`~notetaker.session.Session`:
Start begins background capture + transcription (segments print to the console);
Stop summarizes the meeting and saves a markdown notes file.
"""

from __future__ import annotations

import rumps

from .config import ConfigError, load_config
from .preflight import blockers, preflight
from .session import Session

IDLE_TITLE = "〰️"
RECORDING_TITLE = "🔴"


class NoteTakerApp(rumps.App):
    def __init__(self) -> None:
        super().__init__("AI Notetaker", title=IDLE_TITLE, quit_button=None)
        self.menu = ["Start meeting", "Stop meeting", None, "Quit"]
        self._session: Session | None = None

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

        try:
            session = Session(config)
            session.start()
        except Exception as exc:  # ASRModelError, AudioDeviceError, etc.
            rumps.notification("AI Notetaker", "Could not start", str(exc))
            return
        self._session = session
        self.title = RECORDING_TITLE
        rumps.notification("AI Notetaker", "", "Recording. Transcript prints to the console.")

    @rumps.clicked("Stop meeting")
    def stop_meeting(self, _) -> None:
        if self._session is None:
            rumps.notification("AI Notetaker", "", "No meeting is running.")
            return
        session, self._session = self._session, None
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

    @rumps.clicked("Quit")
    def quit_app(self, _) -> None:
        if self._session is not None:
            self._session.stop()
        rumps.quit_application()


def main() -> None:
    NoteTakerApp().run()


if __name__ == "__main__":
    main()
