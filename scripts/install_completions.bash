#!/bin/bash
# Bash completion installer for clinical-pathway-miner
# Usage: source install_completions.bash

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLI_NAME="clinical-pathway-miner"
COMPLETION_SOURCE="$(dirname "$SCRIPT_DIR")/dist/cli.js"

# Check if CLI is built
if [ ! -f "$COMPLETION_SOURCE" ]; then
    echo "Error: CLI not found at $COMPLETION_SOURCE"
    echo "Please run 'npm run build' first."
    return 1 2>/dev/null || exit 1
fi

echo "Installing bash completion for $CLI_NAME..."

# Generate and install completion script
COMPLETION_SCRIPT=$(node "$COMPLETION_SOURCE" completion --bash 2>/dev/null)

if [ -z "$COMPLETION_SCRIPT" ]; then
    echo "Error: Failed to generate completion script"
    return 1 2>/dev/null || exit 1
fi

# Install to user's config directory
CONFIG_DIR="${HOME}/.config/${CLI_NAME}"
mkdir -p "$CONFIG_DIR"

echo "$COMPLETION_SCRIPT" > "$CONFIG_DIR/completion.bash"

# Add to bashrc if not already present
BASHRC="${HOME}/.bashrc"
COMPLETION_LINE="[ -f \"$CONFIG_DIR/completion.bash\" ] && source \"$CONFIG_DIR/completion.bash\""

if [ -f "$BASHRC" ]; then
    if ! grep -q "$CONFIG_DIR/completion.bash" "$BASHRC"; then
        echo "" >> "$BASHRC"
        echo "# Enable clinical-pathway-miner completion" >> "$BASHRC"
        echo "$COMPLETION_LINE" >> "$BASHRC"
        echo "Added completion to $BASHRC"
    else
        echo "Completion already configured in $BASHRC"
    fi
else
    echo "$COMPLETION_LINE" > "$BASHRC"
    echo "Created $BASHRC with completion"
fi

echo ""
echo "Bash completion installed successfully!"
echo ""
echo "To enable in your current shell, run:"
echo "  source $CONFIG_DIR/completion.bash"
echo ""
echo "Or restart your shell and the completion will be available."
