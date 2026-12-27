# Archived ~/.bashrc aliases & functions (removed from active configs/bashrc on 2026-12-27)
# Load on demand:
#   source "$HOME/antigravity/configs/archive/bashrc-extras.sh"

# ---------------------------------------------------------------------------
# Aliases
# ---------------------------------------------------------------------------
alias watch-live='watch -n 1 ls -lh'
alias ports="ss -tulanp"
alias mem="free -m -h"
alias ...="cd ../.."
alias py="python3"
alias la='eza -a --group-directories-first'
alias e='micro'
alias bat100='asusctl battery oneshot 100 && echo "Battery set to one-shot 100% charge."'
alias steam-theme-fix='(pgrep -x steam >/dev/null && steam -shutdown 2>/dev/null && sleep 2); bash /home/ardaaras/antigravity/scripts/rice/gaming-rice.sh'

# Long-running command notification: sleep 10; alert
alias alert='notify-send --urgency=low -i "$([ $? = 0 ] && echo terminal || echo error)" "$(history | tail -n1 | sed -e "s/^\s*[0-9]\+\s*//;s/[;&|]\s*alert$//")"'

# ---------------------------------------------------------------------------
# Functions
# ---------------------------------------------------------------------------

# Ensure trailing newline and fail cleanly so Starship/Readline prompt never corrupts
unalias myip 2>/dev/null
myip() {
    local ip
    ip="$(curl -fsS --max-time 5 https://ifconfig.me)" || return 1
    printf '%s\n' "$ip"
}

# Extract any common archive format
extract() {
    if [ $# -eq 0 ] || [ ! -f "$1" ]; then
        echo "'${1:-}' is not a valid file"
        return 1
    fi
    case "$1" in
        *.tar.bz2|*.tbz2) tar xjf "$1" ;;
        *.tar.gz|*.tgz)   tar xzf "$1" ;;
        *.tar.xz|*.txz)   tar xJf "$1" ;;
        *.tar.zst|*.tzst) tar --zstd -xf "$1" ;;
        *.tar)            tar xf "$1" ;;
        *.bz2)            bunzip2 "$1" ;;
        *.gz)             gunzip "$1" ;;
        *.xz)             unxz "$1" ;;
        *.zst)            unzstd "$1" ;;
        *.rar)            unrar x "$1" ;;
        *.zip)            unzip "$1" ;;
        *.Z)              uncompress "$1" ;;
        *.7z)             7z x "$1" ;;
        *)                echo "'$1' can't be extracted via extract()"; return 1 ;;
    esac
}

# pv: small single files are printed with raw cat, larger ones go through pv.
pv() {
    if [[ $# -eq 1 && -f "$1" ]]; then
        local size
        size=$(stat -c%s -- "$1")
        if (( size < 100*1024*1024 )); then
            command cat -- "$1"
            return
        fi
    fi
    command pv "$@"
}

# Yazi directory-changing wrapper (reinstall yazi + theme via: bash ~/antigravity/scripts/rice/yazi-rice.sh)
y() {
  local tmp cwd
  tmp="$(mktemp -t "yazi-cwd.XXXXXX")"
  command yazi "$@" --cwd-file="$tmp"
  if cwd="$(command cat -- "$tmp")" && [[ -n "$cwd" && "$cwd" != "$PWD" ]]; then
    builtin cd -- "$cwd"
  fi
  rm -f -- "$tmp"
}

# ---------------------------------------------------------------------------
# CLI / TUI wrappers (archived from rice-cli & rice-tui)
# ---------------------------------------------------------------------------

# Requires: sudo dnf install -y duf
df() {
  if [[ $# -eq 0 && -t 1 ]] && command -v duf >/dev/null 2>&1; then
    duf
  else
    command df "$@"
  fi
}

diff() {
  if [[ $# -eq 2 && -t 1 && -f "$1" && -f "$2" ]] && command -v delta >/dev/null 2>&1; then
    delta "$1" "$2"
  else
    command diff "$@"
  fi
}

kill() {
  if [[ $# -eq 0 && -t 0 && -t 1 ]] && command -v fzf >/dev/null 2>&1; then
    local pids pid
    pids="$(ps -u "${USER:-$(id -un)}" -o pid=,pcpu=,pmem=,comm=,args= --sort=-pcpu | fzf -m --header='Select process(es) to kill (Tab: multi-select)' | awk '{print $1}' || true)"
    while IFS= read -r pid; do
      [[ -n "$pid" ]] && builtin kill "$pid"
    done <<< "$pids"
  else
    builtin kill "$@"
  fi
}

git() {
  if [[ $# -eq 1 && -t 0 && -t 1 ]] && command -v fzf >/dev/null 2>&1; then
    case "$1" in
      log)
        local out key hash
        out="$(command git log --oneline --decorate --color=always 2>/dev/null \
          | fzf --ansi --no-sort --expect=ctrl-p --header='Enter: show commit | Ctrl-P: print hash' \
            --preview 'git show --color=always {1} | (delta --paging=never 2>/dev/null || cat)' || true)"
        key="$(head -n1 <<< "$out")"
        hash="$(sed -n '2p' <<< "$out" | awk '{print $1}')"
        [[ -z "$hash" ]] && return 0
        if [[ "$key" == "ctrl-p" ]]; then
          printf '%s\n' "$hash"
        else
          command git show "$hash"
        fi
        return
        ;;
      switch|checkout)
        local branch
        branch="$(command git branch --all --color=never 2>/dev/null \
          | sed 's/^[* ]*//' | command grep -v -- '->' \
          | fzf --header='Enter: switch branch' \
            --preview 'git log --oneline --decorate --color=always -n 20 {} 2>/dev/null' || true)"
        [[ -z "$branch" ]] && return 0
        command git "$1" "${branch#remotes/origin/}"
        return
        ;;
    esac
  fi
  command git "$@"
}

docker() {
  if [[ $# -eq 1 && -t 0 && -t 1 ]] && command -v fzf >/dev/null 2>&1; then
    case "$1" in
      logs)
        local cid
        cid="$(command docker ps --format '{{.Names}}\t{{.Image}}\t{{.Status}}' 2>/dev/null \
          | fzf --header='Enter: follow logs' \
            --preview 'docker logs --tail 40 {1} 2>&1' \
          | awk '{print $1}' || true)"
        [[ -z "$cid" ]] && return 0
        command docker logs -f "$cid"
        return
        ;;
      exec)
        local cid
        cid="$(command docker ps --format '{{.Names}}\t{{.Image}}\t{{.Status}}' 2>/dev/null \
          | fzf --header='Enter: shell into container' \
            --preview 'docker inspect --format "Image: {{.Config.Image}}\nState: {{.State.Status}}\nPorts: {{.NetworkSettings.Ports}}" {1} 2>/dev/null' \
          | awk '{print $1}' || true)"
        [[ -z "$cid" ]] && return 0
        command docker exec -it "$cid" sh -c 'command -v bash >/dev/null 2>&1 && exec bash || exec sh'
        return
        ;;
    esac
  fi
  command docker "$@"
}
