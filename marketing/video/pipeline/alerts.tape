# Money alerts: the new findings once, then quiet. Uses the statements imported by features.tape.
Output ../out/clips/alerts.mp4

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
Sleep 400ms
Type "aegis-alerts"
Enter
Wait+Screen /charges? to check/
Sleep 5s
Type "aegis-alerts"
Enter
Wait+Screen /Nothing new/
Sleep 6s
