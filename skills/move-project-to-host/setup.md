# One-time setup: let the destination scp from the source

Carry-over files (secrets, local data) don't go through GitHub. The destination pulls them from the source with scp. That needs an SSH server on the source, a key the source accepts, and a non-interactive login. Do this once per machine pair. The receive half's `fetch-carryover.sh` exits 2 until it works.

Agents: this file is for the human. Don't change SSH servers or keys yourself.

## 1. SSH server on the source

- **macOS:** System Settings → General → Sharing → **Remote Login**. Under *Allow access for*, pick **Only these users** and choose yourself. (`sudo systemsetup -setremotelogin on` also works, but Terminal needs Full Disk Access for it.)
- **Linux:** `sudo systemctl enable --now sshd` (the unit is `ssh` on Debian and Ubuntu).
- Check it: `nc -z localhost 22 && echo listening`.
- Recommended: key-only logins. Put this in `/etc/ssh/sshd_config.d/` (for example in `100-keys-only.conf`), then reload sshd. On macOS, toggling Remote Login off and on reloads it.

  ```text
  PasswordAuthentication no
  KbdInteractiveAuthentication no
  ```

- The SSH server listens on every interface. If the machines share a private network such as Tailscale, a firewall rule limiting port 22 to that network is worth adding.

## 2. A key the source accepts

1. On the destination, pick or create a key, ideally one used only for this. If your SSH keys live in a password manager's agent, create the key there and save just the public key on disk (for example `~/.ssh/id_<source>.pub`).
2. Append the public key to `~/.ssh/authorized_keys` on the source (`chmod 700 ~/.ssh && chmod 600 ~/.ssh/authorized_keys`).

## 3. Host alias on the destination

Add a block to the destination's `~/.ssh/config`. If you use `IdentitiesOnly yes`, you need the `IdentityFile` line so the agent offers the right key.

```text
Host <alias>
    HostName <source hostname or IP, e.g. a Tailscale MagicDNS name>
    User <your user on the source>
    IdentityFile ~/.ssh/id_<source>.pub
```

Then, on the source, set `source_ssh_host=<alias>` in `~/.config/move-project-to-host/config`. The send half writes it into each `HANDOFF.md`.

## 4. Test from the destination

```sh
ssh -o BatchMode=yes <alias> 'echo ok'
```

It has to succeed without prompting. If your agent asks you to approve each key use, approve it. `fetch-carryover.sh` sends all its SSH calls over one connection, so you only approve once per run.

If you'd rather not leave the SSH server running, turn it off between moves. The send half checks it and reminds you.
