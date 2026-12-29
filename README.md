# A8S Jenkins Configuration-as-Code (Ansible Automation)

Automates deploying [JCasC/jenkins.yml](JCasC/jenkins.yml), protected secrets (`/etc/jenkins/casc.env`), Docker socket permissions, SSH key generation, and systemd wiring on a bare-metal/VM Jenkins server.

## Before You Start: Install the Plugins

Install these by hand **before** you run the playbook, then restart Jenkins. Without them Jenkins can't read `jenkins.yml`, and it may not start.

In Jenkins open **Manage Jenkins → Plugins → Available plugins** and search for the ID.

**Always install these** (they are not part of "Install suggested plugins"):

| Plugin | ID | Why it is needed |
|---|---|---|
| Configuration as Code | `configuration-as-code` | Reads `jenkins.yml` |
| Job DSL | `job-dsl` | Creates the 7 pipeline jobs |
| SonarQube Scanner | `sonar` | SonarQube server settings, scan and quality gate |

**Check these under Installed plugins** (they normally come with "Install suggested plugins"; install any that are missing):

| Plugin | ID | Why it is needed |
|---|---|---|
| Pipeline | `workflow-aggregator` | Runs every `Jenkinsfile` |
| Pipeline: Groovy Libraries | `pipeline-groovy-lib` | Loads the shared library `share_lib` |
| Git | `git` | Clones the repositories |
| Credentials Binding | `credentials-binding` | Gives the pipelines their secrets |
| Plain Credentials | `plain-credentials` | Stores tokens and the Cosign key file |
| SSH Credentials | `ssh-credentials` | Stores the `gitops-ssh` key |
| Timestamper | `timestamper` | `timestamps()` in the pipelines |
| Workspace Cleanup | `ws-cleanup` | `cleanWs()` in the pipelines |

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

> **Note:** Keep `jenkins_install_plugins: false`. That option uses `jenkins-plugin-cli`, which normally comes only with the Docker image of Jenkins, and the playbook does not report it when the command fails.

## Test the Connections

The last stage of the playbook tests every service Jenkins needs. It runs on the Jenkins server as the `jenkins` user, with the logins that Jenkins received. It only logs in and reads; it never pushes or changes anything, and it never prints a secret.

| Tested | What it proves |
|---|---|
| Jenkins | It started with `jenkins.yml`, and all pipelines exist |
| SonarQube webhook | Jenkins listens for the results of SonarQube |
| Docker | The `jenkins` user may use Docker |
| Harbor | `registry_user` and `registry_password` work and may push to the project |
| GitHub token | `gitops_pat_token` can write to the microservice GitOps repo and read the others |
| GitHub SSH key | The deploy key can write to the monolithic GitOps repo |
| SonarQube | `sonarqube_token` works |
| Argo CD | `argocd_password` works |
| DefectDojo | `defectdojo_api_token` works |

Each line starts with `OK`, `FAIL` (with the reason) or `SKIP`. The playbook ends with an error if a line says `FAIL`; Jenkins itself is already configured then.

To run only the tests, without changing or restarting Jenkins (run the whole playbook once first):

```bash
ansible-playbook playbook.yml --tags test
```

## After the First Run on a New Server

1. **GitHub key:** the playbook prints an SSH public key at the end. Add it to the monolithic GitOps repository as a deploy key **with write access**.
2. **A8S login:** create an API token in Jenkins (your user → **Security → API Token**), put it in `JENKINS_API_TOKEN` of the A8S backend settings, and restart the orchestrator service.
3. **Check:** the 7 jobs are on the Dashboard, and the credentials are under **Manage Jenkins → Credentials**.
