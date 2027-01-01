# ~/.bashrc: executed by bash(1) for non-login shells.

# Exit early when not interactive
case $- in
    *i*) ;;
    *) return ;;
esac

# Source global definitions (Fedora standard)
if [ -f /etc/bashrc ]; then
    . /etc/bashrc
fi

# ---------------------------------------------------------------------------
# History
# ---------------------------------------------------------------------------
HISTCONTROL=ignoreboth      # no duplicates, no lines starting with a space
HISTSIZE=1000
HISTFILESIZE=2000
shopt -s histappend         # append instead of overwrite
shopt -s checkwinsize       # update LINES/COLUMNS after each command

# ---------------------------------------------------------------------------
# PATH (single place, no duplicates)
# ---------------------------------------------------------------------------
path_prepend() {
    case ":$PATH:" in
        *":$1:"*) ;;
        *) PATH="$1:$PATH" ;;
    esac
}
path_prepend "$HOME/.local/bin"
path_prepend "$HOME/.local/go/bin"
path_prepend "$HOME/go/bin"
path_prepend "$HOME/.keploy/bin"
export PATH
export SCCACHE_IDLE_TIMEOUT=120
export TF_PLUGIN_CACHE_DIR="$HOME/.cache/terraform-plugins"
[ -d "$TF_PLUGIN_CACHE_DIR" ] || mkdir -p "$TF_PLUGIN_CACHE_DIR"

# ---------------------------------------------------------------------------
# Less / lesspipe (cached in ~/.cache/bash-init.sh below)
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Prompt (fallback when starship is not installed)
# ---------------------------------------------------------------------------
color_prompt=
case "$TERM" in
    xterm-color|*-256color) color_prompt=yes ;;
esac

if [ "$color_prompt" = yes ]; then
    PS1='\[\033[01;32m\]\u@\h\[\033[00m\]:\[\033[01;34m\]\w\[\033[00m\]\$ '
else
    PS1='\u@\h:\w\$ '
fi

case "$TERM" in
    xterm*|rxvt*)
        PS1="\[\e]0;\u@\h: \w\a\]$PS1"
        ;;
esac
unset color_prompt

# ---------------------------------------------------------------------------
# Colors for grep / dircolors (dircolors cached in ~/.cache/bash-init.sh below)
# ---------------------------------------------------------------------------
if [ -x /usr/bin/dircolors ]; then
    alias grep='grep --color=auto'
    alias fgrep='fgrep --color=auto'
    alias egrep='egrep --color=auto'
fi

# ---------------------------------------------------------------------------
# Local aliases file
# ---------------------------------------------------------------------------
[ -f ~/.bash_aliases ] && . ~/.bash_aliases

# ---------------------------------------------------------------------------
# Programmable completion (skip if /etc/bashrc already loaded bash-completion)
# ---------------------------------------------------------------------------
if ! shopt -oq posix && [[ -z "${BASH_COMPLETION_VERSINFO:-}" ]]; then
    if [ -f /usr/share/bash-completion/bash_completion ]; then
        . /usr/share/bash-completion/bash_completion
    elif [ -f /etc/bash_completion ]; then
        . /etc/bash_completion
    fi
fi

# ---------------------------------------------------------------------------
# Navigation and listing
# ---------------------------------------------------------------------------
alias cr="printf '\033[2J\033[3J\033[H'"
alias ..="cd .."

# ---------------------------------------------------------------------------
# System (Fedora / dnf)
# ---------------------------------------------------------------------------
alias upgrade="sudo dnf upgrade --refresh -y && flatpak update -y && sudo dnf autoremove -y"
alias lstk="npx -y @localstack/lstk"

# ---------------------------------------------------------------------------
# Config editing
# ---------------------------------------------------------------------------
alias opbash='zed ~/.bashrc'
alias rebash='source ~/.bashrc'

if command -v micro >/dev/null 2>&1; then
    export EDITOR=micro
    export VISUAL=micro
fi

# ---------------------------------------------------------------------------
# Functions
# ---------------------------------------------------------------------------

