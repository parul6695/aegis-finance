# Moving to another laptop

For working on the Aegis code from a second or new computer. To just use Aegis, see
[Getting started](GETTING_STARTED.md).

The code, docs, website and releases are on GitHub. Your keys, statements and corrections are **not**,
on purpose. They exist only on your computer.

## 1. On the old laptop: save what isn't on GitHub

| What | Contains | How to move it |
|---|---|---|
| `.env` | Your API keys | A password manager. Never email it |
| `private/` | Statements and your corrections. Can't be recreated | The file below |
| `artifacts/` | Trained model, accuracy history, alerts already sent | The file below |

In the project folder, check that nothing is waiting to be pushed, then pack the two folders:

```bash
git status
git log --branches --not --remotes --oneline
tar czf ~/Desktop/aegis-private.tgz private artifacts
```

The file has real transactions in it and is not encrypted. Move it by AirDrop or an encrypted drive.

Statements kept elsewhere, such as Downloads, need copying too.

## 2. On the new laptop: get the code

Install [git](https://git-scm.com), [uv](https://docs.astral.sh/uv/) and the
[GitHub CLI](https://cli.github.com). Then:

```bash
gh auth login
gh auth setup-git
git clone https://github.com/parul6695/aegis-finance.git
cd aegis-finance
uv --no-config sync --group dev
uv run --no-config pytest -q
```

Tell git who you are, for this project only:

```bash
git config user.name "Your Name"
git config user.email "you@example.com"
```

## 3. Bring back your keys and data

Do this before you run Aegis for the first time:

```bash
cp .env.example .env
tar xzf ~/Desktop/aegis-private.tgz
```

Open `.env` and paste in your keys. Check `git status`: it should list nothing. Then see what Aegis finds:

```bash
uv run --no-config aegis-alerts
```

Linked cards need only the two Sophtron keys. You don't have to link your bank again.

## 4. Reconnect Claude and the daily check

**Claude Desktop:** install the
[extension](https://github.com/parul6695/aegis-finance/releases/latest/download/aegis-finance.mcpb) again.

**Claude Code:** run this in the project folder. It works for the folder you run it in:

```bash
claude mcp add aegis -- "$(which uv)" --directory "$PWD" run --no-config aegis-finance-mcp
claude mcp add aegis-demo -e AEGIS_DEMO_SAMPLE=1 -- "$(which uv)" --directory "$PWD" run --no-config aegis-finance-mcp
```

**Daily check (Mac):** turn it **off on the old laptop first**, or you get every alert twice.

```bash
uv run --no-config aegis-daily off     # old laptop
uv run --no-config aegis-daily on      # new laptop
uv run --no-config aegis-daily         # check that it's on, and when it last worked
```

For shorter commands and other modes, see [Daily check](DAILY_CHECK.md).

## 5. Clean up

- Delete `aegis-private.tgz` from both laptops.
- If you are giving up the old laptop, delete its project folder. Then make new OpenAI, Sophtron and Pushover
  keys and cancel the old ones.

## Accounts you need to release

GitHub, PyPI and TestPyPI. There are no publishing passwords to move: GitHub publishes to PyPI by itself. Keep
the recovery codes for all three somewhere other than your laptop.

## Working on two laptops

Run `git pull` before you start, and push when you finish. Git does not sync `.env`, `private/` or `artifacts/`,
so choose one laptop for real data and use sample data (`AEGIS_DEMO_SAMPLE=1`) on the other.
