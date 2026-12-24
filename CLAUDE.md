# Tiny office: notes for Claude

A game that runs Claude Code agents on the user's own computer. Details for people: `docs/guide.md` (Russian).

## If the user asks to install or start it

Talk to the user in their language and do the steps yourself:

1. Clone the repository if you are not inside it already. Ask where only if the home folder is a bad place.
2. Check `python3 --version` (3.11 or newer), `git --version`, `gh --version`, `claude --version`. Tell the user what is
   missing and ask before installing. The commands for macOS, Windows and Linux are in
   the table in `docs/guide.md`.
3. Check the logins: `gh auth status` and `claude auth status`. If one is missing, ask the user to run `gh auth login` or
   `claude auth login` in their own terminal. Never ask for passwords or tokens.
4. Start `python3 game.py` (on Windows `python game.py`) in the background, from the repository folder. It opens http://127.0.0.1:8766 and has to keep
   running while agents work.
5. Tell the user what to press: the GitHub door to connect a repository, «Рабочие часы» to choose shifts,
   «Дать задачу» to give a task. Do not connect repositories or give tasks yourself unless asked.

Every task uses the limit of the user's Claude subscription. Say so once.

## Rules

- Never expose `game.py` to the network: it acts in the user's name.
- Personal settings go to `settings.toml`, which git ignores. Do not edit `config.toml` for one person.
- If Claude Code has several logins, set `claude_config_dir` in `settings.toml`.

## Changing the code

- `game.py` only starts the game
- `office/server.py` serves the page and keeps the queue
- `office/dispatcher.py` runs `claude -p` in a separate worktree and checks the result
- `office/orders.py` handles connected repositories
- `office/system.py` has everything that differs between macOS, Linux and Windows
- `room/index.html` is the whole page
- `agents/` has the instructions of every agent, `rules/` the rules all of them follow
- `site/` builds a version of the page without the server
- `data/` is written by the game and never committed: queue, tasks, logs, copies of repositories

No libraries. Test on every system: `pip install ./tests/fake && python tests/test_game.py`, best in a virtual environment,
because it installs stand-ins named `claude` and `gh`.
