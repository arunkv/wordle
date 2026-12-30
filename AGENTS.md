# AGENTS.md

## Purpose
- This repository contains a Python Wordle solver with multiple solving strategies in `src`.

## Environment
- Use Python 3.12, as CI does. The pinned `pylint` needs 3.10 or later.
- Install dependencies from repository root:
  - `python -m pip install --upgrade pip`
  - `pip install -r requirements.txt`

## Common Commands
- Run solver:
  - `python src/wordle.py -d words/wordle-nyt-words-14855.txt`
- Run unit tests:
  - `python -m unittest discover -s tests -t .`
  - `(cd src && python -m unittest solvertests)`
- Run lint (matches CI):
  - `pylint --ignore=solvertests.py $(git ls-files '*.py')`

## Change Guidelines
- Keep changes minimal and scoped to the requested task.
- Do not commit generated binaries or temporary files.
- Preserve existing CLI behavior in `src/wordle.py` unless explicitly requested.
- Add or update tests in `tests/` when changing solver logic.

## Repository Notes
- Word list files are under `words`.
- CI includes Tests, Pylint and CodeQL workflows. The Qodana workflow is disabled.
