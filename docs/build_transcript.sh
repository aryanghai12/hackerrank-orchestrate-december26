#!/usr/bin/env bash
# Build agent-trace.zip and chat_transcript.zip from the Claude Code sessions for this checkout.
# Run from the repository root AFTER closing the Claude Code sessions, so their JSONL files are complete.
# Redacts API keys (Gemini AIza..., Groq gsk_..., Anthropic sk-ant-...) and the account email in the staged copies.
set -euo pipefail
cd "$(dirname "$0")/.."
SRC="$HOME/.claude/projects/-home-aryan-hackerrank-orchestrate-december26"
EMAIL_PATTERN="${EMAIL_PATTERN:?set EMAIL_PATTERN to the account email to redact}"

rm -rf agent-trace agent-trace.zip chat_transcript.zip
mkdir -p agent-trace/claude-code
for f in "$SRC"/*.jsonl; do
  cp "$f" agent-trace/claude-code/
  sid="$(basename "$f" .jsonl)"
  [ -d "$SRC/$sid" ] && cp -r "$SRC/$sid" agent-trace/claude-code/   # subagents and tool results
done

# Redact in the staged copies only.
find agent-trace -type f -print0 | xargs -0 sed -i -E \
  -e 's/AIza[0-9A-Za-z_-]{30,}/[REDACTED_GEMINI_KEY]/g' \
  -e 's/gsk_[0-9A-Za-z]{20,}/[REDACTED_GROQ_KEY]/g' \
  -e 's/sk-ant-[0-9A-Za-z_-]{10,}/[REDACTED_ANTHROPIC_KEY]/g' \
  -e "s/${EMAIL_PATTERN//./\\.}/[REDACTED_EMAIL]/g"

# Verify nothing sensitive is left.
if grep -rqE "AIza[0-9A-Za-z_-]{30,}|gsk_[0-9A-Za-z]{20,}|sk-ant-[0-9A-Za-z_-]{10,}" agent-trace \
   || grep -rqF "$EMAIL_PATTERN" agent-trace; then
  echo "secret or email still present in agent-trace/; aborting" >&2; exit 1
fi

python3 -m zipfile -c agent-trace.zip agent-trace/
python3 -m zipfile -t agent-trace.zip
python3 -m zipfile -c chat_transcript.zip log.txt agent-trace.zip
python3 -m zipfile -l chat_transcript.zip
python3 -m zipfile -t chat_transcript.zip
