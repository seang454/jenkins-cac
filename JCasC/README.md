# Jenkins JCasC Setup Guide (Ubuntu)

This folder contains `jenkins.yml` to automatically configure Jenkins (node label `istad`, shared libraries, SonarQube, credentials, and all 7 pipeline jobs) without creating each item manually in the UI.

---

## 1. What to Change in `jenkins.yml` Before Copying

Replace every `<...>` placeholder in `jenkins.yml` with your real values:

| Placeholder | What to Put | Example |
|---|---|---|
| `<YOUR_A8S_SONARQUBE_REPO_URL>` | Git URL for `a8s-sonarqube` shared library | `https://github.com/your-org/a8s-sonarqube.git` |
| `<YOUR_SONARQUBE_URL>` | Your SonarQube server URL | `https://sonarqube.example.com` |
| `<REGISTRY_USER>` | Harbor / Docker registry username | `robot$jenkins` |
| `<REGISTRY_PASSWORD>` | Harbor / Docker registry password or token | `your-registry-secret` |
| `<MICRO_INFRA_REPO_URL>` | Git URL of microservice infra repo (also used in `jobs:`) | `https://github.com/your-org/microservice-infra.git` |
| `<HARBOR_HOST/PROJECT>` | Harbor host + project path | `goharbor-itp.anajak-khmer.site/deployment-pipeline` |
| `<MICRO_GITOPS_REPO_URL>` | Git URL of microservice GitOps repo | `https://github.com/your-org/micro-gitops.git` |
| `<GITOPS_USER>` | GitHub/GitLab username with write access to GitOps | `your-git-user` |
| `<GITOPS_PAT_TOKEN>` | Personal Access Token for pushing to GitOps | `ghp_xxxxxxxxxxxx` |
| `<ARGOCD_SERVER_URL>` | ArgoCD server host/URL (used for `DESTROY_MODE`) | `https://argocd.example.com` |
| `<ARGOCD_USER>` | ArgoCD login username | `admin` |
| `<ARGOCD_PASSWORD>` | ArgoCD login password | `your-argocd-pass` |
| `<MONOLITH_INFRA_REPO_URL>` | Git URL of monolithic infra repo (also used in `jobs:`) | `https://github.com/your-org/monolith-infra.git` |
| `<MONOLITH_GITOPS_REPO_URL>` | Git URL of monolithic GitOps repo (SSH or HTTPS) | `git@github.com:your-org/monolith-gitops.git` |
| `<CALLBACK_SECRET_TOKEN>` | Shared secret matching `a8s-jenkins-callback-token` in Spring | `super-secret-callback-token` |
| `<DEFECTDOJO_API_TOKEN>` | DefectDojo API v2 token | `your-defectdojo-token` |

### Optional / Extra Notes
- **SSH key (`gitops-ssh`):** `jenkins.yml` reads `/var/lib/jenkins/.ssh/id_ed25519`. Make sure that private key exists on Ubuntu (or change the path to your key, e.g. `id_rsa`), and its public key is added as a Deploy Key with write access in your GitOps repo.
- **Unused sections:** If you only use **Microservice** or only **Monolithic**, you can delete the credentials and `createPipeline(...)` lines you don't need.
- **Private `infra-repo`:** If `<MICRO_INFRA_REPO_URL>` or `<MONOLITH_INFRA_REPO_URL>` is a private Git repo, add `credentials('infra-repo-creds')` inside the `remote { ... }` block of `createPipeline`.
- **JDK Tools (if using SonarQube):** In Jenkins UI **Manage Jenkins → Tools**, add JDK installations named `jdk21` / `jdk25` (matching `SONARQUBE_JDK_TOOL_PREFIX=jdk`).

---

## 2. Step-by-Step Setup on Ubuntu

### Step 1: Install Required Jenkins Plugins
In Jenkins UI (**Manage Jenkins → Plugins → Available plugins**), install:
1. **Configuration as Code** (`configuration-as-code`)
2. **Job DSL** (`job-dsl`)
3. **SonarQube Scanner** (`sonar`)

Then check the plugins that normally come with "Install suggested plugins". The full list is in the [main README](../README.md#before-you-start-install-the-plugins).

Restart Jenkins after installing, **before** you point it to `jenkins.yml`.

---

### Step 2: Copy `jenkins.yml` to Ubuntu
Copy your edited `jenkins.yml` to `/var/lib/jenkins/jenkins.yml` on the Ubuntu server, then set ownership and permissions:

```bash
sudo chown jenkins:jenkins /var/lib/jenkins/jenkins.yml
sudo chmod 600 /var/lib/jenkins/jenkins.yml
```

*(Confirm your Jenkins home is `/var/lib/jenkins` under **Manage Jenkins → System → Home directory**.)*

---

### Step 3: Point Jenkins to `jenkins.yml`
Edit the Jenkins systemd service:

```bash
sudo systemctl edit jenkins
```

Add these lines and save:

```ini
[Service]
Environment="CASC_JENKINS_CONFIG=/var/lib/jenkins/jenkins.yml"
```

---

### Step 4: Restart Jenkins
```bash
sudo systemctl daemon-reload
sudo systemctl restart jenkins
```

Wait ~30 seconds and refresh the Jenkins UI. You should see:
- Node label `istad` applied
- Global Shared Libraries (`share_lib`, `a8s-sonarqube`) configured
- All credentials created under **Manage Jenkins → Credentials**
- All 7 pipeline jobs created on the Dashboard

---

### Step 5: Sync Job Parameters (One-Time per Job)
1. Click **Build Now** once on each newly created job (it is normal if the first run stops on parameter validation).
2. Refresh the job page — **Build Now** will become **Build with Parameters**, with all input variables loaded automatically from each `Jenkinsfile`.

---

## 3. How to Update `jenkins.yml` Later
Whenever you edit `/var/lib/jenkins/jenkins.yml`, you do **not** need to restart Jenkins:
1. Go to **Manage Jenkins → Configuration as Code**
2. Click **Reload existing configuration**
