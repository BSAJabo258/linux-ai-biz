#!/usr/bin/env bash
# The machine side of BAU Watch's on-device test (.github/workflows/android.yml): a real
# OpenSSH server on port 22 that lets a key in only with BAU's own station line
# (src/bau/station.py key_line), and a real Jarvis server on 127.0.0.1:8766. Then it checks
# both from this machine with the ordinary ssh client before the emulator starts, and writes
# the arguments the on-device test reads. CI only: it changes this machine's SSH server.
set -euo pipefail
OUT="${1:?usage: host.sh OUT_DIR}"
mkdir -p "${OUT}"
ME="$(id -un)"
HERE="$(cd "$(dirname "$0")" && pwd)"

sudo apt-get install -y -qq openssh-server > /dev/null
sudo systemctl stop ssh.socket ssh.service 2> /dev/null || true
sudo mkdir -p /run/sshd
bau_bin="$(command -v bau)"
# the forced command's path (src/bau/station.py key_line)
[[ "${bau_bin}" == /usr/local/bin/bau ]] || sudo ln -sf "${bau_bin}" /usr/local/bin/bau

ssh-keygen -q -t ecdsa -b 256 -N "" -f "${OUT}/host"
ssh-keygen -q -t ecdsa -b 256 -m PEM -N "" -C bau-watch-e2e -f "${OUT}/tablet"
python3 -c "import sys; from bau.station import key_line; print(key_line(open(sys.argv[1]).read()))" \
  "${OUT}/tablet.pub" > "${OUT}/authorized_keys"
grep -q '^restrict,port-forwarding,permitopen="127.0.0.1:8766"' "${OUT}/authorized_keys"
chmod 600 "${OUT}/authorized_keys"
cat > "${OUT}/sshd_config" <<CONF
Port 22
ListenAddress 127.0.0.1
HostKey ${OUT}/host
AuthorizedKeysFile ${OUT}/authorized_keys
AllowUsers ${ME}
StrictModes no
UsePAM yes
PasswordAuthentication no
KbdInteractiveAuthentication no
AllowTcpForwarding local
AllowStreamLocalForwarding no
X11Forwarding no
PermitTunnel no
GatewayPorts no
CONF
sudo /usr/sbin/sshd -t -f "${OUT}/sshd_config"
sudo /usr/sbin/sshd -f "${OUT}/sshd_config" -E "${OUT}/sshd.log"

python3 "${HERE}/serve_jarvis.py" "${OUT}/bau-home" > "${OUT}/jarvis.log" 2>&1 &
for _ in $(seq 30); do curl -fs -o /dev/null http://127.0.0.1:8766/icon.svg && break; sleep 1; done

# From this machine first: the forced command prints Jarvis's address, the tunnel reaches him.
ssh_opts=(-i "${OUT}/tablet" -o StrictHostKeyChecking=accept-new
          -o UserKnownHostsFile="${OUT}/known_hosts" -o BatchMode=yes)
printed="$(ssh "${ssh_opts[@]}" "${ME}@127.0.0.1" "id; cat /etc/shadow" 2>&1 || true)"
echo "${printed}" | grep -q 'http://127.0.0.1:8766/?k=' || { echo "${printed}"; exit 1; }
if echo "${printed}" | grep -q 'uid='; then echo "a shell ran: the lock is broken"; exit 1; fi
key="$(echo "${printed}" | grep -o 'k=[A-Za-z0-9_-]*' | head -1 | cut -c3-)"
ssh "${ssh_opts[@]}" -N -L 18766:127.0.0.1:8766 "${ME}@127.0.0.1" &
tun=$!
for _ in $(seq 20); do curl -fs -o /dev/null "http://127.0.0.1:18766/watch?k=${key}" && break; sleep 1; done
curl -fs -H "X-Jarvis-Key: ${key}" http://127.0.0.1:18766/api/board | grep -q 'Weekly earnings report'
kill "${tun}"
echo "host checks passed: forced command, no shell, tunnel to the board"

b64() { base64 -w0 < "$1"; }
fp="$(ssh-keygen -lf "${OUT}/host.pub" | cut -d' ' -f2)"
{
  echo "-Pandroid.testInstrumentationRunnerArguments.require_server=1"
  echo "-Pandroid.testInstrumentationRunnerArguments.host=10.0.2.2"
  echo "-Pandroid.testInstrumentationRunnerArguments.user=${ME}"
  echo "-Pandroid.testInstrumentationRunnerArguments.fp=$(printf '%s' "${fp}" | base64 -w0)"
  echo "-Pandroid.testInstrumentationRunnerArguments.priv=$(b64 "${OUT}/tablet")"
  echo "-Pandroid.testInstrumentationRunnerArguments.pub=$(tr -d '\n' < "${OUT}/tablet.pub" | base64 -w0)"
} | tr '\n' ' ' > "${OUT}/gradle-args"
