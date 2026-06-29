-- Double-clickable launcher for AI Notetaker.
-- Starts the menu-bar app detached (no Terminal window) and logs to
-- ~/meeting-notes/notetaker.log. Re-running while it's up does nothing.
on run
	-- Assumes the repo is cloned at ~/ai-notetaker. Adjust if you cloned elsewhere.
	set appBin to (do shell script "echo $HOME/ai-notetaker/.venv/bin/ai-notetaker")
	set isRunning to (do shell script "pgrep -f 'bin/ai-notetaker' >/dev/null 2>&1 && echo yes || echo no")
	if isRunning is "yes" then
		display notification "Already running — see the menu bar." with title "AI Notetaker"
	else
		do shell script "mkdir -p \"$HOME/meeting-notes\"; nohup " & quoted form of appBin & " >> \"$HOME/meeting-notes/notetaker.log\" 2>&1 &"
		display notification "Starting… click the menu-bar icon." with title "AI Notetaker"
	end if
end run
