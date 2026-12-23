# Terminal clips for the feature tour: statement import, then the safeguards.
# Run through record_features.sh, which prepares /tmp/aegis-tour (made-up data only).
Output ../out/clips/terminal.mp4

Set Shell "bash"
Set FontSize 34
Set Width 1920
Set Height 1080
Set Padding 60
Set Theme "Catppuccin Mocha"
Set TypingSpeed 45ms
Set WaitTimeout 90s

Hide
Type "source /tmp/aegis-tour/env.sh && clear"
Enter
Sleep 2s
Show
Sleep 500ms
Type "ls Downloads"
Enter
Sleep 1s
Type "aegis-import Downloads --yes"
Enter
Wait+Screen /imported/
Sleep 5s
Hide
Type "clear"
Enter
Sleep 500ms
Show
Sleep 300ms
Type "python show_guard.py"
Enter
Wait+Screen /flagged/
Sleep 7s
