# yt-learn

Learn from dense YouTube videos with an AI tutor.

- **`ytt`** is a small CLI. It saves an English YouTube transcript (with
  timestamps, title, channel, description and chapters) into a local Markdown
  library. It uses manual YouTube captions when a video has them. Otherwise
  it transcribes the audio locally with a Hugging Face model (Parakeet by
  default, or Whisper; on Apple silicon via MLX), and also saves YouTube's
  auto-captions beside it so an agent can cross-check names and unclear
  passages.
- **`/learn`** is a Claude Code skill. It reads the transcript, researches the
  background with web-search subagents, files that research into a shared
  knowledge base (`topics/`, `sources/`), and teaches you. Most questions get a
  plain explanation. When a question is genuinely debatable, or you take a
  stance, `/learn` researches every major side and acts as a fair, skeptical
  tutor.

The library is plain Markdown with YAML front matter. `library/AGENTS.md`
documents the schema, so any agent can read the library or extend it.

## Requirements

- macOS on Apple silicon (MLX), [`uv`](https://docs.astral.sh/uv/), `ffmpeg`,
  and Node.js. yt-dlp uses Node to solve YouTube's JavaScript challenges.
- English videos only. Non-English videos stop with a clear message.

## Install

```sh
uv tool install --editable .
ytt init
```

`/learn` is a project skill: it is available when Claude Code runs in this
repo. `ytt` is installed globally, so any agent can call it from anywhere.

The library lives at `~/Documents/YTTranscript/library`. To put it somewhere
else, set `YTLEARN_LIBRARY`. `ytt` never writes to the current directory. The
library is in `.gitignore` and stays local.

Upgrade the dependencies (do this when YouTube changes break fetching):

```sh
uv tool upgrade ytlearn        # or: uv tool install --editable . --reinstall
```

## One-time permissions (recommended)

`/learn` starts several background research agents. Without these
permissions, each agent asks you to approve every search and file write.
Merge these rules into `permissions.allow` in this repo's
`.claude/settings.local.json` (replace the path if your library lives
elsewhere). `Edit(...)` rules cover every file-writing tool.

Keep them in this repo, not in `~/.claude/settings.json`. `/learn` reads
transcripts, descriptions and web pages written by strangers. With
`WebFetch` allowed everywhere, text planted in one of those could make an
agent in any project fetch a URL that carries your files, with no prompt to
stop it. The skill tells agents to treat that text as data, but the
permission scope is the backstop.

```json
{
  "permissions": {
    "allow": [
      "Bash(ytt *)",
      "WebSearch",
      "WebFetch",
      "Edit(~/Documents/YTTranscript/library/**)"
    ]
  }
}
```

## `ytt` usage

```sh
ytt fetch <url-or-id>                    # save a transcript, print its path, rebuild the index
ytt fetch <url-or-id> --refresh          # fetch again
ytt fetch <url-or-id> --fast             # YouTube captions only (manual, else auto); no local model
ytt fetch <url-or-id> --force-local      # skip captions, transcribe locally (implies --refresh)
ytt fetch <url-or-id> --engine whisper   # use Whisper instead of Parakeet
ytt fetch <url-or-id> --until 30:00      # only the first 30 minutes (audio is cut locally before transcribing)
ytt find <id | url | title words>        # every word must appear in the title
ytt index                                # rebuild index.md and print library warnings
ytt verify                               # check new or changed source quotes (pages fetched in parallel)
ytt verify <slug> ... | --all            # check named sources, or every source again
ytt init                                 # create the library and AGENTS.md
ytt init --update                        # replace an out-of-date AGENTS.md (old copy: AGENTS.md.bak)
```

### Quote checks

Every claim in a source note carries a verbatim quote from the source's
page. `ytt verify` downloads each page (HTML or plain text) and checks that
every quote is really on it. Case, punctuation and typography may differ,
but the words may not, and `...` may skip only a few words. The result is
stored in the note (`quote_check`, with a fingerprint of the URL and
quotes), and `ytt index` warns about claims without quotes, quotes that
failed, and quotes edited since their last check. Pages it cannot read
(blocked, PDF, built by JavaScript) are listed as `unreachable` and retried
on a later day (or now, with `ytt verify <slug>` or `--all`); `/learn`
then checks those by hand. A separate subagent in `/learn` checks that each
quote actually supports the statement that cites it.

Source order: manual English captions alone → otherwise the local engine
writes `transcript.md`, and YouTube's auto-captions (if any) are saved as
`captions-auto.md` for cross-checking → `--fast` skips the local engine.

Local engines (`--engine`, default `parakeet`):

| Engine | Model | Notes |
|---|---|---|
| `parakeet` | `mlx-community/parakeet-tdt-0.6b-v2` | Default. English only, fast and accurate. Uses YouTube's language info to reject non-English. The first run downloads about 2.5 GB. |
| `whisper` | `mlx-community/whisper-large-v3-turbo` | Detects the language itself and rejects non-English; the engine for other languages once they are supported. The first run downloads about 1.6 GB. |

Temporary audio goes to the system temp folder, never into the library, and
is always deleted. Any failure (invalid URL, unavailable video, not English,
YouTube blocking, transcription error) prints one message and exits with
code 1. Nothing is written.

## `/learn` usage

```
/learn <youtube url>            # fetch, give an overview, ask what you want to learn
/learn <id or title words>      # resume a saved video
/learn                          # list saved videos
/learn --test <id or title>     # Socratic check of what you learned
```

## Library layout

```
library/
  AGENTS.md        # schema and conventions for any agent
  index.md         # generated by `ytt index`
  videos/<id>/transcript.md
  videos/<id>/sessions/YYYY-MM-DD-HHMM-<slug>.md
  topics/<slug>.md
  sources/<slug>.md
  outlets/<slug>.md  # internal: who owns and funds a domain, and its leaning
```

## Development

```sh
uv sync
uv run pytest                              # unit tests + coverage, offline
uv run pytest -m network -o addopts=""     # integration tests (hit YouTube and the web, download models)
```
