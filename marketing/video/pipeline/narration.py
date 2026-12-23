"""The script. Each line is spoken, and shown as the caption, while it is being said.

(name, segment, earliest start within that segment, text). "answer" = when the answer appears.
"\\n" only breaks the caption. Segments are listed, in order, in build_video.py.
"""
LINES = [
    ("01-hook",     "title",  0.4, "Can't I just upload my bank statement to Claude?\nFor one question, yes."),
    ("02-after",    "title",  0.0, "Aegis is for everything after that."),
    ("03-import",   "import", 0.4, "Save your statements once. Aegis finds them,\nand keeps the files on your computer."),
    ("04-ask",      "claude", 0.3, "Ask Claude anything, any time,\nwith nothing to upload again."),
    ("05-answer",   "claude", "answer", "Tested code does the totals. Here, it caught\nSpotify going up two dollars a month."),
    ("06-alert",    "alerts", 0.3, "And you don't have to ask. A daily check alerts you\nto each new duplicate charge or price increase."),
    ("07-once",     "alerts", 0.0, "Once each, on your screen or your phone."),
    ("08-guard",    "guard",  0.3, "It masks card numbers, and flags hidden\ninstructions meant to trick the AI."),
    ("09-checks",   "dash",   0.3, "You can check its accuracy yourself,\nand see what every AI call costs."),
    ("10-sample",   "dash",   "answer", "These scores are on sample data."),
    ("11-learn",    "review", 0.3, "Got a category wrong? Fix it, retrain,\nand it learns from you."),
    ("12-together", "diff",   0.4, "Other tools do some of this.\nIt's rare to find it all in one place."),
    ("13-hood",     "hood",   0.4, "Under the hood: an MCP server, semantic search,\na three-agent crew, and full tracing."),
    ("14-end",      "end",    0.4, "That's Aegis: the money assistant that shows its work.\nMessage me to try it, or to collaborate."),
]
