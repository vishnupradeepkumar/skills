#!/usr/bin/env bash
set -euo pipefail

# Read-only macOS disk audit using dust + kondo.
# Never deletes files. Persists browser caches by excluding them from cleanup suggestions.

PROJECT_ROOTS=("$@")
if [ ${#PROJECT_ROOTS[@]} -eq 0 ]; then
  PROJECT_ROOTS=("$HOME/projects")
fi

echo "=== DISK FREE ==="
df -h /

echo ""
echo "=== APFS LOCAL SNAPSHOTS ==="
tmutil listlocalsnapshots / 2>/dev/null || echo "(unavailable)"

echo ""
echo "=== TOP-LEVEL SYSTEM & USERS (dust) ==="
if command -v dust >/dev/null 2>&1; then
  dust -P -c -b -d 1 -n 15 /Users /Applications /Library /opt 2>/dev/null || true
else
  echo "MISSING: dust (install with: brew install dust)"
fi

echo ""
echo "=== HOME BREAKDOWN (dust depth 2, top 20) ==="
if command -v dust >/dev/null 2>&1; then
  dust -P -c -b -d 2 -n 20 "$HOME" 2>/dev/null || true
fi

echo ""
echo "=== DEV BUILD CACHES (kondo dry-run) ==="
if command -v kondo >/dev/null 2>&1; then
  for root in "${PROJECT_ROOTS[@]}"; do
    if [ -d "$root" ] && [ -r "$root" ]; then
      echo "-- root: $root --"
      kondo -n "$root" 2>/dev/null || true
    fi
  done
else
  echo "MISSING: kondo (install with: brew install kondo)"
fi

echo ""
echo "=== DESKTOP UPDATER CACHES (excluding browser caches) ==="
find "$HOME/Library/Caches" -maxdepth 1 -iname "*updater*" -print0 2>/dev/null \
  | xargs -0 -r du -sh 2>/dev/null | sort -hr || true

echo ""
echo "=== TRASH & /private/tmp TOP ==="
du -sh "$HOME/.Trash" 2>/dev/null || true
du -sh /private/tmp/* /private/tmp/.pnpm-store 2>/dev/null | sort -hr | head -n 10 || true

echo ""
echo "=== HOMEBREW RECLAIMABLE ==="
if command -v brew >/dev/null 2>&1; then
  brew cleanup --dry-run 2>/dev/null | tail -n 3 || true
fi
