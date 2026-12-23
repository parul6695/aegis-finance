# Shot 2: Aegis inside Claude Code, on the bundled sample data only.
# Run through record_claude.sh (it prepares /tmp/aegis-demo/mcp.json and crops the result).
#
# The terminal is recorded 370 px taller than 1080. Claude Code's startup banner
# (account plan, org announcement) sits in that top strip, and record_claude.sh crops
# it away, so it never appears in the video.

Output ../out/clips/shot2_raw.mp4
Output ../out/clips/shot2_raw.txt

Set Shell "bash"
Set FontSize 30
Set Width 1920
Set Height 1450
Set Padding 40
Set Theme "Catppuccin Mocha"
Set TypingSpeed 45ms
Set WaitTimeout 240s

Hide
# Plain prompt, no inherited Claude Code session markers, no update notices.
Type "cd /tmp/aegis-demo && export PS1='$ ' && unset $(env | grep -o '^CLAUDE[A-Z_]*') && export DISABLE_AUTOUPDATER=1 && clear"
Enter
# Only Aegis may appear: no personal plugins or settings, and Claude Code's own chart tool
# is blocked, so the video never credits Aegis with something another tool drew.
Type "claude --strict-mcp-config --mcp-config mcp.json --permission-mode default --allowedTools 'mcp__aegis-demo__*' --setting-sources project --disallowedTools mcp__easel__chart"
Enter
Sleep 8s
# Trust prompt for /tmp/aegis-demo (first run only; harmless otherwise).
Down
Enter
Sleep 8s
Show

Sleep 1s
Type "Where does my money go, and is anything costing me more than it should? A few short lines, no table."
Sleep 800ms
Enter

# Wait for the price-increase finding, then hold on the finished answer.
Wait+Screen /12\.99/
Sleep 14s
