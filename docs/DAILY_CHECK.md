# Daily check: on, off and other modes

The daily check looks for new duplicate charges and price increases, and alerts you once about each. It is
**off until you turn it on**, and works on a Mac.

## Switch modes

| I want to | Command |
|---|---|
| See if it's on, and when it last worked | `aegis-daily` |
| Turn it on, every day at 08:00 | `aegis-daily on` |
| Turn it on at another time, or change the time | `aegis-daily on --at 07:30` |
| Turn it off | `aegis-daily off` |
| Keep it off and check only when I choose | `aegis-daily run` |
| Try the alerts on sample data | `AEGIS_DEMO_SAMPLE=1 aegis-alerts` |

It stays on or off after a restart. Turning it off keeps your keys, statements and history, and Aegis still works
in Claude. While it's off, linked cards are not refreshed by Aegis and you get no alerts.

## Where to type the commands

**Installed with `uv tool install aegis-finance-mcp`:** in any folder, exactly as above.

**Working from the source code:** go to the project folder and put `uv run --no-config` in front:

```bash
cd ~/projects/aegis-finance          # or wherever you cloned it
uv run --no-config aegis-daily on
```

To use the short commands in any folder, run this once in the project folder, then open a new Terminal window:

```bash
echo "alias aegis-daily='uv --directory $PWD run --no-config aegis-daily'" >> ~/.zshrc
```

## Move it to another laptop

Keep it on for **one laptop only**, or you get every alert twice.

1. Old laptop: `aegis-daily off`
2. New laptop: set up Aegis with your keys ([Moving to another laptop](NEW_LAPTOP.md)), then `aegis-daily on`
3. New laptop: `aegis-daily` should say **ON** and, after a few minutes, show a last good check

To go back, do the same the other way round.

## Good to know

- **Asleep, shut down or offline at the chosen time?** It runs when the laptop is back, and tries every hour until
  that day's check works. You're told after 3 failed tries in a day, or 2 days without a good check.
- **Turned on after the chosen time?** Today's check starts right away if it hasn't been done yet.
- **Moved or renamed the project folder?** Run `aegis-daily on` again. The check runs from that folder.
- **Phone alerts** need `PUSHOVER_USER` and `PUSHOVER_TOKEN` in your settings file. `aegis-daily` shows which file
  that is. Without them, you get Mac notifications only.
- **Something wrong?** Details are in `artifacts/logs/daily.log`, in the same folder as your settings file.
