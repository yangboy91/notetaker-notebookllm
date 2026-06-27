"""macOS menu-bar entrypoint.

U1 ships the skeleton: the menu-bar icon, an idle status, and the Start / Stop /
Show-panel items wired to placeholders. Lifecycle wiring lands in later units
(capture U2, ASR U3, panel U4, summary U5, lifecycle/persistence U6).
"""

from __future__ import annotations

# rumps is a macOS-only dependency; importing it elsewhere (e.g. CI) is not expected.
import rumps

IDLE_TITLE = "📝"
RECORDING_TITLE = "🔴 rec"


class NoteTakerApp(rumps.App):
    def __init__(self) -> None:
        super().__init__(IDLE_TITLE, quit_button=None)
        self.menu = [
            "Start meeting",
            "Stop meeting",
            "Show panel",
            None,  # separator
            "Quit",
        ]
        self._set_idle()

    def _set_idle(self) -> None:
        self.title = IDLE_TITLE

    @rumps.clicked("Start meeting")
    def start_meeting(self, _) -> None:
        rumps.notification("AI Notetaker", "", "Capture is not wired yet (lands in U6).")

    @rumps.clicked("Stop meeting")
    def stop_meeting(self, _) -> None:
        rumps.notification("AI Notetaker", "", "Stop is not wired yet (lands in U6).")

    @rumps.clicked("Show panel")
    def show_panel(self, _) -> None:
        rumps.notification("AI Notetaker", "", "Live panel is not wired yet (lands in U4).")

    @rumps.clicked("Quit")
    def quit_app(self, _) -> None:
        rumps.quit_application()


def main() -> None:
    NoteTakerApp().run()


if __name__ == "__main__":
    main()
