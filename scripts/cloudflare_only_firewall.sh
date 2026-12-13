#!/usr/bin/env bash
# Lets ports 80 and 443 be reached only from Cloudflare's IP ranges. SSH and every other port stay
# as they are. On the server, as root: bash cloudflare_only_firewall.sh (DRY_RUN=1 only prints).
#
# !!! DO NOT APPLY YET. Apply only after EVERY domain served by this server goes through Cloudflare
# !!! with the proxy on. Today the Coolify panel, the root domain and the wildcard are not proxied,
# !!! so this script would cut them off. docs/deploy.md has the order of the steps.
#
# Why DOCKER-USER and not ufw: Coolify's proxy (Traefik) publishes 80/443 through Docker, and
# Docker's iptables rules run before ufw's, so ufw rules would stop no one. DOCKER-USER is the chain
# Docker leaves for the admin, checked before its own rules. --ctdir ORIGINAL keeps the replies to
# the server's own HTTPS calls (the Anthropic API, image pulls) out of the filter.
# Undo: iptables -F CLOUDFLARE-ONLY; ip6tables -F CLOUDFLARE-ONLY (an empty chain lets all through).
# The rules do not survive a reboot: docs/deploy.md runs this script again at boot.
set -euo pipefail

CHAIN=CLOUDFLARE-ONLY
IFACE=${IFACE:-$(ip route show default | awk '{print $5; exit}')} # the public interface

run() {
    if [[ ${DRY_RUN:-0} == 1 ]]; then echo "$*"; else "$@"; fi
}

# One CIDR per line from Cloudflare's official list. Stops before touching any rule if the list
# is empty or has anything else in it.
download() {
    local list
    list=$(curl --fail --silent --show-error --max-time 20 "$1")
    if [[ -z $list ]] || grep --quiet --invert-match --extended-regexp "$2" <<< "$list"; then
        echo "unexpected content from $1" >&2
        exit 1
    fi
    echo "$list"
}

# $1: iptables or ip6tables. $2: the Cloudflare ranges for that IP version.
apply() {
    local ipt=$1 ranges=$2 range port proto
    if ! "$ipt" -n -L DOCKER-USER > /dev/null 2>&1; then
        echo "WARNING: $ipt has no DOCKER-USER chain; ports 80/443 over it are NOT filtered" >&2
        return
    fi
    if "$ipt" -n -L "$CHAIN" > /dev/null 2>&1; then run "$ipt" -F "$CHAIN"; else run "$ipt" -N "$CHAIN"; fi
    for range in $ranges; do
        run "$ipt" -A "$CHAIN" -s "$range" -j RETURN
    done
    run "$ipt" -A "$CHAIN" -j DROP
    for port in 80 443; do
        for proto in tcp udp; do # udp: HTTP/3 on 443
            local rule=(DOCKER-USER -i "$IFACE" -p "$proto" -m conntrack --ctorigdstport "$port"
                --ctdir ORIGINAL -j "$CHAIN")
            "$ipt" -C "${rule[@]}" 2> /dev/null || run "$ipt" -I "${rule[@]}"
        done
    done
}

if [[ $(id -u) != 0 ]]; then
    echo "run as root (even with DRY_RUN=1: reading the chains needs it)" >&2
    exit 1
fi
[[ -n $IFACE ]] || { echo "no default route: set IFACE" >&2; exit 1; }

v4=$(download https://www.cloudflare.com/ips-v4 '^[0-9]{1,3}(\.[0-9]{1,3}){3}/[0-9]{1,2}$')
v6=$(download https://www.cloudflare.com/ips-v6 '^[0-9a-f:]+/[0-9]{1,3}$')
apply iptables "$v4"
apply ip6tables "$v6"
echo "80/443 on $IFACE now only from Cloudflare ($(wc -l <<< "$v4") IPv4, $(wc -l <<< "$v6") IPv6 ranges)"
