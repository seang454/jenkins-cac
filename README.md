# A8S Jenkins Configuration-as-Code (Ansible Automation)

Automates deploying [JCasC/jenkins.yml](JCasC/jenkins.yml), protected secrets (`/etc/jenkins/casc.env`), Docker socket permissions, SSH key generation, and systemd wiring on a bare-metal/VM Jenkins server.

## Quick Start

1. **Create your inventory** (gitignored):
   ```bash
   cp inventory.ini.example inventory.ini
   # Edit inventory.ini with your Jenkins VM IP and SSH user/key
   ```

2. **Create your secrets file** (gitignored):
   ```bash
   cp group_vars/jenkins.yml.example group_vars/jenkins.yml
   # Fill in your Harbor, GitHub PAT, Argo CD, Callback, and DefectDojo secrets
   # (Optional) Encrypt with: ansible-vault encrypt group_vars/jenkins.yml
   ```

3. **Run the Ansible playbook**:
   ```bash
   ansible-playbook playbook.yml
   # Or if encrypted with ansible-vault:
   ansible-playbook playbook.yml --ask-vault-pass
   ```

> **Note:** Make sure the **Configuration as Code** (`configuration-as-code`) and **Job DSL** (`job-dsl`) plugins are installed in Jenkins (or set `jenkins_install_plugins: true` in `group_vars/jenkins.yml`).
