#!/bin/bash
# Compiles one .ostw file with the OSTW CLI: prints the compiler's messages and writes the workshop code to <file>.out.txt.
# usage: tools/compile.sh "/absolute/path/to/file.ostw"      (relative imports in the main file resolve from the current folder)
OSTW=${OSTW:-$HOME/.config/Code/User/globalStorage/deltin.overwatch-script-to-workshop/Server/bin/linux-x64/Deltinteger}
echo -n "" | timeout 10 xclip -selection clipboard > /dev/null 2>&1
echo | timeout 180 "$OSTW" "$1" 2>&1 | grep -v "Unable to infer type"
timeout 10 xclip -o -selection clipboard > "$1.out.txt" 2>/dev/null
if grep -q "An exception was thrown\|Internal exception" "$1.out.txt"; then echo "!!! OSTW crashed: $(head -c 200 "$1.out.txt")"; fi
echo "--- output: $(wc -c < "$1.out.txt") bytes"
