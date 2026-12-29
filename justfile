set shell := ["bash", "-euo", "pipefail", "-c"]

# Show available recipes
default:
    @just --list

# Alias for `just --list`
list:
    @just --list

# Copy example inventory & secrets files if they don't exist yet
init:
    @test -f inventory.ini || cp inventory.ini.example inventory.ini
    @test -f group_vars/jenkins.yml || cp group_vars/jenkins.yml.example group_vars/jenkins.yml
    @echo "Ready! Edit inventory.ini and group_vars/jenkins.yml before running 'just apply'."

# Test SSH connectivity to the Jenkins VM
ping:
    ansible jenkins -m ping

# Dry-run Ansible playbook (no changes applied)
check:
    ansible-playbook playbook.yml --check --diff

# Apply Jenkins JCasC, secrets, Docker access & pipelines
apply:
    ansible-playbook playbook.yml

# Only test that Jenkins can use Harbor, GitHub, SonarQube, Argo CD and DefectDojo
test:
    ansible-playbook playbook.yml --tags test

# Apply using an ansible-vault encrypted group_vars/jenkins.yml
apply-vault:
    ansible-playbook playbook.yml --ask-vault-pass

# Encrypt group_vars/jenkins.yml with ansible-vault
encrypt:
    ansible-vault encrypt group_vars/jenkins.yml

# Decrypt group_vars/jenkins.yml
decrypt:
    ansible-vault decrypt group_vars/jenkins.yml

# Edit encrypted group_vars/jenkins.yml in-place
edit-secrets:
    ansible-vault edit group_vars/jenkins.yml

# Check Jenkins systemd status & recent logs on the VM
logs:
    ansible jenkins -b -m shell -a "systemctl status jenkins --no-pager -l && journalctl -u jenkins -n 40 --no-pager"
