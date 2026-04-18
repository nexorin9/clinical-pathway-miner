#!/bin/zsh
# Zsh completion installer for clinical-pathway-miner
# Usage: source install_completions.zsh

set -e

SCRIPT_DIR="${0:A:h}"
CLI_NAME="clinical-pathway-miner"
COMPLETION_SOURCE="${${SCRIPT_DIR}:h}/dist/cli.js"

# Check if CLI is built
if [ ! -f "$COMPLETION_SOURCE" ]; then
    echo "Error: CLI not found at $COMPLETION_SOURCE"
    echo "Please run 'npm run build' first."
    return 1 2>/dev/null || exit 1
fi

echo "Installing zsh completion for $CLI_NAME..."

# Generate completion script
COMPLETION_SCRIPT=$(node "$COMPLETION_SOURCE" completion --zsh 2>/dev/null)

if [ -z "$COMPLETION_SCRIPT" ]; then
    echo "Error: Failed to generate completion script"
    return 1 2>/dev/null || exit 1
fi

# Install to user's config directory
CONFIG_DIR="${HOME}/.config/${CLI_NAME}"
mkdir -p "$CONFIG_DIR"

echo "$COMPLETION_SCRIPT" > "$CONFIG_DIR/_clinical-pathway-miner"

# Add to zshrc if not already present
ZSHRC="${HOME}/.zshrc"
COMPLETION_LINE="fpath=($CONFIG_DIR \$fpath) && autoload -U compinit && compinit"

if [ -f "$ZSHRC" ]; then
    if ! grep -q "$CONFIG_DIR" "$ZSHRC"; then
        echo "" >> "$ZSHRC"
        echo "# Enable clinical-pathway-miner completion" >> "$ZSHRC"
        echo "$COMPLETION_LINE" >> "$ZSHRC"
        echo "Added completion to $ZSHRC"
    else
        echo "Completion already configured in $ZSHRC"
    fi
else
    echo "$COMPLETION_LINE" > "$ZSHRC"
    echo "Created $ZSHRC with completion"
fi

echo ""
echo "Zsh completion installed successfully!"
echo ""
echo "To enable in your current shell, run:"
echo "  fpath=($CONFIG_DIR \$fpath) && autoload -U compinit && compinit"
echo ""
echo "Or restart your shell and the completion will be available."