# Query cheat.sh
cheat() {
    if [ $# -eq 0 ]; then
        echo "Usage: cheat <topic>" >&2
        return 1
    fi
    curl -fsS "https://cheat.sh/${*// /+}"
}

# ---------------------------------------------------------------------------
# Shell Prompt, History & Rice Tools (init scripts cached in ~/.cache/bash-init.sh)
# ---------------------------------------------------------------------------
alias fastfetch="$HOME/.config/fastfetch/fastfetch-rotate.sh"
alias rebash-cache='rm -f "$HOME/.cache/bash-init.sh" && source ~/.bashrc'


[ "$TERM" = "xterm-kitty" ] && alias ssh="kitten ssh"

# >>> rice-cli >>>
export EZA_COLORS="reset:di=1;34:ln=36:ex=32:da=2;37:ur=90:uw=90:ux=90:gr=90:gw=90:gx=90:tr=90:tw=90:tx=90"
alias ls='eza --group-directories-first'
alias ll='eza -la --group-directories-first --git'
alias lt='eza --tree --level=2'
alias cat='command bat --paging=never'
export MANROFFOPT="-c"
export MANPAGER="sh -c 'col -bx | bat -l man -p'"
# <<< rice-cli <<<





# >>> rice-tui >>>

if command -v zoxide >/dev/null 2>&1; then
  export _ZO_FZF_OPTS="$FZF_DEFAULT_OPTS --preview 'eza -la --color=always {2..} 2>/dev/null || ls -la {2..}'"
fi

find() {
  if [[ $# -eq 0 && -t 0 && -t 1 ]] && command -v fzf >/dev/null 2>&1; then
    local out key sel
    if command -v fd >/dev/null 2>&1; then
      out="$(fd --hidden --follow --exclude .git --exclude node_modules --exclude target 2>/dev/null | fzf --exact --tiebreak=end,length --expect=ctrl-p --header='Enter: zed/cd | Ctrl-P: print path' --preview 'if [ -d {} ]; then eza -la --color=always {} 2>/dev/null || ls -la {}; else bat --color=always --style=numbers --line-range :120 {} 2>/dev/null || head -n 120 {}; fi' || true)"
    else
      out="$(command find . -mindepth 1 \( -name .git -o -name node_modules -o -name target \) -prune -o -print 2>/dev/null | sed 's|^\./||' | fzf --exact --tiebreak=end,length --expect=ctrl-p --header='Enter: zed/cd | Ctrl-P: print path' --preview 'if [ -d {} ]; then eza -la --color=always {} 2>/dev/null || ls -la {}; else bat --color=always --style=numbers --line-range :120 {} 2>/dev/null || head -n 120 {}; fi' || true)"
    fi
    key="$(head -n1 <<< "$out")"
    sel="$(sed -n '2p' <<< "$out")"
    [[ -z "$sel" ]] && return 0
    if [[ "$key" == "ctrl-p" ]]; then
      printf '%s\n' "$sel"
    elif [[ -d "$sel" ]]; then
      builtin cd -- "$sel"
    elif command -v zed >/dev/null 2>&1; then
      zed "$sel"
    else
      printf '%s\n' "$sel"
    fi
  else
    command find "$@"
  fi
}

unalias grep 2>/dev/null || true
grep() {
  if [[ $# -eq 0 && -t 0 && -t 1 ]] && command -v rg >/dev/null 2>&1 && command -v fzf >/dev/null 2>&1; then
    local out key sel file line
    out="$(rg --color=always --line-number --no-heading --smart-case "" 2>/dev/null \
      | fzf --ansi --delimiter : --expect=ctrl-p --header='Enter: zed file:line | Ctrl-P: print' \
        --preview 'bat --color=always --style=numbers --highlight-line {2} {1} 2>/dev/null || head -n 120 {1}' \
        --preview-window '+{2}/2' || true)"
    key="$(head -n1 <<< "$out")"
    sel="$(sed -n '2p' <<< "$out")"
    [[ -z "$sel" ]] && return 0
    if [[ "$key" == "ctrl-p" ]] || ! command -v zed >/dev/null 2>&1; then
      printf '%s\n' "$sel"
    else
      file="${sel%%:*}"
      line="${sel#*:}"
      line="${line%%:*}"
      zed "${file}:${line}"
    fi
  else
    command grep --color=auto "$@"
  fi
}

du() {
  if [[ $# -eq 0 && -t 0 && -t 1 ]] && command -v gdu >/dev/null 2>&1; then
    gdu
  else
    command du "$@"
  fi
}

ps() {
  if [[ $# -eq 0 && -t 1 ]] && command -v procs >/dev/null 2>&1; then
    procs
  else
    command ps "$@"
  fi
}

systemctl() {
  if [[ $# -eq 0 && -t 0 && -t 1 ]] && command -v fzf >/dev/null 2>&1; then
    local out key unit
    out="$(command systemctl list-units --type=service --all --no-legend --no-pager 2>/dev/null \
      | sed 's/^[[:space:]●]*//' \
      | fzf --expect=ctrl-l,ctrl-r --header='Enter: status | Ctrl-L: logs | Ctrl-R: restart' --preview 'SYSTEMD_COLORS=1 systemctl status {1} --no-pager 2>/dev/null' || true)"
    key="$(head -n1 <<< "$out")"
    unit="$(sed -n '2p' <<< "$out" | awk '{print $1}')"
    [[ -z "$unit" ]] && return 0
    case "$key" in
      ctrl-l) journalctl -u "$unit" -n 50 --no-pager ;;
      ctrl-r) sudo systemctl restart "$unit" && command systemctl status "$unit" --no-pager ;;
      *)      command systemctl status "$unit" ;;
    esac
  else
    command systemctl "$@"
  fi
}
# <<< rice-tui <<<
# >>> workspace-workflow >>>
# direnv hook is cached in ~/.cache/bash-init.sh below

health() {
  local ws="/home/ardaaras/antigravity"
  local rc=0
  local out

  if out="$(python3 "$ws/scripts/notes/vault_doctor.py" --lychee 2>&1)"; then
    printf '\033[32m[OK]\033[0m   vault_doctor (--lychee)\n'
  else
    printf '\033[31m[FAIL]\033[0m vault_doctor (--lychee)\n%s\n' "$out"
    rc=1
  fi

  if out="$(python3 "$ws/scripts/agent/agent_doctor.py" audit-security 2>&1)"; then
    printf '\033[32m[OK]\033[0m   agent_doctor (security)\n'
  else
    printf '\033[31m[FAIL]\033[0m agent_doctor (security)\n%s\n' "$out"
    rc=1
  fi

  if out="$(python3 "$ws/scripts/agent/agent_doctor.py" audit-tokens 2>&1)"; then
    printf '\033[32m[OK]\033[0m   agent_doctor (tokens)\n'
  else
    printf '\033[31m[FAIL]\033[0m agent_doctor (tokens)\n%s\n' "$out"
    rc=1
  fi

  if systemctl --user is-active --quiet notes-reports-backup.timer 2>/dev/null; then
    printf '\033[32m[OK]\033[0m   notes-reports-backup.timer\n'
  else
    printf '\033[31m[FAIL]\033[0m notes-reports-backup.timer (inactive)\n'
    rc=1
  fi

  if command -v rtk >/dev/null 2>&1 && command -v jq >/dev/null 2>&1; then
    if out="$(rtk gain -f json 2>/dev/null | jq -r '.summary | "\(.total_commands // 0) cmds, \(.total_saved // 0) tokens saved (\((.avg_savings_pct // 0) * 10 | round / 10)%)"' 2>/dev/null)" && [[ -n "$out" ]]; then
      printf '\033[36m[INFO]\033[0m rtk gain: %s\n' "$out"
    fi
  fi

  return "$rc"
}
# <<< workspace-workflow <<<
unset SSH_ASKPASS GIT_ASKPASS

alias ff='fastfetch'

# >>> battery-shortcuts >>>
alias bat80='asusctl battery limit 80 && echo "Battery charge limit set to 80%."'
alias batt='asusctl battery info'

pcstatus() {
  echo "=== POWER & PROFILE ==="
  tuned-adm active 2>/dev/null
  asusctl profile get 2>/dev/null | tr -s '\n'
  asusctl battery info 2>/dev/null
  echo "=== POWER & TEMP LIMITS ==="
  asusctl armoury list 2>/dev/null | grep -E "ppt_pl1_spl|ppt_pl2_sppt|nv_temp_target|current:" | grep -B0 -A1 -E "ppt_pl1_spl|ppt_pl2_sppt|nv_temp_target" | grep -v "^--$"
  echo "=== LIVE TEMP & POWER ==="
  printf "CPU: %s | %s\n" \
    "$(cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null)" \
    "$(sensors 2>/dev/null | awk '/Tctl:/{print $2; exit}')"
  nvidia-smi --query-gpu=name,temperature.gpu,power.draw,pstate --format=csv,noheader 2>/dev/null
  echo "=== DISPLAY ==="
  kscreen-doctor -o 2>/dev/null | grep -E "1920x1080|Vrr:"
}
# <<< battery-shortcuts <<<

# >>> bluetooth-shortcuts >>>
btfix() {
  local mac="${1:-3C:B0:ED:E2:D6:C7}"
  bluetoothctl power off && sleep 1 && bluetoothctl power on && sleep 1 && bluetoothctl connect "$mac"
}

buds() {
  local mac="3C:B0:ED:E2:D6:C7"
  bluetoothctl connect "$mac" 2>/dev/null || btfix "$mac"
}

usb-share() {
  if ! command -v adb >/dev/null 2>&1; then
    echo "Eksik araç: adb -> sudo dnf install -y android-tools" >&2
    return 1
  fi
  GNIREHTET_APK="$HOME/.local/opt/gnirehtet/gnirehtet.apk" "$HOME/.local/opt/gnirehtet/gnirehtet" run "$@"
}
# <<< bluetooth-shortcuts <<<

[ -f ~/.config/gemini-api/env ] && source ~/.config/gemini-api/env

# >>> rice-fzf >>>
[[ -f "$HOME/.config/fzf/theme.sh" ]] && source "$HOME/.config/fzf/theme.sh"
# <<< rice-fzf <<<

# >>> kzapret-on-demand >>>
kz() {
  case "${1:-tui}" in
    tui|"") kztop ;;
    panel)  systemctl --user start kzapret-panel.service && xdg-open "http://127.0.0.1:48922/" >/dev/null 2>&1 & ;;
    stop)   systemctl --user stop kzapret-panel.service && echo "kzapret-panel stopped" ;;
    *)      kz-hub "$@" ;;
  esac
}
# <<< kzapret-on-demand <<<

# >>> system-cleanup >>>
cleanup() {
  local before after
  before="$(df -BG --output=avail / | tail -n1 | tr -d ' G')"
  rm -rf "$HOME/.cache"/{go-build,uv,sccache,trivy,libdnf5,node-gyp,pip} 2>/dev/null
  if [[ "${1:-}" == "--all" ]]; then
    find "$HOME/antigravity/projects" -maxdepth 4 -type d -name target -exec rm -rf {} + 2>/dev/null
    command -v flatpak >/dev/null 2>&1 && flatpak uninstall --unused
  fi
  after="$(df -BG --output=avail / | tail -n1 | tr -d ' G')"
  printf 'Cleanup tamamlandı: %sG -> %sG boş (+%sG)\n' "$before" "$after" "$((after - before))"
  [[ "${1:-}" != "--all" ]] && echo "İpucu: Rust target/ + kullanılmayan Flatpak için: cleanup --all"
}
# <<< system-cleanup <<<

# >>> shell-init-cache >>>
_load_cached_shell_init() {
  local cache="$HOME/.cache/bash-init.sh"
  local stale=0
  local bin src

  if [[ ! -r "$cache" || "$HOME/.bashrc" -nt "$cache" ]]; then
    stale=1
  else
    for src in "$HOME/.dircolors" /usr/bin/lesspipe.sh; do
      [[ -e "$src" && "$src" -nt "$cache" ]] && { stale=1; break; }
    done
    if (( ! stale )); then
      for bin in atuin starship zoxide direnv wt; do
        for src in "/usr/bin/$bin" "$HOME/.local/bin/$bin"; do
          [[ -e "$src" && "$src" -nt "$cache" ]] && { stale=1; break 2; }
        done
      done
    fi
  fi

  if (( stale )); then
    mkdir -p "$HOME/.cache"
    local tmp="${cache}.$$"
    {
      echo "# Auto-generated by ~/.bashrc — regenerate with: rebash-cache"
      if [[ -x /usr/bin/lesspipe.sh ]]; then
        SHELL=/bin/sh /usr/bin/lesspipe.sh
      elif command -v lesspipe >/dev/null 2>&1; then
        SHELL=/bin/sh lesspipe
      fi
      if [[ -x /usr/bin/dircolors ]]; then
        if [[ -r "$HOME/.dircolors" ]]; then
          TERM=xterm-256color dircolors -b "$HOME/.dircolors"
        else
          TERM=xterm-256color dircolors -b
        fi
      fi
      command -v atuin >/dev/null 2>&1 && { atuin init bash; printf '\n'; }
      command -v starship >/dev/null 2>&1 && { starship init bash --print-full-init; printf '\n'; }
      command -v zoxide >/dev/null 2>&1 && { zoxide init bash --cmd cd; printf '\n'; }
      command -v direnv >/dev/null 2>&1 && { direnv hook bash; printf '\n'; }
      command -v wt >/dev/null 2>&1 && { wt config shell init bash; printf '\n'; }
    } >"$tmp" && mv -f "$tmp" "$cache"
  fi

  [[ -f "$HOME/.bash-preexec.sh" ]] && source "$HOME/.bash-preexec.sh"
  [[ -r "$cache" ]] && source "$cache"
}
_load_cached_shell_init
unset -f _load_cached_shell_init
# <<< shell-init-cache <<<
