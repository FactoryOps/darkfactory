#!/bin/bash
# Wrapper script that adapts Codex CLI to Dark Factory's stdin→stdout protocol.
# Reads prompt from stdin, passes it to `codex exec --json`, and extracts
# the agent's response text using Python (because Codex concatenates JSON
# objects on single lines without delimiters, so grep/jq alone can't parse them).

set -euo pipefail

# Read prompt from stdin, run codex with --json, pipe through Python parser
cat | codex exec - --json 2>/dev/null | python3 -c "
import sys, json

decoder = json.JSONDecoder()
last_text = ''

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    pos = 0
    while pos < len(line):
        try:
            obj, end = decoder.raw_decode(line, pos)
            # Extract text from item.completed events with agent_message type
            if obj.get('type') == 'item.completed':
                item = obj.get('item', {})
                if item.get('type') == 'agent_message':
                    text = item.get('text', '')
                    if text:
                        last_text = text
            pos = end
            # skip whitespace between objects
            while pos < len(line) and line[pos] in ' \t':
                pos += 1
        except json.JSONDecodeError:
            break

print(last_text)
"
